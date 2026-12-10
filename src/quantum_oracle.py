"""Build and exactly validate the reversible oracle for the toy cipher."""

from math import pi

from qiskit import QuantumCircuit, QuantumRegister
from qiskit.circuit.library import CCXGate, DiagonalGate, MCXGate, RCCXGate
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


def build_inplace_oracle(
    plaintext: int, ciphertext: int, optimized: bool = False,
) -> QuantumCircuit:
    """Build the same phase oracle using only the four key qubits.

    The reversible S-box is applied directly to the key register, phase-marked,
    then undone. Thus the key register is restored and no work qubits are used.
    """
    if not 0 <= plaintext < 16 or not 0 <= ciphertext < 16:
        raise ValueError("plaintext and ciphertext must be 4-bit values (0 through 15)")

    key = QuantumRegister(NUM_BITS, "key")
    circuit = QuantumCircuit(key, name="toy_cipher_inplace_oracle")
    for bit in range(NUM_BITS):
        if (plaintext >> bit) & 1:
            circuit.x(key[bit])
    if optimized:
        circuit.append(RCCXGate(), [key[0], key[1], key[2]])
        circuit.cx(key[0], key[1])
        circuit.cx(key[2], key[3])
        zero_bits = [key[bit] for bit in range(NUM_BITS)
                     if not ((ciphertext >> bit) & 1)]
        if zero_bits:
            circuit.x(zero_bits)
        circuit.h(key[3])
        circuit.append(MCXGate(NUM_BITS - 1), key)
        circuit.h(key[3])
        if zero_bits:
            circuit.x(zero_bits)
        circuit.cx(key[2], key[3])
        circuit.cx(key[0], key[1])
        circuit.append(RCCXGate().inverse(), [key[0], key[1], key[2]])
    else:
        apply_sbox(circuit, key)
        phases = [1] * (1 << NUM_BITS)
        phases[ciphertext] = -1
        circuit.append(DiagonalGate(phases), key)
        apply_sbox(circuit, key, inverse=True)
    for bit in range(NUM_BITS):
        if (plaintext >> bit) & 1:
            circuit.x(key[bit])
    return circuit


T_LAYOUT_PHASE_NETWORK = ((0, 1), (1, 2)) * 4
T_LAYOUT_REORDERED_PHASE_NETWORK = ((1, 2), (0, 1)) * 4


def append_parity_phase(
    circuit: QuantumCircuit,
    wires: tuple,
    pattern: int,
    network: tuple[tuple[int, int], ...],
    output_masks: tuple[int, ...] | None = None,
    angle: float = pi,
) -> None:
    """Apply an equality phase using a routed parity expansion.

    ``output_masks`` describes each logical output bit as a parity of the
    three supplied wires. The CNOT network computes the needed parities in
    place and restores the wires before returning.
    """
    width = len(wires)
    parities = [1 << bit for bit in range(width)]
    if output_masks is None:
        output_masks = tuple(parities)

    phases = {}
    for subset in range(1, 1 << width):
        parity = 0
        for bit, output_mask in enumerate(output_masks):
            if (subset >> bit) & 1:
                parity ^= output_mask
        sign = (-1) ** ((pattern & subset).bit_count() % 2)
        phases[parity] = -sign * angle / (1 << (width - 1))
    if pattern == 0:
        circuit.global_phase += angle

    for bit, parity in enumerate(parities):
        circuit.p(phases.pop(parity), wires[bit])
    for control, target in network:
        circuit.cx(wires[control], wires[target])
        parities[target] ^= parities[control]
        phase = phases.pop(parities[target], None)
        if phase is not None:
            circuit.p(phase, wires[target])
    if phases or parities != [1 << bit for bit in range(width)]:
        raise AssertionError("Parity network did not restore its wires and phases.")


