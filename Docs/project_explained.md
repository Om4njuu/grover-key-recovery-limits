# Grover key recovery

## Research question

How do the work needed by Grover's key checker, gate errors, and qubit connections affect the chance of recovering the key?

## What the experiment measures

The toy cipher combines a four-bit plaintext and key with XOR, then applies a small substitution rule called an S-box. With the plaintext and ciphertext fixed, exactly one of the 16 keys matches. For plaintext `0x6`, ciphertext `0x7` corresponds to key `0xB`, and ciphertext `0xC` corresponds to key `0x2`. [Cipher specification](toy-cipher-spec.md)

One Grover round consists of an oracle and a diffuser. The oracle flips the sign of the matching key's amplitude. The diffuser uses that sign change to amplify the matching key. With perfect gates, recovery is **6.25%** at zero rounds, **47.27%** at one round, **90.84%** at two rounds, and **96.13%** at three rounds. Hardware recovery is measured by counting how often the device returns the matching key. [Grover circuit source](../src/grover_circuit.py)

## A cheaper oracle improved hardware recovery

The original code uses four key qubits and four work qubits to evaluate the cipher and then erase the temporary calculation. The T-layout circuit uses four key qubits and one scratch qubit. In the specialized version, the first two ciphertext checks already determine the inputs to the S-box AND operation. The circuit uses that implied value in the remaining checks, reducing the gate cost and clearing the scratch qubit before diffusion. [Oracle source](../src/quantum_oracle.py)

| Matching key | Zero-round control | Baseline recovery | Specialized recovery | CZ gates | Depth |
|---|---:|---:|---:|---:|---:|
| `0xB` | 5.52% | 47.12% | **51.56%** | 61 → 53 | 116 → 100 |
| `0x2` | 7.40% | 50.45% | **55.00%** | 65 → 53 | 120 → 100 |

For each key, both two-round circuits ran in the same job with the same qubits and run settings. The changes raised raw recovery by **4.44** and **4.55 percentage points**, respectively. This is evidence that the combined oracle rewrite improved recovery on both tested keys. CZ count and depth changed together in these experiments. A separate rewrite saved four single-qubit R gates while keeping CZ count and depth fixed. Its two jobs gave inconclusive recovery gains.

We then repeated the comparison for all 16 keys at plaintext `0x6`, keeping each pair of circuits in the same Garnet job. Average raw recovery increased from **46.37% to 48.55%**, and **11 of 16 keys** improved. The specialized circuit used 53 CZ gates for every key. The four jobs each showed a positive average gain, although five individual keys had lower recovery.

A six-qubit version uses two scratch qubits to run the key checks in parallel. In a direct comparison across all 16 keys at plaintext `0x6`, it raised mean raw recovery from **52.64% to 57.01%**, with higher recovery on every key. Each pair ran in the same Garnet job, with a zero-round control for each layout. The six-qubit circuit used **46 CZ gates and depth 52**, compared with **53 CZ gates and depth 100** for the five-qubit circuit. This measures the benefit of the complete six-qubit design on its patch, which also changes one measured physical qubit.

## Gate noise limited the benefit of more rounds

Across a repeated eight-pair hardware sample, mean recovery rose from **5.74% at zero rounds** to **13.04% at two**. Fake Garnet gave **16.82%** at two rounds and peaked at one round in the full 256-pair simulation. An earlier live sweep for `0x6 → 0x7` peaked at **11.23% at two rounds** and stayed near the random-guess rate from rounds 3–10. These outcomes show why selecting a round count from the ideal curve alone can give too much circuit depth for noisy hardware.

Two rounds also worked best with the cheaper oracle for all three keys tested in a single Garnet job. Average raw recovery was **33.43% at one round**, **53.68% at two**, and **45.25% at three**. The third round added 26 CZ gates and 48 layers of compiled depth. It raised ideal recovery by 5.29 percentage points and lowered measured recovery by 8.43 points.

Absolute hardware performance also varied across jobs. For example, the same recorded 53-CZ baseline for `0xB` returned the key in **50.78%** of shots in one parity-order job and **32.81%** in another under the same calibration ID. The data do not identify the cause. The within-job comparisons provide a cleaner measure of each circuit change.

## Limited connectivity made noisy circuits more costly

Connectivity describes which physical qubits can interact directly. In the controlled simulation, both Garnet patch graphs produced circuits with more CZ gates and greater depth than all-to-all connectivity. At the modeled noise setting of 0.005 per CZ and 0.001 per one-qubit gate, two-round success fell from **51.51%** with all-to-all connectivity to **28.57%** and **27.49%** on the two patch graphs. With zero modeled gate noise the maps gave nearly the same success. The result isolates connectivity in that simulation. On hardware, changing placement also changes the physical qubits and couplers. [Connectivity runner](../src/connectivity_success_test.py)

## What mitigation changed

Readout correction estimates how often the final bit values were reported incorrectly. In the test with all 16 calibration states, the two-state and 16-state models differed by less than half a percentage point on each two-round circuit. Both gave an inconclusive gain for the four-R-gate rewrite. The pilot reports raw recovery alongside corrected estimates with bootstrap intervals that include calibration shot uncertainty. The gate-noise extrapolation pilot showed a modest gain in one of four conditions. [Readout code](../src/readout_mitigation.py)

For this toy cipher, reducing compiled oracle cost improved recovery in the matched hardware tests. Gate noise limited the useful round count, and constrained connectivity amplified that cost in the controlled simulation. The [README](../README.md) contains the run commands, more detailed comparisons, and links to the recorded results.

The saved CSVs, raw JSON counts, and plots are archived locally under `result/docs/`, which Git ignores.
