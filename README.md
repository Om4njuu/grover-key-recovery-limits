# The Practical Limits of Grover's Algorithm for Cryptographic Key Recovery on Near-Term Quantum Hardware

## Project overview

This project will investigate how circuit depth, gate noise, and hardware connectivity affect Grover's algorithm when it is used to recover a key from a small toy cipher.

Grover's algorithm reduces the number of oracle queries needed for unstructured search from order \(N\) to order \(\sqrt{N}\). That query advantage does not by itself establish a practical cryptographic attack: each oracle query must reversibly evaluate the cipher, compare its output with a known plaintext-ciphertext pair, mark matching keys, and uncompute temporary values. Repeating this circuit can make depth and noise important constraints.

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
- IBM Quantum, [Qiskit compiler documentation](https://quantum.cloud.ibm.com/docs/en/api/qiskit/compiler) and [local simulator guide](https://quantum.cloud.ibm.com/docs/en/guides/local-simulators).

## Status

The toy cipher and known pair are specified in [`Docs/toy-cipher-spec.md`](Docs/toy-cipher-spec.md). The interactive classical exhaustive-search baseline is implemented in [`classical_search.py`](classical_search.py): enter a 4-bit plaintext and its ciphertext in hexadecimal (`0`-`F`), or press Enter to use the example pair (`0x6`, `0x7`). It tries all 16 keys and reports the matching key. The course project outline in `Docs/` provides project prompts, but does not establish a grading rubric or fixed report format; confirm applicable deliverables with the course staff.
