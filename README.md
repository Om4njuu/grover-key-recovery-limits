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

[`src/classical_search.py`](src/classical_search.py) tries the keys one at a time, from `0x0` to `0xF`. For each key, it XORs the key with the plaintext and looks up the result in the substitution table. If the result equals the entered ciphertext, it reports that key. With `0xF` and `0xE`, it reports `0x9`.

### Quantum oracle

[`src/quantum_oracle.py`](src/quantum_oracle.py) builds a reversible circuit for the same check. It computes the cipher result in temporary work qubits and flips the phase of a key if its result matches the ciphertext. It then reverses the computation, clearing the work qubits back to `|0000>`.

The ideal-simulator validation checks each of the 16 key inputs one at a time. It confirms that only matching keys get the phase flip and that the work qubits are cleared every time. For `0xF` and `0xE`, it reports that `0x9` is marked. The oracle marks a key; it does not by itself print or recover that key. Grover's algorithm uses the marked phase to increase the chance of measuring the matching key.

In short, the classical program searches and prints the answer. The quantum oracle checks and marks candidates so a Grover circuit can amplify the right one.

## Grover iteration sweep

Run `python grover_experiment.py` from the project root to compare exact ideal statevector probabilities with a local noisy simulation using IQM's `IQMFakeGarnet` backend. It asks for the same plaintext and ciphertext as the other scripts, then runs a targeted set of 0, 1, 3, 9, and 15 Grover iterations by default. These counts compare the unamplified baseline, short runs, and later ideal peaks. To omit the deeper circuits for a quicker noisy run, use `python grover_experiment.py --iterations 0 1 3 --shots 512`. The circuit is transpiled for Garnet's connectivity and native gates, then sampled with Garnet's device model. The output includes ideal success, raw and readout-mitigated success with uncertainty estimates, compiled depth, native `r` and `cz` gate counts, and the physical qubits selected for each circuit.

The implementation is split into focused files: [`src/grover_circuit.py`](src/grover_circuit.py) builds the key-superposition, oracle/diffuser circuit and computes ideal success; [`src/readout_mitigation.py`](src/readout_mitigation.py) handles calibration circuits, readout correction, and bootstrap uncertainty; [`src/fake_backend_runner.py`](src/fake_backend_runner.py) runs the Fake Garnet noise model through Aer with the simulator seed explicitly applied; [`grover_experiment.py`](grover_experiment.py) handles command-line options, compilation, simulation, and printed results. The seed helper is needed because the installed IQM fake-backend `run()` method forwards the shot count but drops `seed_simulator`.

For unattended multi-seed runs, use [`grover_batch_experiment.py`](grover_batch_experiment.py). It compiles the chosen circuits once, runs each seed without prompts, checkpoints completed results, and writes a per-seed CSV plus a mean/uncertainty summary CSV. For example, from the project root:

```powershell
python grover_batch_experiment.py --seeds 1-100 --iterations 0 1 3 --shots 512 --compare-layouts
```

By default this writes `docs/grover_batch_results.csv` and `docs/grover_batch_summary.csv`. If the run is interrupted, repeat the same command with `--resume`; completed seeds are skipped. The default bootstrap uses 200 resamples per row. You can lower the computation time with `--bootstrap-resamples 50`, but keep that value the same when resuming. Change one setting at a time; resuming requires the same plaintext, ciphertext, iterations, shots, layout setting, and bootstrap count. The runner stops at the first failed seed after recording it in `docs/grover_batch_results_errors.csv`, so a systemic failure does not consume the rest of the batch.

Readout mitigation calibrates the four measured key bits with `|0000>` and `|1111>` circuits on each selected physical layout, then inverts the resulting assignment matrix. It assumes independent readout errors across key bits. This corrects measurement errors only; gate errors in the Grover circuit remain. Raw success uses a binomial standard error. Mitigated uncertainty is estimated by bootstrapping both the algorithm counts and calibration counts 200 times. Calibration circuits use the same number of shots as each Grover circuit, so include their shots when reporting the experiment's total sampling cost.

