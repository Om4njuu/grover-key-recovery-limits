# Grover Key-Recovery Limits

## Project

We test whether Grover's quantum search can find a key for a tiny 4-bit cipher, and how circuit size, gate errors, and qubit connections change its chance of success. We compare a perfect calculation, a Garnet noise simulator, and a limited set of runs on IQM Garnet hardware.

**Research question:** How do the work in Grover's key-checking circuit, gate noise, and qubit connectivity affect key-recovery success?

A plain-language explanation is in [project_explained.md](Docs/project_explained.md). This is a teaching study with 16 possible keys, not an attack on AES or a practical cipher.

The cipher is `E_K(P) = S(P XOR K)`. For our example, `0x6 XOR 0xB = 0xD` and `S(0xD) = 0x7`, so the matching key for `0x6 -> 0x7` is `0xB`. The quantum circuit uses 4 key qubits and 4 temporary work qubits.

## Run the project

From the repository root:

```powershell
python -m src.classical_search
python -m src.quantum_oracle
python grover_experiment.py --iterations 0 1 3 --shots 512 --compare-layouts --seed 1
```

The classical program checks all 16 keys; the oracle program verifies the reversible key checker; the experiment compares ideal and Fake Garnet results. A small multi-seed local batch can be run with:

```powershell
python -m src.grover_batch_experiment --seeds 1-5 --iterations 0 1 3 --shots 512 --compare-layouts
```

Live hardware jobs require IQM Resonance access. `grover_hardware_pilot.py` previews a job by default; add `--submit` only when you intend to queue it. Never put an access token in source code.

## Main results

For the same reproducible sample of eight plaintext/ciphertext pairs, Fake Garnet averages 20 simulator seeds. Live Garnet reports the mean across two jobs on those eight pairs. Success is the fraction of measurements that return the matching key.

| Grover rounds | Ideal | Fake Garnet | Live Garnet |
|---:|---:|---:|---:|
| 0 | 6.25% | 6.19% | 5.74% |
| 1 | 47.27% | 18.48% | 6.99% |
| 2 | 90.84% | 16.82% | 13.04% |

Two rounds beat zero rounds in all 16 pair-and-job comparisons in the repeated hardware sample. This supports a two-round improvement for these pairs under the calibration used; it does not establish a universal best round count. Fake Garnet predicted much higher success than live hardware and slightly favored one round instead.

A separate live run tested `0x6 -> 0x7` from 0 to 10 rounds. Its highest measured success was at two rounds: 11.23% (230 correct results out of 2,048). From rounds 3 to 10, success stayed near the 6.25% random-guess level, while the largest circuit reached depth 1,542 and 979 CZ gates. The 0-10 run covers only one pair and one calibration snapshot.

The all-pairs Fake Garnet study tested all 256 plaintext/ciphertext pairs of this same cipher, using 20 simulator seeds and 512 shots. One round had the best average noisy success from 0 to 5 rounds; ideal success first peaks at three rounds. More rounds increase circuit cost, and noise limits their benefit. See the [detailed results](docs/all_pairs_0_5_results.csv), [summary](docs/all_pairs_0_5_summary.csv), and [success plot](docs/all_pairs_0_5_success_by_iteration.png).

## Connectivity test

Connectivity means which pairs of physical qubits have a direct two-qubit link. When required operations do not fit those links, the compiler may need more gates or a longer circuit. More gates create more chances for error.

We compared the same eight-pair circuits under all-to-all connections and the connection graphs of two Garnet patches. Each condition used 4,096 shots and three simulator seeds. The table shows the change in success (Garnet patch minus all-to-all), in percentage points. For `p2=0`, we also set one-qubit noise `p1=0`; other rows use `p1=0.001`. These are simulated noise settings, not measured Garnet error rates.

| CZ noise (`p2`) | 1 round: higher / lower patch | 2 rounds: higher / lower patch |
|---:|---:|---:|
| 0 (no noise) | +0.17 / -0.16 pp | +0.08 / +0.07 pp |
| 0.0025 | -7.33 / -7.21 pp | -19.78 / -20.98 pp |
| 0.005 | -9.61 / -9.44 pp | -22.93 / -24.02 pp |
| 0.01 | -11.79 / -11.38 pp | -21.37 / -22.12 pp |

