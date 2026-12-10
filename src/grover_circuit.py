"""Build Grover search circuits and calculate ideal success probabilities."""

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.circuit.library import MCXGate
from qiskit.quantum_info import Statevector

from .quantum_oracle import (
    NUM_BITS,
    build_inplace_oracle,
    build_oracle,
    build_parallel_scratch_grover_circuit,
    build_t_layout_grover_circuit,
)


IMPLEMENTATION_QUBITS = {
    "work_register": 2 * NUM_BITS,
    "inplace": NUM_BITS,
    "inplace_optimized": NUM_BITS,
    "t_layout_optimized": NUM_BITS + 1,
    "t_layout_specialized": NUM_BITS + 1,
    "t_layout_reordered": NUM_BITS + 1,
    "parallel_scratch": NUM_BITS + 2,
}


def logical_qubit_count(implementation: str) -> int:
    """Return the logical width for a supported circuit implementation."""
    try:
        return IMPLEMENTATION_QUBITS[implementation]
    except KeyError as exc:
        raise ValueError(f"unknown Grover implementation: {implementation}") from exc


def add_diffuser(circuit: QuantumCircuit, key: QuantumRegister) -> None:
    """Apply Grover diffusion to the key register."""
    circuit.h(key)
    circuit.x(key)
    circuit.h(key[-1])
    circuit.append(MCXGate(NUM_BITS - 1), [*key[:-1], key[-1]])
    circuit.h(key[-1])
    circuit.x(key)
    circuit.h(key)


def build_grover_circuit(
    plaintext: int, ciphertext: int, iterations: int, measure: bool = False,
    implementation: str = "work_register",
) -> QuantumCircuit:
    """Prepare equal key chances and repeat oracle plus diffuser.

    ``work_register`` uses the original four key plus four work qubits.
    ``inplace`` and ``inplace_optimized`` evaluate and uncompute the cipher on
    the key register alone; the optimized option uses relative-phase Toffoli
    and a multi-controlled-Z phase test. ``t_layout_optimized`` uses four key
    qubits and one clean scratch qubit with the fused parity-phase oracle.
    ``parallel_scratch`` uses two clean scratch qubits for parallel pair checks.
    """
    if implementation not in IMPLEMENTATION_QUBITS:
        raise ValueError(f"implementation must be one of {', '.join(IMPLEMENTATION_QUBITS)}")
    if iterations < 0:
        raise ValueError("iterations must be nonnegative")

    if implementation == "parallel_scratch":
        circuit = build_parallel_scratch_grover_circuit(plaintext, ciphertext, iterations)
    elif implementation in ("t_layout_optimized", "t_layout_specialized", "t_layout_reordered"):
        circuit = build_t_layout_grover_circuit(
            plaintext, ciphertext, iterations, specialized=implementation != "t_layout_optimized",
            reordered=implementation == "t_layout_reordered",
        )
    else:
        circuit = None
    if circuit is not None:
        if measure:
            result = ClassicalRegister(NUM_BITS, "result")
            circuit.add_register(result)
            circuit.measure(circuit.qubits[:NUM_BITS], result)
        return circuit

    inplace = implementation != "work_register"
    key = QuantumRegister(NUM_BITS, "key")
    if measure:
        result = ClassicalRegister(NUM_BITS, "result")
        if inplace:
            circuit = QuantumCircuit(key, result)
        else:
            work = QuantumRegister(NUM_BITS, "work")
            circuit = QuantumCircuit(key, work, result)
    else:
        if inplace:
            circuit = QuantumCircuit(key)
        else:
            work = QuantumRegister(NUM_BITS, "work")
            circuit = QuantumCircuit(key, work)

    circuit.h(key)
    oracle = (build_inplace_oracle(
        plaintext, ciphertext, optimized=implementation == "inplace_optimized"
    ) if inplace else build_oracle(plaintext, ciphertext))
    for _ in range(iterations):
        oracle_qubits = list(key) if inplace else [*key, *work]
        circuit.compose(oracle, qubits=oracle_qubits, inplace=True)
        add_diffuser(circuit, key)

    if measure:
        circuit.measure(key, result)
    return circuit


def ideal_success_probability(
    plaintext: int, ciphertext: int, iterations: int, matching_keys: list[int],
    implementation: str = "work_register",
) -> float:
    """Calculate exact correct-key probability with a local statevector."""
    circuit = build_grover_circuit(plaintext, ciphertext, iterations,
                                   implementation=implementation)
    state = Statevector.from_instruction(circuit).data
    # The oracle clears work bits, so key values occupy the first 16 entries.
    return sum(abs(state[key]) ** 2 for key in matching_keys)
