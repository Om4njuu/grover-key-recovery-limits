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

Both pairs showed higher raw recovery with the cheaper oracle. Approximate 95% shot-noise intervals for the gains are **+1.38 to +7.50 pp** and **+1.46 to +7.64 pp**, respectively. The experiment measures the combined effect of the rewrite, which changed CZ count, depth, and single-qubit gate count together.

In the follow-up sweep at plaintext `0x6`, four Garnet jobs covered all 16 keys with 1,024 shots per circuit. The specialized oracle used **53 CZ gates and depth 100** throughout, compared with **57–65 CZ gates and depth 111–120** for the baseline. Mean raw recovery rose from **46.37% to 48.55%**, a **+2.18 pp** paired gain. Recovery increased for **11 of 16 keys**, and the mean gain was positive in each of the four jobs. The approximate 95% interval from shot noise is **+1.10 to +3.26 pp** for this sweep.

A second rewrite changed the order of the parity network and reduced single-qubit R gates from 88 to 84 at **53 CZ and depth 100**. For key `0xB`, raw recovery changed from 50.78% to 51.37%. The readout-mitigated gain was +0.61 pp, with a 95% bootstrap interval of −2.55 to +3.60 pp from the saved counts. A later repeat also gave an interval spanning zero. Across those jobs, baseline raw recovery changed from 50.78% to 32.81% with matching recorded circuit settings and calibration ID. The cause of the absolute shift remains unresolved.

The six-qubit `parallel_scratch` circuit computes two pairwise checks in parallel, applies a CZ between the scratch qubits, and uncomputes them. It uses **46 CZ gates at depth 52**, compared with **53 CZ at depth 100** for the five-qubit specialized circuit. In an initial two-round run for key `0xB`, it reached 57.81% raw recovery versus 5.76% for its same-job control. [Oracle source](src/quantum_oracle.py)

In the direct all-key comparison at plaintext `0x6`, mean two-round raw recovery rose from **52.64% to 57.01%**. The six-qubit circuit improved recovery for **all 16 keys**. Each pair ran in the same job, with a zero-round control for each physical layout and 1,024 shots per circuit. The **+4.37 pp** mean gain had an approximate 95% shot-noise interval of **+3.29 to +5.45 pp**. Mean control recovery was 6.05% for the five-qubit layout and 6.35% for the six-qubit layout. The six-qubit circuit uses an extra scratch qubit and moves one measured key qubit, so this comparison measures the combined effect of the circuit and placement changes. The per-key CSV and four raw-count exports are in the local `result/hardware_pilot/` archive under `hardware_parallel_scratch_key_sweep_20261210_185919_711975_UTC`.

## Exact, simulated, and hardware recovery for the final circuit

We simulated the final six-qubit circuit in Fake Garnet for all 16 target keys at plaintext `0x6`. The simulation used two rounds, **46 CZ gates**, **depth 52**, the same physical layout as the hardware sweep, 20 simulator seeds per key, and 1,024 shots per circuit and seed. Both environments used transpiler optimization level 2 and transpiler seed 3. Fake Garnet uses a bundled noise model, while the live execution used dynamical decoupling.

| Comparison | Exact, no noise | Fake Garnet | Raw Garnet | Readout-corrected Garnet |
|---|---:|---:|---:|---:|
| Key `0xB`, single hardware job | 90.84% | 52.77% | 57.81% | 59.81% |
| Mean across all 16 keys | 90.84% | 52.85% | 57.01% | — |

Across seeds, the simulated `0xB` estimates ranged from **49.02% to 57.03%**. The single-key hardware result used 1,024 shots and two readout calibration circuits. Its corrected estimate has a 95% bootstrap interval of **56.54% to 63.21%**. The all-key hardware sweep used raw recovery with a zero-round control on each physical layout. Simulation results are saved locally in `result/hardware_pilot/parallel_scratch_matched_fake_garnet.csv`. The single-key hardware CSV is archived under `result/docs/hardware_pilot/hardware_study_20261210_180717_UTC.csv`.

## Gate noise and Grover rounds

A repeated eight-pair sample compares exact probabilities, Fake Garnet averages over 20 simulator seeds, and live Garnet averages over two jobs.

| Grover rounds | Ideal | Fake Garnet | Live Garnet |
|---:|---:|---:|---:|
| 0 | 6.25% | 6.19% | 5.74% |
| 1 | 47.27% | 18.48% | 6.99% |
| 2 | 90.84% | 16.82% | 13.04% |

Two rounds beat the zero-round control in all 16 pair-and-job comparisons. In the 256-pair Fake Garnet sweep, one round gave the highest average noisy success across rounds 0–5, while ideal success first peaked at three rounds. In a separate live sweep of `0x6 → 0x7`, recovery peaked at **11.23% at two rounds** and stayed near random guessing from rounds 3–10. The results show how noise limits the benefit of adding rounds and how the best tested round count depends on the circuit and execution setting.

