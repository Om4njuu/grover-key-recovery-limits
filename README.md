# The Practical Limits of Grover's Algorithm for Cryptographic Key Recovery on Near-Term Quantum Hardware

## Project overview

This project will investigate how circuit depth, gate noise, and hardware connectivity affect Grover's algorithm when it is used to recover a key from a small toy cipher.

Grover's algorithm reduces the number of oracle queries needed for unstructured search from order \(N\) to order $\sqrt{N}$. That query advantage does not by itself establish a practical cryptographic attack: each oracle query must reversibly evaluate the cipher, compare its output with a known plaintext-ciphertext pair, mark matching keys, and uncompute temporary values. Repeating this circuit can make depth and noise important constraints. 

The project is a controlled demonstration and resource study. It will not claim to break a real-world cipher or to establish a practical attack on AES.

## Research question

**How do oracle circuit cost, gate noise, and hardware connectivity affect Grover's success probability for toy-cipher key recovery?**

## Goals

- Implement classical exhaustive key search for a small, fully specified toy cipher.
- Construct a reversible key-checking oracle for a known plaintext-ciphertext pair.
- Implement Grover iterations and verify the circuit in an ideal simulator.
- Compare ideal simulation, noisy simulation, and real quantum hardware when access is available.
- Measure how success probability changes with Grover iteration count and compiled circuit cost.
- Document the limitations of extrapolating from a toy cipher to real cryptography.

## Experimental design

Given a plaintext \(P\), ciphertext \(C\), and encryption function \(E_k\), the oracle marks a candidate key when

\[
E_k(P) = C.
\]

Grover's algorithm repeatedly applies this oracle and an amplitude-amplification step to increase the probability of measuring a marked key. The toy cipher, key size, and test pair will be chosen so the complete reversible oracle fits the available simulator and, if possible, hardware circuit limits.

### Execution levels

1. **Ideal simulation:** Validate the oracle and compare measured success probabilities with the ideal Grover prediction.
2. **Noisy simulation:** Add a device-inspired noise model and measure the impact of circuit errors.
3. **Quantum hardware (if accessible):** Run the smallest useful circuits and compare hardware results with both simulation levels.

### Measurements

- Probability of measuring the correct key.
- Key measurement counts or histograms.
- Number of qubits used.
- Compiled circuit depth.
- Two-qubit gate count (and total gate count where useful).
- Number of shots and, for hardware runs, backend and run conditions.

The classical exhaustive-search implementation will provide a correctness baseline. Classical and quantum query counts will be reported separately from compiled circuit cost; they are different measures and should not be presented as direct wall-clock comparisons.

## How the classical search and quantum oracle work

Both programs take a plaintext and its matching ciphertext as 4-bit hexadecimal values (`0` to `F`). Press Enter at both prompts to use the example pair, plaintext `0x6` and ciphertext `0x7`. For example, the pair plaintext `0xF` and ciphertext `0xE` has matching key `0x9`:

```text
Plaintext 0xF = 1111
Key       0x9 = 1001
                ---- XOR
Result          0110 = 0x6
S(0x6) = 0xE
```

XOR compares the bits in the same position: equal bits give `0`, and different bits give `1`. The substitution table then changes `0x6` into `0xE`.

### Classical search

[`classical_search.py`](classical_search.py) tries the keys one at a time, from `0x0` to `0xF`. For each key, it XORs the key with the plaintext and looks up the result in the substitution table. If the result equals the entered ciphertext, it reports that key. With `0xF` and `0xE`, it reports `0x9`.

### Quantum oracle

[`quantum_oracle.py`](quantum_oracle.py) builds a reversible circuit for the same check. It computes the cipher result in temporary work qubits and flips the phase of a key if its result matches the ciphertext. It then reverses the computation, clearing the work qubits back to `|0000>`.

The current ideal-simulator validation checks each of the 16 key inputs one at a time. It confirms that only matching keys get the phase flip and that the work qubits are cleared every time. For `0xF` and `0xE`, it reports that `0x9` is marked. The oracle marks a key; it does not by itself print or recover that key. Grover's algorithm uses the marked phase to increase the chance of measuring the matching key.

In short, the classical program searches and prints the answer. The quantum oracle checks and marks candidates so a Grover circuit can amplify the right one.

## Grover iteration sweep

Run `python grover_experiment.py` to compare exact ideal statevector probabilities with a local noisy simulation using IQM's `IQMFakeGarnet` backend. It asks for the same plaintext and ciphertext as the other scripts, then sweeps Grover iteration counts from 0 through 4 by default. The circuit is transpiled for Garnet's connectivity and native gates, then sampled with Garnet's device model. The output includes ideal success probability, Garnet-model measured success rate, compiled depth, native `r` and `cz` gate counts, and the physical qubits selected for each circuit.

For a shorter run, use `python grover_experiment.py --max-iterations 1 --shots 128`. This uses a local IQM device-model simulation, not an IBM backend or an IQM hardware run. Real Garnet hardware execution is deferred until access is available.

For the default pair (`0x6`, `0x7`), a run with 512 shots and simulator seed 7 gave:

| Grover iterations | Ideal success | Garnet-model success | Compiled depth | `r` gates | `cz` gates |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.0625 | 0.0742 | 2 | 4 | 0 |
| 1 | 0.4727 | 0.1797 | 135 | 138 | 88 |
| 2 | 0.9084 | 0.1602 | 317 | 297 | 191 |
| 3 | 0.9613 | 0.0879 | 450 | 467 | 300 |
| 4 | 0.5817 | 0.0664 | 608 | 642 | 412 |

