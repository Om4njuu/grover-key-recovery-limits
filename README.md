# Grover Key-Recovery Limits on Near-Term Quantum Hardware

## Project

This project studies how circuit size, noise, and qubit connectivity affect Grover search on a 4-bit toy cipher. It compares ideal probabilities with local simulations using IQM's Fake Garnet device model. It is a small educational experiment, not an attack on AES or a claim about real quantum hardware.

**Research question:** How do oracle cost, gate noise, and hardware connectivity affect Grover's success probability for toy-cipher key recovery?

For a plaintext `P` and ciphertext `C`, the oracle marks keys satisfying `E_K(P) = C`. The experiment measures correct-key probability, compiled circuit depth and gate counts, and the effect of readout mitigation. Query count and compiled gate cost are reported separately: one oracle query can itself require many gates.

For a plain-language walkthrough, see [docs/project_explained.md](docs/project_explained.md). The exact cipher definition is in [docs/toy-cipher-spec.md](docs/toy-cipher-spec.md).

## Toy cipher

The cipher uses 4-bit plaintexts, keys, and ciphertexts:

```text
E_K(P) = S(P XOR K)
```

`S` is a reversible substitution built from one Toffoli and two CNOT gates. For the example `P = 0x6`, `K = 0xB`:

```text
0x6 XOR 0xB = 0xD
S(0xD) = 0x7
```

So the example key-recovery pair is plaintext `0x6`, ciphertext `0x7`, with matching key `0xB`. The quantum circuit uses 8 logical qubits: 4 key qubits and 4 temporary work qubits. The oracle clears the work qubits after marking a match.

## Run the programs

Run these commands from the project root.

```powershell
python -m src.classical_search
python -m src.quantum_oracle
python grover_experiment.py --iterations 0 1 3 --shots 512 --compare-layouts --seed 1
```

The classical program checks all 16 keys. The oracle program validates all 16 basis-key inputs with an exact statevector simulation. The experiment runner compares ideal success with noisy Fake Garnet results. Press Enter at the plaintext and ciphertext prompts to use `0x6` and `0x7`.

## Optional IQM Garnet hardware pilot

The all-pairs batch study uses Fake Garnet. The separate `grover_hardware_pilot.py` connects to live Resonance Garnet and defaults to the example pair `0x6 -> 0x7`, whose matching key is `0xB`. The updated study compares 0, 1, 2, and 3 Grover iterations, and can compare automatic placement with a shared starting placement. It requests current IQM quality metrics for transpilation and runs fresh `|0000>` / `|1111>` readout calibration for each distinct measured key layout. Setup follows [the Resonance example notebook](docs/qiskit_sample_notebook.ipynb).

Use the project virtual environment so IQM's supported Qiskit version stays isolated from incompatible optional providers. Set your Resonance token for this PowerShell session, then preview the recommended comparison. Previewing connects and compiles but does not queue a job:

```powershell
py -3.13 -m venv .venv    # only if you have not created it yet
.\.venv\Scripts\Activate.ps1
python -m pip install "iqm-client[qiskit]" matplotlib
python -m pip check
$env:IQM_RESONANCE_TOKEN = "your-token"
python grover_hardware_pilot.py --iterations 0 1 2 3 --compare-layouts --shots 2048
```

Review the calibration set, mappings, depths, and total-shot estimate. Submit the same experiment explicitly:

```powershell
python grover_hardware_pilot.py --iterations 0 1 2 3 --compare-layouts --shots 2048 --submit
```

The script prints the exact shot total before submission because calibration circuits are added for each distinct key layout. It saves raw and readout-mitigated success, per-outcome counts, a CSV, and plots under `docs/hardware_pilot/`. Pass `--use-timeslot` only when running in a booked Resonance timeslot. The token can be read from `IQM_RESONANCE_TOKEN` or entered at the secure prompt; do not put it in source code.

The focused all-pairs seed 1-100 study found one iteration strongest among 0, 1, and 3 for every pair on Fake Garnet; the expanded 20-seed sweep found one iteration best on average across 0-5. The live comparison below uses the same pair and iteration counts as the 20-seed Fake Garnet run. Fake means are 20 seeds at 512 shots each; the first Garnet run used 2,048 shots per circuit and the follow-up used 4,096, both with calibration set `71340e4b-fd00-41bd-aa9d-0ce56ebaa3ea`.

| Iterations | Ideal | Fake auto raw | Fake fixed raw | Garnet auto raw | Garnet fixed raw |
|---:|---:|---:|---:|---:|---:|
| 0 | 6.25% | 6.37% | 6.43% | 5.37% | 5.18% |
| 1 | 47.27% | 19.96% | 19.96% | 5.91% | 5.76% |
| 2 | 90.84% | 15.80% | 18.23% | **9.67%** | 5.22% |
| 3 | 96.13% | 10.82% | 13.07% | 6.25% | 4.54% |

