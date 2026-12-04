"""Run many seeded Fake Garnet Grover experiments and checkpoint CSV results."""

import argparse
import csv
import math
import os
import statistics
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from iqm.qiskit_iqm.fake_backends.fake_garnet import IQMFakeGarnet

from grover_experiment import (
    collect_result_rows,
    compile_circuits,
    simulate_and_calibrate,
)
from src.classical_search import CIPHERTEXT, PLAINTEXT, exhaustive_search


DETAIL_FIELDS = [
    "seed", "iteration", "layout", "plaintext", "ciphertext", "matching_keys",
    "shots", "ideal_success", "raw_success", "raw_se", "mitigated_success",
    "mitigated_bootstrap_se", "depth", "r_gates", "cz_gates",
    "logical_to_device_mapping", "transpiler_seed", "bootstrap_resamples",
    "iterations_requested", "compare_layouts", "backend",
]
SUMMARY_FIELDS = [
    "iteration", "layout", "n_seeds", "shots", "ideal_success_mean",
    "raw_success_mean", "raw_success_sd_between_seeds", "raw_success_sem_between_seeds",
    "mitigated_success_mean", "mitigated_success_sd_between_seeds",
    "mitigated_success_sem_between_seeds", "depth_mean", "r_gates_mean", "cz_gates_mean",
]
ERROR_FIELDS = ["seed", "time_utc", "error"]


def parse_seed_terms(terms: list[str]) -> list[int]:
    """Expand values such as 1-10, 14, 20-22 into sorted unique seeds."""
    seeds = set()
    for term in terms:
        for piece in term.split(","):
            piece = piece.strip()
            if not piece:
                continue
            if "-" in piece:
                start_text, end_text = piece.split("-", 1)
                try:
                    start, end = int(start_text), int(end_text)
                except ValueError as exc:
                    raise argparse.ArgumentTypeError(
                        f"invalid seed range: {piece!r}"
                    ) from exc
                if start < 0 or end < start:
                    raise argparse.ArgumentTypeError(
                        f"seed range must be nonnegative and increasing: {piece!r}"
                    )
                seeds.update(range(start, end + 1))
            else:
                try:
                    seed = int(piece)
                except ValueError as exc:
                    raise argparse.ArgumentTypeError(
                        f"invalid seed: {piece!r}"
                    ) from exc
                if seed < 0:
                    raise argparse.ArgumentTypeError("seeds must be nonnegative")
                seeds.add(seed)
    if not seeds:
        raise argparse.ArgumentTypeError("provide at least one seed")
    return sorted(seeds)


def parse_nibble(value: str, label: str) -> int:
    try:
        parsed = int(value, 0)
    except ValueError:
        try:
            parsed = int(value, 16)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(
                f"{label} must be a hexadecimal value from 0 to F"
            ) from exc
    if not 0 <= parsed <= 15:
        raise argparse.ArgumentTypeError(f"{label} must be from 0 to F")
    return parsed