The ideal probability peaks at three iterations, as expected for 16 keys with one match. In this noisy model, one iteration gave the best observed success in this run; later rounds add enough gate errors to reduce it. The S-box is implemented as one Toffoli and two CNOT gates, reducing the three-iteration circuit from more than 1,300 CZ gates to about 300. These results are for IQM's simulated Garnet device model, not the live processor; the model's error profile is representative and does not track live calibration changes.

### Links to Tutorials 1–5

- **T1 (circuits, statevectors, and sampling):** The project builds Qiskit circuits, checks the oracle with an exact `Statevector`, and estimates measured success from repeated shots.
- **T2 (noisy simulation):** The project compares an ideal result with noisy sampled results and records compiled gate counts. Its noisy run uses IQM's Garnet device model instead of T2's generic depolarizing example.
- **T3 (Hamiltonians and Trotter simulation):** Not used directly; this project searches keys rather than simulating Hamiltonian evolution.
- **T4 (VQE):** Not used directly; this project does not use a variational ansatz or classical optimizer.
- **T5 (IQM Garnet and error mitigation):** The project now follows T5's `IQMFakeGarnet`, backend-aware `transpile`, native-gate counting, and backend `run` workflow. Readout mitigation, zero-noise extrapolation, and hardware execution are not implemented yet.

## Planned figures

- **Correct-key probability vs. Grover iterations**, comparing ideal simulation, noisy simulation, and hardware where available.
- **Correct-key probability vs. compiled circuit depth** or two-qubit gate count.
- **Measurement histograms** showing the distribution over candidate keys.
- **Circuit diagram** illustrating key preparation, cipher evaluation, comparison and phase marking, uncomputation, and diffusion.
- **Resource summary table** with qubits, depth, gate counts, shots, and correct-key probability for each run.

## Tools

The intended implementation framework is Qiskit. Use an ideal local simulator for correctness, a noisy simulator or fake backend for hardware-like testing, and a real backend only if access is available. Record software versions, simulator/backend configuration, transpiler settings, and random seeds where applicable so results can be reproduced.

## Work plan

1. **Read the project outline and finalize scope.** Confirm the required deliverables, then choose the toy cipher, key size, and evaluation limits.
2. **Specify the toy cipher.** Define its key and block sizes, round structure, and test plaintext-ciphertext pair. Verify the pair classically.
3. **Build the classical baseline.** Exhaustively search the toy key space and confirm the expected key is recovered.
4. **Build and validate the quantum oracle.** Check that exactly the intended candidate key or keys are marked; verify reversible computation and uncomputation.
5. **Run ideal Grover simulations.** Sweep iteration counts and compare observed probabilities with theoretical predictions.
6. **Add noise and hardware constraints.** Transpile for a representative device target, collect circuit resources, then test noisy simulation and hardware if available.
7. **Analyze and present results.** Generate the figures, explain the practical limits observed, and clearly state what the toy experiment does and does not show.

## Expected final achievement

A reproducible project that demonstrates recovery of a toy cipher key with Grover's algorithm and quantifies how circuit size, depth, noise, and hardware constraints affect the success probability. The final report or presentation will include the implementation, experimental method, resource measurements, figures, and a discussion of limitations.

## Scope and limitations

- The key space and cipher are intentionally small for demonstration.
- A toy-cipher result is not evidence that AES or another deployed cipher can be practically attacked.
- Grover's quadratic improvement concerns oracle queries; the reversible oracle's gate and depth costs must also be considered.
- Hardware results are subject to device noise, connectivity, calibration, and shot limits.
- If real hardware is unavailable, results must be described as simulator or hardware-inspired results rather than hardware execution.

## Background and references

- Lov K. Grover, [A Fast Quantum Mechanical Algorithm for Database Search](https://arxiv.org/abs/quant-ph/9605043), 1996.
- NIST, [Post-Quantum Cryptography FAQ](https://csrc.nist.gov/Projects/Post-Quantum-Cryptography/faqs) — discusses Grover's search advantage and practical considerations such as parallelization.
- Markus Grassl et al., [Applying Grover's algorithm to AES: quantum resource estimates](https://arxiv.org/abs/1512.04965), 2015.
- Samuel Jaques et al., [Implementing Grover oracles for quantum key search on AES and LowMC](https://arxiv.org/abs/1910.01700), 2019 — studies oracle depth and resource tradeoffs.
- Qiskit documentation, [compiler reference](https://quantum.cloud.ibm.com/docs/en/api/qiskit/compiler) and [local simulator guide](https://quantum.cloud.ibm.com/docs/en/guides/local-simulators). These describe the Qiskit software used with the IQM backend; they do not imply IBM hardware execution.

## Status

The toy cipher and known pair are specified in [`Docs/toy-cipher-spec.md`](Docs/toy-cipher-spec.md). The interactive classical exhaustive-search baseline is implemented in [`classical_search.py`](classical_search.py): enter a 4-bit plaintext and its ciphertext in hexadecimal (`0`-`F`), or press Enter to use the example pair (`0x6`, `0x7`). It tries all 16 keys and reports the matching key. The reversible Qiskit phase oracle is implemented in [`quantum_oracle.py`](quantum_oracle.py); it accepts the same plaintext and ciphertext inputs and defaults. Run `python quantum_oracle.py` to validate all 16 key inputs in Qiskit's exact local statevector simulator. The ideal and IQM Fake Garnet iteration sweep is implemented in [`grover_experiment.py`](grover_experiment.py); live IQM hardware execution is deferred until access is available. The course project outline in `Docs/` provides project prompts, but does not establish a grading rubric or fixed report format; confirm applicable deliverables with the course staff.
