"""Compare two Grover circuit designs across fixed keys."""

import argparse
import csv
import getpass
import os
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from iqm.iqm_client.models import CircuitCompilationOptions, DDMode
from iqm.qiskit_iqm import IQMProvider
from qiskit import transpile

from grover_hardware_pilot import PARALLEL_SCRATCH_QUBIT_NAMES, T_LAYOUT_QUBIT_NAMES, save_counts
from src.classical_search import PLAINTEXT, encrypt
from src.grover_circuit import build_grover_circuit
from src.quantum_oracle import NUM_BITS


ORACLES = {"baseline": "t_layout_optimized", "specialized": "t_layout_specialized"}
PARALLEL_COMPARISON = {"baseline": "t_layout_specialized", "parallel_scratch": "parallel_scratch"}
ROUNDS = 2
OPTIMIZATION_LEVEL = 2
TRANSPILER_SEED = 3
# Balance baseline-first and specialized-first across the baseline CZ counts
# observed on the default T patch by swapping adjacent keys in alternate blocks.
DEFAULT_KEYS = (0, 1, 2, 3, 5, 4, 7, 6, 8, 9, 10, 11, 13, 12, 15, 14)


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", nargs="+", type=lambda value: int(value, 16),
                        default=DEFAULT_KEYS, help="fixed subset of hex keys in execution order")
    parser.add_argument("--shots", type=int, default=1024, help="shots per circuit")
    parser.add_argument("--keys-per-job", type=int, default=4)
    parser.add_argument("--compare-parallel-scratch", action="store_true",
                        help="compare the 53-CZ five-qubit circuit with the six-qubit design")
    parser.add_argument("--offline", action="store_true", help="preview with Fake Garnet")
    parser.add_argument("--submit", action="store_true", help="run the planned paid jobs")
    parser.add_argument("--output-dir", type=Path, default=Path("docs/hardware_pilot"))
    args = parser.parse_args()
    if len(set(args.keys)) != len(args.keys) or any(
        not 0 <= key < 1 << NUM_BITS for key in args.keys
    ):
        parser.error("--keys must contain distinct hexadecimal values from 0 to F")
    if args.shots < 1 or args.keys_per_job < 1:
        parser.error("--shots and --keys-per-job must be positive")
    if args.offline and args.submit:
        parser.error("--offline cannot be used with --submit")
    return args


def compile_sweep(backend, keys, oracles=ORACLES):
    """Compile one control per patch and alternate pair order across keys."""
    layouts = {
        variant: tuple(backend.qubit_name_to_index(name) for name in (
            PARALLEL_SCRATCH_QUBIT_NAMES if implementation == "parallel_scratch" else T_LAYOUT_QUBIT_NAMES
        ))
        for variant, implementation in oracles.items()
    }
    labels = [
        (key, variant)
        for index, key in enumerate(keys)
        for variant in (oracles if index % 2 == 0 else reversed(oracles))
    ]
    controls = {}
    circuits_by_label = {}
    for layout in dict.fromkeys(layouts.values()):
        group = [label for label in labels if layouts[label[1]] == layout]
        control = build_grover_circuit(
            PLAINTEXT, encrypt(keys[0], PLAINTEXT), 0, measure=True,
            implementation=oracles[group[0][1]],
        )
        circuits = [
            build_grover_circuit(
                PLAINTEXT, encrypt(key, PLAINTEXT), ROUNDS, measure=True,
                implementation=oracles[variant],
            )
            for key, variant in group
        ]
        compiled = transpile(
            [control, *circuits], backend=backend, initial_layout=list(layout),
            optimization_level=OPTIMIZATION_LEVEL, seed_transpiler=TRANSPILER_SEED,
        )
        for circuit in compiled:
            if tuple(circuit.layout.final_index_layout()[:NUM_BITS]) != layout[:NUM_BITS]:
                raise SystemExit("A circuit changed the measured key layout. No jobs submitted.")
        controls[layout] = compiled[0]
        circuits_by_label.update(zip(group, compiled[1:]))
    return controls, {label: circuits_by_label[label] for label in labels}, layouts


def target_rate(counts, key):
    """Compute a raw recovery rate from a bitstring histogram."""
    hits = sum(count for bits, count in counts.items() if int(bits.replace(" ", ""), 2) == key)
    return hits / sum(counts.values())


def batch_results(payload):
    """Report one row per key, with both variants and its shared control."""
    controls = payload.get("control_counts_by_variant")
    candidate = payload.get("candidate", "specialized")
    rows = {}
    for entry in payload["experiments"]:
        key, variant = entry["key"], entry["variant"]
        row = rows.setdefault(key, {
            "job_id": payload["job_id"], "key": f"0x{key:X}",
            "ciphertext": f"0x{encrypt(key, PLAINTEXT):X}",
            "first_variant": variant,
        })
        if controls is None:
            row["control_raw"] = target_rate(payload["control_counts"], key)
        else:
            row[f"{variant}_control_raw"] = target_rate(controls[variant], key)
        row[f"{variant}_raw"] = target_rate(entry["counts"], key)
        row[f"{variant}_cz"] = entry["cz"]
        row[f"{variant}_depth"] = entry["depth"]
    for row in rows.values():
        row["paired_gain_pp"] = 100 * (row[f"{candidate}_raw"] - row["baseline_raw"])
    return list(rows.values())


