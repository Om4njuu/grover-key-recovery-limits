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
from tempfile import NamedTemporaryFile

import numpy as np

from qiskit import transpile
from iqm.qiskit_iqm import IQMProvider

from src.classical_search import CIPHERTEXT, PLAINTEXT, exhaustive_search
from src.experiment_plots import write_experiment_plots
from src.grover_circuit import (
    build_grover_circuit,
    ideal_success_probability,
    logical_qubit_count,
)
from src.readout_mitigation import (
    build_readout_calibration_circuits,
    correlated_readout_matrix,
    counts_to_probabilities,
    joint_readout_bootstrap,
    mitigate_readout,
    readout_matrix,
)
from src.quantum_oracle import NUM_BITS

T_LAYOUT_QUBIT_NAMES = ("QB8", "QB4", "QB14", "QB13", "QB9")
T_LAYOUT_IMPLEMENTATIONS = ("t_layout_optimized", "t_layout_specialized", "t_layout_reordered")
PARALLEL_SCRATCH_QUBIT_NAMES = ("QB8", "QB4", "QB15", "QB13", "QB9", "QB14")
FIXED_LAYOUT_IMPLEMENTATIONS = (*T_LAYOUT_IMPLEMENTATIONS, "parallel_scratch")


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plaintext", type=lambda x: int(x, 16), default=PLAINTEXT,
                        help="4-bit plaintext in hex (default: 6)")
    parser.add_argument("--ciphertext", type=lambda x: int(x, 16), default=CIPHERTEXT,
                        help="4-bit target ciphertext in hex (default: 7)")
    parser.add_argument("--iterations", type=int, nargs="+", default=[0, 1, 2, 3],
                        help="Grover iteration counts (default: 0 1 2 3)")
    parser.add_argument("--implementation",
                        choices=("work_register", "inplace", "inplace_optimized",
                                 *FIXED_LAYOUT_IMPLEMENTATIONS),
                        default="work_register",
                        help="choose the oracle and its matching Grover circuit")
    parser.add_argument("--optimization-level", type=int, choices=range(4), default=None,
                        help="Qiskit optimization level (default: 2 for fixed layouts; otherwise 1)")
    parser.add_argument("--transpiler-seed", type=int, default=None,
                        help="transpiler seed (default: 3 for fixed layouts; otherwise 7)")
    parser.add_argument("--t-layout-qubits", nargs=5, default=T_LAYOUT_QUBIT_NAMES,
                        metavar=("KEY0", "KEY1", "KEY2", "KEY3", "SCRATCH"),
                        help="physical IQM qubit names for the T-layout (default: QB8 QB4 QB14 QB13 QB9)")
    parser.add_argument("--shots", type=int, default=512,
                        help="shots per circuit (default: 512)")
    parser.add_argument("--compare-layouts", action="store_true",
                        help="compare current-metrics auto layout with a shared start")
    comparisons = parser.add_mutually_exclusive_group()
    comparisons.add_argument("--compare-t-layout-oracles", action="store_true",
                             help="compare the original and specialized T-layout oracles")
    comparisons.add_argument("--compare-specialized-networks", action="store_true",
                             help="compare the two parity orders of the specialized T-layout")
    parser.add_argument("--offline", action="store_true",
                        help="preview locally using Fake Garnet")
    parser.add_argument("--full-readout-calibration", action="store_true",
                        help="calibrate all 16 key states and compare both readout models")
    parser.add_argument("--no-use-metrics", action="store_true",
                        help="do not pass IQM calibration metrics to transpilation")
    parser.add_argument("--output-dir", type=Path, default=Path("docs/hardware_pilot"),
                        help="directory for CSV results, raw counts, and plots")
    parser.add_argument("--use-timeslot", action="store_true",
                        help="request execution in a booked Resonance timeslot")
    parser.add_argument("--dynamical-decoupling", action="store_true",
                        help="enable IQM dynamical decoupling during circuit compilation")
    parser.add_argument("--submit", action="store_true",
                        help="submit the compiled experiment and calibration circuits")
    args = parser.parse_args()
    if args.offline and args.submit:
        parser.error("--offline cannot be used with --submit")
    if args.compare_t_layout_oracles or args.compare_specialized_networks:
        if args.compare_layouts:
            parser.error("T-layout circuit comparisons use one shared physical layout")
        if not any(iteration > 0 for iteration in args.iterations):
            parser.error("T-layout circuit comparisons require a positive iteration count")
        args.implementation = (
            "t_layout_specialized" if args.compare_specialized_networks else "t_layout_optimized"
        )
        args.iterations.append(0)
    if not (0 <= args.plaintext < 16 and 0 <= args.ciphertext < 16):
        parser.error("plaintext and ciphertext must each be one hex digit (0-F)")
    if args.shots < 1:
        parser.error("shots must be positive")
    if args.optimization_level is None:
        args.optimization_level = 2 if args.implementation in FIXED_LAYOUT_IMPLEMENTATIONS else 1
    if args.transpiler_seed is None:
        args.transpiler_seed = 3 if args.implementation in FIXED_LAYOUT_IMPLEMENTATIONS else 7
    if args.transpiler_seed < 0:
        parser.error("transpiler seed must be nonnegative")
    if len(set(args.t_layout_qubits)) != 5:
        parser.error("T-layout qubit names must be distinct")
    if args.implementation == "parallel_scratch" and tuple(args.t_layout_qubits) != T_LAYOUT_QUBIT_NAMES:
        parser.error("--t-layout-qubits applies only to the five-qubit T-layout")
    if any(iteration < 0 for iteration in args.iterations):
        parser.error("iterations must be nonnegative")
    args.iterations = sorted(set(args.iterations))
    return args