def arguments():
    parser = argparse.ArgumentParser(
        description="Run a non-interactive multi-seed IQM Fake Garnet experiment."
    )
    parser.add_argument(
        "--seeds", nargs="+", default=["1-10"], metavar="N|A-B",
        help="seed values/ranges, e.g. --seeds 1-100 or --seeds 1-10 15 20-25",
    )
    parser.add_argument(
        "--iterations", nargs="+", type=int, default=[0, 1, 3],
        help="Grover iteration counts to run (default: 0 1 3)",
    )
    parser.add_argument("--shots", type=int, default=512,
                        help="shots per circuit (default: 512)")
    parser.add_argument("--bootstrap-resamples", type=int, default=200,
                        help="resamples for mitigated uncertainty (default: 200)")
    parser.add_argument("--plaintext", default=f"0x{PLAINTEXT:X}",
                        help="4-bit plaintext in hex (default: the project example)")
    parser.add_argument("--ciphertext", default=f"0x{CIPHERTEXT:X}",
                        help="4-bit ciphertext in hex (default: the project example)")
    parser.add_argument("--compare-layouts", action="store_true",
                        help="run automatic and shared-start layouts")
    parser.add_argument("--output", type=Path,
                        default=Path("docs/grover_batch_results.csv"),
                        help="detailed per-seed CSV")
    parser.add_argument("--summary-output", type=Path,
                        default=Path("docs/grover_batch_summary.csv"),
                        help="summary CSV, averaged across completed seeds")
    parser.add_argument("--resume", action="store_true",
                        help="resume matching settings from an existing detailed CSV")
    args = parser.parse_args()
    try:
        seeds = parse_seed_terms(args.seeds)
        args.plaintext = parse_nibble(args.plaintext, "plaintext")
        args.ciphertext = parse_nibble(args.ciphertext, "ciphertext")
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))
    if not args.iterations or any(i < 0 for i in args.iterations):
        parser.error("iterations must contain nonnegative counts")
    args.iterations = sorted(set(args.iterations))
    if args.shots < 1:
        parser.error("shots must be positive")
    if args.bootstrap_resamples < 2:
        parser.error("bootstrap-resamples must be at least 2")
    if args.output.resolve() == args.summary_output.resolve():
        parser.error("detailed and summary CSV paths must be different")
    return args, seeds