The two-round auto result repeated: it was 198/2,048 (9.67%) in the first job and 428/4,096 (10.45%) in the follow-up. The corresponding zero-round results were 110/2,048 (5.37%) and 200/4,096 (4.88%). Pooling these auto counts descriptively gives 10.19% at two rounds and 5.05% at zero rounds, about a 5.14 percentage-point increase. This repeat makes the two-round auto improvement more credible for this pair and calibration snapshot, though further jobs and pairs are needed for a broader claim. Fixed-start results were 107/2,048 (5.22%) and 374/4,096 (9.13%) at two rounds. The fixed-start physical mapping changed between jobs, so treat those values as different placement realizations, not a clean same-layout replication. One round, best on average in Fake Garnet, stayed near the guessing baseline on live Garnet. Fake Garnet therefore overestimated success for this circuit, especially at one round. Readout mitigation changed these hardware estimates by only about 0.0-0.3 percentage points; it did not close the gap to simulation or ideal success.

### Live Garnet iteration sweep, 0-10 rounds

A later auto-placement run extended the `0x6 -> 0x7` hardware measurement through 10 rounds. It used 2,048 shots per circuit and the same calibration set shown above. The table reports the ideal statevector probability, raw hardware success, readout-mitigated estimate, and compiled circuit cost. Success values are percentages.

| Rounds | Ideal | Garnet raw ± binomial SE (pp) | Mitigated | Depth | CZ gates |
|---:|---:|---:|---:|---:|---:|
| 0 | 6.25% | 4.15% ± 0.44 pp | 5.16% | 2 | 0 |
| 1 | 47.27% | 6.49% ± 0.54 pp | 6.77% | 136 | 85 |
| 2 | 90.84% | **11.23% ± 0.70 pp** | **11.48%** | 293 | 179 |
| 3 | 96.13% | 5.76% ± 0.51 pp | 5.81% | 446 | 279 |
| 4 | 58.17% | 4.10% ± 0.44 pp | 4.04% | 601 | 379 |
| 5 | 12.55% | 5.42% ± 0.50 pp | 5.47% | 756 | 479 |
| 6 | 2.04% | 4.83% ± 0.47 pp | 4.85% | 924 | 582 |
| 7 | 36.49% | 4.93% ± 0.48 pp | 4.92% | 1,122 | 682 |
| 8 | 83.61% | 4.98% ± 0.48 pp | 4.91% | 1,281 | 797 |
| 9 | 99.22% | 4.54% ± 0.46 pp | 4.53% | 1,389 | 888 |
| 10 | 68.69% | 4.30% ± 0.45 pp | 4.24% | 1,542 | 979 |

Two rounds gave the highest measured success in this run: 230 of 2,048 shots identified the matching key, versus a 6.25% random-guess baseline. One round was close to that baseline, and results from three through ten rounds were also near it despite the large ideal probabilities at some of those counts. Ideal success oscillates: it reaches its first peak at three rounds (96.13%), falls, and rises again to 99.22% at nine rounds in this sweep. The result illustrates the gap between ideal amplification and noisy hardware performance as compiled depth and CZ count grow. Readout mitigation makes only a small adjustment; it cannot correct gate errors.

This is one run for one pair, under one calibration set. Auto placement selected different physical key-qubit mappings for different iteration counts: `(0,1,2,3)` at 0 rounds; `(9,13,3,8)` at 1; `(13,9,18,14)` at 2; `(8,12,14,13)` at 3-6; `(13,9,18,14)` at 7-8; and `(8,12,14,13)` at 9-10. These are the measured key qubits, not the full eight-qubit work-plus-key map. The curve therefore combines iteration count with each circuit's compiled placement. It is consistent with the earlier observation that two rounds performed best on this pair, while Fake Garnet's all-pair average favored one round; it does not establish a general live-Garnet optimum. The one-round circuit had 85 CZ gates (not 88); 2,048 shots were used, with raw binomial SEs shown above. The pilot compared 0, 1, and 2 rounds to establish a baseline and test noisy-simulation candidates, then extended one pair to 10 rounds to compare ideal oscillations with hardware decay. See the [0-10 CSV](docs/hardware_pilot/iteration_sweep_0_10/hardware_study_20261208_124733_UTC.csv), [raw counts](docs/hardware_pilot/iteration_sweep_0_10/hardware_study_20261208_124733_UTC_counts.json), and [success plot](docs/hardware_pilot/iteration_sweep_0_10/hardware_study_20261208_124733_UTC_success_by_iteration.png).

To check whether the two-round effect transfers to other oracle circuits, two more pairs were selected from the lower and upper ends of the Fake Garnet auto-placement improvement. Each live job used 4,096 shots per condition, the same iteration counts (0 and 2), both placement modes, and the same calibration set. The table shows raw success; changes are two rounds minus zero rounds.

