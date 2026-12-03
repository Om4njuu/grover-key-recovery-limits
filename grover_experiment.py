"""Sweep Grover iterations with ideal and noisy local Qiskit simulation."""

import argparse

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister, transpile
from qiskit.circuit.library import MCXGate
from qiskit.quantum_info import Statevector
from iqm.qiskit_iqm.fake_backends.fake_garnet import IQMFakeGarnet

from classical_search import CIPHERTEXT, PLAINTEXT, exhaustive_search, read_nibble
from quantum_oracle import NUM_BITS, build_oracle


def add_diffuser(circuit: QuantumCircuit, key: QuantumRegister) -> None:
    """Apply Grover diffusion to the four key qubits."""
    circuit.h(key)
    circuit.x(key)
    circuit.h(key[-1])
    circuit.append(MCXGate(NUM_BITS - 1), [*key[:-1], key[-1]])
    circuit.h(key[-1])
    circuit.x(key)
    circuit.h(key)


def build_grover_circuit(
    plaintext: int, ciphertext: int, iterations: int, measure: bool = False
) -> QuantumCircuit:
    """Prepare a uniform key search and apply the requested Grover iterations."""
    key = QuantumRegister(NUM_BITS, "key")
    work = QuantumRegister(NUM_BITS, "work")
    if measure:
        result = ClassicalRegister(NUM_BITS, "result")
        circuit = QuantumCircuit(key, work, result)
    else:
        circuit = QuantumCircuit(key, work)

    circuit.h(key)
    oracle = build_oracle(plaintext, ciphertext)
    for _ in range(iterations):
        circuit.compose(oracle, qubits=[*key, *work], inplace=True)
        add_diffuser(circuit, key)

    if measure:
        circuit.measure(key, result)
    return circuit


def ideal_success_probability(
    plaintext: int, ciphertext: int, iterations: int, matching_keys: list[int]
) -> float:
    """Compute exact marked-key probability using the local statevector simulator."""
    circuit = build_grover_circuit(plaintext, ciphertext, iterations)
    state = Statevector.from_instruction(circuit).data
    # Work qubits are restored to zero; key integer values occupy indices 0..15.
    return sum(abs(state[key]) ** 2 for key in matching_keys)


def build_readout_calibration_circuits() -> list[QuantumCircuit]:
    """Prepare |0000> and |1111> to estimate each key bit's readout errors."""
    circuits = []
    for prepared_value in (0, (1 << NUM_BITS) - 1):
        key = QuantumRegister(NUM_BITS, "key")
        result = ClassicalRegister(NUM_BITS, "result")
        circuit = QuantumCircuit(key, result)
        for bit in range(NUM_BITS):
            if (prepared_value >> bit) & 1:
                circuit.x(key[bit])
        circuit.measure(key, result)
        circuits.append(circuit)
    return circuits


def counts_to_probabilities(counts: dict[str, int]) -> list[float]:
    """Convert Qiskit key counts to a probability vector indexed by key value."""
    probabilities = [0.0] * (1 << NUM_BITS)
    shots = sum(counts.values())
    for bitstring, count in counts.items():
        value = int(bitstring.replace(" ", ""), 2)
        probabilities[value] += count / shots
    return probabilities


def readout_matrix(zero_counts: dict[str, int], one_counts: dict[str, int]):
    """Build a 16x16 readout confusion matrix, assuming independent key-bit readout."""
    zero_probs = counts_to_probabilities(zero_counts)
    one_probs = counts_to_probabilities(one_counts)
    bit_matrices = []
    for bit in range(NUM_BITS):
        error_0 = sum(
            probability for value, probability in enumerate(zero_probs)
            if (value >> bit) & 1
        )
        error_1 = sum(
            probability for value, probability in enumerate(one_probs)
            if not ((value >> bit) & 1)
        )
        bit_matrices.append(
            ((1 - error_0, error_1), (error_0, 1 - error_1))
        )

    matrix = [[0.0] * (1 << NUM_BITS) for _ in range(1 << NUM_BITS)]
    for measured in range(1 << NUM_BITS):
        for prepared in range(1 << NUM_BITS):
            probability = 1.0
            for bit, bit_matrix in enumerate(bit_matrices):
                probability *= bit_matrix[(measured >> bit) & 1][(prepared >> bit) & 1]
            matrix[measured][prepared] = probability
    return matrix