def compile_experiments(plaintext, ciphertext, iterations, backend, compare_layouts,
                        implementation="work_register", optimization_level=1,
                        transpiler_seed=7, t_layout_qubits=T_LAYOUT_QUBIT_NAMES):
    """Compile auto circuits and optionally a shared-start layout comparison."""
    circuits = [
        build_grover_circuit(plaintext, ciphertext, count, measure=True,
                             implementation=implementation)
        for count in iterations
    ]
    if implementation in FIXED_LAYOUT_IMPLEMENTATIONS:
        name_to_index = getattr(backend, "qubit_name_to_index", None)
        if name_to_index is None:
            raise RuntimeError("The selected backend cannot map IQM qubit names to indices.")
        parallel = implementation == "parallel_scratch"
        qubit_names = PARALLEL_SCRATCH_QUBIT_NAMES if parallel else t_layout_qubits
        shared_initial_layout = [name_to_index(name) for name in qubit_names]
        optimized = transpile(
            circuits, backend=backend, initial_layout=shared_initial_layout,
            optimization_level=optimization_level, seed_transpiler=transpiler_seed,
        )
        compiled = {"parallel_scratch" if parallel else "t_layout": list(optimized)}
        if compare_layouts:
            automatic = transpile(
                circuits, backend=backend, optimization_level=optimization_level,
                seed_transpiler=transpiler_seed,
            )
            compiled["auto"] = list(automatic)
    else:
        auto = transpile(circuits, backend=backend, optimization_level=optimization_level,
                         seed_transpiler=transpiler_seed)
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
                              optimization_level=optimization_level,
                              seed_transpiler=transpiler_seed)
            compiled["fixed"] = list(fixed)
    return compiled, shared_initial_layout


def compile_calibrations(backend, key_layouts, *, full=False):
    """Compile the selected calibration states for each measured key layout."""
    unique_layouts = list(dict.fromkeys(key_layouts.values()))
    compiled = {}
    for layout in unique_layouts:
        pair = transpile(
            build_readout_calibration_circuits(full=full), backend=backend,
            initial_layout=list(layout), optimization_level=1,
            seed_transpiler=7,
        )
        compiled[layout] = list(pair)
    return compiled


