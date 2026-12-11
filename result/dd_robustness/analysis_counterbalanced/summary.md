# Garnet DD robustness study

Six-qubit `parallel_scratch`, keys `0x1`, `0x2`, and `0xB`, and 1,024 shots per circuit. The primary endpoint is raw two-round recovery. DD ordering is recorded in plan.json; the study supports fixed or alternating symmetric orders. Zero-round circuits check the 6.25% ideal guessing baseline. Readout calibration uses the same measured outcomes to adjust an estimate. It cannot change any shot.

## Results

| Block | Key | Rounds | Raw OFF | Raw ON | Difference (95% shot interval), pp | OFF / ON job gap, pp |
|---|---|---:|---:|---:|---:|---:|
| 1 | 0x1 | 0 | 6.05% | 6.40% | +0.34 [-1.15, +1.84] | 0.39 / 1.07 |
| 1 | 0x1 | 2 | 61.28% | 58.50% | -2.78 [-5.77, +0.22] | 0.68 / 0.98 |
| 1 | 0x2 | 0 | 6.05% | 5.22% | -0.83 [-2.26, +0.60] | 0.78 / 0.10 |
| 1 | 0x2 | 2 | 59.72% | 59.38% | -0.34 [-3.34, +2.66] | 0.88 / 0.20 |
| 1 | 0xB | 0 | 6.64% | 6.01% | -0.63 [-2.14, +0.87] | 0.98 / 0.68 |
| 1 | 0xB | 2 | 54.93% | 61.91% | +6.98 [+3.96, +9.98] | 1.86 / 0.00 |
| 2 | 0x1 | 0 | 6.15% | 6.15% | +0.00 [-1.49, +1.49] | 1.37 / 0.59 |
| 2 | 0x1 | 2 | 58.94% | 57.52% | -1.42 [-4.43, +1.60] | 1.07 / 1.17 |
| 2 | 0x2 | 0 | 6.54% | 5.37% | -1.17 [-2.64, +0.29] | 0.00 / 1.37 |
| 2 | 0x2 | 2 | 57.57% | 60.89% | +3.32 [+0.31, +6.32] | 1.27 / 3.03 |
| 2 | 0xB | 0 | 6.40% | 7.08% | +0.68 [-0.86, +2.24] | 1.07 / 0.88 |
| 2 | 0xB | 2 | 56.49% | 59.81% | +3.32 [+0.30, +6.33] | 0.88 / 1.27 |
| 3 | 0x1 | 0 | 5.86% | 5.13% | -0.73 [-2.15, +0.68] | 1.56 / 0.68 |
| 3 | 0x1 | 2 | 57.86% | 58.54% | +0.68 [-2.33, +3.70] | 3.61 / 4.20 |
| 3 | 0x2 | 0 | 5.96% | 7.08% | +1.12 [-0.40, +2.65] | 0.59 / 0.68 |
| 3 | 0x2 | 2 | 58.94% | 60.69% | +1.76 [-1.24, +4.75] | 0.29 / 0.10 |
| 3 | 0xB | 0 | 6.10% | 5.52% | -0.59 [-2.03, +0.86] | 3.42 / 1.46 |
| 3 | 0xB | 2 | 55.86% | 59.38% | +3.52 [+0.49, +6.53] | 0.59 / 0.98 |
| 4 | 0x1 | 0 | 5.22% | 6.30% | +1.07 [-0.36, +2.52] | 0.10 / 0.29 |
| 4 | 0x1 | 2 | 58.59% | 59.91% | +1.32 [-1.69, +4.32] | 2.93 / 0.29 |
| 4 | 0x2 | 0 | 6.84% | 5.86% | -0.98 [-2.49, +0.53] | 1.17 / 0.39 |
| 4 | 0x2 | 2 | 58.69% | 61.52% | +2.83 [-0.17, +5.82] | 0.39 / 0.20 |
| 4 | 0xB | 0 | 6.25% | 5.42% | -0.83 [-2.29, +0.62] | 0.20 / 0.68 |
| 4 | 0xB | 2 | 58.74% | 58.98% | +0.24 [-2.76, +3.25] | 2.05 / 3.52 |

### Repeatability across blocks

| Key | Rounds | Positive blocks | Mean contrast, pp | Range, pp | Block contrast SD, pp |
|---|---:|---:|---:|---:|---:|
| 0x1 | 0 | 2/4 | +0.17 | -0.73 to +1.07 | 0.75 |
| 0x1 | 2 | 2/4 | -0.55 | -2.78 to +1.32 | 1.89 |
| 0x2 | 0 | 1/4 | -0.46 | -1.17 to +1.12 | 1.07 |
| 0x2 | 2 | 3/4 | +1.89 | -0.34 to +3.32 | 1.63 |
| 0xB | 0 | 1/4 | -0.34 | -0.83 to +0.68 | 0.69 |
| 0xB | 2 | 4/4 | +3.52 | +0.24 to +6.98 | 2.75 |

## Interpretation

Each contrast gives equal weight to the two hardware jobs per DD setting. The approximate 95% intervals combine Wilson limits for independent binomial shot noise conditional on the jobs. They exclude hardware drift. The same-setting job gaps and the spread of block contrasts are descriptive and include shot noise. The summary averages block contrasts equally and supplies no pooled-shot or across-block interval. Four blocks cannot support a precise drift estimate. Keys in one job share hardware conditions and are not independent replications. Intervals are per comparison, with no multiple-testing adjustment.

The symmetric order balances job position against linear drift if time gaps are similar. In the legacy fixed-order protocol DD ON always occupies the inner slots; the optional alternating protocol counterbalances this across blocks. Unequal queue gaps, nonlinear drift, or systematic position effects can still confound the comparison. Compare server execution timestamps when supplied. A common calibration ID does not establish stationary hardware. These data can characterize repeatability under the tested conditions. Broader claims need more blocks across days and layouts.

[Two-round contrasts](round_2_dd_difference.png) · [Zero-round contrasts](round_0_dd_difference.png) · [Raw recovery by job](raw_by_job.png) · [Readout shifts](readout_shifts.png)
