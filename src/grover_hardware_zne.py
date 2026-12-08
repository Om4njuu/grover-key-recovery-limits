"""Run a two-point, readout-mitigated ZNE study of Grover success on IQM Garnet.

The compiled native unitary is globally folded to noise scales 1 and 3. A
barrier separates each folded block so compilation cannot cancel U-dagger U.
Preview first; hardware execution requires the explicit --submit flag.
"""

import argparse
import csv
import getpass
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from qiskit import QuantumCircuit, transpile, qpy
from iqm.qiskit_iqm import IQMProvider

from src.classical_search import exhaustive_search
from src.grover_circuit import build_grover_circuit, ideal_success_probability
from src.quantum_oracle import NUM_BITS
from src.readout_mitigation import (
    build_readout_calibration_circuits,
    counts_to_probabilities,
    mitigate_readout,
    readout_matrix,
)
from src.grover_hardware_followup import parse_layout


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plaintext", type=lambda value: int(value, 16), default=0x6)
    parser.add_argument("--ciphertext", type=lambda value: int(value, 16), default=0x7)
    parser.add_argument("--iterations", type=int, nargs="+", default=[1, 2])
    parser.add_argument("--shots", type=int, default=2048)
    parser.add_argument(
        "--layout-maps", type=parse_layout, nargs="+", required=True,
        help="two named 8-qubit starting maps; e.g. good:q0,...,q7 other:q0,...,q7",
    )
    parser.add_argument("--no-use-metrics", action="store_true")
    parser.add_argument("--output-dir", type=Path,
                        default=Path("docs/hardware_pilot/zne"))
    parser.add_argument("--use-timeslot", action="store_true")
    parser.add_argument("--submit", action="store_true",
                        help="submit scale-1, scale-3, and readout calibration circuits")
    args = parser.parse_args()
    if not (0 <= args.plaintext < 16 and 0 <= args.ciphertext < 16):
        parser.error("plaintext and ciphertext must each be one hex digit (0-F)")
    if args.shots < 1 or any(value < 1 for value in args.iterations):
        parser.error("shots must be positive and iterations must be positive")
    args.iterations = sorted(set(args.iterations))
    if len(args.layout_maps) < 2:
        parser.error("--layout-maps requires at least two named layouts")
    if len({name for name, _ in args.layout_maps}) != len(args.layout_maps):
        parser.error("layout names must be unique")
    return args


def fold_native_circuit(compiled, scale_factor):
    """Globally fold a measured native circuit while retaining its measurements."""
    if scale_factor not in (1, 3):
        raise ValueError("this runner supports two-point ZNE scales 1 and 3")
    if scale_factor == 1:
        return compiled

    folded = QuantumCircuit(compiled.num_qubits, compiled.num_clbits,
                            name=f"{compiled.name}_scale3")
    unitary = []
    measurements = []
    for instruction in compiled.data:
        operation = instruction.operation
        if operation.name == "measure":
            measurements.append(instruction)
        elif operation.name == "barrier":
            continue
        else:
            if instruction.clbits:
                raise ValueError(f"cannot fold instruction {operation.name!r} with classical bits")
            unitary.append(instruction)

    # U U† U scales the number of native noisy gates by exactly three.
    for block in range(3):
        if block:
            folded.barrier(*folded.qubits)
        instructions = reversed(unitary) if block == 1 else unitary
        for instruction in instructions:
            operation = instruction.operation.inverse() if block == 1 else instruction.operation
            qubits = [folded.qubits[compiled.find_bit(bit).index]
                      for bit in instruction.qubits]
            folded.append(operation, qubits)
    for instruction in measurements:
        qubits = [folded.qubits[compiled.find_bit(bit).index]
                  for bit in instruction.qubits]
        clbits = [folded.clbits[compiled.find_bit(bit).index]
                  for bit in instruction.clbits]
        folded.append(instruction.operation, qubits, clbits)
    return folded


def measured_key_layout(circuit):
    """Return physical wires in classical key-bit order."""
    measured = {}
    for instruction in circuit.data:
        if instruction.operation.name == "measure":
            for qubit, clbit in zip(instruction.qubits, instruction.clbits):
                measured[circuit.find_bit(clbit).index] = circuit.find_bit(qubit).index
    if len(measured) != NUM_BITS:
        raise RuntimeError(f"expected {NUM_BITS} measured key bits, found {len(measured)}")
    return tuple(measured[index] for index in range(NUM_BITS))


