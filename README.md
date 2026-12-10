# Grover Key-Recovery Limits

## Research question

How do oracle circuit cost, gate noise, and qubit connectivity affect Grover key-recovery success?

We test a 4-bit toy cipher, `E_K(P) = S(P XOR K)`, using exact statevectors, noisy simulation, and IQM Garnet hardware. Each plaintext–ciphertext pair has one matching key out of 16. Zero Grover rounds give a 6.25% ideal success rate, and two rounds give 90.84%. Hardware success is the fraction of shots that return the matching key. See the [cipher specification](Docs/toy-cipher-spec.md) and [plain-language project guide](Docs/project_explained.md).

## Circuit cost on Garnet

The original oracle uses four key qubits and four temporary work qubits. The in-place variants compute and uncompute the cipher on four qubits. The five-qubit T-layout uses four key qubits and one reusable scratch qubit. Its specialized oracle uses the first two required ciphertext bits to determine the S-box AND term before constructing the remaining parity check. This removes reversible gates while preserving which key receives the phase flip and returning scratch to zero. The specialized oracle matched the original T-layout on all 4,096 plaintext, ciphertext, and candidate-key combinations with clean scratch. [Oracle source](src/quantum_oracle.py) · [Grover circuit builder](src/grover_circuit.py)

Each row below is a same-job comparison between two-round circuits with the same physical placement, compiler settings, dynamical decoupling, and a shared zero-round control. The two rows represent separate hardware jobs.

| Plaintext → ciphertext (key) | Shots per circuit | Zero-round raw | Baseline → specialized CZ | Baseline → specialized depth | Baseline → specialized raw | Raw gain |
|---|---:|---:|---:|---:|---:|---:|
| `0x6 → 0x7` (`0xB`) | 2,048 | 5.52% | 61 → 53 | 116 → 100 | 47.12% → 51.56% | +4.44 pp |
| `0x6 → 0xC` (`0x2`) | 2,000 | 7.40% | 65 → 53 | 120 → 100 | 50.45% → 55.00% | +4.55 pp |

Both pairs showed higher raw recovery with the cheaper oracle. Approximate 95% shot-noise intervals for the gains are **+1.38 to +7.50 pp** and **+1.46 to +7.64 pp**, respectively. The experiment measures the combined effect of the rewrite, which changed CZ count, depth, and single-qubit gate count together. [Key 0xB results](Docs/hardware_pilot/hardware_study_20261210_151724_UTC.csv) · [Key 0x2 results](Docs/hardware_pilot/hardware_study_20261210_160905_UTC.csv)

A second rewrite changed the order of the parity network and reduced single-qubit R gates from 88 to 84 at **53 CZ and depth 100**. For key `0xB`, raw recovery changed from 50.78% to 51.37%. The readout-mitigated gain was +0.61 pp, with a 95% bootstrap interval of −2.55 to +3.60 pp from the saved counts. A later repeat also gave an interval spanning zero. Across those jobs, baseline raw recovery changed from 50.78% to 32.81% with matching recorded circuit settings and calibration ID. The cause of the absolute shift remains unresolved. [First parity-order comparison](Docs/hardware_pilot/hardware_study_20261210_153756_UTC.csv) · [Repeat with full readout calibration](Docs/hardware_pilot/hardware_study_20261210_160257_UTC.csv)

## Gate noise and Grover rounds

A repeated eight-pair sample compares exact probabilities, Fake Garnet averages over 20 simulator seeds, and live Garnet averages over two jobs.

| Grover rounds | Ideal | Fake Garnet | Live Garnet |
|---:|---:|---:|---:|
| 0 | 6.25% | 6.19% | 5.74% |
| 1 | 47.27% | 18.48% | 6.99% |
| 2 | 90.84% | 16.82% | 13.04% |

Two rounds beat the zero-round control in all 16 pair-and-job comparisons. In the 256-pair Fake Garnet sweep, one round gave the highest average noisy success across rounds 0–5, while ideal success first peaked at three rounds. In a separate live sweep of `0x6 → 0x7`, recovery peaked at **11.23% at two rounds** and stayed near random guessing from rounds 3–10. The results show how noise limits the benefit of adding rounds and how the best tested round count depends on the circuit and execution setting. [Eight-pair results](Docs/hardware_pilot/random_sample/) · [All-pair simulation summary](Docs/all_pairs_0_5_summary.csv) · [Live round sweep](Docs/hardware_pilot/iteration_sweep_0_10/)

## Connectivity under controlled noise

The connectivity experiment compiled the same eight-pair circuits with all-to-all connectivity and with two Garnet patch graphs. It used the same compiler path, noise model, and shot counts for each graph. Constrained circuits used more CZ gates and had greater depth. The table shows recovery changes relative to all-to-all connectivity, in percentage points.

| Simulated CZ noise | One round, higher / lower patch | Two rounds, higher / lower patch |
|---:|---:|---:|
| 0 | +0.17 / −0.16 | +0.08 / +0.07 |
| 0.0025 | −7.33 / −7.21 | −19.78 / −20.98 |
| 0.005 | −9.61 / −9.44 | −22.93 / −24.02 |
| 0.01 | −11.79 / −11.38 | −21.37 / −22.12 |

The one-qubit noise probability was 0.001 for the nonzero rows and zero for the noiseless row. These are model settings. The results isolate a connectivity effect for the tested compiler and noise model. Hardware layout changes also change the physical qubits and couplers used, so the isolated connectivity effect comes from simulation. [Connectivity runner](src/connectivity_success_test.py) · [Higher-patch results at 0.005](Docs/connectivity_success_higher.csv) · [Lower-patch results at 0.005](Docs/connectivity_success_lower.csv)

## Error mitigation

The hardware pilot reports raw recovery and a readout-corrected estimate. The default calibrates `0000` and `1111` on the measured qubits and models readout errors independently by bit. The optional 16-state calibration estimates joint readout errors. In the run that measured both models, the two-round corrected estimates differed by less than 0.5 pp for either circuit, and both intervals for the parity-order gain included zero. Bootstrap intervals resample the circuit and calibration shots, sharing each calibration draw across circuits on the same layout. Readout correction addresses final measurement errors. The hardware ZNE pilot showed a modest improvement in one of four tested conditions. [Readout implementation](src/readout_mitigation.py) · [Full-calibration results](Docs/hardware_pilot/hardware_study_20261210_160257_UTC.csv) · [ZNE runner](src/grover_hardware_zne.py)

## Run the experiments

From the repository root with the project environment active:

```powershell
python -m src.classical_search
python -m src.quantum_oracle
python -m src.grover_batch_experiment --seeds 1-5 --iterations 0 1 2 3 --shots 512 --compare-layouts
python grover_hardware_pilot.py --compare-t-layout-oracles --plaintext 6 --ciphertext C --iterations 2 --shots 2000 --dynamical-decoupling --offline
```

The last command previews the same-key comparison using Fake Garnet. Remove `--offline` to preview with IQM Resonance and add `--submit` for hardware execution. Use `--compare-specialized-networks` in place of `--compare-t-layout-oracles` for the parity-order experiment. Add `--full-readout-calibration` to compare both readout models. The pilot saves the raw counts, circuit cost, and recovery estimates together under [the hardware results directory](Docs/hardware_pilot/).
