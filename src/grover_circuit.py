"""Build Grover search circuits and calculate ideal success probabilities."""

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.circuit.library import MCXGate
from qiskit.quantum_info import Statevector

from .quantum_oracle import NUM_BITS, build_oracle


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
    plaintext: int, ciphertext: int, iterations: int, measure: bool = False
) -> QuantumCircuit:
    """Prepare equal key chances and repeat oracle plus diffuser."""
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
    """Calculate exact correct-key probability with a local statevector."""
    circuit = build_grover_circuit(plaintext, ciphertext, iterations)
    state = Statevector.from_instruction(circuit).data
    # The oracle clears work bits, so key values occupy the first 16 entries.
    return sum(abs(state[key]) ** 2 for key in matching_keys)