def save_counts(path, payload):
    """Atomically save raw counts or add analysis to the existing export."""
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False,
    ) as handle:
        temporary_path = Path(handle.name)
    try:
        temporary_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def main():
    args = arguments()
    compare_circuits = args.compare_t_layout_oracles or args.compare_specialized_networks
    use_metrics = not args.offline and not args.no_use_metrics
    if args.offline:
        from iqm.qiskit_iqm.fake_backends.fake_garnet import IQMFakeGarnet

        backend = IQMFakeGarnet()
    else:
        token = os.environ.get("IQM_RESONANCE_TOKEN")
        if not token:
            token = getpass.getpass("IQM Resonance access token: ")
        provider = IQMProvider(
            "https://resonance.iqm.tech/", quantum_computer="garnet", token=token
        )
        backend = provider.get_backend(use_metrics=use_metrics)
    calibration_set_id = str(getattr(
        backend, "calibration_set_id",
        getattr(backend, "_calibration_set_id", "unknown"),
    ))
    matching_keys = exhaustive_search(args.plaintext, args.ciphertext)
    if not matching_keys:
        raise SystemExit("No matching key for this pair; choose a valid pair.")

    compiled, shared_initial_layout = compile_experiments(
        args.plaintext, args.ciphertext, args.iterations, backend,
        args.compare_layouts, args.implementation, args.optimization_level,
        args.transpiler_seed, args.t_layout_qubits,
    )
    data_items = [
        (mode, iteration, circuit)
        for mode, circuits in compiled.items()
        for iteration, circuit in zip(args.iterations, circuits)
    ]
    implementation_by_mode = dict.fromkeys(compiled, args.implementation)
    if compare_circuits:
        positive_rounds = args.iterations[1:]
        candidate = (
            "t_layout_reordered" if args.compare_specialized_networks else "t_layout_specialized"
        )
        comparison, _ = compile_experiments(
            args.plaintext, args.ciphertext, positive_rounds, backend,
            False, candidate, args.optimization_level,
            args.transpiler_seed, args.t_layout_qubits,
        )
        data_items[0] = ("control", 0, data_items[0][2])
        data_items.extend(
            (candidate, iteration, circuit)
            for iteration, circuit in zip(positive_rounds, comparison["t_layout"])
        )
        implementation_by_mode.update({"control": args.implementation, candidate: candidate})
    key_layouts = {
        (mode, iteration): tuple(circuit.layout.final_index_layout()[:NUM_BITS])
        for mode, iteration, circuit in data_items
    }
    if compare_circuits and (
        set(key_layouts.values()) != {tuple(shared_initial_layout[:NUM_BITS])}
    ):
        raise SystemExit(f"Comparison requires the supplied final key layout: {key_layouts}")
    calibrations = compile_calibrations(backend, key_layouts, full=args.full_readout_calibration)
    calibration_items = [
        (layout, state_index, circuit)
        for layout, circuits in calibrations.items()
        for state_index, circuit in enumerate(circuits)
    ]
    submission_circuits = [item[2] for item in data_items + calibration_items]

    print("IQM Garnet Grover hardware study")
    print(f"Oracle implementation: {args.implementation}; logical qubits: "
          f"{logical_qubit_count(args.implementation)}")
    print(f"Pair: P=0x{args.plaintext:X}, C=0x{args.ciphertext:X}; "
          f"matching key(s): {', '.join(f'0x{k:X}' for k in matching_keys)}")
    print("Iterations:", args.iterations)
    print("Circuit groups:", ", ".join(implementation_by_mode))
    print(f"Backend: {backend.name}; calibration set: {calibration_set_id}")
    print("Current IQM quality metrics used:", use_metrics)
    print(f"Transpiler: optimization level {args.optimization_level}, seed {args.transpiler_seed}")
    print("Dynamical decoupling:", args.dynamical_decoupling)
    if shared_initial_layout is not None:
        labels = ("key0..key3, scratch0..scratch1" if args.implementation == "parallel_scratch"
                  else "key0..key3, scratch" if args.implementation in T_LAYOUT_IMPLEMENTATIONS
                  else "key0..key3" if args.implementation != "work_register"
                  else "key0..key3, work0..work3")
        print(f"Fixed shared starting layout [{labels}]:", shared_initial_layout)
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
              f"R={circuit.count_ops().get('r', 0)}, "
              f"key qubits={key_layouts[(mode, iteration)]}")
    if not args.submit:
        if args.offline:
            print("Offline preview complete. Remove --offline for a live compile preview.")
        else:
            print("Nothing submitted. Review the calibration, mapping, and shot estimate, "
                  "then rerun with --submit to queue this study.")
        return

    from iqm.iqm_client.models import CircuitCompilationOptions, DDMode

    job = backend.run(
        submission_circuits, shots=args.shots, use_timeslot=args.use_timeslot,
        circuit_compilation_options=CircuitCompilationOptions(
            dd_mode=DDMode.ENABLED if args.dynamical_decoupling else DDMode.DISABLED,
        ),
    )
    job_id = job.job_id()
    print("Submitted job:", job_id)
    result = job.result()
    calibration_counts = {}
    offset = len(data_items)
    for index, (layout, state_index, _) in enumerate(calibration_items):
        calibration_counts.setdefault(layout, [None] * len(calibrations[layout]))[state_index] = \
            result.get_counts(offset + index)
    data_counts = [result.get_counts(index) for index in range(offset)]
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    prefix = f"hardware_study_{timestamp}"
    csv_path = args.output_dir / f"{prefix}.csv"
    counts_path = args.output_dir / f"{prefix}_counts.json"
    counts_payload = {
        "job_id": job_id,
        "backend": backend.name,
        "calibration_set_id": calibration_set_id,
        "implementation": args.implementation,
        "optimization_level": args.optimization_level,
        "transpiler_seed": args.transpiler_seed,
        "dynamical_decoupling": args.dynamical_decoupling,
        "use_metrics": use_metrics,
        "shots_per_circuit": args.shots,
        "plaintext": args.plaintext,
        "ciphertext": args.ciphertext,
        "matching_keys": matching_keys,
        "experiment_counts": [
            {
                "layout": mode, "iteration": iteration,
                "implementation": implementation_by_mode[mode],
                "physical_key_qubits": key_layouts[(mode, iteration)],
                "circuit_depth": circuit.depth(),
                "r_gates": circuit.count_ops().get("r", 0),
                "cz_gates": circuit.count_ops().get("cz", 0),
                "counts": data_counts[index],
            }
            for index, (mode, iteration, circuit) in enumerate(data_items)
        ],
        "readout_calibration_counts": {
            ",".join(map(str, layout)):
                {"zero": counts[0], "one": counts[-1]}
            for layout, counts in calibration_counts.items()
        },
    }
    if args.full_readout_calibration:
        counts_payload["full_readout_calibration_counts"] = {
            ",".join(map(str, layout)): {
                f"{state:0{NUM_BITS}b}": counts for state, counts in enumerate(state_counts)
            }
            for layout, state_counts in calibration_counts.items()
        }
    save_counts(counts_path, counts_payload)
    print("Saved raw counts:", counts_path)

    local_samples = {}
    full_samples = {}
    for layout, counts in calibration_counts.items():
        indices = [
            index for index, (mode, iteration, _) in enumerate(data_items)
            if key_layouts[(mode, iteration)] == layout
        ]
        local, full = joint_readout_bootstrap(
            [data_counts[index] for index in indices], counts, matching_keys
        )
        local_samples.update(zip(indices, local.T))
        if full is not None:
            full_samples.update(zip(indices, full.T))

    plot_rows = []
    control_raw = None
    fields = [
        "job_id", "backend", "calibration_set_id", "use_metrics",
        "implementation", "optimization_level", "transpiler_seed", "dynamical_decoupling",
        "plaintext", "ciphertext", "matching_keys", "iteration", "layout",
        "shots", "ideal_success", "raw_success", "raw_se",
        "mitigated_success", "physical_key_qubits", "circuit_depth",
        "r_gates", "cz_gates",
        "mitigated_ci_low", "mitigated_ci_high",
    ]
    if args.full_readout_calibration:
        fields.extend(("correlated_mitigated_success", "correlated_ci_low", "correlated_ci_high"))
    if compare_circuits:
        fields.append("raw_lift_over_control")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for index, (mode, iteration, circuit) in enumerate(data_items):
            counts = data_counts[index]
            key_layout = key_layouts[(mode, iteration)]
            calibration = calibration_counts[key_layout]
            zero_counts, one_counts = calibration[0], calibration[-1]
            probabilities = counts_to_probabilities(counts)
            raw = sum(probabilities[key] for key in matching_keys)
            if mode == "control":
                control_raw = raw
            lift = raw - control_raw if control_raw is not None else None
            corrected = mitigate_readout(
                counts, readout_matrix(zero_counts, one_counts)
            )
            mitigated = sum(corrected[key] for key in matching_keys)
            ci_low, ci_high = np.quantile(local_samples[index], [0.025, 0.975])
            raw_se = (raw * (1 - raw) / args.shots) ** 0.5
            implementation = implementation_by_mode[mode]
            ideal = ideal_success_probability(
                args.plaintext, args.ciphertext, iteration, matching_keys,
                implementation=implementation,
            )
            operations = circuit.count_ops()
            row = {
                "job_id": job_id, "backend": backend.name,
                "calibration_set_id": calibration_set_id,
                "implementation": implementation,
                "optimization_level": args.optimization_level,
                "transpiler_seed": args.transpiler_seed,
                "dynamical_decoupling": args.dynamical_decoupling,
                "use_metrics": use_metrics,
                "plaintext": f"0x{args.plaintext:X}",
                "ciphertext": f"0x{args.ciphertext:X}",
                "matching_keys": ";".join(f"0x{k:X}" for k in matching_keys),
                "iteration": iteration, "layout": mode, "shots": args.shots,
                "ideal_success": ideal, "raw_success": raw, "raw_se": raw_se,
                "mitigated_success": mitigated,
                "mitigated_ci_low": ci_low, "mitigated_ci_high": ci_high,
                "physical_key_qubits": ";".join(map(str, key_layout)),
                "circuit_depth": circuit.depth(),
                "r_gates": operations.get("r", 0),
                "cz_gates": operations.get("cz", 0),
            }
            if compare_circuits:
                row["raw_lift_over_control"] = lift
            if args.full_readout_calibration:
                full_corrected = mitigate_readout(counts, correlated_readout_matrix(calibration))
                full_success = sum(full_corrected[key] for key in matching_keys)
                full_low, full_high = np.quantile(full_samples[index], [0.025, 0.975])
                row.update(correlated_mitigated_success=full_success,
                           correlated_ci_low=full_low, correlated_ci_high=full_high)
            writer.writerow(row)
            plot_rows.append({
                "seed": 1, "iteration": iteration, "layout": mode,
                "plaintext": f"0x{args.plaintext:X}",
                "ciphertext": f"0x{args.ciphertext:X}", "shots": args.shots,
                "ideal_success": ideal, "raw_success": raw, "raw_se": raw_se,
            })
            print(f"{mode} iter {iteration}: raw={raw:.4f} +/- {raw_se:.4f}, "
                  f"readout-mitigated={mitigated:.4f} (95% CI {ci_low:.4f} to {ci_high:.4f}), "
                  f"ideal={ideal:.4f}"
                  + (f", lift={lift * 100:+.2f} pp" if lift is not None and iteration else ""))
            if args.full_readout_calibration:
                print(f"  correlated readout={full_success:.4f} "
                      f"(95% CI {full_low:.4f} to {full_high:.4f})")

    comparison_intervals = []
    if compare_circuits:
        indices_by_group = {
            (mode, iteration): index for index, (mode, iteration, _) in enumerate(data_items)
        }
        for iteration in positive_rounds:
            baseline_index = indices_by_group[("t_layout", iteration)]
            candidate_index = indices_by_group[(candidate, iteration)]
            for label, samples in (("two-state", local_samples), ("correlated", full_samples)):
                if samples:
                    low, high = np.quantile(
                        samples[candidate_index] - samples[baseline_index], [0.025, 0.975]
                    )
                    comparison_intervals.append({
                        "iteration": iteration, "readout_model": label,
                        "candidate": candidate, "baseline": args.implementation,
                        "ci_low": float(low), "ci_high": float(high),
                    })
                    print(f"Iter {iteration} {label} candidate-minus-baseline "
                          f"95% CI {100 * low:+.2f} to {100 * high:+.2f} pp")

    if comparison_intervals:
        counts_payload["mitigated_difference_intervals"] = comparison_intervals
        save_counts(counts_path, counts_payload)
    print("Saved:", csv_path)
    write_experiment_plots(plot_rows, args.output_dir / prefix)


if __name__ == "__main__":
    main()
