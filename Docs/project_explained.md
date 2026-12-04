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

For a long, unattended sweep, run from the project root:

```powershell
python grover_batch_experiment.py --seeds 1-100 --iterations 0 1 3 --shots 512 --compare-layouts
```

This writes `docs/grover_batch_results.csv` (one row per seed, iteration, and layout) and `docs/grover_batch_summary.csv` (averages and between-seed uncertainty). It saves a checkpoint after each finished seed. If the run stops, repeat the same command with `--resume` to skip completed seeds. Keep the settings the same when resuming. Use `--bootstrap-resamples 50` to make the uncertainty calculation faster; the default is 200. Keep the laptop plugged in and set it so it does not sleep during the run, or the sweep will pause.

To check every plaintext and ciphertext pair (`0x0`–`0xF` for each), add `--all-pairs`. This is 256 pairs, so start with fewer seeds and use separate CSV names:

```powershell
python grover_batch_experiment.py --all-pairs --seeds 1-5 --iterations 0 1 3 --shots 512 --compare-layouts --output docs/all_pairs_results.csv --summary-output docs/all_pairs_summary.csv
```

The CSVs include the plaintext and ciphertext for each row. The program prints a maximum work estimate before starting and saves progress after every pair/seed. Add `--resume` to the same command if it stops. A 100-seed sweep across all 256 pairs is extremely large; screen all pairs first, then repeat selected pairs with more seeds.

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

## What the 15-seed results say

The earlier study used 15 runs with 512 shots per circuit. At that time, the installed IQM fake-backend `run()` method dropped the `seed_simulator` option, so those runs were not controlled or repeatable by the printed seed values. The table below is still an average across 15 independent random runs, but it should be regenerated before making seed-specific claims. The fixed runner now explicitly passes the seed to Aer. A shot is one circuit run and one measured key; uncertainty is the standard error across runs, in percentage points (`pp`).

| Grover rounds | Ideal | Automatic raw success | Fixed-start raw success | CZ gates, auto/fixed |
|---:|---:|---:|---:|---:|
| 0 | 6.25% | 6.37% ± 0.22 pp | 6.44% ± 0.30 pp | 0 / 0 |
| 1 | 47.27% | 19.27% ± 0.36 pp | 18.93% ± 0.37 pp | 85 / 85 |
| 3 | 96.13% | 9.39% ± 0.35 pp | 11.86% ± 0.36 pp | 309 / 282 |
| 9 | 99.22% | 6.08% ± 0.27 pp | 6.39% ± 0.26 pp | 930 / 927 |
| 15 | 99.96% | 6.37% ± 0.25 pp | 5.95% ± 0.24 pp | 1608 / 1611 |

One round had the highest average noisy success, about 19%. At 15 rounds, ideal success was nearly 100%, while noisy success was near the random-guess level of 6.25%. The 15-round circuit had about 1,600 CZ gates.

At three rounds, fixed-start placement averaged 11.86% versus 9.39% for auto, used 27 fewer CZ gates, and had higher raw success in 13 of 15 seeds. That suggests placement affects this circuit, but does not prove fixed placement is always better.

See the [15-seed graph](grover_15_seed_comparison.png) and [summary CSV](grover_15_seed_summary.csv).

## Latest reproducible check: seed 14

After fixing seed handling, this run used simulator seed 14, calibration seed 10014, transpiler seed 7, and 512 shots. It tested iterations 0, 1, and 3. This is a **single run**, not a new average across many seeds.

| Rounds | Layout | Ideal | Raw success +/- SE | Mitigated +/- bootstrap SE | Depth | r | CZ |
|---:|:---|---:|---:|---:|---:|---:|---:|
| 0 | auto | 6.25% | 7.23% +/- 1.14 pp | 7.37% +/- 1.25 pp | 2 | 4 | 0 |
| 1 | auto | 47.27% | **21.88% +/- 1.83 pp** | **23.90% +/- 2.15 pp** | 142 | 135 | 85 |
| 3 | auto | 96.13% | 8.98% +/- 1.26 pp | 9.09% +/- 1.41 pp | 464 | 485 | 309 |
| 0 | fixed | 6.25% | 6.45% +/- 1.09 pp | 6.48% +/- 1.28 pp | 2 | 4 | 0 |
| 1 | fixed | 47.27% | 17.58% +/- 1.68 pp | 18.82% +/- 1.87 pp | 140 | 137 | 85 |
| 3 | fixed | 96.13% | 8.98% +/- 1.26 pp | 9.22% +/- 1.50 pp | 456 | 430 | 282 |

The strongest measured result in the controlled spot-checks so far is one round with auto layout: **21.88% raw success**. Readout correction estimates **23.90%**. That is one sample of 512 shots, not a final average or proof that auto is always better. The full iteration sweep still needs to be repeated with seed forwarding enabled.

## Readout mitigation, in simple terms

Sometimes the circuit produces the right final bit but the measurement reports the wrong bit. The program measures calibration states `0000` and `1111`, estimates these readout mistakes for each key bit, and corrects the observed key probabilities. It assumes errors on different bits are independent. It **does not fix gate errors** that happened during the calculation.

At one round, the 15-seed average changed from 19.27% to 20.73% for automatic layout and from 18.93% to 20.35% for fixed-start layout. This is a modest correction, not full error correction.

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

1. **First finish the corrected simulation comparison.** Repeat the selected seeds after the seed-forwarding fix and compare averages and uncertainty for the same iteration counts and layouts. This gives a stable Fake Garnet baseline.
2. **Then prepare the hardware version.** Do this before writing final conclusions, once access to a real IQM Garnet backend is confirmed. The current runner explicitly creates `IQMFakeGarnet` and uses local Aer simulation, so it needs a separate real-backend connection and submission path. Do not expect Fake Garnet's exact qubit mappings or gate counts to carry over.
3. **Start with a small pilot.** Use one layout condition, iteration 0 and iteration 1, and 512 shots per circuit. Confirm the transpiled circuit is accepted, the four key bits are read in the expected order, and the measured outputs are sensible. Add iteration 3 only after that works and if the hardware budget allows.
4. **Expand after the pilot.** Add readout calibration for each distinct physical key layout. Then compare auto and fixed layouts and raise shots if access and runtime allow. Keep live-device results separate from Fake Garnet results.

For the current `0 1 3 --compare-layouts` experiment, there are 6 Grover circuits. Based on the latest mappings, five distinct key layouts need two calibration circuits each, for **16 circuits total**. At 512 shots each, that is **8,192 circuit shots**. The current code groups these into four submissions containing 3, 3, 6, and 4 circuits. IQM supports batching circuits that share a shot count, but actual job limits depend on the service and account. Before submission, confirm the available backend/calibration set and inspect the circuits transpiled for that real backend. See the [IQM Qiskit hardware and batch execution guide](https://docs.iqm.tech/iqm-client/user_guide_qiskit.html).
