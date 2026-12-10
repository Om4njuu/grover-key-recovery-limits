"""Run the ideal and noisy Grover iteration sweep for the toy cipher."""

import argparse
from pathlib import Path

from qiskit import transpile
from iqm.qiskit_iqm.fake_backends.fake_garnet import IQMFakeGarnet

from src.classical_search import CIPHERTEXT, PLAINTEXT, exhaustive_search, read_nibble
from src.fake_backend_runner import run_seeded
from src.experiment_plots import write_experiment_plots
from src.grover_circuit import (
    build_grover_circuit,
    ideal_success_probability,
    logical_qubit_count,
)
from src.readout_mitigation import (
    bootstrap_mitigated_success,
    calibrate_readout_layouts,
    counts_to_probabilities,
    mitigate_readout,
    readout_matrix,
)

T_LAYOUT_QUBIT_NAMES = ("QB8", "QB4", "QB14", "QB13", "QB9")


def parse_arguments() -> tuple[argparse.Namespace, list[int]]:
    """Read command-line options and validate the selected iteration counts."""
    parser = argparse.ArgumentParser(
        description="Compare ideal and IQM Fake Garnet Grover simulations."
    )
    parser.add_argument(
        "--iterations", type=int, nargs="+", default=[0, 1, 3, 9, 15],
        help="selected Grover iteration counts (default: 0 1 3 9 15)",
    )
    parser.add_argument(
        "--max-iterations", type=int, default=None,
        help="legacy option: simulate every count from 0 through this value",
    )
    parser.add_argument(
        "--shots", type=int, default=512,
        help="noisy simulation shots per iteration count (default: 512)",
    )
    parser.add_argument(
        "--seed", type=int, default=7,
        help="random seed for noisy and calibration shots (default: 7)",
    )
    parser.add_argument(
        "--compare-layouts", action="store_true",
        help="compare automatic placement with a shared initial placement",
    )
    parser.add_argument(
        "--implementation",
        choices=("work_register", "inplace", "inplace_optimized", "t_layout_optimized"),
        default="work_register",
        help="circuit implementation (default: original 8-qubit work-register circuit)",
    )
    parser.add_argument(
        "--optimization-level", type=int, choices=range(4), default=None,
        help="Qiskit optimization level (default: 2 for T-layout; otherwise 1)",
    )
    parser.add_argument(
        "--transpiler-seed", type=int, default=None,
        help="transpiler seed (default: 3 for T-layout; otherwise 7)",
    )
    parser.add_argument(
        "--plot-dir", type=Path, default=Path("result"),
        help="directory for automatically generated plots (default: result)",
    )
    args = parser.parse_args()

    if args.shots < 1:
        parser.error("shots must be positive")
    if args.seed < 0:
        parser.error("seed must be nonnegative")
    if args.transpiler_seed is not None and args.transpiler_seed < 0:
        parser.error("transpiler seed must be nonnegative")
    if args.optimization_level is None:
        args.optimization_level = 2 if args.implementation == "t_layout_optimized" else 1
    if args.transpiler_seed is None:
        args.transpiler_seed = 3 if args.implementation == "t_layout_optimized" else 7
    if args.max_iterations is not None:
        if args.max_iterations < 0:
            parser.error("max iterations must be nonnegative")
        iterations = list(range(args.max_iterations + 1))
    else:
        if any(iteration < 0 for iteration in args.iterations):
            parser.error("iterations must be nonnegative")
        iterations = sorted(set(args.iterations))
    return args, iterations