With no noise, success is effectively the same for both maps. At all three nonzero noise settings, the constrained maps have lower success on both patches. They also use more CZ gates and have greater depth. This supports a connectivity effect for this compiler setup, the two tested patches, and these noise settings. It does not establish a universal effect or isolate connectivity on live Garnet. An earlier IQM-specific compile check found no added CZ gates; it used a different compilation path, so we report it separately. The live hardware placement comparison also changes physical qubits, couplers, and compiler results, so it cannot isolate connectivity's effect on hardware success.

Results: [original higher/lower-patch CSVs](docs/connectivity_success_higher.csv), [noiseless checks](docs/connectivity_noiseless_higher.csv) and [second patch](docs/connectivity_noiseless_lower.csv), [lower-noise checks](docs/connectivity_low_noise_higher.csv) and [second patch](docs/connectivity_low_noise_lower.csv), [higher-noise checks](docs/connectivity_high_noise_higher.csv) and [second patch](docs/connectivity_high_noise_lower.csv). The [runner](src/connectivity_success_test.py) reproduces the comparison; the earlier [IQM compile check](docs/connectivity_isolation.csv) used another compiler path.

## Error mitigation

Readout correction estimates errors made while measuring the final key bits. It changed the eight-pair live average at two rounds from 12.76% to 12.97%. It cannot fix errors from gates.

We also ran a small zero-noise extrapolation (ZNE) pilot. One of four hardware conditions showed a modest improvement; the others did not. The pilot does not establish a general benefit or prove ZNE cannot help. See the [ZNE analysis](docs/hardware_pilot/zne/job-results-01a2578a-7fd1-706f-b37e-bb92d2d0659a_zne_analysis.csv) and [raw counts](docs/hardware_pilot/zne/job-results-01a2578a-7fd1-706f-b37e-bb92d2d0659a_zne_counts.json).

## Direct answer and limits

- **Circuit cost:** More Grover rounds mean more gates and greater depth. Ideal success rises and falls in a wave; noisy success does not keep pace as circuits grow.
- **Gate noise:** Both the simulator and live hardware fall well below ideal success for deeper circuits. Fake Garnet is useful for comparisons but did not predict live success accurately in these runs.
- **Connectivity:** Restricting connections reduced success in the controlled simulation. The effect on live Garnet itself remains unresolved because device connectivity cannot be changed independently of physical qubits, couplers, and placement.

The project covers the course steps: ideal and noisy simulation, evaluation of readout mitigation and ZNE, live hardware runs, and comparisons with uncertainty estimates. Its conclusions apply to this small cipher and the tested settings. They do not demonstrate a practical quantum advantage or generalize to AES.

## Reproducible data

- [Live 0-10 sweep: CSV, counts, and plot](docs/hardware_pilot/iteration_sweep_0_10/)
- [Eight-pair hardware sample and repeat](docs/hardware_pilot/random_sample/)
- [Controlled hardware placement comparison](docs/hardware_pilot/controlled_layout/)
- [Calibration snapshot for set `71340e4b-fd00-41bd-aa9d-0ce56ebaa3ea`](docs/garnet/8-12-26/calibration-data-2026-12-08T02_42_35.943383Z.json)

The original provider exports are preserved under dated folders in [`docs/garnet/`](docs/garnet/): [0-10 sweep](docs/garnet/8-12-26/job-results-01a25590-c02a-778f-968f-1a4465e7bda2-all.json), [eight-pair first run](docs/garnet/8-12-26/job-results-01a255df-04b0-747b-9274-9743b5efc21a-all.json), [eight-pair repeat](docs/garnet/8-12-26/job-results-01a257b2-9019-728a-8437-296233404dc9-all.json), and [controlled placement job](docs/garnet/8-12-26/job-results-01a2575f-b709-74c9-b756-21487652c3bf-all.json). The calibration snapshot is a separate record of device quality metrics, not the fresh readout calibration used during each job.
- [Focused 100-seed all-pairs data](docs/results_all_pairs.csv) and [summary](docs/summary_all_pairs.csv)
- [Expanded 20-seed all-pairs data](docs/all_pairs_0_5_results.csv) and [summary](docs/all_pairs_0_5_summary.csv)

Important scripts: `src/grover_circuit.py` builds Grover's circuit; `src/grover_batch_experiment.py` runs local Fake Garnet batches; `grover_hardware_pilot.py` and `src/grover_hardware_followup.py` run live Garnet studies; `src/grover_hardware_zne.py` runs the ZNE pilot; `src/connectivity_success_test.py` compares success under the two connection maps.