def build_t_layout_oracle(plaintext: int, ciphertext: int) -> QuantumCircuit:
    """Build the optimized five-qubit phase oracle used by the T-layout study.

    Four key qubits and one clean scratch qubit implement the reversible S-box.
    The affine output bit is fused into a parity phase test, reducing the
    compiled two-round circuit to the five-qubit T-layout used in the report.
    The scratch qubit is returned to zero.
    """
    if not 0 <= plaintext < 16 or not 0 <= ciphertext < 16:
        raise ValueError("plaintext and ciphertext must be 4-bit values (0 through 15)")

    key = QuantumRegister(NUM_BITS, "key")
    scratch = QuantumRegister(1, "scratch")
    circuit = QuantumCircuit(key, scratch, name="toy_cipher_t_layout_oracle")
    first, second, third, _fourth = key
    aux = scratch[0]
    line = (aux, third, key[3])
    xor_bits = [qubit for bit, qubit in enumerate(key) if (plaintext >> bit) & 1]
    wanted_first = ciphertext & 1
    wanted_second = (ciphertext >> 1) & 1
    line_pattern = 1 | (ciphertext >> 2) << 1

    def transform_scratch_to_match() -> None:
        wanted_input_second = wanted_first ^ wanted_second
        if not wanted_input_second:
            circuit.cx(first, aux)
        if not wanted_first:
            circuit.cx(second, aux)
        if not (wanted_first or wanted_input_second):
            circuit.x(aux)

    if xor_bits:
        circuit.x(xor_bits)
    circuit.append(RCCXGate(), [first, second, aux])
    circuit.cx(aux, third)
    transform_scratch_to_match()
    append_parity_phase(
        circuit, line, line_pattern, T_LAYOUT_PHASE_NETWORK,
        output_masks=(1, 2, 6),
    )
    transform_scratch_to_match()
    circuit.cx(aux, third)
    circuit.append(RCCXGate().inverse(), [first, second, aux])
    if xor_bits:
        circuit.x(xor_bits)
    return circuit


def _ciphertext_check_pattern(plaintext: int, ciphertext: int) -> int:
    """Translate the ciphertext constraints using the implied S-box AND."""
    if not 0 <= plaintext < 16 or not 0 <= ciphertext < 16:
        raise ValueError("plaintext and ciphertext must be 4-bit values (0 through 15)")
    first = ciphertext & 1
    second = first ^ ((ciphertext >> 1) & 1)
    output_third = (ciphertext >> 2) & 1
    third = output_third ^ ((plaintext >> 2) & 1) ^ (first & second)
    fourth = ((ciphertext ^ plaintext) >> 3) ^ output_third
    low_pattern = (first | (second << 1)) ^ (plaintext & 3)
    return low_pattern | (third << 2) | (fourth << 3)


def build_specialized_t_layout_oracle(
    plaintext: int, ciphertext: int,
    phase_network: tuple[tuple[int, int], ...] = T_LAYOUT_PHASE_NETWORK,
) -> QuantumCircuit:
    """Mark the ciphertext using the AND value implied by its low two bits."""
    pattern = _ciphertext_check_pattern(plaintext, ciphertext)
    key = QuantumRegister(NUM_BITS, "key")
    scratch = QuantumRegister(1, "scratch")
    circuit = QuantumCircuit(key, scratch, name="toy_cipher_specialized_t_layout_oracle")
    zero_controls = [key[bit] for bit in range(2) if not ((pattern >> bit) & 1)]
    compute_match = RCCXGate()
    controls_and_scratch = [key[0], key[1], scratch[0]]

    if zero_controls:
        circuit.x(zero_controls)
    circuit.append(compute_match, controls_and_scratch)
    append_parity_phase(
        circuit, (scratch[0], key[2], key[3]), 1 | ((pattern >> 2) << 1),
        phase_network,
    )
    circuit.append(compute_match.inverse(), controls_and_scratch)
    if zero_controls:
        circuit.x(zero_controls)
    return circuit


