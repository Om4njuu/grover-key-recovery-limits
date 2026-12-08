"""Run a controlled Grover iteration/layout study on IQM Resonance Garnet.

Without --submit, the script connects and compiles but does not queue a job.
With --submit, it runs the Grover circuits plus fresh readout calibration for
each distinct physical key-register layout.
"""

import argparse
import csv
import getpass
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from qiskit import transpile
from iqm.qiskit_iqm import IQMProvider

from src.classical_search import CIPHERTEXT, PLAINTEXT, exhaustive_search
from src.experiment_plots import write_experiment_plots
from src.grover_circuit import build_grover_circuit, ideal_success_probability
from src.readout_mitigation import (
    build_readout_calibration_circuits,
    counts_to_probabilities,
    mitigate_readout,
    readout_matrix,
)
from src.quantum_oracle import NUM_BITS


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plaintext", type=lambda x: int(x, 16), default=PLAINTEXT,
                        help="4-bit plaintext in hex (default: 6)")
    parser.add_argument("--ciphertext", type=lambda x: int(x, 16), default=CIPHERTEXT,
                        help="4-bit target ciphertext in hex (default: 7)")
    parser.add_argument("--iterations", type=int, nargs="+", default=[0, 1, 2, 3],
                        help="Grover iteration counts (default: 0 1 2 3)")
    parser.add_argument("--shots", type=int, default=512,
                        help="shots per circuit (default: 512)")
    parser.add_argument("--compare-layouts", action="store_true",
                        help="compare current-metrics auto layout with a shared start")
    parser.add_argument("--no-use-metrics", action="store_true",
                        help="do not pass IQM calibration metrics to transpilation")
    parser.add_argument("--output-dir", type=Path, default=Path("docs/hardware_pilot"),
                        help="directory for CSV results, raw counts, and plots")
    parser.add_argument("--use-timeslot", action="store_true",
                        help="request execution in a booked Resonance timeslot")
    parser.add_argument("--submit", action="store_true",
                        help="submit the compiled experiment and calibration circuits")
    args = parser.parse_args()
    if not (0 <= args.plaintext < 16 and 0 <= args.ciphertext < 16):
        parser.error("plaintext and ciphertext must each be one hex digit (0-F)")
    if args.shots < 1:
        parser.error("shots must be positive")
    if any(iteration < 0 for iteration in args.iterations):
        parser.error("iterations must be nonnegative")
    args.iterations = sorted(set(args.iterations))
    return args


def compile_experiments(plaintext, ciphertext, iterations, backend, compare_layouts):
    """Compile auto circuits and optionally a shared-start layout comparison."""
    circuits = [
        build_grover_circuit(plaintext, ciphertext, count, measure=True)
        for count in iterations
    ]
    auto = transpile(circuits, backend=backend, optimization_level=1,
                     seed_transpiler=7)
    compiled = {"auto": list(auto)}
    shared_initial_layout = None
    if compare_layouts:
        reference_index = iterations.index(1) if 1 in iterations else next(
            (i for i, count in enumerate(iterations) if count > 0), 0
        )
        initial_map = auto[reference_index].layout.initial_layout.get_virtual_bits()
        shared_initial_layout = [
            initial_map[qubit] for qubit in circuits[reference_index].qubits
        ]
        fixed = transpile(circuits, backend=backend,
                          initial_layout=shared_initial_layout,
                          optimization_level=1, seed_transpiler=7)
        compiled["fixed"] = list(fixed)
    return compiled, shared_initial_layout


def key_layouts_by_circuit(compiled, iterations):
    """Return each circuit's final physical key-qubit tuple."""
    return {
        (mode, iteration): tuple(circuit.layout.final_index_layout()[:NUM_BITS])
        for mode, circuits in compiled.items()
        for iteration, circuit in zip(iterations, circuits)
    }


def compile_calibrations(backend, key_layouts):
    """Compile two calibration states per distinct measured key layout."""
    unique_layouts = list(dict.fromkeys(key_layouts.values()))
    compiled = {}
    for layout in unique_layouts:
        pair = transpile(
            build_readout_calibration_circuits(), backend=backend,
            initial_layout=list(layout), optimization_level=1,
            seed_transpiler=7,
        )
        compiled[layout] = list(pair)
    return compiled


