"""Run IQM fake-backend circuits with an explicitly seeded Aer simulator.

The installed IQMFakeBackend.run() accepts arbitrary options but currently
forwards only ``shots`` to AerSimulator.run(). This wrapper preserves the
backend's validation, gate conversion, and noise model while forwarding the
simulator seed so repeated runs can be reproduced.
"""

from qiskit import QuantumCircuit
from qiskit_aer import AerSimulator

from iqm.qiskit_iqm.iqm_backend import IQM_TO_QISKIT_GATE_NAME
from iqm.qiskit_iqm.iqm_circuit_validation import validate_circuit
from iqm.qiskit_iqm.iqm_transpilation import IQMReplaceGateWithUnitaryPass
from iqm.qiskit_iqm.move_gate import MOVE_GATE_UNITARY


def run_seeded(backend, circuits, shots: int, seed: int):
    """Run circuits with Fake Garnet noise and a forwarded simulator seed."""
    circuits = [circuits] if isinstance(circuits, QuantumCircuit) else circuits
    prepared = []
    move_unitaries = {"move": MOVE_GATE_UNITARY}

    for circuit in circuits:
        validate_circuit(circuit, backend)
        converted = circuit
        for gate in backend.noise_model.basis_gates:
            if gate not in IQM_TO_QISKIT_GATE_NAME.values():
                converted = IQMReplaceGateWithUnitaryPass(
                    gate, move_unitaries[gate]
                )(converted)
        prepared.append(converted)

    simulator = AerSimulator(noise_model=backend.noise_model)
    return simulator.run(
        prepared,
        shots=shots,
        seed_simulator=seed,
    ).result()