def gate_loci(circuit, backend):
    loci = {}
    for instruction in circuit.data:
        gate = instruction.operation.name
        if gate not in {"r", "cz"}:
            continue
        physical = [circuit.find_bit(qubit).index for qubit in instruction.qubits]
        names = [backend.index_to_qubit_name(index) for index in physical]
        label = f"{gate}:" + "__".join(names)
        loci[label] = loci.get(label, 0) + 1
    return loci


def bootstrap_zne(counts_one, counts_three, calibration_counts, matching_keys,
                  seed, resamples=500):
    """Jointly bootstrap data and shared readout calibration for mitigated ZNE."""
    import numpy as np

    zero_counts, one_counts = calibration_counts
    distributions = [
        np.asarray(counts_to_probabilities(counts), dtype=float)
        for counts in (counts_one, counts_three, zero_counts, one_counts)
    ]
    shot_counts = [sum(counts.values()) for counts in
                   (counts_one, counts_three, zero_counts, one_counts)]
    rng = np.random.default_rng(seed)
    samples = [[], [], [], []]

    def as_counts(values):
        return {format(index, f"0{NUM_BITS}b"): int(count)
                for index, count in enumerate(values)}

    for _ in range(resamples):
        sampled = [as_counts(rng.multinomial(n, p))
                   for n, p in zip(shot_counts, distributions)]
        matrix = readout_matrix(sampled[2], sampled[3])
        corrected_one = mitigate_readout(sampled[0], matrix)
        corrected_three = mitigate_readout(sampled[1], matrix)
        p_one = sum(corrected_one[key] for key in matching_keys)
        p_three = sum(corrected_three[key] for key in matching_keys)
        samples[0].append(p_one)
        samples[1].append(p_three)
        samples[2].append((3 * p_one - p_three) / 2)
        samples[3].append((p_one - p_three) / 2)
    return [float(np.std(values, ddof=1)) for values in samples]