def main():
    args = arguments()
    token = os.environ.get("IQM_RESONANCE_TOKEN")
    if not token:
        token = getpass.getpass("IQM Resonance access token: ")

    provider = IQMProvider(
        "https://resonance.iqm.tech/", quantum_computer="garnet", token=token
    )
    # Create a new backend for every run and request current quality metrics so
    # the IQM target can use today's calibration data during transpilation.
    backend = provider.get_backend(use_metrics=not args.no_use_metrics)
    calibration_set_id = str(getattr(
        backend, "calibration_set_id",
        getattr(backend, "_calibration_set_id", "unknown"),
    ))
    matching_keys = exhaustive_search(args.plaintext, args.ciphertext)
    if not matching_keys:
        raise SystemExit("No matching key for this pair; choose a valid pair.")

    compiled, shared_initial_layout = compile_experiments(
        args.plaintext, args.ciphertext, args.iterations, backend,
        args.compare_layouts,
    )
    key_layouts = key_layouts_by_circuit(compiled, args.iterations)
    calibrations = compile_calibrations(backend, key_layouts)
    data_items = [
        (mode, iteration, circuit)
        for mode, circuits in compiled.items()
        for iteration, circuit in zip(args.iterations, circuits)
    ]
    calibration_items = [
        (layout, state_index, circuit)
        for layout, circuits in calibrations.items()
        for state_index, circuit in enumerate(circuits)
    ]
    submission_circuits = [item[2] for item in data_items + calibration_items]

    print("IQM Garnet Grover hardware study")
    print(f"Pair: P=0x{args.plaintext:X}, C=0x{args.ciphertext:X}; "
          f"matching key(s): {', '.join(f'0x{k:X}' for k in matching_keys)}")
    print("Iterations:", args.iterations)
    print("Layouts:", ", ".join(compiled))
    print(f"Backend: {backend.name}; calibration set: {calibration_set_id}")
    print("Current IQM quality metrics used:", not args.no_use_metrics)
    if shared_initial_layout is not None:
        print("Fixed shared starting layout [key0..key3, work0..work3]:",
              shared_initial_layout)
    print(f"Data circuits: {len(data_items)}; distinct readout layouts: "
          f"{len(calibrations)}; calibration circuits: {len(calibration_items)}")
    print(f"Shots per circuit: {args.shots}; total planned shots: "
          f"{len(submission_circuits) * args.shots}")
    max_circuits = getattr(backend, "max_circuits", None)
    if max_circuits is not None:
        print(f"Backend circuit limit per job: {max_circuits}")
        if len(submission_circuits) > max_circuits:
            raise SystemExit(
                f"Plan has {len(submission_circuits)} circuits, exceeding this "
                f"backend's per-job limit of {max_circuits}."
            )
    for mode, iteration, circuit in data_items:
        print(f"  {mode} iter {iteration}: depth={circuit.depth()}, "
              f"CZ={circuit.count_ops().get('cz', 0)}, "
              f"key qubits={key_layouts[(mode, iteration)]}")
    if not args.submit:
        print("Nothing submitted. Review the current calibration, mapping, and shot "
              "estimate, then rerun with --submit to queue this study.")
        return

    job = backend.run(submission_circuits, shots=args.shots,
                      use_timeslot=args.use_timeslot)
    job_id = job.job_id()
    print("Submitted job:", job_id)
    result = job.result()
    calibration_counts = {}
    offset = len(data_items)
    for index, (layout, state_index, _) in enumerate(calibration_items):
        calibration_counts.setdefault(layout, [None, None])[state_index] = \
            result.get_counts(offset + index)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    prefix = f"hardware_study_{timestamp}"
    csv_path = args.output_dir / f"{prefix}.csv"
    counts_path = args.output_dir / f"{prefix}_counts.json"
    plot_rows = []
    fields = [
        "job_id", "backend", "calibration_set_id", "use_metrics",
        "plaintext", "ciphertext", "matching_keys", "iteration", "layout",
        "shots", "ideal_success", "raw_success", "raw_se",
        "mitigated_success", "physical_key_qubits", "circuit_depth",
        "r_gates", "cz_gates",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for index, (mode, iteration, circuit) in enumerate(data_items):
            counts = result.get_counts(index)
            key_layout = key_layouts[(mode, iteration)]
            zero_counts, one_counts = calibration_counts[key_layout]
            probabilities = counts_to_probabilities(counts)
            raw = sum(probabilities[key] for key in matching_keys)
            corrected = mitigate_readout(
                counts, readout_matrix(zero_counts, one_counts)
            )
            mitigated = sum(corrected[key] for key in matching_keys)
            raw_se = (raw * (1 - raw) / args.shots) ** 0.5
            ideal = ideal_success_probability(
                args.plaintext, args.ciphertext, iteration, matching_keys
            )
            operations = circuit.count_ops()
            writer.writerow({
                "job_id": job_id, "backend": backend.name,
                "calibration_set_id": calibration_set_id,
                "use_metrics": not args.no_use_metrics,
                "plaintext": f"0x{args.plaintext:X}",
                "ciphertext": f"0x{args.ciphertext:X}",
                "matching_keys": ";".join(f"0x{k:X}" for k in matching_keys),
                "iteration": iteration, "layout": mode, "shots": args.shots,
                "ideal_success": ideal, "raw_success": raw, "raw_se": raw_se,
                "mitigated_success": mitigated,
                "physical_key_qubits": ";".join(map(str, key_layout)),
                "circuit_depth": circuit.depth(),
                "r_gates": operations.get("r", 0),
                "cz_gates": operations.get("cz", 0),
            })
            plot_rows.append({
                "seed": 1, "iteration": iteration, "layout": mode,
                "plaintext": f"0x{args.plaintext:X}",
                "ciphertext": f"0x{args.ciphertext:X}", "shots": args.shots,
                "ideal_success": ideal, "raw_success": raw, "raw_se": raw_se,
            })
            print(f"{mode} iter {iteration}: raw={raw:.4f} +/- {raw_se:.4f}, "
                  f"readout-mitigated={mitigated:.4f}, ideal={ideal:.4f}")

    counts_payload = {
        "job_id": job_id,
        "backend": backend.name,
        "calibration_set_id": calibration_set_id,
        "use_metrics": not args.no_use_metrics,
        "shots_per_circuit": args.shots,
        "experiment_counts": [
            {"layout": mode, "iteration": iteration,
             "counts": result.get_counts(index)}
            for index, (mode, iteration, _) in enumerate(data_items)
        ],
        "readout_calibration_counts": {
            ",".join(map(str, layout)):
                {"zero": counts[0], "one": counts[1]}
            for layout, counts in calibration_counts.items()
        },
    }
    counts_path.write_text(json.dumps(counts_payload, indent=2), encoding="utf-8")
    print("Saved:", csv_path)
    print("Saved raw counts:", counts_path)
    write_experiment_plots(plot_rows, args.output_dir / prefix)


if __name__ == "__main__":
    main()