| Pair (matching key) | Fake auto, 0 → 2 (change) | Garnet auto, 0 → 2 (change) | Garnet fixed, 0 → 2 (change) |
|---|---:|---:|---:|
| `0x6 → 0x7` (`0xB`) | 6.37% → 15.80% (+9.43 pp) | 5.05% → 10.19% (+5.14 pp, pooled across two jobs) | 5.62% → 9.13% (+3.52 pp, latest job) |
| `0x0 → 0x4` (`0xC`) | 6.35% → 11.98% (+5.63 pp) | 7.40% → 11.13% (+3.74 pp) | 6.49% → 10.84% (+4.35 pp) |
| `0x2 → 0x0` (`0x2`) | 6.07% → 18.37% (+12.30 pp) | 6.86% → 15.63% (+8.76 pp) | 5.71% → 14.65% (+8.94 pp) |

Two rounds increased raw success over zero rounds for both new pairs and both placement modes. The ranking of their auto-placement gains matched Fake Garnet: `0x2 → 0x0` had the largest gain, followed by `0x6 → 0x7`, then `0x0 → 0x4`. However, Garnet success was lower than Fake Garnet predicted. This is encouraging evidence that pair-dependent trends in the simulator can carry over, but only three deliberately selected pairs have been run on hardware. Since the new pairs were chosen after inspecting Fake results, this is a targeted comparison, not an unbiased sample of all pairs.

### Reproducible random hardware sample

To test whether the one-versus-two-round pattern generalized beyond the three targeted pairs, a reproducible sample of eight previously untested pairs was drawn from the remaining pair set (selection seed `20261209`). Each pair had one matching key and was run on live Garnet at 0, 1, and 2 rounds with 2,048 shots per circuit. The same eight pairs were extracted from the expanded 20-seed Fake Garnet sweep for comparison.

| Rounds | Ideal | Fake Garnet auto mean ± SE (pp) | Live Garnet raw mean ± SE (pp) | Mitigated mean ± SE (pp) | Hardware pairs above 6.25% |
|---:|---:|---:|---:|---:|---:|
| 0 | 6.25% | 6.19% ± 0.11 pp | 5.52% ± 0.43 pp | 5.62% ± 0.36 pp | 2/8 |
| 1 | 47.27% | **18.48% ± 0.42 pp** | 7.11% ± 0.70 pp | 7.14% ± 0.68 pp | 6/8 |
| 2 | 90.84% | 16.82% ± 0.20 pp | **12.76% ± 1.15 pp** | **12.97% ± 1.10 pp** | 8/8 |

The ± values in the table are standard errors, in percentage points, across the eight pair-level means. Each Fake Garnet pair-level mean averages 20 simulator seeds; each hardware pair-level value uses 2,048 shots. The separate per-circuit raw binomial standard error is `sqrt(p(1-p)/N)`; averaged across the eight hardware pairs it is 0.50, 0.56, and 0.73 percentage points at 0, 1, and 2 rounds. These estimates do not include uncertainty shared through the single hardware calibration set.

In the first job, two rounds beat zero rounds on all eight pairs and gave the highest raw point estimate on each pair; the average increase over zero rounds was 7.24 percentage points. A second job repeated the same eight pairs and again found two rounds above zero on every pair. The one-versus-two ranking differed between hardware and Fake Garnet: Fake Garnet slightly favored one round on average, while live Garnet favored two. Live results were also substantially below Fake Garnet means, especially at one round. Readout mitigation changed hardware averages only slightly. The repeated result strengthens the pair-specific finding under this calibration set, not a universal best iteration count; auto placement still used different physical mappings across iteration counts.

The sampled pairs were `0x4→0xB`, `0xC→0x7`, `0xB→0x7`, `0x6→0x1`, `0x6→0xE`, `0xF→0xC`, `0xF→0x0`, and `0x8→0xD`. The auto-transpiled key-qubit mappings were `(0,1,2,3)` at 0 rounds, `(9,13,3,8)` at 1 round for seven pairs (the `0xB→0x7` case used `(9,3,13,8)`), and `(13,9,18,14)` at 2 rounds. The saved hardware CSV records the key-qubit map, not the full work-qubit map. One round compiled to depth 136-139 with 82-85 CZ gates; two rounds used depth 293 and 179 CZ gates. We included 0, 1, and 2 rounds to compare the no-search baseline with the Fake Garnet and live-hardware candidates. At 2,048 shots per circuit, observed per-circuit binomial SEs averaged 0.50-0.73 percentage points across the three settings. Doubling shots to 4,096 would reduce shot-sampling SE by about 29% (`1 - 1/sqrt(2)`) while doubling the shot volume; actual credit cost depends on the provider's billing and execution accounting. See the [sample CSV](docs/hardware_pilot/random_sample/hardware_followup_20261208_134335_UTC.csv), [raw counts](docs/hardware_pilot/random_sample/hardware_followup_20261208_134335_UTC_counts.json), and [success plot](docs/hardware_pilot/random_sample/hardware_followup_20261208_134335_UTC_success_by_iteration.png).