def mitigate_readout(counts: dict[str, int], confusion_matrix) -> list[float]:
    """Invert readout assignment errors and project the result onto probabilities."""
    import numpy as np

    observed = np.asarray(counts_to_probabilities(counts))
    corrected = np.linalg.lstsq(np.asarray(confusion_matrix), observed, rcond=None)[0]
    corrected = np.clip(corrected, 0.0, None)
    total = corrected.sum()
    if total == 0:
        return observed.tolist()
    return (corrected / total).tolist()


def bootstrap_mitigated_success(
    counts: dict[str, int],
    calibration_counts: tuple[dict[str, int], dict[str, int]],
    matching_keys: list[int],
    seed: int,
    resamples: int = 200,
) -> float:
    """Estimate uncertainty by resampling both data and readout calibration shots."""
    import numpy as np

    zero_counts, one_counts = calibration_counts
    observed = np.asarray(counts_to_probabilities(counts))
    zero = np.asarray(counts_to_probabilities(zero_counts))
    one = np.asarray(counts_to_probabilities(one_counts))
    rng = np.random.default_rng(seed)
    samples = []

    def as_counts(values):
        return {
            format(value, f"0{NUM_BITS}b"): int(count)
            for value, count in enumerate(values)
        }

    for _ in range(resamples):
        sampled_data = as_counts(rng.multinomial(sum(counts.values()), observed))
        sampled_zero = as_counts(
            rng.multinomial(sum(zero_counts.values()), zero)
        )
        sampled_one = as_counts(rng.multinomial(sum(one_counts.values()), one))
        matrix = readout_matrix(sampled_zero, sampled_one)
        corrected = mitigate_readout(sampled_data, matrix)
        samples.append(sum(corrected[key] for key in matching_keys))
    return float(np.std(samples, ddof=1))


def calibrate_readout_layouts(compiled, backend, shots: int, seed: int):
    """Calibrate key readout separately for each distinct compiled key layout."""
    key_layouts = [
        tuple(circuit.layout.final_index_layout()[:NUM_BITS]) for circuit in compiled
    ]
    unique_layouts = list(dict.fromkeys(key_layouts))
    calibration_compiled = []
    calibration_slices = {}
    for layout in unique_layouts:
        pair = transpile(
            build_readout_calibration_circuits(),
            backend=backend,
            initial_layout=list(layout),
            optimization_level=1,
            seed_transpiler=7,
        )
        start = len(calibration_compiled)
        calibration_compiled.extend(pair)
        calibration_slices[layout] = (start, start + 1)
    result = backend.run(
        calibration_compiled, shots=shots, seed_simulator=seed
    ).result()
    calibration_counts = {
        layout: (result.get_counts(indices[0]), result.get_counts(indices[1]))
        for layout, indices in calibration_slices.items()
    }
    return key_layouts, calibration_counts


