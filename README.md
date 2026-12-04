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

### Run a batch of seeds

The batch runner saves detailed per-seed results and summary CSVs, checkpointing as it goes. Example:

```powershell
python grover_batch_experiment.py --seeds 1-100 --iterations 0 1 3 --shots 512 --compare-layouts
```

To resume an interrupted run, repeat the same command with `--resume`. Keep the plaintext, ciphertext, iterations, shots, layout setting, and bootstrap count unchanged when resuming. Use `--output` and `--summary-output` to choose different CSV paths.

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

The table gives raw success averaged over 200 simulator seeds, with 512 shots per circuit, for two plaintext/ciphertext pairs. Values are percentages.

| Pair | Layout | 0 iterations | 1 iteration | 3 iterations |
|---|---|---:|---:|---:|
| `0x6 → 0x7` | Auto | 6.17% | **18.74%** | 8.58% |
|  | Fixed | 6.22% | 16.52% | 10.00% |
| `0x6 → 0x8` | Auto | 6.32% | 18.81% | 8.41% |
|  | Fixed | 6.22% | **21.15%** | 11.12% |

One iteration gave the highest noisy success for both pairs. Three iterations still beat the random-guess baseline, but not the one-iteration result. Which layout performed better depended on the pair. These are Fake Garnet simulations, not live-device results. A wider all-pairs sweep is in progress; its findings should be added here after coverage and seed counts are checked.

## Code map

| File | Purpose |
|---|---|
| `src/classical_search.py` | Toy cipher and classical exhaustive search. |
| `src/quantum_oracle.py` | Reversible cipher check, phase marking, uncomputation, and oracle validation. |
| `src/grover_circuit.py` | Key superposition, oracle/diffuser circuit, and ideal success calculation. |
| `src/readout_mitigation.py` | Readout calibration, correction, and uncertainty estimates. |
| `src/fake_backend_runner.py` | Runs Fake Garnet's noise model with simulator seeds forwarded to Aer. |
| `grover_experiment.py` | Interactive single-run experiment. |
| `grover_batch_experiment.py` | Multi-seed and all-pairs experiments with CSV output and resume support. |

## Scope and next steps

The current implementation uses an ideal statevector for algorithm checks and a local Fake Garnet model for noisy results. It does not submit jobs to IQM hardware. If hardware access becomes available, first recompile for the live backend and run a small pilot with iteration 0 and 1, one layout, and readout calibration. Keep hardware results separate from simulator results.

The toy key space has only 16 candidates and can be solved algebraically. It demonstrates reversible oracle construction and the effect of noise and circuit cost; it does not demonstrate a practical cryptographic speedup.

## References

- Lov K. Grover, [A Fast Quantum Mechanical Algorithm for Database Search](https://arxiv.org/abs/quant-ph/9605043), 1996.
- Ronald de Wolf, [Quantum Computing: Lecture Notes](https://arxiv.org/abs/1907.09415), Chapter 7, “Grover's Search Algorithm.” The local copy is [docs/Grover Search.pdf](docs/Grover%20Search.pdf).
- Markus Grassl et al., [Applying Grover's algorithm to AES: quantum resource estimates](https://arxiv.org/abs/1512.04965), 2015.
- Samuel Jaques et al., [Implementing Grover oracles for quantum key search on AES and LowMC](https://arxiv.org/abs/1910.01700), 2019.
