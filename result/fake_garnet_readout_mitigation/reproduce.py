"""Run the matched Fake Garnet readout experiment from the repository root."""

import argparse
import csv
from importlib.metadata import version
import json
from math import sqrt
from pathlib import Path
from statistics import mean, stdev

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from iqm.qiskit_iqm.fake_backends.fake_garnet import IQMFakeGarnet
from qiskit import transpile

from grover_hardware_pilot import PARALLEL_SCRATCH_QUBIT_NAMES, compile_calibrations
from src.classical_search import PLAINTEXT, encrypt
from src.fake_backend_runner import run_seeded
from src.grover_circuit import build_grover_circuit
from src.grover_parallel_scratch_simulation import (
    IMPLEMENTATION, OPTIMIZATION_LEVEL, ROUNDS, SEEDS, TRANSPILER_SEED,
)
from src.readout_mitigation import counts_to_probabilities, mitigate_readout, readout_matrix

SHOTS = 1024
CAL_SHOTS = 1024
CAL_SEED_OFFSET = 10000
FILENAMES = ("results_per_key.csv", "summary.json", "counts_by_seed.json",
             "readout_mitigation_comparison.png")


def measure_map(circuit):
    return {circuit.find_bit(item.clbits[0]).index: circuit.find_bit(item.qubits[0]).index
            for item in circuit.data if item.operation.name == "measure"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    if any((output / name).exists() for name in FILENAMES):
        parser.error("Choose a fresh output directory to preserve existing results.")

    backend = IQMFakeGarnet()
    layout = [backend.qubit_name_to_index(name) for name in PARALLEL_SCRATCH_QUBIT_NAMES]
    circuits = transpile([
        build_grover_circuit(PLAINTEXT, encrypt(key, PLAINTEXT), ROUNDS, True, IMPLEMENTATION)
        for key in range(16)
    ], backend=backend, initial_layout=layout, optimization_level=OPTIMIZATION_LEVEL,
        seed_transpiler=TRANSPILER_SEED, num_processes=1)
    measured = tuple(layout[:4])
    calibration = compile_calibrations(backend, {"matched": measured})[measured]
    if any(measure_map(circuit) != dict(enumerate(measured))
           for circuit in [*circuits, *calibration]):
        raise RuntimeError("Unexpected classical-bit to physical-qubit mapping")
    if any((circuit.count_ops().get("cz"), circuit.depth()) != (46, 52)
           for circuit in circuits):
        raise RuntimeError("Compilation differs from the original benchmark")

    records, per_seed = [], []
    negative = above_one = 0
    for seed in SEEDS:
        raw = run_seeded(backend, circuits, SHOTS, seed)
        cal = run_seeded(backend, calibration, CAL_SHOTS, seed + CAL_SEED_OFFSET)
        endpoints = [dict(cal.get_counts(index)) for index in range(2)]
        counts = [dict(raw.get_counts(key)) for key in range(16)]
        if any(sum(hist.values()) != SHOTS for hist in counts) or any(
                sum(hist.values()) != CAL_SHOTS for hist in endpoints):
            raise RuntimeError("Unexpected shot count")
        matrix = readout_matrix(*endpoints)
        records.append(dict(seed=seed, calibration_seed=seed + CAL_SEED_OFFSET,
                            calibration=dict(zip(("0000", "1111"), endpoints)),
                            grover={f"0x{key:X}": hist for key, hist in enumerate(counts)}))
        rows = []
        for key, hist in enumerate(counts):
            observed = counts_to_probabilities(hist)
            solution = np.linalg.lstsq(matrix, observed, rcond=None)[0]
            negative += bool(np.any(solution < 0))
            above_one += bool(np.any(solution > 1))
            corrected = mitigate_readout(hist, matrix)
            if not all(0 <= p <= 1 for p in corrected) or not np.isclose(sum(corrected), 1):
                raise RuntimeError("Invalid corrected distribution")
            hits = round(observed[key] * SHOTS)
            rows.append((hits, corrected[key]))
        per_seed.append(rows)

    table = []
    for key in range(16):
        hits = sum(rows[key][0] for rows in per_seed)
        raw_pct = 100 * hits / (SHOTS * len(SEEDS))
        corrected_pct = 100 * mean(rows[key][1] for rows in per_seed)
        table.append(dict(key=f"0x{key:X}", raw_correct_shots=hits,
                          total_grover_shots=SHOTS * len(SEEDS), raw_success_pct=raw_pct,
                          corrected_estimate_pct=corrected_pct, difference_pp=corrected_pct - raw_pct,
                          positive_seed_corrections=sum(corrected > hits / SHOTS
                                                        for rows in per_seed
                                                        for hits, corrected in [rows[key]])))
    seed_differences = [100 * mean(corrected - hits / SHOTS for hits, corrected in rows)
                        for rows in per_seed]
    delta = mean(seed_differences)
    # Student t critical value for 20 independent seed means (19 degrees of freedom).
    margin = 2.093024054 * stdev(seed_differences) / sqrt(len(SEEDS))
    baseline_path = Path("result/hardware_pilot/parallel_scratch_matched_fake_garnet.csv")
    with baseline_path.open(newline="", encoding="utf-8-sig") as handle:
        baseline = {(int(row["seed"]), int(row["key"], 16)): float(row["raw_success"])
                    for row in csv.DictReader(handle) if int(row["shots"]) == SHOTS}
    expected = {(seed, key) for seed in SEEDS for key in range(16)}
    if set(baseline) != expected:
        raise RuntimeError("Saved baseline does not cover the expected seed and key grid")
    matches = sum(rows[key][0] / SHOTS == baseline[seed, key]
                  for seed, rows in zip(SEEDS, per_seed) for key in range(16))
    summary = dict(
        keys_tested=16, rounds=ROUNDS, shots_per_key_per_seed=SHOTS, grover_seeds=list(SEEDS),
        total_grover_shots=16 * SHOTS * len(SEEDS),
        mean_raw_pct=mean(row["raw_success_pct"] for row in table),
        mean_corrected_pct=mean(row["corrected_estimate_pct"] for row in table),
        mean_difference_pp=delta, paired_seed_mean_95_t_interval_pp=[delta - margin, delta + margin],
        seed_mean_difference_range_pp=[min(seed_differences), max(seed_differences)],
        positive_key_mean_corrections=sum(row["difference_pp"] > 0 for row in table),
        positive_key_seed_corrections=sum(row["positive_seed_corrections"] for row in table),
        key_b=table[11], negative_unclipped_distributions=int(negative),
        above_one_unclipped_distributions=int(above_one), baseline_raw_pct=100 * mean(baseline.values()),
        baseline_exact_seed_key_matches=matches, baseline_path=str(baseline_path),
        calibration=dict(states=["0000", "1111"], noisy=True, shots_per_state_per_seed=CAL_SHOTS,
                         total_shots=2 * CAL_SHOTS * len(SEEDS), seeds=[s + CAL_SEED_OFFSET for s in SEEDS],
                         optimization_level=1, transpiler_seed=7, shared_across_keys_within_seed=True,
                         method="Independent four-bit assignment matrix and least-squares inversion",
                         postprocessing="Clip negative entries to zero and divide by their remaining sum. "
                                        "If that sum is zero, return the measured distribution."),
        backend=dict(name=backend.name, noise_model="Bundled IQMFakeGarnet noise model for both batches",
                     dynamical_decoupling=False, layout=layout, measured_physical_qubits=list(measured),
                     plaintext=f"0x{PLAINTEXT:X}", implementation=IMPLEMENTATION, depth=52, cz_gates=46,
                     optimization_level=OPTIMIZATION_LEVEL, transpiler_seed=TRANSPILER_SEED,
                     versions={pkg: version(pkg) for pkg in ("iqm-client", "qiskit", "qiskit-aer", "numpy")}))
    with (output / FILENAMES[0]).open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=table[0])
        writer.writeheader()
        writer.writerows(table)
    for name, value in ((FILENAMES[1], summary), (FILENAMES[2], records)):
        with (output / name).open("x", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2)
            handle.write("\n")

    fig, axis = plt.subplots(figsize=(11, 4.8), layout="constrained")
    for x, row in enumerate(table):
        axis.plot([x, x], [row["raw_success_pct"], row["corrected_estimate_pct"]],
                  color="#a9b5c3", linewidth=1.5)
    axis.scatter(range(16), [row["raw_success_pct"] for row in table],
                 color="#24558a", label="Raw recovery", zorder=3)
    axis.scatter(range(16), [row["corrected_estimate_pct"] for row in table],
                 color="#b34f1d", marker="D", label="Readout-corrected estimate", zorder=3)
    axis.set(xticks=range(16), xticklabels=[row["key"] for row in table],
             xlabel="Target key", ylabel="Mean recovery across 20 seeds (%)")
    axis.set_title("Fake Garnet · Six-qubit Grover circuit\nTwo rounds, 1,024 shots per key and seed", loc="left")
    axis.grid(axis="y", alpha=0.25)
    axis.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncols=2, frameon=False)
    fig.savefig(output / FILENAMES[3], dpi=200)
    plt.close(fig)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