def _add_parallel_match_phase(circuit, key, scratch, pattern: int) -> None:
    """Compute two disjoint pair checks, phase-mark their conjunction and uncompute."""
    zero_controls = [qubit for bit, qubit in enumerate(key) if not ((pattern >> bit) & 1)]
    first_pair = [key[0], key[1], scratch[0]]
    second_pair = [key[2], key[3], scratch[1]]
    compute = RCCXGate()
    uncompute = compute.inverse()
    if zero_controls:
        circuit.x(zero_controls)
    circuit.append(compute, first_pair)
    circuit.append(compute, second_pair)
    circuit.cz(scratch[0], scratch[1])
    circuit.append(uncompute, second_pair)
    circuit.append(uncompute, first_pair)
    if zero_controls:
        circuit.x(zero_controls)


def build_parallel_scratch_oracle(plaintext: int, ciphertext: int) -> QuantumCircuit:
    """Mark the same cipher predicate using two clean scratch qubits."""
    key = QuantumRegister(NUM_BITS, "key")
    scratch = QuantumRegister(2, "scratch")
    circuit = QuantumCircuit(key, scratch, name="toy_cipher_parallel_scratch_oracle")
    _add_parallel_match_phase(circuit, key, scratch, _ciphertext_check_pattern(plaintext, ciphertext))
    return circuit


def build_parallel_scratch_grover_circuit(
    plaintext: int, ciphertext: int, iterations: int,
) -> QuantumCircuit:
    """Use parallel scratch checks in both the oracle and diffuser."""
    if iterations < 0:
        raise ValueError("iterations must be nonnegative")
    oracle = build_parallel_scratch_oracle(plaintext, ciphertext)
    key, scratch = oracle.qregs
    circuit = QuantumCircuit(key, scratch, name="toy_cipher_parallel_scratch_grover")
    circuit.h(key)
    for _ in range(iterations):
        circuit.compose(oracle, inplace=True)
        circuit.h(key)
        _add_parallel_match_phase(circuit, key, scratch, 0)
        circuit.h(key)
    return circuit


def add_t_layout_diffuser(
    circuit: QuantumCircuit, key: QuantumRegister, scratch,
    phase_network: tuple[tuple[int, int], ...] = T_LAYOUT_PHASE_NETWORK,
) -> None:
    """Apply the T-layout diffuser using its clean scratch qubit."""
    first, second, third = key[0], key[1], key[2]
    circuit.h(key)
    circuit.x([first, second])
    circuit.append(RCCXGate(), [first, second, scratch])
    append_parity_phase(
        circuit, (scratch, third, key[3]), 0b001, phase_network
    )
    circuit.append(RCCXGate().inverse(), [first, second, scratch])
    circuit.x([first, second])
    circuit.h(key)


def build_t_layout_grover_circuit(
    plaintext: int, ciphertext: int, iterations: int, *, specialized: bool = False,
    reordered: bool = False,
) -> QuantumCircuit:
    """Build Grover search with the optimized five-qubit T-layout oracle."""
    if iterations < 0:
        raise ValueError("iterations must be nonnegative")
    key = QuantumRegister(NUM_BITS, "key")
    scratch = QuantumRegister(1, "scratch")
    circuit = QuantumCircuit(key, scratch, name="toy_cipher_t_layout_grover")
    phase_network = (
        T_LAYOUT_REORDERED_PHASE_NETWORK if reordered else T_LAYOUT_PHASE_NETWORK
    )
    oracle = (
        build_specialized_t_layout_oracle(plaintext, ciphertext, phase_network)
        if specialized else build_t_layout_oracle(plaintext, ciphertext)
    )
    circuit.h(key)
    for _ in range(iterations):
        circuit.compose(oracle, qubits=[*key, scratch[0]], inplace=True)
        add_t_layout_diffuser(circuit, key, scratch[0], phase_network)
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