The specialized oracle also performed best at **two rounds** for each of the three keys in a same-job Garnet sweep. The shared zero-round control averaged 5.96%. Each circuit used 1,024 shots on the same T-layout with dynamical decoupling.

| Rounds | CZ gates | Compiled depth | Ideal recovery | Mean raw recovery |
|---:|---:|---:|---:|---:|
| 1 | 27 | 52 | 47.27% | 33.43% |
| 2 | 53 | 100 | 90.84% | **53.68%** |
| 3 | 79 | 148 | 96.13% | 45.25% |

The third round raised ideal recovery by 5.29 percentage points and lowered raw recovery by 8.43 points. The approximate 95% shot-noise interval for the raw change was −10.92 to −5.94 points. The shorter oracle improved two-round recovery in the circuit comparisons, and a third round still reduced recovery for the three keys tested here.

## Connectivity under controlled noise

The connectivity experiment compiled the same eight-pair circuits with all-to-all connectivity and with two Garnet patch graphs. It used the same compiler path, noise model, and shot counts for each graph. Constrained circuits used more CZ gates and had greater depth. The table shows recovery changes relative to all-to-all connectivity, in percentage points.

| Simulated CZ noise | One round, higher / lower patch | Two rounds, higher / lower patch |
|---:|---:|---:|
| 0 | +0.17 / −0.16 | +0.08 / +0.07 |
| 0.0025 | −7.33 / −7.21 | −19.78 / −20.98 |
| 0.005 | −9.61 / −9.44 | −22.93 / −24.02 |
| 0.01 | −11.79 / −11.38 | −21.37 / −22.12 |

The one-qubit noise probability was 0.001 for the nonzero rows and zero for the noiseless row. These are model settings. The results isolate a connectivity effect for the tested compiler and noise model. Hardware layout changes also change the physical qubits and couplers used, so the isolated connectivity effect comes from simulation. [Connectivity runner](src/connectivity_success_test.py)

## Error mitigation

The hardware pilot reports raw recovery and a readout-corrected estimate. The default calibrates `0000` and `1111` on the measured qubits and models readout errors independently by bit. The optional 16-state calibration estimates joint readout errors. In the run that measured both models, the two-round corrected estimates differed by less than 0.5 pp for either circuit, and both intervals for the parity-order gain included zero. Bootstrap intervals resample the circuit and calibration shots, sharing each calibration draw across circuits on the same layout. Readout correction addresses final measurement errors. The hardware ZNE pilot showed a modest improvement in one of four tested conditions. [Readout implementation](src/readout_mitigation.py) · [ZNE runner](src/grover_hardware_zne.py)

## Run the experiments

The saved CSVs, raw JSON counts, and plots are archived locally under `result/docs/`, which Git ignores.

From the repository root with the project environment active:

```powershell
python -m src.classical_search
python -m src.quantum_oracle
python -m src.grover_batch_experiment --seeds 1-5 --iterations 0 1 2 3 --shots 512 --compare-layouts
python grover_hardware_pilot.py --compare-t-layout-oracles --plaintext 6 --ciphertext C --iterations 2 --shots 2000 --dynamical-decoupling --offline
```

The last command previews the same-key comparison using Fake Garnet. Remove `--offline` to preview with IQM Resonance and add `--submit` for hardware execution. Use `--compare-specialized-networks` in place of `--compare-t-layout-oracles` for the parity-order experiment. Add `--full-readout-calibration` to compare both readout models. The pilot saves the raw counts, circuit cost, and recovery estimates together under `Docs/hardware_pilot/` by default. Pass `--output-dir result/hardware_pilot` to keep new outputs local.

To preview the paired sweep across all 16 keys at plaintext `0x6`:

```powershell
python -m src.grover_hardware_key_sweep --offline
```

The default plan uses four jobs of nine circuits and 36,864 shots total. Each job has a shared zero-round control, and each key's two-round baseline and specialized circuits run consecutively in alternating order. The sweep reports raw recovery, per-key gains, and the mean paired gain. Use `--keys` for a preselected subset, or adjust `--shots` and `--keys-per-job`. Remove `--offline` for a live preview and add `--submit` to execute.

To preview the specialized oracle's one-, two-, and three-round comparison:

```powershell
python -m src.grover_hardware_round_sweep --offline
```

The round sweep uses keys `0x1`, `0x2`, and `0xB` at plaintext `0x6`, with a shared zero-round control. All ten circuits run in one job on the same T-layout. The default is 1,024 shots per circuit. The output reports raw and ideal success, compiled gate cost, and the observed best round count for each key and across the three keys. Remove `--offline` for a live preview and add `--submit` to execute.

To preview the six-qubit candidate without a hardware job:

```powershell
python grover_hardware_pilot.py --implementation parallel_scratch --iterations 0 2 --shots 1024 --dynamical-decoupling --offline
```

To reproduce the six-qubit Fake Garnet results used in the presentation:

```powershell
python -m src.grover_parallel_scratch_simulation
```

The script runs locally and writes the rerun CSV to `result/hardware_pilot/`.