### Repeat of the eight-pair hardware sample

The same seeded eight-pair sample was run a second time with the same iterations, shots, auto-placement settings, and calibration set. Two rounds again beat zero rounds on every pair; two rounds had the highest raw estimate on 7 of 8 pairs in the repeat. Across the two jobs, that is 16/16 paired comparisons favoring two over zero and 15/16 where two rounds was the highest of 0, 1, and 2.

| Rounds | First-job mean raw success across pairs | Repeat-job mean raw success across pairs | Mean of the two job results |
|---:|---:|---:|---:|
| 0 | 5.52% | 5.96% | 5.74% ± 0.42 pp |
| 1 | 7.11% | 6.87% | 6.99% ± 0.91 pp |
| 2 | 12.76% | 13.32% | 13.04% ± 1.10 pp |

The final column's uncertainty is the standard error across the eight pair-level means after averaging each pair across both jobs. The average paired two-minus-zero increase was 7.30 ± 1.07 percentage points across those eight pair means; the job-level increases were 7.23 and 7.36 points. This strengthens the repeatability claim for these eight pairs, but both jobs used calibration set `71340e4b-fd00-41bd-aa9d-0ce56ebaa3ea`, so this does not measure variation across calibration periods or establish a universal iteration optimum. The one-round mean stayed much closer to the guessing baseline and its advantage over zero was not as consistent. See the [repeat CSV](docs/hardware_pilot/random_sample/hardware_followup_20261208_220729_UTC_results.csv), [repeat counts](docs/hardware_pilot/random_sample/hardware_followup_20261208_220729_UTC_results_counts.json), and [repeat plot](docs/hardware_pilot/random_sample/hardware_followup_20261208_220729_UTC_results_success_by_iteration.png).

The pair selection and circuit plan can be reproduced as a no-submit preview. To recreate the original seeded selection from the remaining pair set, use `--random-pairs 8 --pair-seed 20261209 --exclude-pairs 6:7 0:4 2:0`. This gives the same eight pairs, though recompilation may differ if backend metrics or software have changed. Reproducing measurement counts requires a new job; the `--submit` flag is required to queue one.

```powershell
python -m src.grover_hardware_followup --random-pairs 8 --pair-seed 20261209 --exclude-pairs 6:7 0:4 2:0 --iterations 0 1 2 --shots 2048 --output-dir docs/hardware_pilot/random_sample
```

To inspect complete compiled circuits for a repeatable preview without submitting another job, run `python -m src.grover_hardware_followup` with the same pair selection and iteration arguments but omit `--submit`. The runner now saves a QPY circuit bundle and a JSON manifest with each circuit's full eight-qubit logical-to-physical mapping and counts of native gates by physical qubit/coupler. The manifest includes the calibration set ID, so compare it with the saved snapshot before using those metrics to interpret the earlier run. A new preview may compile differently if the backend calibration, compiler, or software version has changed; it can explain a matching compilation, but cannot reconstruct missing historical layouts by itself.

### Mapping calibration snapshot

The saved quality-metric snapshot matches calibration set `71340e4b-fd00-41bd-aa9d-0ce56ebaa3ea` used by the random-sample job. Qiskit indices are zero-based; Garnet's names start at QB1 (for example, Qiskit index 12 is QB13, as shown in the [Tutorial 5 notebook](docs/T5-mitigation_qiskit_solutions.ipynb)). The one-round key indices `(9,13,3,8)` therefore map to QB10, QB14, QB4, QB9. The exceptional one-round ordering `(9,3,13,8)` uses the same four physical qubits. The two-round indices `(13,9,18,14)` map to QB14, QB10, QB19, QB15.

| Rounds | Key-qubit readout assignment errors in snapshot | Mean assignment error | Mean readout fidelity |
|---:|---|---:|---:|
| 1 | QB10 1.36%; QB14 1.74%; QB4 0.88%; QB9 3.40% | 1.85% | 98.16% |
| 2 | QB14 1.74%; QB10 1.36%; QB19 6.61%; QB15 2.38% | 3.02% | 96.98% |

For additional context, the three directly connected couplers among each mapped set of key qubits also do not make the two-round set look uniformly cleaner. The snapshot's interleaved-RB CZ infidelities (`1 - fidelity`) average 0.270% for QB14–QB9, QB4–QB9, and QB10–QB9 in the one-round mapping, and 0.595% for QB19–QB15, QB10–QB15, and QB14–QB15 in the two-round mapping. Another RB metric in the snapshot gives the same ordering (0.828% versus 1.117% mean infidelity); these are distinct benchmarking protocols, so we keep them separate.

