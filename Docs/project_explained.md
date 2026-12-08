# Project guide: Grover key recovery in simple words

## The project in one sentence

We know a plaintext and its ciphertext. We try to find the key that connects them, then compare ordinary key-search with Grover's quantum search in an ideal simulator, a local IQM Fake Garnet model, and live IQM Garnet hardware.

This is a tiny teaching example with 16 keys. It does not show a practical attack on AES or any real cipher.

## The toy cipher

The full table and exact rules are in [`toy-cipher-spec.md`](toy-cipher-spec.md). A cipher changes a message using a key. Here the plaintext, key, and ciphertext are all 4 bits long. The encryption rule is:

```text
E_K(P) = S(P XOR K)
```

That means: XOR the plaintext and key, then look up the result in the S-box table. XOR makes a 1 where two bits differ and a 0 where they match.

### Worked encryption example

We test plaintext `P = 0x6` with key `K = 0xB`:

```text
P = 0x6 = 0110
K = 0xB = 1011
           ---- XOR each pair
           1101 = 0xD

S-box table: S(0xD) = 0x7
So E_0xB(0x6) = 0x7.
```

This is why the search problem uses plaintext `0x6`, ciphertext `0x7`, and expects to find key `0xB`.

## How many qubits?

The circuit uses **8 logical qubits** (the bits the program asks the quantum circuit to use):

- 4 **key qubits** hold one of the 16 candidate keys.
- 4 **work qubits** temporarily calculate the cipher output and are then reset to `0000` by reversing the calculation.

At the end, only the four key qubits are measured. The work qubits help calculate; they are not part of the reported key.

## Oracle: how a candidate is checked and marked

An oracle is a circuit that checks a candidate key. It does not print the answer. If the candidate encrypts the plaintext to the target ciphertext, it flips the sign of that candidate's quantum amplitude. Grover's diffuser uses this sign mark later.

### Matching candidate: `0xB`

```text
Plaintext P = 0x6 = 0110
Candidate K = 0xB = 1011
                    ---- XOR
                    1101 = 0xD
S(0xD) = 0x7, which equals target ciphertext C.
```

The oracle marks this key. At the start of the search every candidate has amplitude `+1/4`, so the marked one changes like this:

```text
before oracle: amplitude +1/4   probability (+1/4)^2 = 1/16 = 6.25%
after oracle:  amplitude -1/4   probability (-1/4)^2 = 1/16 = 6.25%
```

The minus sign is the mark. On its own it does **not** make the key more likely to be measured.

### Nonmatching candidate: `0x0`

```text
Plaintext P = 0x6 = 0110
Candidate K = 0x0 = 0000
                    ---- XOR
                    0110 = 0x6
S(0x6) = 0xE, which does not equal target ciphertext 0x7.
```

The oracle leaves key `0x0` unmarked. Its amplitude remains positive.

### What the oracle circuit does

```mermaid
flowchart LR
    A[Start: key bits and work bits 0000] --> B[Compute plaintext XOR key]
    B --> C[Apply the reversible S-box]
    C --> D{Does result equal ciphertext?}
    D -- Yes --> E[Flip matching key amplitude sign]
    D -- No --> F[Leave key sign alone]
    E --> G[Reverse calculation: clear work bits]
    F --> G
    G --> H[Return key plus work bits 0000]
```

The work bits must be cleared at the end. Otherwise they could retain information about the candidate and interfere with Grover's search.

## Grover: how the marked key gets a larger chance

There are 16 candidate keys. At the start each has a `1/16 = 6.25%` chance. One Grover round consists of:

1. **Oracle:** change the correct key's amplitude sign.
2. **Diffuser:** use the sign difference to boost the correct key's chance.

Here is the first round for the example pair:

| Stage | Key `0xB` amplitude | Chance of `0xB` | Chance for each other key |
|---|---:|---:|---:|
| Start, equal chances | `+0.25` | 6.25% | 6.25% |
| After oracle | `-0.25` | 6.25% | 6.25% |
| After diffuser (one full round) | about `+0.687` | about 47.27% | about 3.52% |

The diffuser changes the chances; the oracle by itself does not. In an ideal circuit, success rises and falls in a cycle. In a noisy circuit, more rounds also mean more gates where errors can occur.

The ideal probability for one marked answer after `r` rounds is:

```text
sin²((2r + 1) θ), where sin²(θ) = 1/16.
```