You can choose any nonnegative counts with `--iterations`, for example `python grover_experiment.py --iterations 0 1 3 9 15 --shots 512`. Use `--seed N` to change the random shots; the transpiler seed stays fixed at 7 so layout selection stays controlled. The older `--max-iterations N` option remains available and runs every count from 0 through N. This uses a local IQM device-model simulation, not an IBM backend or an IQM hardware run. Real Garnet hardware execution is deferred until access is available.

To compare layouts fairly, run `python grover_experiment.py --iterations 0 1 3 --shots 512 --compare-layouts --seed 1`. It reports automatic placement and a shared initial placement side by side. The shared starting placement comes from the automatic one-iteration circuit (or the first nonzero count if 1 is not included). Routing can still move qubits during the circuit, so final mappings may differ; the output shows those mappings. Repeating with seeds 1–15 changes the sampled shots while keeping iteration counts, shots, and transpiler seed (7) fixed.

### Previous results across 15 simulator runs

These runs were collected before the seed-forwarding fix above. The backend ignored `seed_simulator`, so they are 15 separate random runs, not reproducible runs controlled by seed values 1–15. The averages still summarize those 15 samples, but rerun the sweep with the fixed runner before using seed-specific comparisons. For the default pair (`0x6`, `0x7`), automatic and fixed-start layouts were compared at 512 shots per circuit. The fixed layout uses the same initial physical-qubit placement for each iteration count; the transpiler may route qubits differently as the circuit runs. The table shows mean success across the 15 runs and standard error (SE). Uncertainty is in percentage points (pp).

| Iterations | Ideal | Auto raw success | Fixed raw success | Auto CZ | Fixed CZ |
|---:|---:|---:|---:|---:|---:|
| 0 | 6.25% | 6.37% ± 0.22 pp | 6.44% ± 0.30 pp | 0 | 0 |
| 1 | 47.27% | 19.27% ± 0.36 pp | 18.93% ± 0.37 pp | 85 | 85 |
| 3 | 96.13% | 9.39% ± 0.35 pp | 11.86% ± 0.36 pp | 309 | 282 |
| 9 | 99.22% | 6.08% ± 0.27 pp | 6.39% ± 0.26 pp | 930 | 927 |
| 15 | 99.96% | 6.37% ± 0.25 pp | 5.95% ± 0.24 pp | 1608 | 1611 |

One Grover iteration gave the highest average noisy success in both layout conditions, about 19%. The ideal probability at 15 iterations is almost 100%, but the compiled circuit has roughly 1,600 CZ gates and noisy success is near the 6.25% random-guess baseline. At three iterations, the fixed-start layout averaged 11.86% versus 9.39% for automatic placement, used 27 fewer CZ gates, and had higher raw success in 13 of 15 seeds. This suggests placement can affect performance for this circuit, though the size of the benefit varies by seed.

Readout mitigation modestly improved the seed-averaged one-iteration estimate: 19.27% to 20.73% for automatic placement and 18.93% to 20.35% for fixed-start placement. It corrects readout errors only, so gate errors remain and the improvement does not bring noisy results close to the ideal probabilities. The S-box is implemented as one Toffoli and two CNOT gates; this keeps the three-iteration circuit to about 300 CZ gates, compared with more than 1,300 in the earlier implementation. These are local IQM Fake Garnet simulations, not live hardware results.

### Latest reproducible spot-check: seed 14

After fixing seed forwarding, this run used simulator seed 14, calibration seed 10014, transpiler seed 7, and 512 shots. It tests iterations 0, 1, and 3 only; it is not a full sweep.

| Iterations | Layout | Ideal | Raw success +/- SE | Mitigated +/- bootstrap SE | Depth | r | CZ |
|---:|:---|---:|---:|---:|---:|---:|---:|
| 0 | auto | 6.25% | 7.23% +/- 1.14 pp | 7.37% +/- 1.25 pp | 2 | 4 | 0 |
| 1 | auto | 47.27% | **21.88% +/- 1.83 pp** | **23.90% +/- 2.15 pp** | 142 | 135 | 85 |
| 3 | auto | 96.13% | 8.98% +/- 1.26 pp | 9.09% +/- 1.41 pp | 464 | 485 | 309 |
| 0 | fixed | 6.25% | 6.45% +/- 1.09 pp | 6.48% +/- 1.28 pp | 2 | 4 | 0 |
| 1 | fixed | 47.27% | 17.58% +/- 1.68 pp | 18.82% +/- 1.87 pp | 140 | 137 | 85 |
| 3 | fixed | 96.13% | 8.98% +/- 1.26 pp | 9.22% +/- 1.50 pp | 456 | 430 | 282 |

