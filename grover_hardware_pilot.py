"""Run a small, explicitly submitted Grover pilot on IQM Resonance Garnet.

By default this only connects, compiles, and reports what it would submit.
Pass --submit to send the two experiment circuits and two readout calibration
circuits to the device.
"""

import argparse
import csv
import getpass
import os
from datetime import datetime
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
    parser.add_argument("--shots", type=int, default=512,
                        help="shots per circuit, including calibration (default: 512)")
    parser.add_argument("--output-dir", type=Path, default=Path("docs/hardware_pilot"),
                        help="directory for CSV results and plots")
    parser.add_argument("--use-timeslot", action="store_true",
                        help="request execution in a booked Resonance timeslot")
    parser.add_argument("--submit", action="store_true",
                        help="submit the four circuits to IQM Garnet")
    args = parser.parse_args()
    if not (0 <= args.plaintext < 16 and 0 <= args.ciphertext < 16):
        parser.error("plaintext and ciphertext must each be one hex digit (0-F)")
    if args.shots < 1:
        parser.error("shots must be positive")
    return args


def transpile_with_layout(circuit, backend, initial_layout):
    """Compile with a complete virtual-to-physical initial layout."""
    return transpile(circuit, backend=backend, initial_layout=initial_layout,
                     optimization_level=1, seed_transpiler=7)


def main():
    args = arguments()
    token = os.environ.get("IQM_RESONANCE_TOKEN")
    if not token:
        token = getpass.getpass("IQM Resonance access token: ")

    provider = IQMProvider(
        "https://resonance.iqm.tech/", quantum_computer="garnet", token=token
    )
    backend = provider.get_backend()
    matches = exhaustive_search(args.plaintext, args.ciphertext)
    if not matches:
        raise SystemExit("No matching key for this pair; choose a valid pair.")

    # Derive a device-compatible key placement from the one-iteration circuit,
    # then hold those four physical key qubits fixed for both measurements.
    source = build_grover_circuit(args.plaintext, args.ciphertext, 1, measure=True)
    source_compiled = transpile(source, backend=backend, optimization_level=1,
                                seed_transpiler=7)
    source_initial_map = source_compiled.layout.initial_layout.get_virtual_bits()
    full_layout = [source_initial_map[qubit] for qubit in source.qubits]
    key_layout = full_layout[:NUM_BITS]
    experiments = [
        build_grover_circuit(args.plaintext, args.ciphertext, count, measure=True)
        for count in (0, 1)
    ]
    compiled = [transpile_with_layout(circuit, backend, full_layout)
                for circuit in experiments]
    calibration = [
        transpile_with_layout(circuit, backend, key_layout)
        for circuit in build_readout_calibration_circuits()
    ]

    print("IQM Garnet Grover hardware pilot")
    print(f"Pair: P=0x{args.plaintext:X}, C=0x{args.ciphertext:X}; "
          f"matching key(s): {', '.join(f'0x{k:X}' for k in matches)}")
    print("Conditions: 0 and 1 Grover iteration; same key-qubit placement")
    print(f"Shots: {args.shots} per circuit; 4 circuits; "
          f"{4 * args.shots} total shots (including calibration)")
    print(f"Backend: {backend.name}")
    print("Physical key-qubit indices:", key_layout)
    print("Physical work-qubit indices:", full_layout[NUM_BITS:])
    print("Compiled experiment depths:", [c.depth() for c in compiled])
    if not args.submit:
        print("Nothing submitted. Review the plan, then rerun with --submit to queue it.")
        return

    # Use one job so experiment and |0000>/<1111> calibration data come back
    # with a single identifier. The first two entries are the Grover circuits.
    job = backend.run([*compiled, *calibration], shots=args.shots,
                      use_timeslot=args.use_timeslot)
    print("Submitted job:", job.job_id())
    result = job.result()
    zero_counts, one_counts = result.get_counts(2), result.get_counts(3)
    matrix = readout_matrix(zero_counts, one_counts)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / f"hardware_pilot_{timestamp}.csv"
    plot_rows = []
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        fields = ["job_id", "backend", "plaintext", "ciphertext", "matching_keys",
                  "iteration", "shots", "ideal_success", "raw_success",
                  "raw_se", "mitigated_success", "physical_key_qubits",
                  "circuit_depth"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for index, (iteration, circuit) in enumerate(zip((0, 1), compiled)):
            counts = result.get_counts(index)
            probabilities = counts_to_probabilities(counts)
            raw = sum(probabilities[key] for key in matches)
            corrected = mitigate_readout(counts, matrix)
            mitigated = sum(corrected[key] for key in matches)
            se = (raw * (1 - raw) / args.shots) ** 0.5
            ideal = ideal_success_probability(args.plaintext, args.ciphertext,
                                              iteration, matches)
            writer.writerow({
                "job_id": job.job_id(), "backend": backend.name,
                "plaintext": f"0x{args.plaintext:X}",
                "ciphertext": f"0x{args.ciphertext:X}",
                "matching_keys": ";".join(f"0x{k:X}" for k in matches),
                "iteration": iteration, "shots": args.shots,
                "ideal_success": ideal, "raw_success": raw, "raw_se": se,
                "mitigated_success": mitigated,
                "physical_key_qubits": ";".join(map(str, key_layout)),
                "circuit_depth": circuit.depth(),
            })
            plot_rows.append({
                "seed": 1, "iteration": iteration, "layout": "auto",
                "plaintext": f"0x{args.plaintext:X}",
                "ciphertext": f"0x{args.ciphertext:X}", "shots": args.shots,
                "ideal_success": ideal, "raw_success": raw, "raw_se": se,
            })
            print(f"iter={iteration}: raw={raw:.4f} +/- {se:.4f}, "
                  f"readout-mitigated={mitigated:.4f}, ideal={ideal:.4f}")

    print(f"Calibration counts: |0000> {zero_counts}; |1111> {one_counts}")
    print("Saved:", csv_path)
    write_experiment_plots(plot_rows, args.output_dir / f"hardware_pilot_{timestamp}")
    print("Mitigation uses the project's independent-bit readout model; inspect raw "
          "counts too, especially for this first hardware run.")


if __name__ == "__main__":
    main()