This snapshot does not support a simple explanation that the two-round auto-placement result came from cleaner measured key qubits. The original random-sample CSV does not retain the four work-qubit mappings, so we cannot reconstruct full-circuit gate exposure for those exact historical auto-placed circuits. A later controlled-layout job saved its full compiled maps and supports the separate, approximate CZ-only analysis below. The snapshot was collected before the hardware job; fresh readout calibration circuits were run for each job, so snapshot readout values are not the exact readout calibration used in the mitigation estimates. See the [snapshot JSON](calibration-data-2026-12-08T02_42_35.943383Z.json) and the [original job CSV](docs/hardware_pilot/random_sample/hardware_followup_20261208_134335_UTC.csv).

### CZ-error estimate and ZNE sampling cost

As a circuit-level diagnostic, we combined the compiled controlled-layout circuits with the matching calibration snapshot. For each CZ coupler `e`, define the rough exposure proxy `λ = Σₑ nₑ(1 − Fₑ)`, where `nₑ` is that circuit's CZ count on the coupler and `Fₑ` is its interleaved-RB CZ fidelity. This uses the full compiled gate locations, but treats a benchmark infidelity as an independent per-gate error probability; it is **not** a measured circuit failure probability.

| Iterations | Starting map | Compiled CZs | `λ` proxy | Mean `1 − F` per CZ | Illustrative `e^(2λ)` |
|---:|---|---:|---:|---:|---:|
| 1 | Higher-fidelity | 109 | 0.498 | 0.457% | 2.71× |
| 1 | Lower-fidelity | 103 | 0.794 | 0.771% | 4.89× |
| 2 | Higher-fidelity | 212 | 1.032 | 0.487% | 7.87× |
| 2 | Lower-fidelity | 218 | 1.189 | 0.545% | 10.77× |

The higher-fidelity starting map had lower proxy exposure for both rounds, consistent with its higher raw success in the one controlled job. The difference is suggestive only: the proxy depends on noisy calibration estimates (especially the QB19–QB20 link in the lower-map one-round circuit), does not include one-qubit, idle, coherent, or correlated errors, and `e^(2λ)` is a model-dependent overhead illustration rather than a prediction of actual ZNE cost or performance.

We ran a two-point hardware ZNE pilot with `c=1` and globally folded `c=3` circuits in the same job, for both placements and 1 and 2 rounds. Readout was calibrated separately for each measured layout and mitigated after each scale. The table gives raw scale probabilities and the linearly extrapolated estimate `p(0) ≈ (3p(1) − p(3))/2`; uncertainty on the extrapolate is propagated shot error for raw values and joint bootstrap uncertainty for mitigated values.

| Starting map | Rounds | Raw `p(1)` | Raw `p(3)` | Raw ZNE `p(0) ± SE` | Mitigated ZNE `p(0) ± bootstrap SE` |
|---|---:|---:|---:|---:|---:|
| Higher-fidelity | 1 | 6.25% | 4.20% | 7.28% ± 0.83 pp | 7.59% ± 0.91 pp |
| Higher-fidelity | 2 | 4.88% | 5.37% | 4.64% ± 0.76 pp | 4.71% ± 0.81 pp |
| Lower-fidelity | 1 | 6.35% | 6.10% | 6.47% ± 0.85 pp | 6.58% ± 0.91 pp |
| Lower-fidelity | 2 | 5.08% | 4.35% | 5.44% ± 0.76 pp | 5.17% ± 0.94 pp |

At 2,048 shots per scale, extrapolated errors are about 0.8–0.9 percentage points, versus roughly 0.5 points for a single raw-scale estimate. To compare the extrapolate with `p(1)`, account for shared scale-1 data: `p(0) − p(1) = (p(1) − p(3))/2`. On the higher-fidelity map at one round, this paired shift was +1.03 ± 0.35 percentage points raw (+1.09 ± 0.37 pp after readout mitigation), a nominal ~3-standard-error increase in this one condition. The other three paired shifts were −0.24 ± 0.34, +0.12 ± 0.38, and +0.37 ± 0.33 pp raw. That is a suggestive single-condition signal, not a consistent gain across round counts and placements. The extrapolated success values remain near the 6.25% guessing baseline rather than the ideal 47.27% or 90.84%, and the scale response is not consistently monotonic. With one pair and one job, this pilot neither establishes a general ZNE benefit nor proves ZNE ineffective. At equal shots per scale, the two-point coefficients alone amplify standard error by about `sqrt(2.5) = 1.58`; with a fixed total shot budget split evenly, the amplification is about `sqrt(5) = 2.24`. The model-based `e^(2λ)` values above are motivation only, not measured ZNE costs. See the [ZNE CSV](docs/hardware_pilot/zne/job-results-01a2578a-7fd1-706f-b37e-bb92d2d0659a_zne_analysis.csv), [recovered raw counts](docs/hardware_pilot/zne/job-results-01a2578a-7fd1-706f-b37e-bb92d2d0659a_zne_counts.json), [circuit manifest](docs/hardware_pilot/zne/grover_zne_20261208_212343_UTC_compiled_metadata.json), and [folded-circuit runner](src/grover_hardware_zne.py).

