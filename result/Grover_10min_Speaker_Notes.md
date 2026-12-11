# 10-minute presentation speaker notes

**Timing:** 9 minutes speaking plus 1 minute for questions/transitions. Each of three speakers has two topics and 3 minutes total.

## Speaker 1 — problem and code (3 minutes)

### Topic 1: Introduce the problem (1:30)

We ask: how do oracle circuit cost, gate noise, and hardware connectivity affect Grover's success probability for toy-cipher key recovery? We use a deliberately tiny 4-bit key space so we can inspect all 16 candidates and directly compare ideal, noisy simulation, and hardware. For the example, plaintext `0x6` encrypts to ciphertext `0x7` under matching key `0xB`. The search oracle marks keys satisfying `E_K(P)=C`. A random guess succeeds with probability 1/16, or 6.25%. This is an educational study of a toy cipher, not a practical attack on AES.

### Topic 2: Code created (1:30)

The circuit prepares four key qubits in an equal superposition. Four work qubits reversibly compute the toy cipher, compare the result to the target ciphertext, apply a phase mark to matching keys, then uncompute the work. Uncomputation clears intermediate data so it does not remain entangled with the key register. We validate the cipher and matching key with classical search and an exact statevector calculation. One Grover iteration means one oracle call plus the diffuser; iterations are distinct from the gate cost of compiling that oracle.

## Speaker 2 — simulation and mitigation (3 minutes)

### Topic 1: Inputs, seeds, and noise (2:00)

The expanded noisy simulation covers all 256 plaintext/ciphertext pairs for this one cipher, both automatic and fixed starting layouts, 0–5 iterations, 20 simulator seeds, and 512 shots per circuit. It is not 256 different ciphers. Ideal success reaches 96.13% at three iterations, but Fake Garnet's all-pair mean peaks at one: 18.40% with automatic placement and 18.44% with fixed placement. At two rounds it is 16.98% and 16.21%, and at three it falls to 12.88% and 11.69%. The circuit grows as rounds are added. The reported uncertainty is the standard error across 20 seed-level means, each averaged over the 256 pairs; it does not represent uncertainty across devices or calibration snapshots. Placement has no consistent winner, so these results do not isolate connectivity by itself.

### Topic 2: Error mitigation (1:00)

We implemented readout mitigation. We measure the all-zero and all-one key states to estimate per-key-bit readout errors, then invert the estimated confusion matrices under an independent-bit assumption. This corrects measurement bias, but not errors from oracle and diffuser gates. In the live eight-pair sample, mean raw success at 0, 1, and 2 rounds was 5.52%, 7.11%, and 12.76%; mitigation changed these to 5.62%, 7.14%, and 12.97%. The small change is the measured result. The course outline allows a mitigation method or evidence explaining its limits; it does not require ZNE.

## Speaker 3 — hardware and comparison (3 minutes)

### Topic 1: Run on real hardware (1:30)

We ran circuits on live IQM Garnet using the current quality metrics and fresh readout calibration. The 0–10 iteration sweep is one pair, `0x6 -> 0x7`, at 2,048 shots per circuit under one calibration set. Its measured raw peak was two rounds: 230/2,048, or 11.23%, compared with 6.25% guessing. The raw binomial standard error is about 0.70 percentage points. At three rounds ideal success is 96.13%, but hardware measured 5.76%; at nine rounds ideal success is 99.22%, while hardware measured 4.54%. Compiled cost increased from 85 CZ gates at one round to 979 CZ gates at ten. Placement changed across iteration counts, so the curve combines iteration and mapping effects.

We then ran a reproducible eight-pair sample, excluding the three targeted pairs, at 0, 1, and 2 rounds with 2,048 shots each. This gives broader evidence than the single-pair sweep, though it is still one hardware job and one calibration snapshot.

### Topic 2: Compare real hardware and simulation (1:30)

For the same eight pairs, Fake Garnet mean success was 6.19%, 18.48%, and 16.82% at 0, 1, and 2 rounds. Live Garnet was 5.52%, 7.11%, and 12.76%. The table's error bars are standard errors across the eight pair-level means: at one round, 0.42 percentage points for Fake Garnet and 0.70 for hardware; at two rounds, 0.20 and 1.15. Two rounds beat zero rounds and had the highest raw estimate on all eight pairs. Hardware favored two rounds while Fake Garnet slightly favored one, and hardware success was much lower than Fake Garnet predicted. This supports a two-round improvement in this sample, not a universal optimum.

The project covers the five course steps: algorithm simulation, noisy simulation informing hardware settings, an implemented readout-mitigation method, successful hardware runs, and comparisons with uncertainty estimates. Connectivity remains only partially isolated: current layout comparisons mix routing with gate calibration and compilation. We do not have a saved SWAP-count comparison against an all-to-all control, so we avoid claiming a quantitative connectivity effect.

## Suggested response to questions

- **Why only four key qubits on a 20-qubit device?** The logical search uses four key qubits plus four work qubits. The saved hardware CSV records the four measured key-qubit indices; for the random sample these are `(0,1,2,3)` at 0 rounds, approximately `(9,13,3,8)` at 1 round, and `(13,9,18,14)` at 2 rounds. The full work-qubit mapping was not retained in that CSV.
- **Why did two rounds win on hardware?** It is the strongest observed result for this pair and the eight sampled pairs, while the deeper circuits likely accumulate more gate errors. Because placement changed and the sample is limited, we present this as an empirical trend rather than a universal optimum.
- **What remains to test?** A controlled connectivity study with reproducible mappings and a transparent routing/SWAP baseline. This is the meaningful remaining evidence gap; another large random hardware sweep is not needed to support the current bounded conclusion.
