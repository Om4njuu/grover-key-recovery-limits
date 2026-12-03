# Project guide: Grover key recovery in simple terms

## The project in one sentence

This project checks whether Grover's search algorithm can find the key that turns a known plaintext into a known ciphertext. It uses a tiny teaching cipher and a local noisy device simulation.

## How many qubits are used?

The circuit uses **8 logical qubits**:

- **4 key qubits** hold one of the 16 possible 4-bit keys.
- **4 work qubits** temporarily calculate the cipher output and are then cleared back to `0000`.

Only the 4 key qubits are measured at the end. The work qubits help the calculation, but are not part of the reported key. When the circuit is compiled for IQM Fake Garnet, the 8 logical qubits are mapped onto physical qubits named, for example, `QB1` or `QB13`. The physical qubit labels can differ between layouts. This is a local device-model simulation, not a hardware run.

## 1. The toy cipher

The cipher is specified in [`toy-cipher-spec.md`](toy-cipher-spec.md). A cipher is a rule for changing a message using a key. Here, the message and key are each **4 bits** long, so there are only **16 possible keys**.

The encryption rule is:

```text
E_K(P) = S(P XOR K)
```

In words:

1. XOR the plaintext and key, bit by bit.
2. Look up the result in a small substitution table called the S-box.

The S-box is built from one Toffoli operation and two CNOT operations. These are reversible quantum logic operations; the spec lists their exact bit-level actions and the complete lookup table.

### Worked example

The project uses plaintext `P = 0x6` and ciphertext `C = 0x7`. We check whether key `K = 0xB` works:

```text
Plaintext P = 0x6 = 0110
Key       K = 0xB = 1011
                   ---- XOR
                   1101 = 0xD
```

XOR gives `1` when the two bits differ and `0` when they match. Therefore `0110 XOR 1011 = 1101`, which is `0xD` in hexadecimal. The S-box table says `S(0xD) = 0x7`, so the ciphertext is `0x7`. Key `0xB` matches this plaintext-ciphertext pair.

This cipher is only a teaching example. Its 16-key space is small enough to search directly on a regular computer, and it does not demonstrate a practical attack on AES or any real-world cipher.

## 2. What the Python files do

### `classical_search.py`: the straightforward answer

This file tries each possible key, from `0x0` through `0xF`. For each key, it applies the cipher rule and checks whether the result equals the entered ciphertext.

For example, it checks key `0xB` like this:

```text
S(0x6 XOR 0xB) = S(0xD) = 0x7
```

So it reports `0xB` as a match. This gives us a simple correctness check for the quantum circuit.

Run it with:

```powershell
python classical_search.py
```

Press Enter at the prompts to use the example pair, plaintext `0x6` and ciphertext `0x7`.

### `quantum_oracle.py`: a circuit that marks a matching key

This file builds and checks the **oracle**. An oracle is a circuit that answers “does this candidate key work?” It marks matching keys by changing a quantum property called the *phase*. The oracle itself does not print the key; Grover's algorithm uses the mark to make the answer more likely to appear when measured.

The circuit uses the four work qubits to calculate the cipher result. It flips the phase if that result equals the target ciphertext, then reverses the calculation so the work qubits return to `0000`. This cleanup prevents leftover calculation information from interfering with the search.

The file also checks all 16 possible key inputs in an ideal, exact simulation. It confirms that only matching keys are marked and the work qubits are cleared. For the example pair, it should mark only `0xB`.

Run it with:

```powershell
python quantum_oracle.py
```

### `grover_experiment.py`: runs the search and measures results

This file builds the full search circuit. It starts the key qubits in an equal superposition, so before searching each of the 16 keys has the same chance of being measured. It then repeats two steps:

1. The oracle marks the matching key.
2. The **diffuser** boosts the chance of measuring marked keys.

After the circuit runs, the program measures the four key qubits and counts how often it got the right key. It also calculates an ideal prediction, simulates noise using the local IQM Fake Garnet model, applies readout mitigation, and reports circuit cost such as depth and gate counts.

Run it with:

```powershell
python grover_experiment.py
```

Press Enter to use the example plaintext and ciphertext. By default, the script tries 0, 1, 3, 9, and 15 Grover iterations with 512 shots per setting.

## 3. How to read the Grover result table

