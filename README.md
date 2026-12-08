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

Two rounds beat zero rounds on all eight pairs and gave the highest raw point estimate on each pair; the average increase over zero rounds was 7.24 percentage points. The one-versus-two ranking differed between this hardware sample and the Fake Garnet sample: Fake Garnet slightly favored one round on average, while live Garnet favored two. Live results were also substantially below the Fake Garnet means, especially at one round. Readout mitigation changed the hardware averages only slightly. This supports a pair-generalization claim for the sampled cases and calibration snapshot, not a universal best iteration count. The comparison is one hardware job under one calibration set, and auto placement used different physical mappings across iteration counts.

The sampled pairs were `0x4→0xB`, `0xC→0x7`, `0xB→0x7`, `0x6→0x1`, `0x6→0xE`, `0xF→0xC`, `0xF→0x0`, and `0x8→0xD`. The auto-transpiled key-qubit mappings were `(0,1,2,3)` at 0 rounds, `(9,13,3,8)` at 1 round for seven pairs (the `0xB→0x7` case used `(9,3,13,8)`), and `(13,9,18,14)` at 2 rounds. The saved hardware CSV records the key-qubit map, not the full work-qubit map. One round compiled to depth 136-139 with 82-85 CZ gates; two rounds used depth 293 and 179 CZ gates. We included 0, 1, and 2 rounds to compare the no-search baseline with the Fake Garnet and live-hardware candidates. At 2,048 shots per circuit, observed per-circuit binomial SEs averaged 0.50-0.73 percentage points across the three settings. Doubling shots to 4,096 would reduce shot-sampling SE by about 29% (`1 - 1/sqrt(2)`) while doubling the shot volume; actual credit cost depends on the provider's billing and execution accounting. See the [sample CSV](docs/hardware_pilot/random_sample/hardware_followup_20261208_134335_UTC.csv), [raw counts](docs/hardware_pilot/random_sample/hardware_followup_20261208_134335_UTC_counts.json), and [success plot](docs/hardware_pilot/random_sample/hardware_followup_20261208_134335_UTC_success_by_iteration.png).

## Group presentation

The [10-minute group deck](docs/Grover_10min_Group_Presentation.pptx) assigns two topics and three speaking minutes to each of three speakers, followed by one minute for questions or transitions. The [speaker notes](docs/Grover_10min_Speaker_Notes.md) include a timed script and the interpretation limits. The existing deck is a presentation artifact; a source script to regenerate it is not currently included.

The first job's [raw counts](docs/hardware_pilot/hardware_study_20261208_105748_UTC_counts.json), [CSV](docs/hardware_pilot/hardware_study_20261208_105748_UTC.csv), [success plot](docs/hardware_pilot/hardware_study_20261208_105748_UTC_success_by_iteration.png), and [layout plot](docs/hardware_pilot/hardware_study_20261208_105748_UTC_fixed_vs_auto_by_pair.png) are available, along with the [follow-up counts](docs/hardware_pilot/replication/hardware_study_20261208_112611_UTC_counts.json), [CSV](docs/hardware_pilot/replication/hardware_study_20261208_112611_UTC.csv), [success plot](docs/hardware_pilot/replication/hardware_study_20261208_112611_UTC_success_by_iteration.png), and [layout plot](docs/hardware_pilot/replication/hardware_study_20261208_112611_UTC_fixed_vs_auto_by_pair.png). The new `0x0 → 0x4` and `0x2 → 0x0` runs have their [counts and plots](docs/hardware_pilot/pair_0_4/) and [counts and plots](docs/hardware_pilot/pair_2_0/). The earlier 512-shot hardware pilot remains available as a [CSV](docs/hardware_pilot/hardware_pilot_20261207_021339.csv). Simulator seeds do not transfer to hardware, and device results can change with calibration and drift. This is not a full 256-pair hardware replication.

Each experiment automatically saves a success-by-iteration plot as PNG and SVG. The interactive runner defaults to `docs/`; the batch runner defaults to the detailed CSV's folder. With `--compare-layouts`, a fixed-versus-auto plot is also saved. Use `--plot-dir PATH` to choose another folder. Matplotlib is required for plots; install it with `python -m pip install matplotlib` if it is missing.

### Run a batch of seeds

The batch runner saves detailed per-seed results and summary CSVs, checkpointing as it goes. Example:

```powershell
python grover_batch_experiment.py --seeds 1-100 --iterations 0 1 3 --shots 512 --compare-layouts
```