## Group presentation

The [10-minute group deck](docs/Grover_10min_Group_Presentation.pptx) assigns two topics and three speaking minutes to each of three speakers, followed by one minute for questions or transitions. The [speaker notes](docs/Grover_10min_Speaker_Notes.md) include a timed script and the interpretation limits. The existing deck is a presentation artifact; a source script to regenerate it is not currently included.

The first job's [raw counts](docs/hardware_pilot/hardware_study_20261208_105748_UTC_counts.json), [CSV](docs/hardware_pilot/hardware_study_20261208_105748_UTC.csv), [success plot](docs/hardware_pilot/hardware_study_20261208_105748_UTC_success_by_iteration.png), and [layout plot](docs/hardware_pilot/hardware_study_20261208_105748_UTC_fixed_vs_auto_by_pair.png) are available, along with the [follow-up counts](docs/hardware_pilot/replication/hardware_study_20261208_112611_UTC_counts.json), [CSV](docs/hardware_pilot/replication/hardware_study_20261208_112611_UTC.csv), [success plot](docs/hardware_pilot/replication/hardware_study_20261208_112611_UTC_success_by_iteration.png), and [layout plot](docs/hardware_pilot/replication/hardware_study_20261208_112611_UTC_fixed_vs_auto_by_pair.png). The new `0x0 → 0x4` and `0x2 → 0x0` runs have their [counts and plots](docs/hardware_pilot/pair_0_4/) and [counts and plots](docs/hardware_pilot/pair_2_0/). The earlier 512-shot hardware pilot remains available as a [CSV](docs/hardware_pilot/hardware_pilot_20261207_021339.csv). Simulator seeds do not transfer to hardware, and device results can change with calibration and drift. This is not a full 256-pair hardware replication.

Each experiment automatically saves a success-by-iteration plot as PNG and SVG. The interactive runner defaults to `docs/`; the batch runner defaults to the detailed CSV's folder. With `--compare-layouts`, a fixed-versus-auto plot is also saved. Use `--plot-dir PATH` to choose another folder. Matplotlib is required for plots; install it with `python -m pip install matplotlib` if it is missing.

### Run a batch of seeds

The batch runner saves detailed per-seed results and summary CSVs, checkpointing as it goes. Example:

```powershell
python -m src.grover_batch_experiment --seeds 1-100 --iterations 0 1 3 --shots 512 --compare-layouts
```

To resume an interrupted run, repeat the same command with `--resume`. Keep the plaintext, ciphertext, iterations, shots, layout setting, and bootstrap count unchanged when resuming. Use `--output` and `--summary-output` to choose different CSV paths. After the run completes, plots are refreshed from the full detailed CSV; by default they are saved next to it. Use `--plot-dir docs` to save them in `docs/` instead.

To sweep every plaintext/ciphertext pair, add `--all-pairs`. This covers 256 pairs, so start with a small run and separate output files:

```powershell
python -m src.grover_batch_experiment --all-pairs --seeds 1-5 --iterations 0 1 3 --shots 512 --compare-layouts --output docs/all_pairs_results.csv --summary-output docs/all_pairs_summary.csv
```

The batch runner includes pair values in the CSVs and checkpoints each pair/seed. Add `--resume` to continue an interrupted run with the same settings. A 100-seed all-pairs sweep is much larger; check the estimated workload and available runtime before starting it.

## Understanding the results

- **Ideal success** is the statevector prediction with no noise.
- **Raw success** is the fraction of measured keys that match, before correction.
- **Mitigated success** corrects estimated readout errors. It does not correct gate errors.
- **Depth, `r`, and `CZ`** describe the compiled circuit. Lower gate counts and depth usually mean fewer opportunities for errors.
- **Auto and fixed** compare the transpiler's automatic placement with a shared starting placement. Routing can still change the final mapping.
- **Seed** controls simulator sampling; it is not a quality score. Repeated runs with the same seed and settings reproduce the same samples.

For one matching key among 16, random guessing succeeds with probability 6.25%. Ideal Grover success is 47.27% after one iteration and 96.13% after three. More iterations are not always better in a noisy circuit because they add gates.

Readout mitigation calibrates each measured key bit using `|0000>` and `|1111>` states and assumes independent errors between bits. Calibration shots are additional sampling cost. See [docs/project_explained.md](docs/project_explained.md) for a fuller explanation of the output and mitigation method.

## Current findings

Two completed all-pairs Fake Garnet sweeps answer related questions. The focused run used seeds 1-100 and iterations 0, 1, and 3. The expanded run used seeds 1-20 and iterations 0 through 5. Each tested all 256 plaintext/ciphertext pairs, both layouts, and 512 shots per circuit. Every pair has one matching key.

The focused sweep found one iteration strongest for every pair among 0, 1, and 3. Its all-pair raw means were 18.80% (auto) and 19.80% (fixed) after one iteration, versus 9.04% and 11.19% after three. Fixed placement averaged 0.99 percentage points higher at one iteration and 2.14 points higher at three.

