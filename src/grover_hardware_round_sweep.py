"""Compare one to three Grover rounds on the specialized Garnet circuit."""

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

from grover_hardware_pilot import T_LAYOUT_QUBIT_NAMES, save_counts
from src.classical_search import PLAINTEXT, encrypt
from src.grover_circuit import build_grover_circuit, ideal_success_probability
from src.grover_hardware_key_sweep import OPTIMIZATION_LEVEL, TRANSPILER_SEED, target_rate
from src.quantum_oracle import NUM_BITS


KEYS = (0x1, 0x2, 0xB)
ROUNDS = (1, 2, 3)
IMPLEMENTATION = "t_layout_specialized"


def compile_round_sweep(backend):
    """Keep the physical placement fixed and rotate the round order per key."""
    layout = [backend.qubit_name_to_index(name) for name in T_LAYOUT_QUBIT_NAMES]
    labels = [(KEYS[0], 0)]
    for index, key in enumerate(KEYS):
        labels.extend((key, rounds) for rounds in ROUNDS[index:] + ROUNDS[:index])
    compiled = transpile(
        [
            build_grover_circuit(
                PLAINTEXT, encrypt(key, PLAINTEXT), rounds,
                measure=True, implementation=IMPLEMENTATION,
            )
            for key, rounds in labels
        ],
        backend=backend, initial_layout=layout,
        optimization_level=OPTIMIZATION_LEVEL, seed_transpiler=TRANSPILER_SEED,
    )
    if any(circuit.layout.final_index_layout()[:NUM_BITS] != layout[:NUM_BITS]
           for circuit in compiled):
        raise SystemExit("A circuit changed the measured key layout. No job submitted.")
    return labels, compiled, layout


