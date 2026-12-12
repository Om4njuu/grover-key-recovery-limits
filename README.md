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

Raw recovery is the fraction of all shots that report a correct key. Dynamical decoupling (DD) acts during execution and can change that fraction. Readout mitigation instead uses measurement calibration and the same shot counts to estimate recovery before readout errors. It cannot change a single observed outcome. The target key is used only to score outcomes. Discarding shots that fail this check would be postselection.

The default readout model uses the `0000` and `1111` calibration states and assumes independent bit errors. The optional 16-state calibration estimates joint readout errors. Both estimate a matrix of measured outcomes given prepared states. Correction uses least squares, clips negative estimates, and renormalizes. Bootstrap intervals resample the circuit and calibration shots. The intervals account for finite sample sizes, while the independent model can still miss correlated errors. The hardware ZNE pilot showed a modest shift toward ideal recovery in one of four tested conditions. [Readout implementation](src/readout_mitigation.py) · [ZNE runner](src/grover_hardware_zne.py)

### Dynamical decoupling and readout correction on six qubits

On 2026-12-11, two DD OFF/ON job pairs ran the `parallel_scratch` circuit for key `0xB` (plaintext `0x6`, ciphertext `0x7`) on IQM Garnet. The four jobs used the same recorded calibration-set ID, fixed physical layout, compiler settings, and two-round circuit cost (46 CZ gates, depth 52), with 1,024 shots per circuit. Each job collected its own readout calibration counts. The pilot enables DD through IQM's circuit compilation options. IQM applies its DD strategy to eligible idle windows. The saved files capture the requested DD mode and pre-pulse-compiler circuit metrics. They lack the executed pulse schedules. [IQM DD documentation](https://docs.iqm.tech/iqm-pulla/Example%20-%20Dynamical%20Decoupling.html)

| Two-round pair | Raw OFF | Raw ON | Raw ON minus OFF (95% shot-noise interval) | Readout-corrected OFF | Readout-corrected ON |
|---|---:|---:|---:|---:|---:|
| First | 557/1,024 (54.39%) | 603/1,024 (58.89%) | +4.49 pp (+0.20 to +8.76 pp) | 57.08% | 61.21% |
| Repeat | 516/1,024 (50.39%) | 570/1,024 (55.66%) | +5.27 pp (+0.95 to +9.57 pp) | 52.85% | 57.92% |

DD-on raw recovery was higher in both pairs, providing preliminary evidence for this key, circuit, and layout. The four unique job IDs confirm separate submissions with no job reused. The exports contain no hardware start and end timestamps. Their filename timestamps record when the pilot saved the results, so execution order and interleaving are unverified.

The Newcombe intervals assume independent binomial shots within each comparison and quantify shot noise only. Between the first pair and the repeat, raw recovery fell by 4.00 pp with DD off and 3.22 pp with DD on. These changes include shot noise and any between-job effects. With two pairs for one key, there is too little information to estimate a stable between-job variance. Pooling shots would require assuming stable recovery probabilities across jobs for each setting. We report the pairs individually.

Zero-round controls check the readout of a uniform key superposition against the 6.25% ideal guessing rate. The first pair recorded 63 and 54 hits with DD off and on, respectively, and the repeat recorded 58 and 70, out of 1,024 shots each. Both control difference intervals span zero. The controls are shallower than the two-round circuits and cannot rule out drift in the deeper runs. Readout correction shifted the first pair's estimates by +2.69 pp (OFF) and +2.33 pp (ON), calculated before rounding.

The December 10 DD-on run recorded 592 correct shots out of 1,024 on the same measured qubits under a different calibration set. The archived all-key sweeps use DD enabled, so they cannot supply additional DD OFF/ON pairs. Use the same-job readout calibration counts for each corrected estimate.

#### What we can tell the professor

With DD enabled, the device returned the right key more often in both two-round comparisons. DD acts while the circuit runs. Readout mitigation uses the same measured answers to adjust our estimate of recovery and cannot change any individual answer. We tested one key in two job pairs, so hardware drift could still explain part of the observed difference. The next experiment should randomize DD order within short time blocks, repeat across keys and calibration periods, and record actual execution timestamps.

### Reproduce the DD analysis offline

With the project environment active, point each `--pair` at saved hardware-pilot counts JSON files in OFF, ON order. The paths below use the local archive. Adjust them if your exports are stored elsewhere. The analysis verifies recorded settings and reconstructs both recovery metrics from the JSON counts. The CSV output keeps individual job pairs, keys, round counts, and layouts available for comparison.

```powershell
$runs = 'result/hardware_pilot'
python -m src.analyze_dd `
  --pair "$runs/hardware_study_20261211_122314_UTC_counts.json" "$runs/hardware_study_20261211_122315_UTC_counts.json" `
  --pair "$runs/hardware_study_20261211_130602_UTC_counts.json" "$runs/hardware_study_20261211_130539_UTC_counts.json" `
  --verify-csv --output-dir result/dd_analysis_review
