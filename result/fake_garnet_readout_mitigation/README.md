# Fake Garnet readout mitigation

This experiment uses the project's 4-bit toy cipher with plaintext 0x6, the final six-qubit parallel_scratch oracle and diffuser, and two Grover rounds. Every seed runs the original 16-circuit batch in ascending key order with 1,024 shots per circuit. The Grover transpiler settings are optimization level 2 and seed 3. The compiled circuits have 46 CZ gates and depth 52. The starting physical layout is [7, 3, 14, 12, 8, 13] in key-then-scratch order.

## Calibration and correction

Each Grover seed from 1 through 20 has a separate noisy calibration batch from the same bundled Fake Garnet model. The calibration seeds are 10001 through 10020. The batch prepares 0000 and 1111 in separate circuits with 1,024 calibration shots each. Calibration is shared across the 16 keys within a seed. The two noise-model simulations use separate random streams and include the noise modeled for both preparation gates and measurement. No live hardware or hardware dynamical decoupling is involved.

The script verifies the compiled measurements for both batches. Classical bit c[0] receives physical qubit 7, c[1] receives 3, c[2] receives 14, and c[3] receives 12. Qiskit displays bitstrings as c[3] through c[0], so 1011 represents key 0xB.

The repository's two-state calibration estimates directional bit-flip probabilities for each measured bit and forms a 16-by-16 assignment matrix assuming independent readout errors. Each column represents a prepared key state and each row an observed state. For each Grover histogram, a least-squares solve estimates the underlying probability vector. The existing helper clips negative entries to zero and divides the clipped vector by its sum, which also brings all probabilities into [0, 1]. If the clipped sum is zero, it returns the observed distribution. The summary records how many unprocessed vectors contained negative entries or entries above one.

Raw recovery and corrected recovery use the exact same Grover histogram. Raw recovery is a count fraction. The corrected value is a probability estimate produced after measurement. Every shot contributes to the input histogram.

## Reproduce

From the repository root with the project environment active, choose a fresh output directory.

```powershell
python -m result.fake_garnet_readout_mitigation.reproduce --output-dir result/fake_garnet_readout_mitigation_rerun
```

The runner compares all 320 raw seed–key values against the archived 1,024-shot benchmark. The per-key CSV combines 20 seeds, so its integer hit counts have a denominator of 20,480 per key. Corrected probabilities are averaged after correcting each seed separately. The counts JSON retains the 1,024-shot histograms for every circuit and the separate calibration histograms.

## Interpretation and limitations

The approximate paired 95% Student t interval treats the 20 seed-level means as replicates. Each mean averages the corrected-minus-raw difference across the 16 keys. Grouping by seed retains the dependence created by sharing one calibration across keys. The interval quantifies simulation sampling variability for the specified model and estimator. It excludes readout-model bias, hardware drift, and hardware generalization.

The two-state model assumes independent bit errors and can miss correlated readout. Noisy state preparation can affect the fitted matrix. Finite calibration shots and clipping can bias the correction. The method addresses the estimated measurement distribution and leaves gate noise and each recorded outcome as they were.

## Verified results

| Scope | Raw recovery | Readout-corrected estimate | Difference |
|---|---:|---:|---:|
| All 16 keys | 52.85% | 58.36% | +5.51 pp |
| Key 0xB | 52.77% | 58.14% | +5.36 pp |

All 320 raw seed–key values match the archived benchmark exactly. The correction was positive for all 320 seed–key combinations, and the paired 95% interval for the mean correction was +5.36 to +5.66 pp. The 320 unprocessed least-squares vectors had zero negative or above-one entries.

[Per-key data](results_per_key.csv) · [Summary](summary.json) · [Raw histograms](counts_by_seed.json) · [Comparison plot](readout_mitigation_comparison.png)