def main() -> None:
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
    parser.add_argument("--shots", type=int, default=512,
                        help="noisy simulation shots per iteration count (default: 512)")
    parser.add_argument(
        "--seed", type=int, default=7,
        help="random seed for noisy and calibration shots (default: 7)",
    )
    parser.add_argument(
        "--compare-layouts", action="store_true",
        help="compare automatic placement with a shared initial placement",
    )
    args = parser.parse_args()
    if args.shots < 1:
        parser.error("shots must be positive")
    if args.seed < 0:
        parser.error("seed must be nonnegative")
    if args.max_iterations is not None:
        if args.max_iterations < 0:
            parser.error("max iterations must be nonnegative")
        iterations = list(range(args.max_iterations + 1))
    else:
        if any(iteration < 0 for iteration in args.iterations):
            parser.error("iterations must be nonnegative")
        iterations = sorted(set(args.iterations))

    print("Grover iteration sweep: ideal statevector and IQM Fake Garnet simulation")
    print("Enter the same plaintext and ciphertext used by the key-search scripts.")
    print(f"Press Enter for the example pair: 0x{PLAINTEXT:X}, 0x{CIPHERTEXT:X}.\n")
    plaintext = read_nibble("Plaintext", PLAINTEXT)
    ciphertext = read_nibble("Ciphertext", CIPHERTEXT)
    matching_keys = exhaustive_search(plaintext, ciphertext)
    if not matching_keys:
        raise SystemExit("No key matches this pair; Grover search needs at least one match.")

    garnet = IQMFakeGarnet()
    circuits = [
        build_grover_circuit(plaintext, ciphertext, iteration, measure=True)
        for iteration in iterations
    ]
    auto_compiled = transpile(
        circuits, backend=garnet, optimization_level=1, seed_transpiler=7
    )
    compiled_by_mode = {"auto": auto_compiled}
    common_initial_layout = None
    if args.compare_layouts:
        reference_index = iterations.index(1) if 1 in iterations else next(
            (i for i, count in enumerate(iterations) if count > 0), 0
        )
        reference = auto_compiled[reference_index]
        initial_map = reference.layout.initial_layout.get_virtual_bits()
        common_initial_layout = [
            initial_map[qubit] for qubit in circuits[reference_index].qubits
        ]
        compiled_by_mode["fixed"] = transpile(
            circuits,
            backend=garnet,
            initial_layout=common_initial_layout,
            optimization_level=1,
            seed_transpiler=7,
        )

    results_by_mode = {
        mode: garnet.run(
            compiled, shots=args.shots, seed_simulator=args.seed
        ).result()
        for mode, compiled in compiled_by_mode.items()
    }
    calibration_by_mode = {
        mode: calibrate_readout_layouts(
            compiled, garnet, args.shots, seed=args.seed + 10_000
        )
        for mode, compiled in compiled_by_mode.items()
    }

    print(f"\nMatching key(s): {', '.join(f'0x{k:X}' for k in matching_keys)}")
    print(f"Backend model: IQMFakeGarnet; shots={args.shots}")
    print(f"Seeds: simulator={args.seed}, calibration={args.seed + 10_000}, "
          "transpiler=7")
    if common_initial_layout is not None:
        names = [garnet.index_to_qubit_name(index) for index in common_initial_layout]
        print("Shared starting layout [key0..key3, work0..work3] -> "
              + ", ".join(names))

    headers = (
        "iter", "layout", "ideal", "raw success +/- SE",
        "mitigated success +/- bootstrap SE", "depth", "r", "CZ",
    )
    rows = []
    layout_lines = []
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
            mitigated_success = sum(corrected_probabilities[key] for key in matching_keys)
            raw_error = (raw_success * (1 - raw_success) / args.shots) ** 0.5
            mitigated_error = bootstrap_mitigated_success(
                counts, layout_calibration, matching_keys,
                seed=args.seed + 100 + iteration,
            )
            ideal_success = ideal_success_probability(
                plaintext, ciphertext, iteration, matching_keys
            )
            op_counts = circuit.count_ops()
            rows.append((
                str(iteration), mode, f"{ideal_success:.4f}",
                f"{raw_success:.4f} +/- {raw_error:.4f}",
                f"{mitigated_success:.4f} +/- {mitigated_error:.4f}",
                str(circuit.depth()), str(op_counts.get("r", 0)),
                str(op_counts.get("cz", 0)),
            ))
            physical_qubits = [
                garnet.index_to_qubit_name(index)
                for index in circuit.layout.final_index_layout()
            ]
            layout_lines.append(
                f"{mode} iter {iteration}: " + ", ".join(physical_qubits)
            )

    widths = [max(len(header), *(len(row[i]) for row in rows)) for i, header in enumerate(headers)]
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

    print("\nReadout mitigation uses |0000> and |1111> calibration circuits and assumes "
          "independent key-bit readout errors.")
    print("This is a local IQM device-model simulation, not a hardware run.")


if __name__ == "__main__":
    main()