python -m unittest discover -s tests -v
```

The optional `--verify-csv` flag checks reconstructed rates and recorded settings against each input's sibling CSV. The output directory contains `dd_comparison.csv`, `raw_recovery.png`, `dd_difference.png`, `readout_adjustment.png`, and a report-ready `summary.md`. The command uses the original saved runs under the specified path.

### Garnet DD robustness study

On 2026-12-11, all 16 jobs completed on Garnet under the same recorded calibration-set ID. The server execution timestamps confirmed **OFF → ON → ON → OFF** in all four blocks. Each two-round contrast compares the mean raw recovery of two DD-on jobs with the mean of two DD-off jobs. The table gives equal weight to each block.

| Target key | Raw DD OFF | Raw DD ON | Mean difference | Block difference range | Positive blocks |
|---|---:|---:|---:|---:|---:|
| `0x1` | 51.42% | 55.02% | +3.60 pp | −0.54 to +8.35 pp | 3/4 |
| `0x2` | 51.00% | 54.14% | +3.14 pp | −0.44 to +7.57 pp | 3/4 |
| `0xB` | 48.78% | 54.75% | +5.97 pp | +2.34 to +10.11 pp | 4/4 |

The positive difference repeated most consistently for `0xB`. The three keys shared hardware jobs, so the 12 key-by-block contrasts are correlated. Six of the 12 two-round shot-noise intervals were entirely above zero, before any multiple-comparison adjustment. The intervals cover shot noise conditional on the jobs. They exclude hardware drift. Zero-round recovery stayed near the 6.25% guessing baseline, and 11 of its 12 difference intervals included zero. Readout calibration raised the two-round estimates by 1.28 to 3.69 pp across individual runs using the same measurements. [Completed report and figures](result/dd_robustness_report/summary.md)

Four sequential blocks each use **OFF → ON → ON → OFF**. Each job runs the six-qubit `parallel_scratch` circuit for keys `0x1`, `0x2`, and `0xB` at zero and two rounds, then prepares `0000` and `1111` for readout calibration on the measured qubits. The fixed layout is `[7, 3, 14, 12, 8, 13]` in key-then-scratch order, with transpiler optimization level 2 and seed 3. The balanced schedule puts both DD settings at the same mean position within each block. This helps with approximately linear drift when job timings are evenly spaced. It leaves DD tied to outer versus inner positions, so nonlinear drift or uneven queue delays can still matter. Jobs are submitted one at a time after the preceding job finishes.

The plan needs **16 jobs**, **8 circuits per job**, and **1,024 shots per circuit** (98,304 data shots and 32,768 calibration shots, **131,072 total**). Fake Garnet compiles all two-round circuits to depth 52 with 46 CZ gates each, for 2,208 CZ instructions across the 16 job circuit lists before shot repetition or pulse compilation. These are circuit resource counts. Runtime and billing require provider data. Check the current Garnet limits and pricing in Resonance before submitting. If the circuit cap is between six and seven, one shared uniform zero-round histogram per job could be scored for all three keys. That would need a separate design revision that accounts for shared control counts. The runner reports known SDK limits and does not silently change the plan. [IQM on OLCF](https://docs.olcf.ornl.gov/quantum/quantum_systems/iqm.html)

From the activated project environment, preview the plan and generate empty report figures offline:

```powershell
python -m src.grover_dd_robustness --dry-run
python -m src.analyze_dd_robustness --template --output-dir result/dd_robustness_template
python -m unittest discover -s tests -v
```

An optional authenticated `--live-preview` pins the current calibration and validates the circuit definitions without submitting. After approving the paid plan, run:

```powershell
python -m src.grover_dd_robustness --submit --output-dir result/dd_robustness
```

The runner creates a new timestamped study directory. Its plan records the full layout, expected settings, and a digest of the submitted circuit definitions before DD. Each submitted job gets an immediate receipt with its job ID and local submission timestamps. Completed jobs have separate JSON and CSV records for circuit counts, including both readout calibrations, and any IQM execution timestamps and calibration IDs returned in the results. A job that fails interrupts the study, and completed artifacts remain available. Running `--submit` again starts a separate study.

Reproduce the completed study report from its saved run directory. Use a fresh output directory for each report.

```powershell
python -m src.analyze_dd_robustness --run-dir result/dd_robustness/dd_robustness_20261211_165300_635221_UTC --output-dir result/dd_robustness_report_recomputed
```

The report compares the two DD-on jobs with the two DD-off jobs within each block and key. It reports approximate 95% Wilson-based shot-noise intervals for the contrasts, same-setting job gaps, and descriptive variation across blocks. Keys share hardware jobs and are not independent replications. The report lists incomplete blocks and blocks with unmatched or missing execution calibration metadata separately. The per-job table retains those measurements and shows execution ranks within each block when all four start times are available. Zero-round raw recovery is shown against the 6.25% ideal guessing baseline. Readout-adjusted estimates and shifts are reported separately from the raw endpoint.

## Run the experiments

The saved CSVs, raw JSON counts, and plots are saved under `result/docs/` and `result/hardware_pilot/`. Superseded outputs are under the Git-ignored `result/archive/` folder.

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

## References

See [References](Docs/REFERENCES.md) for the papers, course materials, hardware documentation, and statistical methods behind this project.