For `r = 1`, this gives about `47.27%`. For the tested 4-bit example, the ideal chance is almost 100% at 15 rounds, but that very long circuit performs poorly in the noisy simulation.

## How Fake Garnet qubits are assigned and used

The program has 8 **logical** qubits. Fake Garnet models a device with named **physical** qubits, such as `QB1` and `QB13`, plus rules about which physical qubits can directly interact.

1. The program builds the logical circuit (4 key bits plus 4 work bits).
2. Qiskit's **transpiler** rewrites it into gates supported by the model and chooses device qubits connected well for those gates.
3. If two qubits need to interact but are not connected, routing can move their logical states using swaps. That can change the final mapping and add gates.
4. The simulator samples the compiled circuit using Fake Garnet's device error model. It is not sending the circuit to a processor.

One example shared starting layout printed by the project was:

```text
Logical:  key0 key1 key2 key3 work0 work1 work2 work3
Device:   QB13 QB9  QB3  QB10 QB8   QB4   QB1   QB5
```

This example maps the 8 logical qubits onto 8 selected model qubits. It is not a permanent assignment: automatic layout can choose differently, and routing can change the final mapping. `--compare-layouts` compares automatic placement with a common starting placement. The transpiler seed stays at 7 to keep compilation choices controlled; `--seed` changes the simulator's random sampling. Printed lines called “Final logical-to-device mappings” show where the logical bits ended up for each compiled circuit.

## The Python files

| File | In simple terms |
|---|---|
| [`src/classical_search.py`](../src/classical_search.py) | Tries all 16 keys on a normal computer and prints matches. This is the easy answer to check against. |
| [`src/quantum_oracle.py`](../src/quantum_oracle.py) | Builds the reversible key-checking circuit, marks matches by a phase flip, validates every key in an exact simulator, and provides an interactive prompt. |
| [`src/grover_circuit.py`](../src/grover_circuit.py) | Builds the starting superposition, repeats oracle plus diffuser, and calculates ideal success. |
| [`src/readout_mitigation.py`](../src/readout_mitigation.py) | Runs readout calibration, corrects measured probabilities, and estimates uncertainty by resampling. |
| [`src/experiment_plots.py`](../src/experiment_plots.py) | Automatically plots success by iteration and, when both layouts are present, fixed-versus-auto differences. |
| [`src/fake_backend_runner.py`](../src/fake_backend_runner.py) | Runs circuits with Fake Garnet's noise model and forwards the simulator seed to Aer. |
| [`grover_experiment.py`](../grover_experiment.py) | The experiment driver: reads options, compiles circuits, runs the noisy model, and prints results. |
| [`src/grover_batch_experiment.py`](../src/grover_batch_experiment.py) | Runs many seeds without prompts, checkpoints each completed seed, and saves detailed and summary CSV files. |
| [`src/connectivity_isolation.py`](../src/connectivity_isolation.py) | Compares routing cost on a fixed Garnet patch and an all-to-all control without submitting hardware jobs. |

Run commands from the project root (the folder containing `grover_experiment.py`):

```powershell
python -m src.classical_search
python -m src.quantum_oracle
python grover_experiment.py
```

Press Enter at the plaintext and ciphertext prompts to use `0x6` and `0x7`.

Each run saves success-by-iteration plots as PNG and SVG. The interactive runner defaults to `docs/`; the batch runner defaults to the detailed CSV's folder. If `--compare-layouts` is enabled, it also saves a fixed-versus-auto plot. Use `--plot-dir PATH` to change the plot folder. Matplotlib is required for plots; install it with `python -m pip install matplotlib` if it is missing.

For a long, unattended sweep, run from the project root:

```powershell
python -m src.grover_batch_experiment --seeds 1-100 --iterations 0 1 3 --shots 512 --compare-layouts
```

By default this writes `result/grover_batch_results.csv` (one row per seed, iteration, and layout) and `result/grover_batch_summary.csv` (averages and between-seed uncertainty). It saves a checkpoint after each finished seed. When the run completes, it creates or refreshes plots from the full detailed CSV next to that file. Use `--plot-dir docs` to save plots in `docs/`. If the run stops, repeat the same command with `--resume` to skip completed seeds; plots refresh when the resumed run completes. Keep the settings the same when resuming. Use `--bootstrap-resamples 50` to make the uncertainty calculation faster; the default is 200. Keep the laptop plugged in and set it so it does not sleep during the run, or the sweep will pause.

