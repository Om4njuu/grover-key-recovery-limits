"""Build and exactly validate the reversible oracle for the toy cipher."""

from qiskit import QuantumCircuit, QuantumRegister
from qiskit.circuit.library import DiagonalGate
from qiskit.quantum_info import Statevector

from .classical_search import (
    CIPHERTEXT,
    EXPECTED_KEY,
    PLAINTEXT,
    encrypt,
    read_nibble,
)

NUM_BITS = 4
VALIDATION_TOLERANCE = 1e-10


SBOX_OPERATIONS = (
    ("ccx", 0, 1, 2),  # bit 2 ^= bit 0 AND bit 1
    ("cx", 0, 1),      # bit 1 ^= bit 0
    ("cx", 2, 3),      # bit 3 ^= bit 2
)


def apply_sbox(circuit: QuantumCircuit, work: QuantumRegister, inverse: bool = False) -> None:
    """Apply S as a short reversible network of one Toffoli and two CNOTs."""
    operations = reversed(SBOX_OPERATIONS) if inverse else SBOX_OPERATIONS
    for operation in operations:
        if operation[0] == "cx":
            _, control, target = operation
            circuit.cx(work[control], work[target])
        else:
            _, control_a, control_b, target = operation
            circuit.ccx(work[control_a], work[control_b], work[target])


def build_oracle(plaintext: int, ciphertext: int) -> QuantumCircuit:
    """Build a phase oracle that marks keys encrypting plaintext to ciphertext.

    The four work qubits start and finish in |0000>. The four key qubits are
    left unchanged; matching keys receive phase -1.
    """
    if not 0 <= plaintext < 16 or not 0 <= ciphertext < 16:
        raise ValueError("plaintext and ciphertext must be 4-bit values (0 through 15)")

    key = QuantumRegister(NUM_BITS, "key")
    work = QuantumRegister(NUM_BITS, "work")
    circuit = QuantumCircuit(key, work, name="toy_cipher_oracle")
    # Compute P XOR K into work, then reversibly evaluate S(P XOR K).
    for bit in range(NUM_BITS):
        if (plaintext >> bit) & 1:
            circuit.x(work[bit])
        circuit.cx(key[bit], work[bit])
    apply_sbox(circuit, work)

    # Flip the phase only when the computed ciphertext equals the target.
    phases = [1] * (1 << NUM_BITS)
    phases[ciphertext] = -1
    circuit.append(DiagonalGate(phases), work)

    # Uncompute the S-box result and restore the work register to |0000>.
    apply_sbox(circuit, work, inverse=True)
    for bit in range(NUM_BITS):
        circuit.cx(key[bit], work[bit])
        if (plaintext >> bit) & 1:
            circuit.x(work[bit])

    return circuit


def validate_oracle(plaintext: int, ciphertext: int) -> list[int]:
    """Check all 16 basis keys with Qiskit's exact local statevector simulator."""
    oracle = build_oracle(plaintext, ciphertext)
    matching_keys = []

    for candidate in range(1 << NUM_BITS):
        circuit = QuantumCircuit(2 * NUM_BITS)
        for bit in range(NUM_BITS):
            if (candidate >> bit) & 1:
                circuit.x(bit)
        circuit.compose(oracle, qubits=range(2 * NUM_BITS), inplace=True)

        state = Statevector.from_instruction(circuit).data
        # key qubits are 0..3; work qubits are 4..7, so index `candidate`
        # represents |candidate>_key |0000>_work.
        amplitude = state[candidate]
        expected_match = encrypt(candidate, plaintext) == ciphertext
        expected_phase = -1 if expected_match else 1

        if abs(amplitude - expected_phase) > VALIDATION_TOLERANCE:
            raise AssertionError(
                f"key 0x{candidate:X}: expected phase {expected_phase}, got {amplitude}"
            )
        leakage = sum(abs(value) ** 2 for index, value in enumerate(state) if index != candidate)
        if leakage > VALIDATION_TOLERANCE:
            raise AssertionError(f"key 0x{candidate:X}: work qubits were not uncomputed")
        if expected_match:
            matching_keys.append(candidate)

    return matching_keys


def main() -> None:
    print("Ideal simulator validation for the 4-bit toy cipher")
    print("Enter a plaintext and its matching ciphertext as hexadecimal values 0-F.")
    print("Press Enter to use the project's example pair: plaintext 0x6, ciphertext 0x7.\n")
    plaintext = read_nibble("Plaintext", PLAINTEXT)
    ciphertext = read_nibble("Ciphertext", CIPHERTEXT)

    matches = validate_oracle(plaintext, ciphertext)
    print("\nIdeal statevector validation passed for all 16 key inputs.")
    print(f"Marked key(s): {', '.join(f'0x{key:X}' for key in matches)}")
    print("For every key, the work register returned to |0000>.")
    if plaintext == PLAINTEXT and ciphertext == CIPHERTEXT:
        if matches != [EXPECTED_KEY]:
            raise SystemExit(
                f"Expected oracle to mark only 0x{EXPECTED_KEY:X}, but it marked {matches}"
            )
        print(f"For the example pair, the expected key is 0x{EXPECTED_KEY:X}.")


if __name__ == "__main__":
    main()