Each row describes a circuit run for a particular number of Grover rounds and a particular layout. A *round* here means one oracle call followed by one diffuser.

| Column | Meaning | Which direction is usually better? |
|---|---|---|
| `iter` | Number of Grover rounds | Neither by itself; compare success with cost. |
| `layout` | How the program assigned circuit bits to simulated device qubits | Neither label is always better; compare with the same settings over multiple seeds. |
| `ideal` | Chance of measuring the correct key with perfect gates | Higher is better for the ideal prediction. |
| `raw success` | Fraction of measured results that were correct before readout correction | Higher is better. |
| `SE` | Uncertainty in the raw success estimate | Lower means a more precise estimate; it is not a success score. |
| `mitigated success` | Estimate after correcting for some measurement errors | Higher may be better, but check its uncertainty too. |
| `bootstrap SE` | Uncertainty estimate for the mitigated result | Lower means a more precise estimate. |
| `depth` | Length of the compiled circuit's longest chain of operations | Lower usually means less time or exposure for errors to affect the circuit. |
| `r` | Count of a native one-qubit gate used by the simulator | Usually, fewer operations mean less exposure to gate errors. |
| `CZ` | Count of a native two-qubit gate | Usually, fewer is preferable because two-qubit gates can be error-prone. |

For example, an ideal success of `47%` and raw success of `19%` means the perfect-circuit calculation predicts about 47 correct answers per 100 measurements, while the noisy simulation produced about 19. The gap indicates that errors in the simulated circuit reduce performance.

Success does not rise every time another Grover round is added. In an ideal circuit, it rises and falls in a cycle. In a noisy circuit, additional rounds also add gates where errors can occur.

## 4. What the 15-seed results show

The project repeated the comparison for **15 simulator seeds**, with **512 shots per circuit for each seed**. A *shot* is one run of the circuit that produces one measured result. The seed changes the simulator's random outcomes, helping us see whether a result holds across runs.

The average raw success was highest at **one Grover round**, at about **19%**, compared with about **6.25%** for a random guess among 16 keys.

At **15 rounds**, the ideal calculation predicted almost 100% success, but the noisy simulation was near the 6.25% random-guess level. That circuit had roughly 1,600 CZ gates, so it was much deeper and had many more opportunities for gate errors.

For this setup, one round gave the best average noisy success. This does not prove that one round is best for every device or cipher.

## 5. What readout mitigation does

A measurement can report the wrong bit even when the circuit prepared the right one. **Readout mitigation** estimates some of those measurement mistakes using calibration circuits that prepare `0000` and `1111`. It then adjusts the measured key probabilities.

Across the 15 seeds at one round, the average estimate changed:

- Automatic layout: **19.27% raw → 20.73% mitigated**
- Fixed-start layout: **18.93% raw → 20.35% mitigated**

This is a modest improvement. The method addresses errors when reading the final bits; it does not repair errors that happened during the calculation. The code also assumes that readout errors on different key bits are independent.

## 6. What the layout comparison shows

The `auto` layout lets the transpiler choose physical qubits for each circuit. The `fixed` layout starts from one shared placement so the layouts can be compared more fairly. The circuit can still move qubits during routing, so their final mappings may differ.

At three rounds, fixed-start placement had higher raw success in 13 of the 15 seeds and used 27 fewer CZ gates. This suggests layout can affect performance in this experiment, but it does not prove that the fixed layout is always better.

## 7. Commands to try

Run these commands from the project folder. Press Enter at the plaintext and ciphertext prompts to use the default pair (`0x6`, `0x7`).

Try a different simulator seed:

```powershell
python grover_experiment.py --iterations 0 1 3 --shots 512 --compare-layouts --seed 4
```

Try different numbers of Grover rounds:

```powershell
python grover_experiment.py --iterations 0 1 2 3 5 --shots 512 --seed 1
```

Use more shots:

```powershell
python grover_experiment.py --iterations 0 1 3 --shots 2048 --seed 1
```

More shots usually give a steadier estimate, but take longer. When comparing results, keep the other settings the same and use multiple seeds instead of choosing only the single best run.

For the seed graph and summary data, see the [15-seed comparison](grover_15_seed_comparison.png) and [summary CSV](grover_15_seed_summary.csv).