To resume an interrupted run, repeat the same command with `--resume`. Keep the plaintext, ciphertext, iterations, shots, layout setting, and bootstrap count unchanged when resuming. Use `--output` and `--summary-output` to choose different CSV paths. After the run completes, plots are refreshed from the full detailed CSV; by default they are saved next to it. Use `--plot-dir docs` to save them in `docs/` instead.

To sweep every plaintext/ciphertext pair, add `--all-pairs`. This covers 256 pairs, so start with a small run and separate output files:

```powershell
python grover_batch_experiment.py --all-pairs --seeds 1-5 --iterations 0 1 3 --shots 512 --compare-layouts --output docs/all_pairs_results.csv --summary-output docs/all_pairs_summary.csv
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

On live Garnet, the 0-10 curve for `0x6 -> 0x7` peaked at two rounds (11.23% raw), while the eight-pair random sample also favored two rounds: its mean was 12.76%, compared with 7.11% at one round and 5.52% at zero. In that same sample Fake Garnet slightly favored one round (18.48% versus 16.82%) and predicted substantially higher success. This is evidence that the measured two-round improvement generalizes across the eight sampled pairs, but not proof of a device-wide optimum: the hardware data come from one calibration snapshot, and auto placement changes the physical mapping across iteration counts.

The five steps in the NTQC project outline are covered: ideal simulation and oracle validation; noisy simulation used to select iteration counts, layouts, and a 2,048-shot hardware sample; readout-matrix inversion as an implemented mitigation method; successful live Garnet runs; and exact/ideal, Fake Garnet, raw hardware, and mitigated comparisons with uncertainty estimates. The readout correction had a small measured effect, which is a result, not a missing implementation. The course outline does not require ZNE specifically.

These conclusions are limited to this experiment:

- The cipher has a 4-bit key and one fixed S-box. Testing 256 plaintext/ciphertext pairs tests 256 inputs to this cipher, not 256 different ciphers. Each pair has one matching key in a 16-key search.
- The all-pairs noisy results come from local Fake Garnet, not live hardware. Live Garnet tested three targeted pairs and a reproducible sample of eight additional pairs; the 0-10 curve covers only `0x6 -> 0x7`. These measurements use limited pair coverage and one calibration snapshot, and say nothing about AES.
- The expanded all-pairs sweep tested 0 through 5 iterations with 20 seeds and 512 shots per circuit. Its per-pair winner counts have finite sampling uncertainty; they should not be read as definitive pair-by-pair rankings.
- Connectivity is only partially isolated. Auto/fixed and explicit starting-layout comparisons measure the combined effect of routing, gate/readout calibration, and compilation. The saved result tables do not contain a native SWAP count or an all-to-all baseline, so they cannot attribute a success difference to connectivity alone.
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
| `grover_batch_experiment.py` | Multi-seed and all-pairs experiments with CSV output and resume support. |
| `grover_hardware_pilot.py` | Optional, explicitly submitted IQM Garnet pilot. |

## Scope and next steps

The batch studies use an ideal statevector and local Fake Garnet. Live Garnet measurements cover three targeted pairs plus a reproducible eight-pair sample. The 0-10 auto-placement sweep on `0x6 -> 0x7` and the random-pair iteration comparison are complete. The follow-up runner source and presentation build script are not present in the current workspace, although the submitted job results and finished deck are retained. The remaining scientific gap is a controlled connectivity analysis: the planned two-map hardware comparison was previewed but not run, and even that comparison would bundle connectivity with gate/readout calibration. A saved SWAP-count and all-to-all baseline comparison is also absent. The completed study can be reported now, but claims about connectivity should remain limited to observed layout and compilation differences.

The toy key space has only 16 candidates and can be solved algebraically. It demonstrates reversible oracle construction and the effect of noise and circuit cost; it does not demonstrate a practical cryptographic speedup.

## References

- Lov K. Grover, [A Fast Quantum Mechanical Algorithm for Database Search](https://arxiv.org/abs/quant-ph/9605043), 1996.
- Ronald de Wolf, [Quantum Computing: Lecture Notes](https://arxiv.org/abs/1907.09415), Chapter 7, “Grover's Search Algorithm.” The local copy is [docs/Grover Search.pdf](docs/Grover%20Search.pdf).
- Markus Grassl et al., [Applying Grover's algorithm to AES: quantum resource estimates](https://arxiv.org/abs/1512.04965), 2015.
- Samuel Jaques et al., [Implementing Grover oracles for quantum key search on AES and LowMC](https://arxiv.org/abs/1910.01700), 2019.
