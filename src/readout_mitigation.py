"""Readout calibration, correction, and uncertainty helpers for Grover runs."""

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister, transpile

from .fake_backend_runner import run_seeded
from .quantum_oracle import NUM_BITS


def build_readout_calibration_circuits(*, full: bool = False) -> list[QuantumCircuit]:
    """Prepare the two endpoint states or every basis state in key order."""
    circuits = []
    states = range(1 << NUM_BITS) if full else (0, (1 << NUM_BITS) - 1)
    for prepared_value in states:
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
    """Convert measured bitstring counts to probabilities indexed by key."""
    probabilities = [0.0] * (1 << NUM_BITS)
    shots = sum(counts.values())
    for bitstring, count in counts.items():
        value = int(bitstring.replace(" ", ""), 2)
        probabilities[value] += count / shots
    return probabilities


def readout_matrix(zero_counts: dict[str, int], one_counts: dict[str, int]):
    """Build a readout confusion matrix, assuming independent bit errors."""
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
        bit_matrices.append(((1 - error_0, error_1), (error_0, 1 - error_1)))

    matrix = [[0.0] * (1 << NUM_BITS) for _ in range(1 << NUM_BITS)]
    for measured in range(1 << NUM_BITS):
        for prepared in range(1 << NUM_BITS):
            probability = 1.0
            for bit, bit_matrix in enumerate(bit_matrices):
                probability *= bit_matrix[
                    (measured >> bit) & 1
                ][(prepared >> bit) & 1]
            matrix[measured][prepared] = probability
    return matrix


def mitigate_readout(counts: dict[str, int], confusion_matrix) -> list[float]:
    """Invert estimated readout errors and project onto probabilities."""
    return _correct_probabilities(counts_to_probabilities(counts), confusion_matrix).tolist()


def _correct_probabilities(probabilities, confusion_matrix):
    """Correct one probability vector or several vectors arranged as columns."""
    import numpy as np

    observed = np.asarray(probabilities, dtype=float)
    corrected = np.linalg.lstsq(np.asarray(confusion_matrix), observed, rcond=None)[0]
    corrected = np.clip(corrected, 0.0, None)
    totals = corrected.sum(axis=0)
    return np.divide(corrected, totals, out=observed.copy(), where=totals != 0)


def correlated_readout_matrix(calibration_counts):
    """Estimate P(measured | prepared) using one column per basis state."""
    import numpy as np

    if len(calibration_counts) != 1 << NUM_BITS:
        raise ValueError("Full readout calibration requires counts for every key state")
    return np.asarray([counts_to_probabilities(counts) for counts in calibration_counts]).T


def joint_readout_bootstrap(data_counts, calibration_counts, matching_keys, *,
                            seed=42, resamples=2000):
    """Return readout-corrected samples with common calibration draws across circuits.

    The first array uses the two-state model. The second uses the full
    assignment matrix when all prepared states are available.
    """
    import numpy as np

    rng = np.random.default_rng(seed)
    full = len(calibration_counts) == 1 << NUM_BITS

    def resample(counts):
        shots = sum(counts.values())
        return rng.multinomial(shots, counts_to_probabilities(counts), size=resamples)

    def as_counts(draw):
        return {format(value, f"0{NUM_BITS}b"): int(count)
                for value, count in enumerate(draw)}

    calibration_draws = [resample(counts) for counts in calibration_counts]
    if not data_counts:
        empty = np.empty((resamples, 0))
        return empty, empty.copy() if full else None
    data_draws = np.stack(
        [resample(counts) / sum(counts.values()) for counts in data_counts], axis=-1
    )
    local_samples = np.empty((resamples, len(data_counts)))
    full_samples = np.empty_like(local_samples) if full else None
    for trial in range(resamples):
        local = readout_matrix(as_counts(calibration_draws[0][trial]),
                               as_counts(calibration_draws[-1][trial]))
        observed = data_draws[trial]
        corrected = _correct_probabilities(observed, local)
        local_samples[trial] = corrected[matching_keys, :].sum(axis=0)
        if full:
            columns = np.asarray([draws[trial] for draws in calibration_draws]).T
            correlated = columns / columns.sum(axis=0)
            corrected = _correct_probabilities(observed, correlated)
            full_samples[trial] = corrected[matching_keys, :].sum(axis=0)
    return local_samples, full_samples


def bootstrap_mitigated_success(
    counts: dict[str, int],
    calibration_counts: tuple[dict[str, int], dict[str, int]],
    matching_keys: list[int],
    seed: int,
    resamples: int = 200,
) -> float:
    """Estimate uncertainty by resampling data and calibration shots."""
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
        sampled_one = as_counts(
            rng.multinomial(sum(one_counts.values()), one)
        )
        matrix = readout_matrix(sampled_zero, sampled_one)
        corrected = mitigate_readout(sampled_data, matrix)
        samples.append(sum(corrected[key] for key in matching_keys))
    return float(np.std(samples, ddof=1))


def calibrate_readout_layouts(compiled, backend, shots: int, seed: int):
    """Calibrate separately for each distinct compiled key layout."""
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
    result = run_seeded(
        backend, calibration_compiled, shots=shots, seed=seed
    )
    calibration_counts = {
        layout: (result.get_counts(indices[0]), result.get_counts(indices[1]))
        for layout, indices in calibration_slices.items()
    }
    return key_layouts, calibration_counts
