# Project guide: Grover key recovery in simple words

## The project in one sentence

We know a plaintext and its ciphertext. We try to find the key that connects them, then compare ordinary key-search with Grover's quantum search in an ideal simulator and in a local IQM Fake Garnet device model.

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
| [`grover_batch_experiment.py`](../grover_batch_experiment.py) | Runs many seeds without prompts, checkpoints each completed seed, and saves detailed and summary CSV files. |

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
python grover_batch_experiment.py --seeds 1-100 --iterations 0 1 3 --shots 512 --compare-layouts
```

By default this writes `result/grover_batch_results.csv` (one row per seed, iteration, and layout) and `result/grover_batch_summary.csv` (averages and between-seed uncertainty). It saves a checkpoint after each finished seed. When the run completes, it creates or refreshes plots from the full detailed CSV next to that file. Use `--plot-dir docs` to save plots in `docs/`. If the run stops, repeat the same command with `--resume` to skip completed seeds; plots refresh when the resumed run completes. Keep the settings the same when resuming. Use `--bootstrap-resamples 50` to make the uncertainty calculation faster; the default is 200. Keep the laptop plugged in and set it so it does not sleep during the run, or the sweep will pause.

To run every plaintext and ciphertext pair (`0x0` through `0xF` for each), use `--all-pairs`. The completed sweep covers 256 pairs, seeds 1-100, iterations 0, 1, and 3, 512 shots, and both layouts. It saved the detailed and summary data here:

- [Detailed per-seed results](results_all_pairs.csv)
- [Per-pair summary](summary_all_pairs.csv)

To repeat the sweep with separate output files, run:

```powershell
python grover_batch_experiment.py --all-pairs --seeds 1-100 --iterations 0 1 3 --shots 512 --compare-layouts --output docs/all_pairs_run_results.csv --summary-output docs/all_pairs_run_summary.csv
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

In the ideal calculation, more rounds raised success: 6.25% with zero rounds, 47.27% with one, and 96.13% with three. In Fake Garnet, one round raised average success to about 19-20%. At three rounds it fell to about 9-11%, as the circuit became much larger. One round was best **among the counts tested: 0, 1, and 3**. The ideal curve does not include noise; the noisy result does.

Fixed placement did better on average than auto placement at one and three rounds. It won for most pairs at three rounds, but auto still won for some. This suggests placement can affect the result on this model, not that fixed placement is always best.

Keep these limits in mind when explaining the result:

- All 256 cases use the same 4-bit toy cipher, the same S-box, and the same 16 possible keys. They are different plaintext/ciphertext questions for one cipher, not 256 ciphers. Each case has one matching key.
- The noisy runs use a local Fake Garnet noise model. They are not measurements from live IQM hardware, and they do not predict how AES would perform.
- The all-pairs comparison tested only 0, 1, and 3 rounds, with 100 simulator seeds and 512 shots per circuit. The results identify the strongest of those tested counts, not the best possible count.
- Readout mitigation estimates and corrects measurement mistakes, assuming independent readout errors between key bits. It does not correct errors from gates.
- Simulator seeds provide repeated samples from the model. They do not represent repeated runs on different physical devices or different hardware calibrations.

## Readout mitigation, in simple terms

Sometimes the circuit produces the right final bit but the measurement reports the wrong bit. The program measures calibration states `0000` and `1111`, estimates these readout mistakes for each key bit, and corrects the observed key probabilities. It assumes errors on different bits are independent. It **does not fix gate errors** that happened during the calculation.

Across all pairs, readout correction changed the one-round mean from 18.80% to 20.30% for auto and from 19.80% to 21.34% for fixed. At three rounds it changed 9.04% to 9.31% for auto and 11.19% to 11.70% for fixed. This is a modest correction; gate errors remain.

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

## When to move from Fake Garnet to real hardware

The recommended order is:

1. **Use the completed simulation as the baseline.** The 100-seed all-pairs sweep and the separate 200-seed studies for two pairs establish the current Fake Garnet results. Keep their CSVs and report averages rather than selecting the best seed.
2. **If real hardware access is available, prepare a hardware run before final submission.** The current runner explicitly creates `IQMFakeGarnet` and uses local Aer simulation, so it needs a separate real-backend connection and submission path. Do not expect Fake Garnet's exact qubit mappings or gate counts to carry over. If hardware is unavailable, present the completed simulator study with its limitations clearly stated.
3. **Start with a small pilot.** Use one layout condition, iteration 0 and iteration 1, and 512 shots per circuit. Confirm the transpiled circuit is accepted, the four key bits are read in the expected order, and the measured outputs are sensible. Add iteration 3 only after that works and if the hardware budget allows.
4. **Expand after the pilot.** Add readout calibration for each distinct physical key layout. Then compare auto and fixed layouts and raise shots if access and runtime allow. Keep live-device results separate from Fake Garnet results.

For the current `0 1 3 --compare-layouts` experiment, there are 6 Grover circuits. Based on the latest mappings, five distinct key layouts need two calibration circuits each, for **16 circuits total**. At 512 shots each, that is **8,192 circuit shots**. The current code groups these into four submissions containing 3, 3, 6, and 4 circuits. IQM supports batching circuits that share a shot count, but actual job limits depend on the service and account. Before submission, confirm the available backend/calibration set and inspect the circuits transpiled for that real backend. See the [IQM Qiskit hardware and batch execution guide](https://docs.iqm.tech/iqm-client/user_guide_qiskit.html).