def validate_inplace_oracle(
    plaintext: int, ciphertext: int, optimized: bool = False,
) -> list[int]:
    """Check every basis key and its phase for the four-qubit oracle."""
    oracle = build_inplace_oracle(plaintext, ciphertext, optimized=optimized)
    matching_keys = []
    for candidate in range(1 << NUM_BITS):
        circuit = QuantumCircuit(NUM_BITS)
        for bit in range(NUM_BITS):
            if (candidate >> bit) & 1:
                circuit.x(bit)
        circuit.compose(oracle, inplace=True)
        state = Statevector.from_instruction(circuit).data
        expected_match = encrypt(candidate, plaintext) == ciphertext
        expected_phase = -1 if expected_match else 1
        if abs(state[candidate] - expected_phase) > VALIDATION_TOLERANCE:
            raise AssertionError(
                f"in-place key 0x{candidate:X}: expected phase {expected_phase}, "
                f"got {state[candidate]}"
            )
        leakage = sum(abs(value) ** 2 for index, value in enumerate(state)
                      if index != candidate)
        if leakage > VALIDATION_TOLERANCE:
            raise AssertionError(f"in-place oracle changed key 0x{candidate:X}")
        if expected_match:
            matching_keys.append(candidate)
    return matching_keys


def validate_t_layout_oracle(
    plaintext: int, ciphertext: int, *, specialized: bool = False, reordered: bool = False,
) -> list[int]:
    """Check every key's phase and verify the scratch qubit is uncomputed."""
    if specialized or reordered:
        phase_network = (
            T_LAYOUT_REORDERED_PHASE_NETWORK if reordered else T_LAYOUT_PHASE_NETWORK
        )
        oracle = build_specialized_t_layout_oracle(plaintext, ciphertext, phase_network)
    else:
        oracle = build_t_layout_oracle(plaintext, ciphertext)
    return _validate_scratch_oracle(oracle, plaintext, ciphertext)


def _validate_scratch_oracle(oracle: QuantumCircuit, plaintext: int, ciphertext: int) -> list[int]:
    """Verify the key phase and clean scratch on every basis key."""
    matching_keys = []
    for candidate in range(1 << NUM_BITS):
        circuit = QuantumCircuit(oracle.num_qubits)
        for bit in range(NUM_BITS):
            if (candidate >> bit) & 1:
                circuit.x(bit)
        circuit.compose(oracle, inplace=True)
        state = Statevector.from_instruction(circuit).data
        expected_match = encrypt(candidate, plaintext) == ciphertext
        expected_phase = -1 if expected_match else 1
        if abs(state[candidate] - expected_phase) > VALIDATION_TOLERANCE:
            raise AssertionError(
                f"{oracle.name}, key 0x{candidate:X}: expected phase {expected_phase}, "
                f"got {state[candidate]}"
            )
        leakage = sum(abs(value) ** 2 for index, value in enumerate(state)
                      if index != candidate)
        if leakage > VALIDATION_TOLERANCE:
            raise AssertionError(
                f"{oracle.name} changed key 0x{candidate:X} or left scratch data behind"
            )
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
    variants = {
        "in-place": validate_inplace_oracle(plaintext, ciphertext),
        "optimized in-place": validate_inplace_oracle(plaintext, ciphertext, optimized=True),
        "T-layout": validate_t_layout_oracle(plaintext, ciphertext),
        "specialized T-layout": validate_t_layout_oracle(plaintext, ciphertext, specialized=True),
        "reordered T-layout": validate_t_layout_oracle(plaintext, ciphertext, reordered=True),
        "parallel scratch": _validate_scratch_oracle(
            build_parallel_scratch_oracle(plaintext, ciphertext), plaintext, ciphertext,
        ),
    }
    for label, variant_matches in variants.items():
        if variant_matches != matches:
            raise AssertionError(f"standard oracle matches {matches}, {label} matches {variant_matches}")
    print("\nIdeal statevector validation passed for all 16 key inputs.")
    print(f"All {len(variants) + 1} implementations mark the same key(s).")
    print(f"Marked key(s): {', '.join(f'0x{key:X}' for key in matches)}")
    print("All temporary work and scratch qubits return to zero.")
    if plaintext == PLAINTEXT and ciphertext == CIPHERTEXT:
        if matches != [EXPECTED_KEY]:
            raise SystemExit(
                f"Expected oracle to mark only 0x{EXPECTED_KEY:X}, but it marked {matches}"
            )
        print(f"For the example pair, the expected key is 0x{EXPECTED_KEY:X}.")


if __name__ == "__main__":
    main()
