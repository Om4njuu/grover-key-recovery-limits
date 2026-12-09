# Grover key recovery: plain-language guide

## Project in brief

We know one 4-bit message and its encrypted result. We test how well Grover's quantum search can find the matching key as the circuit gets larger and noisier. We compare a perfect mathematical simulation, a Garnet-based noise simulator, and a small set of runs on IQM Garnet hardware.

**Research question:** How do the work needed by Grover's key-checking circuit, gate errors, and qubit connections affect the chance of finding the right key?

This is a teaching example with only 16 possible keys. It is not an attack on AES or a practical cipher.

## The toy cipher

The cipher uses the rule `E_K(P) = S(P XOR K)`: combine the 4-bit plaintext and key with XOR, then look up the result in a small S-box table. The full table is in [toy-cipher-spec.md](../docs/toy-cipher-spec.md).

For the example, `P = 0x6` and `K = 0xB`:

```text
0x6 XOR 0xB = 0xD
S(0xD) = 0x7
```

So the known pair `0x6 -> 0x7` has matching key `0xB`.

## How Grover search works

The circuit uses 8 logical qubits (quantum bits): 4 hold a possible key, and 4 temporarily calculate the cipher. A reversible calculation clears the temporary bits before the next search step.

The **oracle** is a key checker inside the circuit. It flips a sign associated with a matching key. A second operation, the **diffuser**, uses that sign change to raise the matching key's chance of being measured. One Grover round means one oracle call followed by one diffuser. More rounds mean more gates, and each gate is another chance for error.

With perfect gates, the chance for the example starts at 6.25%, rises to 47.27% after one round, 90.84% after two, and 96.13% after three. It later falls and rises again; Grover success is a wave, not a steady climb.

## What we compared

- **Ideal simulation:** calculates what the circuit would do if every gate worked perfectly.
- **Fake Garnet:** simulates the circuit using a model of Garnet's gate errors. It is not a real processor.
- **Live Garnet:** sends circuits to the 20-qubit device and estimates success from repeated measurements, called shots. A measured success rate is the fraction of shots that return the matching key.

The project tests all 256 plaintext/ciphertext pairs of this one toy cipher in simulation. On hardware it tests three selected pairs and a repeatable sample of eight more; the eight-pair sample was run twice under the same calibration set.

## Main results

For the eight-pair sample, the table compares the ideal probability, Fake Garnet's average, and live Garnet's average across both hardware jobs. Values are percentages.

| Grover rounds | Ideal | Fake Garnet | Live Garnet |
|---:|---:|---:|---:|
| 0 | 6.25% | 6.19% | 5.74% |
| 1 | 47.27% | 18.48% | 6.99% |
| 2 | 90.84% | 16.82% | 13.04% |

Two rounds beat zero rounds for all 16 pair-and-job comparisons in the repeated hardware sample. This is encouraging for those pairs, but it does not prove that two rounds is best on every device or under every calibration. Fake Garnet also predicted higher success than the hardware delivered.

A separate live run tested `0x6 -> 0x7` from 0 to 10 rounds. Its highest measured success was at two rounds: 11.23% (230 correct results in 2,048 shots). From rounds 3 to 10, success stayed near the 6.25% random-guess level, even when the ideal circuit predicted a high success chance. That run used one pair and one calibration snapshot.

## Noise and error correction

Readout mitigation estimates mistakes made while measuring the final key bits. It changed the eight-pair live average only slightly: from 12.76% to 12.97% at two rounds. It cannot fix errors that happened during the gates.

The project also tried zero-noise extrapolation (ZNE), which runs circuits at increased noise levels and estimates what the result might have been at zero noise. One of four hardware conditions showed a modest improvement; the others did not. The small pilot does not establish a general ZNE benefit or show that ZNE never works.

## What connectivity changed in simulation

Connectivity describes which physical qubits have a direct two-qubit link. When the circuit needs an interaction between unconnected qubits, the compiler may have to rewrite or route the circuit. This can add gates and make it deeper, giving errors more chances to occur.

A controlled offline test compiled the same eight-pair circuits with either all-to-all connections or the connection graph from each of two Garnet patches. It applied the same simple noise to both: `p1=0.001` after each one-qubit gate and `p2=0.005` after each CZ gate. It used 4,096 shots and three simulator seeds per pair and setting. These are chosen model values, not measured Garnet error rates.

| Rounds | All-to-all success | Higher-patch success | Change | Lower-patch success | Change |
|---:|---:|---:|---:|---:|---:|
| 0 | 6.34% | 6.34% | 0.00 pp | 6.34% | 0.00 pp |
| 1 | 35.21% | 25.60% | -9.61 pp | 25.78% | -9.44 pp |
| 2 | 51.51% | 28.57% | -22.93 pp | 27.49% | -24.02 pp |

We checked whether this result depended on the chosen noise level. With no gate noise, the two maps gave essentially the same success. With three nonzero CZ-noise settings (`p2=0.0025`, `0.005`, and `0.01`), the Garnet-constrained map gave lower success on both patches at one and two rounds. The difference was about 7-12 percentage points at one round and 20-24 points at two rounds. The constrained circuits also used more CZ gates and had greater depth. This supports a connectivity effect in the tested compiler and noise model, but it is not a measurement of connectivity's separate effect on live Garnet.

An earlier connectivity compile check used a different IQM-specific compilation path and found no added CZ gates or explicit SWAPs on its two patches. The results depend on the compilation path, so the two checks should be reported separately. In the new test, the compiler decomposed the routed work into native gates without leaving explicit SWAP instructions; zero SWAP instructions does not mean zero connectivity cost.

## What we can conclude

- More Grover rounds raise ideal success only up to the wave's peaks, while also making circuits larger and more exposed to noise.
- Fake Garnet and live Garnet do not give the same success estimates or the same best round count in every comparison.
- In a controlled simulation, limiting the available qubit connections reduced success on both tested patches when the same noise model was used.
- The hardware runs do not isolate connectivity from the quality of the chosen qubits and couplers, circuit placement, compiler choices, or calibration changes.

These findings answer the question for this small cipher and the tested models. They do not prove a universal rule for quantum algorithms, real encryption systems, or all hardware.

## Reproducibility and files

Run commands from the repository root. The [README](../README.md) has the experiment commands and full tables.

- [Connectivity success runner](../src/connectivity_success_test.py)
- [Higher-patch connectivity results](../docs/connectivity_success_higher.csv)
- [Lower-patch connectivity results](../docs/connectivity_success_lower.csv)
- [Noiseless higher-patch check](../docs/connectivity_noiseless_higher.csv) and [lower-patch check](../docs/connectivity_noiseless_lower.csv)
- [Lower-noise higher-patch check](../docs/connectivity_low_noise_higher.csv) and [lower-patch check](../docs/connectivity_low_noise_lower.csv)
- [Higher-noise higher-patch check](../docs/connectivity_high_noise_higher.csv) and [lower-patch check](../docs/connectivity_high_noise_lower.csv)
- [All-pair simulation results](../docs/all_pairs_0_5_results.csv) and [summary](../docs/all_pairs_0_5_summary.csv)
- [Live Garnet results, plots, and counts](../docs/hardware_pilot/)
- [Dated raw Garnet job exports and calibration snapshots](../docs/garnet/)
- [10-minute presentation](../docs/Grover_10min_Group_Presentation.pptx)