The expanded sweep tests whether that pattern holds across more iteration counts. The table gives raw success averaged over all pairs and seeds, plus the mean compiled depth and CZ count. The ± values are standard errors across 20 seed-level means, each averaged over all 256 pairs; they describe seed-to-seed sampling variation, not uncertainty across hardware calibrations. Percentages are rounded.

| Iterations | Ideal | Auto raw ± SE (pp) | Fixed raw ± SE (pp) | Auto depth / CZ | Fixed depth / CZ |
|---:|---:|---:|---:|---:|---:|
| 0 | 6.25% | 6.25% ± 0.00 pp | 6.25% ± 0.00 pp | 2 / 0 | 2 / 0 |
| 1 | 47.27% | **18.40% ± 0.05 pp** | **18.44% ± 0.05 pp** | 137 / 84 | 137 / 84 |
| 2 | 90.84% | 16.98% ± 0.07 pp | 16.21% ± 0.04 pp | 293 / 179 | 299 / 184 |
| 3 | 96.13% | 12.88% ± 0.02 pp | 11.69% ± 0.03 pp | 456 / 286 | 463 / 286 |
| 4 | 58.17% | 8.23% ± 0.00 pp | 8.86% ± 0.01 pp | 630 / 392 | 618 / 392 |
| 5 | 12.55% | 8.45% ± 0.00 pp | 7.73% ± 0.01 pp | 760 / 488 | 783 / 498 |

One iteration has the highest noisy mean in this expanded sweep, about three times the 6.25% guessing baseline. Two iterations come next. The ideal curve peaks at three iterations, but the noisy success drops as the circuits grow. One iteration had the highest observed per-pair mean for 226 pairs with auto placement and 222 with fixed; two iterations were highest for the remaining 30 and 34 pairs. These per-pair winners are descriptive estimates from 20 seeds, not proof that one setting is best for every pair.

Placement has no consistent winner in the expanded run: auto and fixed are nearly tied at one iteration; auto averages higher at two, three, and five; fixed averages higher at four. Readout correction raises the expanded run's one-iteration means to 19.82% (auto) and 19.87% (fixed), but it does not correct gate errors.

The compiled circuit metrics in the expanded run vary by pair and differ from the earlier focused run. Package versions were not recorded in the older CSV, so treat the two runs as separate compiler/model snapshots; do not attribute their differences only to seed count. Record software versions with future batches.

Both sweeps are local Fake Garnet simulations, not hardware results. Each tests 256 input/target pairs for the same toy cipher, not 256 different ciphers. See the [100-seed detailed data](docs/results_all_pairs.csv) and [summary](docs/summary_all_pairs.csv), and the [expanded detailed data](docs/all_pairs_0_5_results.csv) and [summary](docs/all_pairs_0_5_summary.csv).

Figures: [expanded success by iteration](docs/all_pairs_0_5_success_by_iteration.png) and [expanded fixed-versus-auto comparison](docs/all_pairs_0_5_fixed_vs_auto_by_pair.png). The original focused-run figures are [here](docs/all_pairs_success_by_iteration.png) and [here](docs/all_pairs_fixed_vs_auto_by_pair.png).

## Conclusion and limitations

The expanded 0-5 sweep confirms that one round has the best all-pair average noisy success among these settings, while the ideal probability peaks at three rounds. More iterations add circuit cost and lower noisy success after one round. Two rounds led on some individual pairs, so one round is the strongest overall setting tested, not a universal per-pair winner.

The layout comparison is mixed. Fixed placement was ahead in the focused 0/1/3 study, but auto and fixed were almost tied at one round in the expanded run, with the average edge changing by iteration. Placement effects depend on the transpiled circuit and the model.

On live Garnet, the 0-10 curve for `0x6 -> 0x7` peaked at two rounds (11.23% raw). Across two jobs on the same eight-pair sample, mean raw success was 13.04% at two rounds, 6.99% at one, and 5.74% at zero; two rounds beat zero on all 16 pair-job comparisons and was highest on 15 of 16. Fake Garnet slightly favored one round (18.48% versus 16.82% at two) and predicted substantially higher success. The repeat strengthens evidence for a two-round improvement on these eight pairs, but both jobs used the same calibration set; it does not establish a device-wide optimum, and auto placement changes physical mappings across iteration counts.

The five steps in the NTQC project outline are covered: ideal simulation and oracle validation; noisy simulation used to select iteration counts and layouts; readout-matrix inversion and a two-point ZNE pilot as evaluated mitigation methods; live Garnet runs; and exact/ideal, Fake Garnet, raw hardware, and mitigated comparisons with uncertainty estimates. Readout correction had a small measured effect, while the ZNE pilot showed a modest scale response in one of four settings but no consistent improvement. The course outline does not require ZNE specifically.

These conclusions are limited to this experiment:

