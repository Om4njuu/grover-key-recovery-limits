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
| [`grover_experiment.py`](../grover_experiment.py) | The experiment driver: reads options, compiles circuits, runs the noisy model, and prints results. |

Run commands from the project root (the folder containing `grover_experiment.py`):

```powershell
python -m src.classical_search
python -m src.quantum_oracle
python grover_experiment.py
```

Press Enter at the plaintext and ciphertext prompts to use `0x6` and `0x7`.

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

The reported study used seeds 1–15 and 512 shots per circuit for each seed. A shot is one circuit run and one measured key. The table below reports seed-averaged raw success; uncertainty is the standard error across seeds, in percentage points (`pp`).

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