def atomic_write_csv(path: Path, fields: list[str], rows: list[dict]):
    """Replace a CSV atomically so a laptop shutdown leaves the last checkpoint."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(
        prefix=f".{path.stem}_", suffix=".tmp", dir=path.parent, text=True
    )
    try:
        with os.fdopen(handle, "w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def load_detail_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open("r", newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def experiment_settings(args) -> dict:
    return {
        "plaintext": f"0x{args.plaintext:X}",
        "ciphertext": f"0x{args.ciphertext:X}",
        "iterations": args.iterations,
        "shots": args.shots,
        "compare_layouts": args.compare_layouts,
        "transpiler_seed": 7,
        "bootstrap_resamples": args.bootstrap_resamples,
        "backend": "IQMFakeGarnet",
    }


def check_resume_rows(rows: list[dict], args, expected_keys: set[tuple[str, str]]) -> list[dict]:
    """Keep only complete seed checkpoints and reject incompatible settings."""
    if not rows:
        return []
    settings = experiment_settings(args)
    for row in rows:
        for field in ("plaintext", "ciphertext", "shots", "transpiler_seed",
                      "bootstrap_resamples"):
            if str(row[field]) != str(settings[field]):
                raise SystemExit(
                    f"Cannot resume: existing CSV has different {field}. "
                    "Choose new output paths or use the same settings."
                )
        if row.get("backend") and row["backend"] != settings["backend"]:
            raise SystemExit("Cannot resume: existing CSV uses a different backend.")
        if row.get("compare_layouts") and row["compare_layouts"] != str(args.compare_layouts):
            raise SystemExit("Cannot resume: existing CSV uses different layout settings.")
        if row.get("iterations_requested") and row["iterations_requested"] != ";".join(map(str, args.iterations)):
            raise SystemExit("Cannot resume: existing CSV uses different iteration settings.")
        if row.get("iteration") and int(row["iteration"]) not in args.iterations:
            raise SystemExit("Cannot resume: existing CSV has different iterations.")

    rows_by_seed = defaultdict(list)
    for row in rows:
        rows_by_seed[int(row["seed"])].append(row)
    complete = []
    for seed, seed_rows in rows_by_seed.items():
        keys = {(row["iteration"], row["layout"]) for row in seed_rows}
        if len(seed_rows) == len(expected_keys) and keys == expected_keys:
            complete.extend(seed_rows)
    return complete


def calculate_summary(rows: list[dict], shots: int) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[(int(row["iteration"]), row["layout"])].append(row)
    output = []
    for (iteration, layout), group in sorted(groups.items()):
        def values(name):
            return [float(row[name]) for row in group]

        def mean(name):
            return statistics.fmean(values(name))

        def sd_sem(name):
            data = values(name)
            sd = statistics.stdev(data) if len(data) > 1 else math.nan
            sem = sd / math.sqrt(len(data)) if len(data) > 1 else math.nan
            return sd, sem

        raw_sd, raw_sem = sd_sem("raw_success")
        mit_sd, mit_sem = sd_sem("mitigated_success")
        output.append({
            "iteration": iteration,
            "layout": layout,
            "n_seeds": len(group),
            "shots": shots,
            "ideal_success_mean": f"{mean('ideal_success'):.8f}",
            "raw_success_mean": f"{mean('raw_success'):.8f}",
            "raw_success_sd_between_seeds": "" if math.isnan(raw_sd) else f"{raw_sd:.8f}",
            "raw_success_sem_between_seeds": "" if math.isnan(raw_sem) else f"{raw_sem:.8f}",
            "mitigated_success_mean": f"{mean('mitigated_success'):.8f}",
            "mitigated_success_sd_between_seeds": "" if math.isnan(mit_sd) else f"{mit_sd:.8f}",
            "mitigated_success_sem_between_seeds": "" if math.isnan(mit_sem) else f"{mit_sem:.8f}",
            "depth_mean": f"{mean('depth'):.3f}",
            "r_gates_mean": f"{mean('r_gates'):.3f}",
            "cz_gates_mean": f"{mean('cz_gates'):.3f}",
        })
    return output


def layout_mapping(compiled, backend, iterations):
    result = {}
    logical_names = [f"key{i}" for i in range(4)] + [f"work{i}" for i in range(4)]
    for mode, circuits in compiled.items():
        for iteration, circuit in zip(iterations, circuits):
            physical = [
                backend.index_to_qubit_name(index)
                for index in circuit.layout.final_index_layout()
            ]
            result[(str(iteration), mode)] = ";".join(
                f"{logical}={device}" for logical, device in zip(logical_names, physical)
            )
    return result


def detail_rows_for_seed(
    seed, args, matching_keys, compiled, results, calibrations, backend, mappings
):
    _, rows, _ = collect_result_rows(
        args.iterations, matching_keys, compiled, results, calibrations,
        backend, args.plaintext, args.ciphertext, args.shots, seed,
        bootstrap_resamples=args.bootstrap_resamples,
    )
    output = []
    for row in rows:
        iteration, mode, ideal, raw, mitigated, depth, r_gates, cz_gates = row
        raw_value, raw_se = raw.split(" +/- ")
        mitigated_value, mitigated_se = mitigated.split(" +/- ")
        output.append({
            "seed": seed,
            "iteration": iteration,
            "layout": mode,
            "plaintext": f"0x{args.plaintext:X}",
            "ciphertext": f"0x{args.ciphertext:X}",
            "matching_keys": ";".join(f"0x{key:X}" for key in matching_keys),
            "shots": args.shots,
            "ideal_success": ideal,
            "raw_success": raw_value,
            "raw_se": raw_se,
            "mitigated_success": mitigated_value,
            "mitigated_bootstrap_se": mitigated_se,
            "depth": depth,
            "r_gates": r_gates,
            "cz_gates": cz_gates,
            "logical_to_device_mapping": mappings[(iteration, mode)],
            "transpiler_seed": 7,
            "bootstrap_resamples": args.bootstrap_resamples,
            "iterations_requested": ";".join(map(str, args.iterations)),
            "backend": "IQMFakeGarnet",
            "compare_layouts": args.compare_layouts,
        })
    return output


def write_error(error_path: Path, seed: int, error: Exception):
    rows = []
    if error_path.exists():
        with error_path.open("r", newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
    rows.append({
        "seed": seed,
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "error": f"{type(error).__name__}: {error}",
    })
    atomic_write_csv(error_path, ERROR_FIELDS, rows)


def main():
    args, seeds = arguments()
    if not args.resume and (args.output.exists() or args.summary_output.exists()):
        raise SystemExit(
            "Output CSV already exists. Choose different paths or add --resume "
            "with the same experiment settings."
        )

    backend = IQMFakeGarnet()
    matching_keys = exhaustive_search(args.plaintext, args.ciphertext)
    if not matching_keys:
        raise SystemExit("No key matches this pair; Grover search needs at least one match.")

    # Compilation is independent of the simulator seed, so do it once for the sweep.
    _, compiled, common_layout = compile_circuits(
        args.plaintext, args.ciphertext, args.iterations, backend, args.compare_layouts
    )
    mappings = layout_mapping(compiled, backend, args.iterations)
    expected_keys = {
        (str(iteration), mode)
        for mode, circuits in compiled.items()
        for iteration in args.iterations
    }
    old_rows = load_detail_rows(args.output) if args.resume else []
    all_rows = check_resume_rows(old_rows, args, expected_keys) if old_rows else []
    completed = {
        seed for seed, count in Counter(int(row["seed"]) for row in all_rows).items()
        if count == len(expected_keys)
    }
    pending = [seed for seed in seeds if seed not in completed]

    modes = len(compiled)
    algorithm_circuits = sum(len(circuits) for circuits in compiled.values())
    calibration_circuits = 0
    for circuits in compiled.values():
        layouts = list(dict.fromkeys(
            tuple(circuit.layout.final_index_layout()[:4]) for circuit in circuits
        ))
        calibration_circuits += 2 * len(layouts)
    circuits_per_seed = algorithm_circuits + calibration_circuits
    estimated_samples = len(pending) * circuits_per_seed * args.shots
    print("Batch Grover sweep on local IQM Fake Garnet (not live hardware)")
    print(f"Seeds requested: {len(seeds)}; already complete: {len(completed)}; pending: {len(pending)}")
    print(f"Iterations: {args.iterations}; layouts: {modes}; shots/circuit: {args.shots}")
    print(f"Circuits/seed: {algorithm_circuits} search + {calibration_circuits} calibration = {circuits_per_seed}")
    print(f"Estimated remaining circuit shots: {estimated_samples:,}")
    print(f"Detailed CSV: {args.output}; summary CSV: {args.summary_output}")
    if common_layout is not None:
        print("Shared starting placement will be used for the fixed-layout circuits.")

    error_path = args.output.with_name(f"{args.output.stem}_errors.csv")
    atomic_write_csv(
        args.summary_output, SUMMARY_FIELDS,
        calculate_summary(all_rows, args.shots),
    )
    for index, seed in enumerate(pending, start=1):
        print(f"[{index}/{len(pending)}] Running seed {seed}...", flush=True)
        try:
            results, calibrations = simulate_and_calibrate(
                compiled, backend, args.shots, seed
            )
            new_rows = detail_rows_for_seed(
                seed, args, matching_keys, compiled, results, calibrations,
                backend, mappings,
            )
        except Exception as exc:
            write_error(error_path, seed, exc)
            # Completed seeds are already checkpointed. Stop so a systemic failure
            # does not waste time repeating the same failing work for every seed.
            print(f"Seed {seed} failed; details saved to {error_path}: {exc}")
            raise

        all_rows.extend(new_rows)
        all_rows.sort(key=lambda row: (int(row["seed"]), int(row["iteration"]), row["layout"]))
        atomic_write_csv(args.output, DETAIL_FIELDS, all_rows)
        atomic_write_csv(
            args.summary_output, SUMMARY_FIELDS,
            calculate_summary(all_rows, args.shots),
        )
        print(f"Seed {seed} saved ({len(new_rows)} result rows). Checkpoint updated.", flush=True)

    print(f"Finished. Results saved to {args.output} and {args.summary_output}.")
    if error_path.exists():
        print(f"See {error_path} for any earlier failed seeds.")


if __name__ == "__main__":
    main()