To run every plaintext and ciphertext pair (`0x0` through `0xF` for each), use `--all-pairs`. The completed sweep covers 256 pairs, seeds 1-100, iterations 0, 1, and 3, 512 shots, and both layouts. It saved the detailed and summary data here:

- [Detailed per-seed results](results_all_pairs.csv)
- [Per-pair summary](summary_all_pairs.csv)

To repeat the sweep with separate output files, run:

```powershell
python -m src.grover_batch_experiment --all-pairs --seeds 1-100 --iterations 0 1 3 --shots 512 --compare-layouts --output docs/all_pairs_run_results.csv --summary-output docs/all_pairs_run_summary.csv
```

The program checkpoints each pair/seed. Add `--resume` to the same command after an interruption. This is a large local simulation: the completed configuration used 6 Grover circuits plus 10 readout-calibration circuits per pair/seed, or about 209.7 million circuit shots including calibration.

## How to read the result table

Each row is one chosen Grover iteration count and layout. The table compares how often the correct key appeared with how large the compiled circuit was.

| Column | Meaning | Which direction is usually better? |
|---|---|---|
| `iter` | Oracle-plus-diffuser rounds | Neither by itself; compare success and cost. |
| `layout` | Automatic or shared starting physical-qubit placement | Neither always wins; repeat with the same settings. |
| `ideal` | Prediction if every gate worked perfectly | Higher is better for the ideal prediction. |
| `raw success` | Correct-key fraction before readout correction | Higher is better. |
| `SE` | Uncertainty in raw success | Lower means a more precise estimate, not higher success. |
| `mitigated success` | Estimate after readout-error correction | Higher may help; check the error bar too. |
| `bootstrap SE` | Uncertainty in mitigated estimate | Lower means a more precise estimate. |
| `depth` | Longest sequence of compiled operations | Lower usually gives errors less time to build up. |
| `r` | Count of native one-qubit gates | Usually fewer means fewer opportunities for gate error. |
| `CZ` | Count of native two-qubit gates | Usually fewer is preferable because these gates are error-prone. |

“Higher is better” mainly applies to success probability. “Lower is better” mainly applies to uncertainty and circuit cost. Iterations and layout labels have no universally best direction.

## Completed all-pairs results

The full sweep used the same cipher and 16-key search for every pair, with 100 simulator seeds and 512 shots per circuit. Because the S-box is a permutation, every one of the 256 plaintext/ciphertext pairs has exactly one matching key. The ideal success probabilities are therefore the same for every pair. The table reports average raw success across all pairs and seeds; values are percentages.

| Grover rounds | Ideal | Auto raw success | Fixed raw success | CZ gates, auto/fixed |
|---:|---:|---:|---:|---:|
| 0 | 6.25% | 6.25% | 6.25% | 0 / 0 |
| 1 | 47.27% | **18.80%** | **19.80%** | 85 / 85 |
| 3 | 96.13% | 9.04% | 11.19% | 309 / 282 |

Across the 256 pairs, one round beat zero rounds and three rounds every time. Three rounds still exceeded the 6.25% random-guess baseline, but their much larger circuits reduced success compared with one round. This is the main noise-versus-iteration finding.

Fixed placement averaged 0.99 percentage points above auto at one round and 2.14 points above auto at three rounds. Fixed was higher for 183 of 256 pairs at one round and 243 of 256 pairs at three rounds. It used 27 fewer CZ gates at three rounds (282 versus 309), alongside slightly lower depth. Some pairs still did better with auto, so this is a broad trend in this model rather than a rule for every pair.

The transpiled depth, gate counts, and recorded mappings were the same across pairs for each iteration/layout. Noisy success still varied by pair, which shows that the particular oracle operations and their interaction with the noise model matter even when the summary circuit resources match. Grouped by plaintext or ciphertext, one-round averages varied only modestly; there is no simple plaintext or ciphertext value that always wins.

The all-pairs sweep complements the separate 200-seed studies of `0x6 -> 0x7` and `0x6 -> 0x8`. Those two pair-specific runs also found one round strongest among 0, 1, and 3, while their auto/fixed ordering differed. All these results are local IQM Fake Garnet simulations, not hardware runs. The files are [detailed results](results_all_pairs.csv) and [per-pair summaries](summary_all_pairs.csv).

