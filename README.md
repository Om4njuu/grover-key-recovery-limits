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

## Optional IQM Garnet hardware pilot

The batch study used Fake Garnet, not the physical device. To make a small real-device comparison, `grover_hardware_pilot.py` compiles the example pair `0x6 -> 0x7` at zero and one Grover iterations, holds the same four physical key qubits for both circuits, and prepares `|0000>` and `|1111>` readout calibration circuits. It follows the Resonance setup in [the example notebook](docs/qiskit_sample_notebook.ipynb). The pair's matching key is `0xB`.

The first command only connects and compiles; it does not queue a job:

```powershell
python -m pip install -U "iqm-client[qiskit]" matplotlib
$env:IQM_RESONANCE_TOKEN = "your-token"
python grover_hardware_pilot.py
```

After reviewing the printed backend, placement, depths, and shot estimate, submit the pilot explicitly:

```powershell
python grover_hardware_pilot.py --submit
```

It submits four circuits at 512 shots each (2,048 shots total, including calibration) and writes raw and readout-mitigated success, a CSV, and the standard experiment plot under `docs/hardware_pilot/`. Pass `--use-timeslot` only when running in a booked Resonance timeslot. The Resonance token is read from `IQM_RESONANCE_TOKEN` or prompted securely; do not put it in source code.

The all-pairs seed 1–100 study found one Grover iteration strongest among 0, 1, and 3 for every pair on Fake Garnet. This pilot checks whether the expected one-round improvement over the 6.25% guessing baseline appears on physical Garnet for the project's representative cipher pair. Simulator seeds do not transfer to hardware: device jobs are sampled measurements subject to current calibration and drift. Treat this as a first hardware check, then repeat at higher shots or on another day if the result is promising; it is not a hardware-wide conclusion or a full 256-pair replication.

Each experiment automatically saves a success-by-iteration plot as PNG and SVG. The interactive runner defaults to `docs/`; the batch runner defaults to the detailed CSV's folder. With `--compare-layouts`, a fixed-versus-auto plot is also saved. Use `--plot-dir PATH` to choose another folder. Matplotlib is required for plots; install it with `python -m pip install matplotlib` if it is missing.

### Run a batch of seeds

The batch runner saves detailed per-seed results and summary CSVs, checkpointing as it goes. Example:

```powershell
python grover_batch_experiment.py --seeds 1-100 --iterations 0 1 3 --shots 512 --compare-layouts
```

To resume an interrupted run, repeat the same command with `--resume`. Keep the plaintext, ciphertext, iterations, shots, layout setting, and bootstrap count unchanged when resuming. Use `--output` and `--summary-output` to choose different CSV paths. After the run completes, plots are refreshed from the full detailed CSV; by default they are saved next to it. Use `--plot-dir docs` to save them in `docs/` instead.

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

The completed Fake Garnet sweep covers all 256 plaintext/ciphertext pairs, 100 simulator seeds per pair, 512 shots per circuit, and 0, 1, or 3 Grover iterations in both layouts. Each pair has one matching key. The table shows raw success averaged over all pairs and seeds; values are percentages.

| Iterations | Ideal | Auto raw | Fixed raw | CZ gates, auto/fixed |
|---:|---:|---:|---:|---:|
| 0 | 6.25% | 6.25% | 6.25% | 0 / 0 |
| 1 | 47.27% | **18.80%** | **19.80%** | 85 / 85 |
| 3 | 96.13% | 9.04% | 11.19% | 309 / 282 |

One iteration beat both zero and three iterations for every pair. Three iterations still beat random guessing, but success fell from the one-iteration result as the circuits became much larger. Fixed placement averaged 0.99 percentage points higher at one iteration and 2.14 points higher at three; it performed better for 183/256 pairs at one iteration and 243/256 pairs at three. The result depends on the pair, so fixed placement is not a guaranteed winner for every case.