def main():
    args = arguments()
    if args.offline:
        from iqm.qiskit_iqm.fake_backends.fake_garnet import IQMFakeGarnet

        backend = IQMFakeGarnet()
    else:
        token = os.environ.get("IQM_RESONANCE_TOKEN") or getpass.getpass("IQM Resonance access token: ")
        provider = IQMProvider(
            "https://resonance.iqm.tech/", quantum_computer="garnet", token=token,
        )
        backend = provider.get_backend(use_metrics=True)

    requested_calibration = (
        getattr(getattr(backend, "architecture", None), "calibration_set_id", None)
        or getattr(backend, "calibration_set_id", None)
    )
    oracles = PARALLEL_COMPARISON if args.compare_parallel_scratch else ORACLES
    candidate = next(variant for variant in oracles if variant != "baseline")
    controls, paired, layouts = compile_sweep(backend, args.keys, oracles)
    batches = [
        args.keys[start:start + args.keys_per_job]
        for start in range(0, len(args.keys), args.keys_per_job)
    ]
    max_circuits = getattr(backend, "max_circuits", None)
    if max_circuits is not None and len(controls) + 2 * len(batches[0]) > max_circuits:
        raise SystemExit(f"Backend allows {max_circuits} circuits per job. Lower --keys-per-job.")
    total_circuits = 2 * len(args.keys) + len(controls) * len(batches)
    print(f"{backend.name}, calibration {requested_calibration or 'unknown'}")
    for variant, implementation in oracles.items():
        print(f"  {variant}: {implementation}, initial layout {layouts[variant]}")
    print(f"Plaintext 0x{PLAINTEXT:X}, {ROUNDS} rounds, dynamical decoupling enabled")
    print(f"{len(batches)} jobs, {total_circuits} circuits, {total_circuits * args.shots:,} shots")
    plans = []
    for batch_number, batch in enumerate(batches, 1):
        members = [(key, variant, circuit) for (key, variant), circuit in paired.items()
                   if key in batch]
        entries = [
            {"key": key, "ciphertext": encrypt(key, PLAINTEXT), "variant": variant,
             "cz": int(circuit.count_ops().get("cz", 0)), "depth": circuit.depth()}
            for key, variant, circuit in members
        ]
        plans.append((entries, [*controls.values(), *(circuit for _, _, circuit in members)]))
        print(f"Job {batch_number}: {len(controls)} zero-round control(s), then")
        for entry in entries:
            print(f"  K=0x{entry['key']:X}, C=0x{entry['ciphertext']:X} {entry['variant']}"
                  f" CZ={entry['cz']}, depth={entry['depth']}")
    if not args.submit:
        print("Preview complete. No jobs submitted.")
        return

    args.output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f_UTC")
    experiment_name = "hardware_parallel_scratch_key_sweep" if args.compare_parallel_scratch else "hardware_key_sweep"
    prefix = args.output_dir / f"{experiment_name}_{timestamp}"
    options = CircuitCompilationOptions(dd_mode=DDMode.ENABLED)
    rows = []
    for batch_number, (entries, circuits) in enumerate(plans, 1):
        job = backend.run(circuits, shots=args.shots, circuit_compilation_options=options)
        job_id = job.job_id()
        print(f"Submitted batch {batch_number}/{len(plans)}: {job_id}", flush=True)
        result = job.result()
        execution_calibration = {
            str(experiment.calibration_set_id)
            for experiment in getattr(result, "results", ())
            if getattr(experiment, "calibration_set_id", None)
        }
        control_counts = {layout: result.get_counts(index) for index, layout in enumerate(controls)}
        for index, entry in enumerate(entries, len(controls)):
            entry["counts"] = result.get_counts(index)
        payload = {
            "job_id": job_id, "backend": backend.name,
            "requested_calibration_set_id": str(requested_calibration or "unknown"),
            "calibration_set_id": next(iter(execution_calibration))
            if len(execution_calibration) == 1 else "unknown",
            "execution_calibration_set_ids": sorted(execution_calibration),
            "plaintext": PLAINTEXT, "rounds": ROUNDS, "shots_per_circuit": args.shots,
            "implementations": oracles, "candidate": candidate, "dynamical_decoupling": True,
            "optimization_level": OPTIMIZATION_LEVEL, "transpiler_seed": TRANSPILER_SEED,
            "experiments": entries,
        }
        if len(controls) == 1:
            payload["initial_layout"] = layouts["baseline"]
            payload["control_counts"] = control_counts[layouts["baseline"]]
        else:
            payload["initial_layouts"] = layouts
            payload["control_counts_by_variant"] = {
                variant: control_counts[layout] for variant, layout in layouts.items()
            }
        counts_path = prefix.with_name(f"{prefix.name}_batch{batch_number:02d}_counts.json")
        save_counts(counts_path, payload)
        rows.extend(batch_results(payload))
        csv_path = prefix.with_suffix(".csv")
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"Saved batch counts: {counts_path}")
    for row in rows:
        print(f"{row['key']}: {row['baseline_raw']:.2%} to {row[f'{candidate}_raw']:.2%}"
              f" ({row['paired_gain_pp']:+.2f} pp)")
    improved = sum(row["paired_gain_pp"] > 0 for row in rows)
    gain = mean(row["paired_gain_pp"] for row in rows)
    print(f"Mean paired gain: {gain:+.2f} pp. Keys improved: {improved}/{len(rows)}.")
    save_counts(prefix.with_name(f"{prefix.name}_summary.json"), {
        "keys_tested": len(rows), "keys_improved": improved, "mean_paired_gain_pp": gain,
        "implementations": oracles,
    })
    print("Saved per-key results:", csv_path)


if __name__ == "__main__":
    main()