- The cipher has a 4-bit key and one fixed S-box. Testing 256 plaintext/ciphertext pairs tests 256 inputs to this cipher, not 256 different ciphers. Each pair has one matching key in a 16-key search.
- The all-pairs noisy results come from local Fake Garnet, not live hardware. Live Garnet tested three targeted pairs and repeated the same reproducible sample of eight additional pairs; the 0-10 curve covers only `0x6 -> 0x7`. This remains limited pair coverage under one calibration snapshot and says nothing about AES.
- The expanded all-pairs sweep tested 0 through 5 iterations with 20 seeds and 512 shots per circuit. Its per-pair winner counts have finite sampling uncertainty; they should not be read as definitive pair-by-pair rankings.
- Connectivity routing cost has been checked offline for two fixed eight-qubit patches: the previewed higher- and lower-CZ-fidelity starting maps. At 1, 2, and 3 rounds, both all-to-all and Garnet compilations had matching CZ counts within each patch, with zero routing SWAPs (higher-fidelity patch: 127/248/366 CZ; lower-fidelity patch: 115/236/396 CZ). This means no routing overhead for these compiled networks and layouts under the recorded settings; it does not establish a device-wide connectivity effect or explain success probability. The absolute CZ totals differ between patches, so interpret only within-patch deltas. These compiles use optimization level 0 and no calibration metrics and are not directly comparable to live-job counts. See the [higher-fidelity patch CSV](docs/connectivity_isolation.csv) and [lower-fidelity patch CSV](docs/connectivity_isolation_lower.csv). Auto/fixed hardware comparisons still combine routing, calibration, and compilation effects.
- No saved before/after benchmark substantiates the suggested `1,300+ CZ → 300 CZ` or `~77%` S-box optimization claim. The project documents the implemented S-box network and reports compiled circuit costs; do not include that optimization percentage unless its benchmark artifacts are recovered.
- Readout mitigation corrects estimated measurement errors under an independent-bit assumption. It does not remove gate errors.

## Code map

| File | Purpose |
|---|---|
| `src/classical_search.py` | Toy cipher and classical exhaustive search. |
| `src/quantum_oracle.py` | Reversible cipher check, phase marking, uncomputation, and oracle validation. |
| `src/grover_circuit.py` | Key superposition, oracle/diffuser circuit, and ideal success calculation. |
| `src/readout_mitigation.py` | Readout calibration, correction, and uncertainty estimates. |
| `src/experiment_plots.py` | Generates success and layout-comparison plots from experiment results. |
| `src/fake_backend_runner.py` | Runs Fake Garnet's noise model with simulator seeds forwarded to Aer. |
| `grover_experiment.py` | Interactive single-run experiment. |
| `src/grover_batch_experiment.py` | Multi-seed and all-pairs experiments with CSV output and resume support. |
| `grover_hardware_pilot.py` | Optional, explicitly submitted IQM Garnet pilot. |
| `src/grover_hardware_followup.py` | Random-pair sampling and explicit-layout follow-up jobs for live Garnet. |
| `src/grover_hardware_zne.py` | Preview-first, two-point native-gate ZNE runs for marked-key success on live Garnet. |
| `src/recover_grover_zne_results.py` | Reprocesses saved IQM job exports if a postprocessing run needs recovery. |
| `src/connectivity_isolation.py` | Offline all-to-all versus Garnet routing-cost comparison. |

## Scope and next steps

The batch studies use an ideal statevector and local Fake Garnet. Live Garnet measurements cover three targeted pairs plus two jobs on the same reproducible eight-pair sample. The 0-10 sweep, controlled two-map comparison, and random-pair repeat are complete. The follow-up runner is in `src/`; the presentation build script is not present, although the finished deck is retained. Offline all-to-all comparisons found zero routing overhead for two fixed eight-qubit patches at 1-3 rounds. A device-wide connectivity claim remains open: the two-map job compared complete placements with different compilation outcomes and calibration exposures, so it does not isolate connectivity's effect on success. The completed study can be reported with these limits.

The toy key space has only 16 candidates and can be solved algebraically. It demonstrates reversible oracle construction and the effect of noise and circuit cost; it does not demonstrate a practical cryptographic speedup.

## References

- Lov K. Grover, [A Fast Quantum Mechanical Algorithm for Database Search](https://arxiv.org/abs/quant-ph/9605043), 1996.
- Ronald de Wolf, [Quantum Computing: Lecture Notes](https://arxiv.org/abs/1907.09415), Chapter 7, “Grover's Search Algorithm.” The local copy is [docs/Grover Search.pdf](docs/Grover%20Search.pdf).
- Markus Grassl et al., [Applying Grover's algorithm to AES: quantum resource estimates](https://arxiv.org/abs/1512.04965), 2015.
- Samuel Jaques et al., [Implementing Grover oracles for quantum key search on AES and LowMC](https://arxiv.org/abs/1910.01700), 2019.