def main():
    args = arguments()
    token = os.environ.get("IQM_RESONANCE_TOKEN") or getpass.getpass(
        "IQM Resonance access token: "
    )
    provider = IQMProvider("https://resonance.iqm.tech/",
                           quantum_computer="garnet", token=token)
    backend = provider.get_backend(use_metrics=not args.no_use_metrics)
    calibration_set_id = str(getattr(
        backend, "calibration_set_id", getattr(backend, "_calibration_set_id", "unknown")
    ))
    matching_keys = exhaustive_search(args.plaintext, args.ciphertext)
    if not matching_keys:
        raise SystemExit("The selected plaintext/ciphertext pair has no matching key.")

    data_items = []
    key_layouts = {}
    for mode, starting_layout in args.layout_maps:
        for iteration in args.iterations:
            logical = build_grover_circuit(
                args.plaintext, args.ciphertext, iteration, measure=True
            )
            native = transpile(logical, backend=backend,
                               initial_layout=starting_layout,
                               optimization_level=1, seed_transpiler=7)
            base_cz = int(native.count_ops().get("cz", 0))
            for scale in (1, 3):
                circuit = fold_native_circuit(native, scale)
                circuit = transpile(
                    circuit, backend=backend,
                    initial_layout=list(range(circuit.num_qubits)),
                    optimization_level=0, routing_method="none", seed_transpiler=7,
                )
                cz_count = int(circuit.count_ops().get("cz", 0))
                if cz_count != base_cz * scale:
                    raise RuntimeError(
                        f"Folding failed for {mode} iteration {iteration} scale {scale}: "
                        f"expected {base_cz * scale} CZs, got {cz_count}"
                    )
                layout = measured_key_layout(circuit)
                key_layouts[(mode, iteration, scale)] = layout
                data_items.append({
                    "layout": mode, "iteration": iteration, "scale": scale,
                    "circuit": circuit, "key_layout": layout,
                    "cz_count": cz_count, "depth": circuit.depth(),
                    "gate_loci": gate_loci(circuit, backend),
                })

    unique_layouts = list(dict.fromkeys(item["key_layout"] for item in data_items))
    calibration_items = []
    for layout in unique_layouts:
        pair = transpile(build_readout_calibration_circuits(), backend=backend,
                         initial_layout=list(layout), optimization_level=1,
                         seed_transpiler=7)
        for state, circuit in enumerate(pair):
            calibration_items.append((layout, state, circuit))

    submission_circuits = [item["circuit"] for item in data_items]
    submission_circuits.extend(item[2] for item in calibration_items)
    modes = [name for name, _ in args.layout_maps]
    print("IQM Garnet Grover two-point ZNE study")
    print(f"Pair: P=0x{args.plaintext:X}, C=0x{args.ciphertext:X}; "
          f"matching key(s): {', '.join(f'0x{k:X}' for k in matching_keys)}")
    print("Iterations:", args.iterations, "Noise scales: [1, 3]")
    print("Layouts:", ", ".join(modes))
    print(f"Backend: {backend.name}; calibration set: {calibration_set_id}")
    print("Current IQM quality metrics used:", not args.no_use_metrics)
    print(f"Data circuits: {len(data_items)}; distinct readout layouts: {len(unique_layouts)}; "
          f"calibration circuits: {len(calibration_items)}")
    print(f"Shots per circuit: {args.shots}; total planned shots: "
          f"{len(submission_circuits) * args.shots}")
    max_circuits = getattr(backend, "max_circuits", None)
    if max_circuits is not None and len(submission_circuits) > max_circuits:
        raise SystemExit(f"Plan has {len(submission_circuits)} circuits, "
                         f"exceeding backend limit {max_circuits}.")
    for item in data_items:
        print(f"  {item['layout']} iter {item['iteration']} scale {item['scale']}: "
              f"depth={item['depth']}, CZ={item['cz_count']}, "
              f"key qubits={item['key_layout']}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    prefix = f"grover_zne_{timestamp}"
    qpy_path = args.output_dir / f"{prefix}_compiled_circuits.qpy"
    metadata_path = args.output_dir / f"{prefix}_compiled_metadata.json"
    circuits_metadata = []
    for index, item in enumerate(data_items):
        circuits_metadata.append({
            "qpy_index": index, "purpose": "grover_data",
            "plaintext": f"0x{args.plaintext:X}",
            "ciphertext": f"0x{args.ciphertext:X}",
            "matching_keys": [f"0x{k:X}" for k in matching_keys],
            "layout_mode": item["layout"], "iteration": item["iteration"],
            "noise_scale": item["scale"],
            "physical_key_qubit_indices": list(item["key_layout"]),
            "depth": item["depth"], "cz_gates": item["cz_count"],
            "native_gate_locus_counts": item["gate_loci"],
        })
    for offset, (layout, state, circuit) in enumerate(calibration_items,
                                                       start=len(data_items)):
        circuits_metadata.append({
            "qpy_index": offset, "purpose": "readout_calibration",
            "physical_key_qubit_indices": list(layout),
            "prepared_key_state": "0" * NUM_BITS if state == 0 else "1" * NUM_BITS,
            "depth": circuit.depth(),
        })
    with qpy_path.open("wb") as handle:
        qpy.dump(submission_circuits, handle)
    metadata = {
        "backend": backend.name, "calibration_set_id": calibration_set_id,
        "use_metrics": not args.no_use_metrics,
        "plaintext": f"0x{args.plaintext:X}",
        "ciphertext": f"0x{args.ciphertext:X}",
        "matching_keys": [f"0x{k:X}" for k in matching_keys],
        "iterations": args.iterations, "noise_scales": [1, 3],
        "layouts": {name: layout for name, layout in args.layout_maps},
        "shots_per_circuit": args.shots,
        "folding": "global native-gate U U† U with barriers between blocks",
        "compiled_circuits_qpy": qpy_path.name,
        "circuits": circuits_metadata,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print("Saved compiled circuits:", qpy_path)
    print("Saved circuit and gate-locus metadata:", metadata_path)
    if not args.submit:
        print("Nothing submitted. Review the plan, then rerun with --submit.")
        return

    job = backend.run(submission_circuits, shots=args.shots,
                      use_timeslot=args.use_timeslot)
    job_id = job.job_id()
    print("Submitted job:", job_id)
    result = job.result()
    calibration_counts = {}
    for index, (layout, state, _) in enumerate(calibration_items,
                                                start=len(data_items)):
        calibration_counts.setdefault(layout, [None, None])[state] = result.get_counts(index)

    # Persist the provider results before postprocessing so an analysis error
    # cannot discard a completed and potentially expensive hardware job.
    counts_path = args.output_dir / f"{prefix}_results_counts.json"
    raw_counts = [
        {
            "layout": item["layout"], "iteration": item["iteration"],
            "noise_scale": item["scale"], "counts": result.get_counts(index),
        }
        for index, item in enumerate(data_items)
    ]
    counts_path.write_text(json.dumps({
        "job_id": job_id, "backend": backend.name,
        "calibration_set_id": calibration_set_id,
        "shots_per_circuit": args.shots,
        "experiment_counts": raw_counts,
        "readout_calibration_counts": {
            ",".join(map(str, layout)): {"zero": counts[0], "one": counts[1]}
            for layout, counts in calibration_counts.items()
        },
    }, indent=2), encoding="utf-8")

    grouped = {}
    for index, item in enumerate(data_items):
        counts = raw_counts[index]["counts"]
        layout = item["key_layout"]
        probabilities = counts_to_probabilities(counts)
        raw_success = sum(probabilities[key] for key in matching_keys)
        raw_se = (raw_success * (1 - raw_success) / args.shots) ** 0.5
        zero, one = calibration_counts[layout]
        corrected = mitigate_readout(counts, readout_matrix(zero, one))
        mitigated = sum(corrected[key] for key in matching_keys)
        group_key = (item["layout"], item["iteration"])
        grouped.setdefault(group_key, {})[item["scale"]] = {
            "raw_success": raw_success, "raw_se": raw_se,
            "mitigated_success": mitigated, "counts": counts,
            "key_layout": layout,
        }

    rows = []
    for (mode, iteration), values in grouped.items():
        one, three = values[1], values[3]
        raw_zne = (3 * one["raw_success"] - three["raw_success"]) / 2
        raw_zne_se = ((1.5 * one["raw_se"]) ** 2 +
                      (0.5 * three["raw_se"]) ** 2) ** 0.5
        raw_zne_delta = raw_zne - one["raw_success"]
        raw_zne_delta_se = ((one["raw_se"] ** 2 + three["raw_se"] ** 2) ** 0.5) / 2
        corrected_se = bootstrap_zne(
            one["counts"], three["counts"], calibration_counts[one["key_layout"]],
            matching_keys, seed=20261209 + iteration + modes.index(mode),
        )
        corrected_zne = (3 * one["mitigated_success"] -
                         three["mitigated_success"]) / 2
        corrected_zne_delta = corrected_zne - one["mitigated_success"]
        ideal = ideal_success_probability(args.plaintext, args.ciphertext,
                                         iteration, matching_keys)
        rows.append({
            "job_id": job_id, "backend": backend.name,
            "calibration_set_id": calibration_set_id,
            "plaintext": f"0x{args.plaintext:X}",
            "ciphertext": f"0x{args.ciphertext:X}",
            "matching_keys": ";".join(f"0x{k:X}" for k in matching_keys),
            "layout": mode, "iteration": iteration, "shots_per_scale": args.shots,
            "ideal_success": ideal,
            "raw_success_scale_1": one["raw_success"],
            "raw_se_scale_1": one["raw_se"],
            "raw_success_scale_3": three["raw_success"],
            "raw_se_scale_3": three["raw_se"],
            "raw_zne_linear": raw_zne, "raw_zne_linear_se": raw_zne_se,
            "raw_zne_minus_scale_1": raw_zne_delta,
            "raw_zne_minus_scale_1_se": raw_zne_delta_se,
            "mitigated_success_scale_1": one["mitigated_success"],
            "mitigated_success_scale_3": three["mitigated_success"],
            "mitigated_zne_linear": corrected_zne,
            "mitigated_zne_bootstrap_se": corrected_se[2],
            "mitigated_zne_minus_scale_1": corrected_zne_delta,
            "mitigated_zne_minus_scale_1_bootstrap_se": corrected_se[3],
            "cz_scale_1": next(x["cz_count"] for x in data_items
                                if x["layout"] == mode and x["iteration"] == iteration and x["scale"] == 1),
            "cz_scale_3": next(x["cz_count"] for x in data_items
                                if x["layout"] == mode and x["iteration"] == iteration and x["scale"] == 3),
        })
        print(f"{mode} iter {iteration}: raw c1={one['raw_success']:.4f}, "
              f"c3={three['raw_success']:.4f}, ZNE={raw_zne:.4f} +/- {raw_zne_se:.4f}; "
              f"ZNE-scale1={raw_zne_delta:+.4f} +/- {raw_zne_delta_se:.4f}; "
              f"readout-mitigated ZNE={corrected_zne:.4f} +/- {corrected_se[2]:.4f}, "
              f"ideal={ideal:.4f}")

    csv_path = args.output_dir / f"{prefix}_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("Saved:", csv_path)
    print("Saved raw counts:", counts_path)


if __name__ == "__main__":
    main()