def compile_circuits(plaintext, ciphertext, iterations, backend, compare_layouts,
                     implementation="work_register", optimization_level=1,
                     transpiler_seed=7):
    """Compile automatic circuits and, optionally, a shared-start comparison."""
    circuits = [
        build_grover_circuit(plaintext, ciphertext, count, measure=True,
                             implementation=implementation)
        for count in iterations
    ]
    if implementation == "t_layout_optimized":
        name_to_index = getattr(backend, "qubit_name_to_index", None)
        if name_to_index is None:
            raise RuntimeError("The selected backend cannot map IQM qubit names to indices.")
        common_initial_layout = [name_to_index(name) for name in T_LAYOUT_QUBIT_NAMES]
        optimized = transpile(
            circuits, backend=backend, initial_layout=common_initial_layout,
            optimization_level=optimization_level, seed_transpiler=transpiler_seed,
        )
        compiled_by_mode = {"t_layout": list(optimized)}
        if compare_layouts:
            automatic = transpile(
                circuits, backend=backend, optimization_level=optimization_level,
                seed_transpiler=transpiler_seed,
            )
            compiled_by_mode["auto"] = list(automatic)
    else:
        auto_compiled = transpile(
            circuits, backend=backend, optimization_level=optimization_level,
            seed_transpiler=transpiler_seed,
        )
        compiled_by_mode = {"auto": list(auto_compiled)}
        common_initial_layout = None
        if compare_layouts:
            reference_index = iterations.index(1) if 1 in iterations else next(
                (i for i, count in enumerate(iterations) if count > 0), 0
            )
            reference = auto_compiled[reference_index]
            initial_map = reference.layout.initial_layout.get_virtual_bits()
            common_initial_layout = [
                initial_map[qubit] for qubit in circuits[reference_index].qubits
            ]
            compiled_by_mode["fixed"] = list(transpile(
                circuits, backend=backend, initial_layout=common_initial_layout,
                optimization_level=optimization_level, seed_transpiler=transpiler_seed,
            ))
    return circuits, compiled_by_mode, common_initial_layout


def simulate_and_calibrate(compiled_by_mode, backend, shots, seed):
    """Run each compiled layout and gather its readout calibration data."""
    results_by_mode = {
        mode: run_seeded(backend, compiled, shots=shots, seed=seed)
        for mode, compiled in compiled_by_mode.items()
    }
    calibration_by_mode = {
        mode: calibrate_readout_layouts(
            compiled, backend, shots, seed=seed + 10_000
        )
        for mode, compiled in compiled_by_mode.items()
    }
    return results_by_mode, calibration_by_mode


def collect_result_rows(
    iterations, matching_keys, compiled_by_mode, results_by_mode,
    calibration_by_mode, backend, plaintext, ciphertext, shots, seed,
    bootstrap_resamples=200, implementation="work_register",
):
    """Calculate success and resource metrics for all rows in the table."""
    headers = (
        "iter", "layout", "ideal", "raw success +/- SE",
        "mitigated success +/- bootstrap SE", "depth", "r", "CZ",
    )
    rows = []
    layout_lines = []
    plot_rows = []
    for mode, compiled in compiled_by_mode.items():
        noisy_result = results_by_mode[mode]
        key_layouts, calibration_counts = calibration_by_mode[mode]
        for result_index, (iteration, circuit) in enumerate(zip(iterations, compiled)):
            counts = noisy_result.get_counts(result_index)
            raw_probabilities = counts_to_probabilities(counts)
            layout = key_layouts[result_index]
            layout_calibration = calibration_counts[layout]
            corrected_probabilities = mitigate_readout(
                counts, readout_matrix(*layout_calibration)
            )
            raw_success = sum(raw_probabilities[key] for key in matching_keys)
            mitigated_success = sum(
                corrected_probabilities[key] for key in matching_keys
            )
            raw_error = (raw_success * (1 - raw_success) / shots) ** 0.5
            mitigated_error = bootstrap_mitigated_success(
                counts, layout_calibration, matching_keys,
                seed=seed + 100 + iteration,
                resamples=bootstrap_resamples,
            )
            ideal_success = ideal_success_probability(
                plaintext, ciphertext, iteration, matching_keys,
                implementation=implementation,
            )
            plot_rows.append({
                "seed": seed,
                "iteration": iteration,
                "layout": mode,
                "plaintext": f"0x{plaintext:X}",
                "ciphertext": f"0x{ciphertext:X}",
                "shots": shots,
                "ideal_success": ideal_success,
                "raw_success": raw_success,
                "raw_se": raw_error,
            })
            op_counts = circuit.count_ops()
            rows.append((
                str(iteration), mode, f"{ideal_success:.4f}",
                f"{raw_success:.4f} +/- {raw_error:.4f}",
                f"{mitigated_success:.4f} +/- {mitigated_error:.4f}",
                str(circuit.depth()), str(op_counts.get("r", 0)),
                str(op_counts.get("cz", 0)),
            ))
            physical_qubits = [
                backend.index_to_qubit_name(index)
                for index in circuit.layout.final_index_layout()
            ]
            layout_lines.append(
                f"{mode} iter {iteration}: " + ", ".join(physical_qubits)
            )
    return headers, rows, layout_lines, plot_rows