Figures: [success by iteration](all_pairs_success_by_iteration.png) and [fixed-versus-auto placement across pairs](all_pairs_fixed_vs_auto_by_pair.png).

## Conclusion and limits

The focused all-pairs Fake Garnet sweep tested 0, 1, and 3 rounds with 100 seeds; the expanded sweep tested 0 through 5 with 20 seeds. In the expanded sweep, one round had the highest average noisy success, while ideal success peaked at three rounds. The simulator therefore shows the cost of adding oracle rounds: ideal amplification grows, but noise in the larger circuits limits measured success.

Live Garnet has been tested on three targeted plaintext/ciphertext pairs and a reproducible random sample of eight more, with the eight-pair sample repeated in a second job. In the first sample job, two rounds beat zero rounds on all eight cases and had the highest measured point estimate on each. A repeat again put two rounds above zero on all eight, and highest on seven. Across both jobs, mean raw success was 5.74% at zero rounds, 6.99% at one, and 13.04% at two; two rounds beat zero in all 16 pair-job comparisons. The random-guess baseline is 6.25%. On the same pairs, Fake Garnet averaged 6.19%, 18.48%, and 16.82%, respectively. This strengthens the two-round improvement finding for these sampled pairs, while showing that Fake Garnet overpredicted live success and gave a different one-versus-two ranking. A separate 0-10 auto-placement sweep on `0x6 -> 0x7` also found the highest measured success at two rounds (11.23%); from rounds 3-10, measured success stayed near the 6.25% guessing baseline even when ideal success was high. All hardware jobs discussed here used the same calibration set, so this is not evidence that two rounds is always best across calibration periods or devices.

The placement results are mixed. Fake Garnet's all-pairs comparisons show no single layout winner across every iteration. Hardware auto and fixed-start results were close on two of the three selected pairs, and the earlier difference for `0x6 -> 0x7` changed on repeat. Placement can affect compiled circuit cost and success, but the current results do not establish that one strategy is generally better.

Keep these limits in mind when explaining the result:

- All 256 cases use the same 4-bit toy cipher, the same S-box, and the same 16 possible keys. They are different plaintext/ciphertext questions for one cipher, not 256 ciphers. Each case has one matching key.
- The all-pairs noisy runs use a local Fake Garnet model. Live hardware covers three targeted pairs plus eight randomly sampled pairs, not all 256 pairs or different cipher designs; the 0-10 curve adds iteration counts for one pair, not pair coverage.
- The expanded all-pairs comparison tested 0 through 5 rounds with 20 simulator seeds and 512 shots per circuit. Its strongest average was one round among those tested counts; this does not prove it is best for every pair or every device.
- The random-pair sample was repeated in two hardware jobs, but both used one calibration set and the same eight pairs. The controlled two-map placement comparison was run on one reference pair; it showed point-estimate differences but does not isolate CZ quality from other placement and compilation effects. Offline compile checks found zero routing overhead on two fixed patches; they do not compare noisy success probabilities or generalize across all layouts.
- Readout mitigation estimates and corrects measurement mistakes, assuming independent readout errors between key bits. It does not correct errors from gates.
- Simulator seeds provide repeated samples from the model. They do not represent repeated runs on different physical devices or different hardware calibrations.

## Readout mitigation, in simple terms

Sometimes the circuit produces the right final bit but the measurement reports the wrong bit. The program measures calibration states `0000` and `1111`, estimates these readout mistakes for each key bit, and corrects the observed key probabilities. It assumes errors on different bits are independent. It **does not fix gate errors** that happened during the calculation.

Across all pairs, readout correction changed the one-round mean from 18.80% to 20.30% for auto and from 19.80% to 21.34% for fixed. At three rounds it changed 9.04% to 9.31% for auto and 11.19% to 11.70% for fixed. This is a modest correction; gate errors remain.

The same method was used on live Garnet. In the eight-pair sample, mean raw success at 0, 1, and 2 rounds was 5.52%, 7.11%, and 12.76%; readout correction changed these to 5.62%, 7.14%, and 12.97%. That small change is the observed result: this mitigation corrects measurement errors, not the many gate errors in the circuit. The course outline accepts implementing one method or explaining its limits; it does not require zero-noise extrapolation (ZNE).

## Try your own runs

Change the simulator seed (new sampled outcomes):

```powershell
python grover_experiment.py --iterations 0 1 3 --shots 512 --compare-layouts --seed 4
```

Try different iteration counts:

