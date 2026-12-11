# Dynamical decoupling and readout mitigation

Raw recovery counts every shot and is the observed probability of measuring a correct key. DD changes the executed pulse schedule. Readout mitigation uses the same shots and the job's own two-state calibration to adjust the estimated probability. It cannot change an observed outcome. The target key is used only to score outcomes.

## Grover circuits

| Pair | Key | Rounds | Measured qubits | Raw OFF | Raw ON | Raw ON−OFF (95% interval), pp | Corrected OFF | Corrected ON | Readout shift OFF / ON, pp |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | 0xB | 2 | 7;3;14;12 | 557/1024 (54.39%) | 603/1024 (58.89%) | +4.49 [+0.20, +8.76] | 57.08% | 61.21% | +2.69 / +2.33 |
| 2 | 0xB | 2 | 7;3;14;12 | 516/1024 (50.39%) | 570/1024 (55.66%) | +5.27 [+0.95, +9.57] | 52.85% | 57.92% | +2.46 / +2.25 |

## Zero-round controls

| Pair | Key | Rounds | Measured qubits | Raw OFF | Raw ON | Raw ON−OFF (95% interval), pp | Corrected OFF | Corrected ON | Readout shift OFF / ON, pp |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | 0xB | 0 | 7;3;14;12 | 63/1024 (6.15%) | 54/1024 (5.27%) | -0.88 [-2.92, +1.15] | 6.15% | 5.14% | -0.01 / -0.13 |
| 2 | 0xB | 0 | 7;3;14;12 | 58/1024 (5.66%) | 70/1024 (6.84%) | +1.17 [-0.94, +3.30] | 5.73% | 6.93% | +0.07 / +0.09 |

## Interpretation

Number of distinct job pairs: 2. The comparisons provide preliminary evidence for the tested conditions. Each pair matches distinct jobs on recorded settings. The 95% Newcombe intervals assume independent binomial shots and quantify shot noise only. A shared calibration-set ID does not rule out temporal drift or differences in the job-local readout calibrations. Matching gate counts and measured qubits cannot establish pulse-schedule equivalence. Repeats and targets are shown individually. Pooling shots would assume that each DD setting has a stable recovery probability across jobs. A between-job variance model needs more independent repeats. The readout shift is descriptive and has calibration and shot uncertainty.

The counts exports identify jobs and recorded circuit settings. Export filenames give save times. They cannot establish hardware execution order or whether jobs were interleaved.

Zero-round controls check recovery near the ideal uniform-guess baseline (6.25% for one correct key among 16). They are shallower circuits and do not measure drift in a deeper circuit directly.

## What we can tell the professor

DD acts while the computer runs, so it can change how often it returns the right key. Readout calibration uses the same answers to improve our estimate of recovery before measurement error. The DD comparison covers only the jobs listed above. Repeat the test with randomized DD order within time blocks, across more keys and calibration periods, and record execution timestamps.

[Raw recovery plot](raw_recovery.png) · [DD difference plot](dd_difference.png) · [Readout adjustment plot](readout_adjustment.png) · [Full table](dd_comparison.csv)