The ideal probabilities and compiled depth/gate counts are the same across pairs. Differences in noisy success therefore reflect the pair-dependent circuit operations and their interaction with the noise model and shot sampling, rather than a pair receiving a larger circuit. Readout correction raises the all-pair one-iteration means to 20.30% (auto) and 21.34% (fixed); gate errors remain.

These are local Fake Garnet simulations, not live-device results. The sweep tests every input/target pair for this one toy cipher; it does not test 256 cipher designs. See the [detailed results](docs/results_all_pairs.csv) and [pair summaries](docs/summary_all_pairs.csv).

Figures: [success by iteration](docs/all_pairs_success_by_iteration.png) and [fixed-versus-auto placement across pairs](docs/all_pairs_fixed_vs_auto_by_pair.png).

## Conclusion and limitations

For the tested iteration counts, ideal success rose from 6.25% at zero rounds to 47.27% at one and 96.13% at three. In the noisy model, one round improved success to about 19-20%; three rounds fell to about 9-11%. More rounds raised the ideal probability, while the much larger three-round circuits lowered noisy success relative to one round. One round performed best **among 0, 1, and 3 rounds tested**.

Fixed-start placement had higher average noisy success than auto placement for one and three rounds, especially at three rounds, but auto still performed better for some pairs. Placement matters in this simulation; fixed placement is not a universal winner.

These conclusions are limited to this experiment:

- The cipher has a 4-bit key and one fixed S-box. Testing 256 plaintext/ciphertext pairs tests 256 inputs to this cipher, not 256 different ciphers. Each pair has one matching key in a 16-key search.
- Noisy results come from the local IQM Fake Garnet model. No live hardware was run, so the results do not establish performance on a real IQM device or on AES.
- The full all-pairs sweep tested only 0, 1, and 3 Grover iterations, with 100 simulator seeds and 512 shots per circuit. It does not show which iteration count is best outside that tested set.
- Readout mitigation corrects estimated measurement errors under an independent-bit assumption. It does not remove gate errors.

## Code map

| File | Purpose |
|---|---|
| `src/classical_search.py` | Toy cipher and classical exhaustive search. |
| `src/quantum_oracle.py` | Reversible cipher check, phase marking, uncomputation, and oracle validation. |
| `src/grover_circuit.py` | Key superposition, oracle/diffuser circuit, and ideal success calculation. |
| `src/readout_mitigation.py` | Readout calibration, correction, and uncertainty estimates. |
| `src/experiment_plots.py` | Generates success and layout-comparison plots from experiment results. |
| `src/fake_backend_runner.py` | Runs Fake Garnet's noise model with simulator seeds forwarded to Aer. |
| `grover_experiment.py` | Interactive single-run experiment. |
| `grover_batch_experiment.py` | Multi-seed and all-pairs experiments with CSV output and resume support. |
| `grover_hardware_pilot.py` | Optional, explicitly submitted IQM Garnet pilot. |

## Scope and next steps

The simulator study uses an ideal statevector for algorithm checks and a local Fake Garnet model for noisy results. The optional pilot recompiles for live IQM Garnet and keeps hardware data separate from simulator results. Hardware submission requires the explicit `--submit` flag.

The toy key space has only 16 candidates and can be solved algebraically. It demonstrates reversible oracle construction and the effect of noise and circuit cost; it does not demonstrate a practical cryptographic speedup.

## References

- Lov K. Grover, [A Fast Quantum Mechanical Algorithm for Database Search](https://arxiv.org/abs/quant-ph/9605043), 1996.
- Ronald de Wolf, [Quantum Computing: Lecture Notes](https://arxiv.org/abs/1907.09415), Chapter 7, “Grover's Search Algorithm.” The local copy is [docs/Grover Search.pdf](docs/Grover%20Search.pdf).
- Markus Grassl et al., [Applying Grover's algorithm to AES: quantum resource estimates](https://arxiv.org/abs/1512.04965), 2015.
- Samuel Jaques et al., [Implementing Grover oracles for quantum key search on AES and LowMC](https://arxiv.org/abs/1910.01700), 2019.