```powershell
python grover_experiment.py --iterations 0 1 2 3 5 --shots 512 --seed 1
```

Use more shots (usually a steadier estimate, but longer to run):

```powershell
python grover_experiment.py --iterations 0 1 3 --shots 2048 --seed 1
```

Compare layouts:

```powershell
python grover_experiment.py --iterations 0 1 3 --shots 512 --compare-layouts --seed 1
```

For a fair comparison, change one setting at a time and repeat over multiple seeds. Report the average and uncertainty rather than choosing only the single best seed.

## Live Garnet hardware results and remaining gap

The simulator study and the planned initial hardware measurements are complete. Live Garnet tested three targeted plaintext/ciphertext pairs, then a reproducible eight-pair random sample. It also measured the reference pair `0x6 -> 0x7` from 0 through 10 rounds.

The ideal probability peaks at three rounds first (96.13%), falls, then reaches 99.22% at nine rounds. Hardware did not follow that ideal curve: its highest measured success was at two rounds, 230 of 2,048 shots (11.23% ± 0.70 percentage points of binomial shot error). From three through ten rounds it stayed near the 6.25% guessing baseline, while compiled depth grew to 1,542 and CZ count to 979. At one round, the circuit used 85 CZ gates. The 2,048-shot setting gives a raw binomial standard error of roughly 0.4–0.7 percentage points over this sweep; this describes shot sampling and does not include drift or calibration uncertainty.