def analyze_round_sweep(payload):
    """Summarize recovery by key and compare each round count across keys."""
    control = payload["control_counts"]
    ideal_by_round = {
        rounds: ideal_success_probability(
            PLAINTEXT, encrypt(KEYS[0], PLAINTEXT), rounds, [KEYS[0]],
            implementation=IMPLEMENTATION,
        )
        for rounds in (0, *ROUNDS)
    }
    rows = []
    for key in KEYS:
        control_raw = target_rate(control, key)
        rows.append({
            "job_id": payload["job_id"], "key": f"0x{key:X}",
            "ciphertext": f"0x{encrypt(key, PLAINTEXT):X}", "rounds": 0,
            "cz_gates": 0, "depth": payload["control_depth"],
            "shots": sum(control.values()), "raw_success": control_raw,
            "ideal_success": ideal_by_round[0], "raw_lift_over_control": 0.0,
        })
        for entry in sorted(payload["experiments"], key=lambda item: item["rounds"]):
            if entry["key"] != key:
                continue
            rounds = entry["rounds"]
            raw = target_rate(entry["counts"], key)
            rows.append({
                "job_id": payload["job_id"], "key": f"0x{key:X}",
                "ciphertext": f"0x{entry['ciphertext']:X}", "rounds": rounds,
                "cz_gates": entry["cz_gates"], "depth": entry["depth"],
                "shots": sum(entry["counts"].values()), "raw_success": raw,
                "ideal_success": ideal_by_round[rounds],
                "raw_lift_over_control": raw - control_raw,
            })
    means = {
        rounds: mean(row["raw_success"] for row in rows if row["rounds"] == rounds)
        for rounds in (0, *ROUNDS)
    }
    best_by_key = {}
    for key in KEYS:
        label = f"0x{key:X}"
        values = {row["rounds"]: row["raw_success"] for row in rows if row["key"] == label}
        best_by_key[label] = [rounds for rounds, raw in values.items() if raw == max(values.values())]
    return rows, {
        "job_id": payload["job_id"],
        "mean_raw_by_round": means,
        "best_observed_rounds": [rounds for rounds, raw in means.items() if raw == max(means.values())],
        "best_observed_rounds_by_key": best_by_key,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots", type=int, default=1024, help="shots per circuit")
    parser.add_argument("--offline", action="store_true", help="preview with Fake Garnet")
    parser.add_argument("--submit", action="store_true", help="submit the paid live job")
    parser.add_argument("--output-dir", type=Path, default=Path("docs/hardware_pilot"))
    args = parser.parse_args()
    if args.shots < 1:
        parser.error("--shots must be positive")
    if args.offline and args.submit:
        parser.error("--offline cannot be used with --submit")

    if args.offline:
        from iqm.qiskit_iqm.fake_backends.fake_garnet import IQMFakeGarnet

        backend = IQMFakeGarnet()
    else:
        token = os.environ.get("IQM_RESONANCE_TOKEN") or getpass.getpass("IQM Resonance access token: ")
        provider = IQMProvider(
            "https://resonance.iqm.tech/", quantum_computer="garnet", token=token,
        )
        backend = provider.get_backend(use_metrics=True)

    labels, circuits, layout = compile_round_sweep(backend)
    max_circuits = getattr(backend, "max_circuits", None)
    if max_circuits is not None and len(circuits) > max_circuits:
        raise SystemExit(f"One-job comparison needs {len(circuits)} circuits, limit is {max_circuits}.")
    requested_calibration = (
        getattr(getattr(backend, "architecture", None), "calibration_set_id", None)
        or getattr(backend, "calibration_set_id", None)
    )
    entries = [
        {"key": key, "ciphertext": encrypt(key, PLAINTEXT), "rounds": rounds,
         "cz_gates": int(circuit.count_ops().get("cz", 0)), "depth": circuit.depth()}
        for (key, rounds), circuit in zip(labels[1:], circuits[1:])
    ]
    print(f"{backend.name}, calibration {requested_calibration or 'unknown'}, T-layout {layout}")
    print(f"Plaintext 0x{PLAINTEXT:X}, {IMPLEMENTATION}, dynamical decoupling enabled")
    print(f"One job, {len(circuits)} circuits, {len(circuits) * args.shots:,} shots")
    print("  Shared zero-round control")
    for entry in entries:
        print(f"  K=0x{entry['key']:X}, C=0x{entry['ciphertext']:X}, rounds={entry['rounds']}, "
              f"CZ={entry['cz_gates']}, depth={entry['depth']}")
    if not args.submit:
        print("Preview complete. No job submitted.")
        return

    args.output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f_UTC")
    prefix = args.output_dir / f"hardware_round_sweep_{timestamp}"
    job = backend.run(
        circuits, shots=args.shots,
        circuit_compilation_options=CircuitCompilationOptions(dd_mode=DDMode.ENABLED),
    )
    job_id = job.job_id()
    print(f"Submitted job: {job_id}", flush=True)
    result = job.result()
    execution_calibrations = sorted({
        str(experiment.calibration_set_id)
        for experiment in getattr(result, "results", ())
        if getattr(experiment, "calibration_set_id", None)
    })
    for index, entry in enumerate(entries, 1):
        entry["counts"] = result.get_counts(index)
    payload = {
        "job_id": job_id, "backend": backend.name, "plaintext": PLAINTEXT,
        "implementation": IMPLEMENTATION, "initial_layout": layout,
        "optimization_level": OPTIMIZATION_LEVEL, "transpiler_seed": TRANSPILER_SEED,
        "requested_calibration_set_id": str(requested_calibration or "unknown"),
        "execution_calibration_set_ids": execution_calibrations,
        "dynamical_decoupling": True, "shots_per_circuit": args.shots,
        "control_counts": result.get_counts(0), "control_depth": circuits[0].depth(),
        "experiments": entries,
    }
    counts_path = prefix.with_name(f"{prefix.name}_counts.json")
    save_counts(counts_path, payload)
    print(f"Saved raw counts: {counts_path}")
    rows, summary = analyze_round_sweep(payload)
    csv_path = prefix.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    save_counts(prefix.with_name(f"{prefix.name}_summary.json"), summary)
    for row in rows:
        print(f"{row['key']} rounds={row['rounds']}: raw={row['raw_success']:.2%}, "
              f"ideal={row['ideal_success']:.2%}, CZ={row['cz_gates']}")
    for rounds, raw in summary["mean_raw_by_round"].items():
        print(f"Mean raw success, {rounds} rounds: {raw:.2%}")
    print(f"Best observed round counts: {summary['best_observed_rounds']}")
    print(f"Saved per-key results: {csv_path}")


if __name__ == "__main__":
    main()