def print_results(headers, rows, layout_lines):
    """Print the results table and final logical-to-device mappings."""
    widths = [
        max(len(header), *(len(row[i]) for row in rows))
        for i, header in enumerate(headers)
    ]
    print()
    print("| " + " | ".join(
        header.ljust(width) for header, width in zip(headers, widths)
    ) + " |")
    print("|" + "|".join("-" * (width + 2) for width in widths) + "|")
    for row in rows:
        print("| " + " | ".join(
            value.rjust(width) for value, width in zip(row, widths)
        ) + " |")
    print("\nFinal logical-to-device mappings:")
    for line in layout_lines:
        print("  " + line)


def main() -> None:
    args, iterations = parse_arguments()
    print("Grover iteration sweep: ideal statevector and IQM Fake Garnet simulation")
    print("Enter the same plaintext and ciphertext used by the key-search scripts.")
    print(f"Press Enter for the example pair: 0x{PLAINTEXT:X}, 0x{CIPHERTEXT:X}.\n")
    plaintext = read_nibble("Plaintext", PLAINTEXT)
    ciphertext = read_nibble("Ciphertext", CIPHERTEXT)
    matching_keys = exhaustive_search(plaintext, ciphertext)
    if not matching_keys:
        raise SystemExit("No key matches this pair; Grover search needs at least one match.")

    backend = IQMFakeGarnet()
    _, compiled_by_mode, common_initial_layout = compile_circuits(
        plaintext, ciphertext, iterations, backend, args.compare_layouts,
        args.implementation, args.optimization_level, args.transpiler_seed,
    )
    results_by_mode, calibration_by_mode = simulate_and_calibrate(
        compiled_by_mode, backend, args.shots, args.seed
    )

    print(f"\nMatching key(s): {', '.join(f'0x{k:X}' for k in matching_keys)}")
    print(f"Oracle implementation: {args.implementation}; logical qubits: "
          f"{logical_qubit_count(args.implementation)}")
    print(f"Backend model: IQMFakeGarnet; shots={args.shots}")
    print(f"Seeds: simulator={args.seed}, calibration={args.seed + 10_000}, "
          f"transpiler={args.transpiler_seed}; optimization={args.optimization_level}")
    if common_initial_layout is not None:
        names = [backend.index_to_qubit_name(i) for i in common_initial_layout]
        labels = ("key0..key3, scratch" if args.implementation == "t_layout_optimized"
                  else "key0..key3" if args.implementation != "work_register"
                  else "key0..key3, work0..work3")
        print(f"Shared starting layout [{labels}] -> "
              + ", ".join(names))

    headers, rows, layout_lines, plot_rows = collect_result_rows(
        iterations, matching_keys, compiled_by_mode, results_by_mode,
        calibration_by_mode, backend, plaintext, ciphertext, args.shots, args.seed,
        implementation=args.implementation,
    )
    print_results(headers, rows, layout_lines)
    print("\nReadout mitigation uses |0000> and |1111> calibration circuits and assumes "
          "independent key-bit readout errors.")
    print("This is a local IQM device-model simulation, not a hardware run.")
    write_experiment_plots(
        plot_rows, args.plot_dir / "grover_experiment"
    )


if __name__ == "__main__":
    main()