Among the controlled spot-checks completed so far, the highest raw success is seed 14, one iteration, automatic layout: **21.88%**. The readout-corrected estimate is **23.90%**. These are results from one 512-shot run, not an average across seeds; rerun the full iteration sweep before making a final overall claim.

See the [15-seed comparison graph](docs/grover_15_seed_comparison.png) and [summary data](docs/grover_15_seed_summary.csv) for the plotted values and uncertainty estimates.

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
6. **Finish the corrected Fake Garnet comparison.** Repeat the chosen seeds and iteration counts after the seed-forwarding fix. Compare averages and uncertainty for auto and fixed layouts; keep this as the stable baseline.
7. **Prepare a real Garnet pilot, if access is granted.** Use the actual backend target to re-transpile the circuits, inspect the native gates, qubit mapping, and depth, then run only a small pilot first. Fake Garnet mappings and gate counts are not guaranteed to match the live device.
8. **Expand the hardware study only after the pilot works.** Start with iteration 0 and 1 at 512 shots per circuit. If submission, measurement order, and results look sensible and budget allows, add iteration 3; then compare layouts and increase shots for the final measurements.
9. **Analyze and present results.** Keep Fake Garnet and live-hardware results separate. Compare ideal, noisy-model, and hardware success with circuit resources and uncertainties, and state what the toy experiment can and cannot show.

### When and how to move from Fake Garnet to real hardware

Do the hardware work **after** the corrected seed sweep establishes a reproducible simulation baseline and **before** writing final conclusions. First confirm access to a real IQM Garnet backend and its current calibration set. The current experiment runner explicitly constructs `IQMFakeGarnet` and uses a local Aer noise model, so hardware execution needs a separate backend connection and a hardware-safe run path; changing only the backend name is not enough.

For the first pilot, use one layout condition and compare iteration 0 (baseline) with iteration 1 (the strongest current ideal/noisy compromise). Begin at 512 shots per circuit. Check that the submitted circuit is accepted, the four key bits are interpreted in the expected order, and the measured baseline and Grover result are returned. Then add iteration 3 if the pilot succeeds and the hardware budget allows. Collect readout-calibration circuits for every distinct physical key layout used; the project currently uses `|0000>` and `|1111>` for each layout. Only after that pilot should the full auto-versus-fixed layout study or larger shot counts be scheduled.

The current full comparison (`--iterations 0 1 3 --compare-layouts`) contains 6 Grover circuits. Based on the layouts shown in the latest run, it needs 10 calibration circuits (two for each of five distinct key layouts), or 16 circuits total at 512 shots each. The current program groups these as four submissions with 3, 3, 6, and 4 circuits. IQM supports circuit batches with a shared shot count, but actual job limits and access depend on the service/account; confirm those before submission. See the [IQM Qiskit hardware and batch execution guide](https://docs.iqm.tech/iqm-client/user_guide_qiskit.html).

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

The toy cipher and known pair are specified in [`docs/toy-cipher-spec.md`](docs/toy-cipher-spec.md). The interactive classical exhaustive-search baseline is implemented in [`src/classical_search.py`](src/classical_search.py): enter a 4-bit plaintext and its ciphertext in hexadecimal (`0`-`F`), or press Enter to use the example pair (`0x6`, `0x7`). It tries all 16 keys and reports the matching key. The reversible Qiskit phase oracle is implemented in [`src/quantum_oracle.py`](src/quantum_oracle.py); run `python -m src.quantum_oracle` from the project root to validate all 16 key inputs in Qiskit's exact local statevector simulator. Grover's circuit builder and readout mitigation helpers are in [`src/grover_circuit.py`](src/grover_circuit.py) and [`src/readout_mitigation.py`](src/readout_mitigation.py); [`grover_experiment.py`](grover_experiment.py) is the command-line runner. Live IQM hardware execution is deferred until access is available. The course project outline in `docs/` provides project prompts, but does not establish a grading rubric or fixed report format; confirm applicable deliverables with the course staff.
