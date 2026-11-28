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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare ideal and IQM Fake Garnet Grover simulations."
    )
    parser.add_argument("--max-iterations", type=int, default=4,
                        help="largest Grover iteration count to simulate (default: 4)")
    parser.add_argument("--shots", type=int, default=512,
                        help="noisy simulation shots per iteration count (default: 512)")
    args = parser.parse_args()
    if args.max_iterations < 0 or args.shots < 1:
        parser.error("max iterations must be nonnegative and shots must be positive")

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
        for iteration in range(args.max_iterations + 1)
    ]
    compiled = transpile(circuits, backend=garnet, optimization_level=1)
    noisy_result = garnet.run(
        compiled, shots=args.shots, seed_simulator=7
    ).result()

    print(f"\nMatching key(s): {', '.join(f'0x{k:X}' for k in matching_keys)}")
    print(f"Backend model: IQMFakeGarnet; shots={args.shots}")
    print("\n iter | ideal success | Garnet-model success | depth | r gates | CZ gates")
    print("------+---------------+----------------------+-------+---------+---------")

    for iteration, circuit in enumerate(compiled):
        counts = noisy_result.get_counts(iteration)
        noisy_success = sum(
            count for bits, count in counts.items()
            if int(bits.replace(" ", ""), 2) in matching_keys
        ) / args.shots
        ideal_success = ideal_success_probability(
            plaintext, ciphertext, iteration, matching_keys
        )
        op_counts = circuit.count_ops()
        r_count = op_counts.get("r", 0)
        cz_count = op_counts.get("cz", 0)
        print(f"{iteration:5d} | {ideal_success:13.4f} | {noisy_success:20.4f} | "
              f"{circuit.depth():5d} | {r_count:7d} | {cz_count:7d}")
        physical_qubits = [
            garnet.index_to_qubit_name(index)
            for index in circuit.layout.final_index_layout()
        ]
        print("       logical [key0..key3, work0..work3] -> "
              + ", ".join(physical_qubits))

    print("\nThis is a local IQM device-model simulation, not a hardware run.")


if __name__ == "__main__":
    main()