Auto placement chose different measured key-qubit positions across rounds: `(0,1,2,3)` at 0; `(9,13,3,8)` at 1; `(13,9,18,14)` at 2; `(8,12,14,13)` at 3–6; `(13,9,18,14)` at 7–8; and `(8,12,14,13)` at 9–10. These are the four measured key-qubit positions, not the full map of the four key and four work qubits. Since placement changed with round count and the run used one calibration set, the curve cannot separate iteration effects from placement or day-to-day device variation. See the [0–10 results table](../README.md#live-garnet-iteration-sweep-0-10-rounds), [CSV](hardware_pilot/iteration_sweep_0_10/hardware_study_20261208_124733_UTC.csv), [raw counts](hardware_pilot/iteration_sweep_0_10/hardware_study_20261208_124733_UTC_counts.json), and [success plot](hardware_pilot/iteration_sweep_0_10/hardware_study_20261208_124733_UTC_success_by_iteration.png).

The eight-pair sample checks whether the two-round increase holds beyond the reference pair. These are means across eight pair-level results; the ± values below are standard errors across those eight pairs, in percentage points.

| Rounds | Ideal | Fake Garnet | Live Garnet raw | Readout corrected |
|---:|---:|---:|---:|---:|
| 0 | 6.25% | 6.19% ± 0.11 pp | 5.52% ± 0.43 pp | 5.62% ± 0.36 pp |
| 1 | 47.27% | 18.48% ± 0.42 pp | 7.11% ± 0.70 pp | 7.14% ± 0.68 pp |
| 2 | 90.84% | 16.82% ± 0.20 pp | 12.76% ± 1.15 pp | 12.97% ± 1.10 pp |

Two rounds beat zero rounds and had the highest raw success estimate on all eight pairs in the first job. In this sample, live Garnet favored two rounds while Fake Garnet slightly favored one, and Fake Garnet predicted much higher success than hardware delivered. The repeat described below strengthens the two-round versus zero-round comparison for these sampled pairs, but both jobs used the same calibration set and do not establish a universal best iteration count. See the [eight-pair results](../README.md#reproducible-random-hardware-sample), [CSV](hardware_pilot/random_sample/hardware_followup_20261208_134335_UTC.csv), [raw counts](hardware_pilot/random_sample/hardware_followup_20261208_134335_UTC_counts.json), and [success plot](hardware_pilot/random_sample/hardware_followup_20261208_134335_UTC_success_by_iteration.png).

We repeated the same eight-pair sample in a second job with the same 2,048 shots, iterations, auto placement, and calibration set. Two rounds beat zero rounds on all eight pairs again; two rounds was the highest estimate on seven of eight in the repeat. Across both jobs, two beat zero in all 16 pair-job comparisons and was the highest of 0, 1, and 2 rounds in 15 of 16. The mean paired increase from zero to two rounds was 7.30 ± 1.07 percentage points across the eight pair-level averages. This supports a repeatable two-round improvement for this sample and calibration set, not a universal optimum or stability across calibration periods. See the [repeat results and interpretation](../README.md#repeat-of-the-eight-pair-hardware-sample), [CSV](../docs/hardware_pilot/random_sample/hardware_followup_20261208_220729_UTC_results.csv), [counts](../docs/hardware_pilot/random_sample/hardware_followup_20261208_220729_UTC_results_counts.json), and [plot](../docs/hardware_pilot/random_sample/hardware_followup_20261208_220729_UTC_results_success_by_iteration.png).

The saved calibration snapshot also helps check whether the one- and two-round key-qubit placements were simply on cleaner qubits. Qiskit numbers start at 0, but Garnet labels qubits QB1 through QB20, so index 9 is QB10. The one-round key-qubit set averaged 98.16% readout fidelity; the two-round set averaged 96.98%. The two-round key set was therefore not cleaner by this measure. The snapshot's CZ metrics for the direct links among the key qubits had a higher average infidelity in the two-round set too, but the work-qubit mapping is missing, so this is not a full-circuit error comparison. Read the [detailed calibration comparison](../README.md#mapping-calibration-snapshot), [snapshot JSON](../calibration-data-2026-12-08T02_42_35.943383Z.json), and [hardware CSV](hardware_pilot/random_sample/hardware_followup_20261208_134335_UTC.csv).

A later controlled-layout job saved the complete compiled circuits for the reference pair. Using its CZ locations and the same calibration snapshot, the rough proxy `λ = Σ CZ_count × (1 − interleaved-RB CZ fidelity)` was 0.498 versus 0.794 for the two starting maps at one round, and 1.032 versus 1.189 at two rounds. This is a calibration-based exposure estimate, not the probability that a circuit fails. The illustrative `e^(2λ)` values range from 2.71 to 10.77 and depend on a simplified independent-error model; they are not measured ZNE overheads. The higher-fidelity map's lower proxy exposure is consistent with its higher raw success in that single controlled job, but the shot-error bars overlap and do not establish a placement effect.

The two-point Grover ZNE pilot is complete. To compare the extrapolate with `c=1`, account for the shared `c=1` samples: `p(0) − p(1) = (p(1) − p(3))/2`. On the higher-fidelity map at one round, this paired shift was +1.03 ± 0.35 percentage points raw (+1.09 ± 0.37 pp after readout mitigation); the other three shifts were small compared with their errors. This suggests a scale response in that one condition, but does not establish a general ZNE gain. Extrapolation uncertainty was about 0.8–0.9 pp, and the estimates remain near the 6.25% guessing baseline. See the [ZNE analysis and its limits](../README.md#cz-error-estimate-and-zne-sampling-cost), [results CSV](../docs/hardware_pilot/zne/job-results-01a2578a-7fd1-706f-b37e-bb92d2d0659a_zne_analysis.csv), and [raw counts](../docs/hardware_pilot/zne/job-results-01a2578a-7fd1-706f-b37e-bb92d2d0659a_zne_counts.json).

To inspect a full compiled layout and its native gate locations, rerun the follow-up script in preview mode with the same pair selection and iteration counts, omitting `--submit`. It now saves a QPY circuit bundle and a JSON manifest with all eight logical-to-physical qubit assignments and gate counts by physical qubit or coupler. Compare the manifest's calibration-set ID with the snapshot. If it differs, the new compile describes the current calibration and compiler choices, not the exact historical circuits from the completed job.

The course outline's five steps are covered: simulate an algorithm, study noisy simulation, apply and evaluate mitigation, run on hardware, and compare ideal, simulated, and measured results with uncertainty. Offline connectivity checks found zero added routing SWAPs for both tested patches at 1–3 rounds, but they do not compare noisy success probabilities or cover all possible layouts. The controlled two-map hardware job was submitted for the reference pair; the higher-fidelity-labelled starting map had higher point estimates at all three iteration counts, but the differences are modest relative to shot uncertainty. Auto/fixed hardware placement comparisons combine routing, gate/readout calibration, and compiler choices, so these results do not attribute a measured success difference to connectivity alone. See the [controlled-layout results](../docs/hardware_pilot/controlled_layout/hardware_followup_20261208_203700_UTC_results.csv), [higher-fidelity patch CSV](connectivity_isolation.csv), [lower-fidelity patch CSV](connectivity_isolation_lower.csv), and [README findings and limitations](../README.md#conclusion-and-limitations) for the consolidated project summary.
