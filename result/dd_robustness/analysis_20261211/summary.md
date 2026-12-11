# Garnet DD robustness study

Six-qubit `parallel_scratch`, keys `0x1`, `0x2`, and `0xB`, and 1,024 shots per circuit. The primary endpoint is raw two-round recovery. DD ordering is recorded in plan.json; the study supports fixed or alternating symmetric orders. Zero-round circuits check the 6.25% ideal guessing baseline. Readout calibration uses the same measured outcomes to adjust an estimate. It cannot change any shot.

## Results

| Block | Key | Rounds | Raw OFF | Raw ON | Difference (95% shot interval), pp | OFF / ON job gap, pp |
|---|---|---:|---:|---:|---:|---:|
| 1 | 0x1 | 0 | 6.25% | 6.88% | +0.63 [-0.89, +2.17] | 1.56 / 0.68 |
| 1 | 0x1 | 2 | 54.69% | 54.15% | -0.54 [-3.58, +2.50] | 4.69 / 5.57 |
| 1 | 0x2 | 0 | 7.47% | 6.35% | -1.12 [-2.69, +0.44] | 0.88 / 0.00 |
| 1 | 0x2 | 2 | 53.56% | 53.12% | -0.44 [-3.49, +2.61] | 3.61 / 0.39 |
| 1 | 0xB | 0 | 7.18% | 5.62% | -1.56 [-3.08, -0.06] | 0.29 / 0.49 |
| 1 | 0xB | 2 | 48.34% | 54.30% | +5.96 [+2.90, +8.99] | 4.30 / 4.49 |
| 2 | 0x1 | 0 | 5.91% | 6.35% | +0.44 [-1.04, +1.93] | 0.68 / 0.20 |
| 2 | 0x1 | 2 | 52.88% | 55.03% | +2.15 [-0.90, +5.19] | 1.07 / 1.86 |
| 2 | 0x2 | 0 | 6.15% | 6.05% | -0.10 [-1.58, +1.38] | 0.59 / 0.39 |
| 2 | 0x2 | 2 | 53.22% | 55.91% | +2.69 [-0.36, +5.72] | 1.37 / 0.68 |
| 2 | 0xB | 0 | 7.03% | 5.66% | -1.37 [-2.88, +0.14] | 0.78 / 0.20 |
| 2 | 0xB | 2 | 52.78% | 55.13% | +2.34 [-0.71, +5.39] | 3.03 / 0.29 |
| 3 | 0x1 | 0 | 6.01% | 6.20% | +0.20 [-1.29, +1.68] | 1.46 / 0.68 |
| 3 | 0x1 | 2 | 51.56% | 56.01% | +4.44 [+1.40, +7.47] | 7.03 / 4.39 |
| 3 | 0x2 | 0 | 6.69% | 6.59% | -0.10 [-1.64, +1.44] | 0.68 / 1.46 |
| 3 | 0x2 | 2 | 50.59% | 53.32% | +2.73 [-0.32, +5.78] | 3.12 / 0.00 |
| 3 | 0xB | 0 | 6.10% | 6.54% | +0.44 [-1.06, +1.94] | 0.49 / 2.73 |
| 3 | 0xB | 2 | 48.68% | 54.15% | +5.47 [+2.41, +8.51] | 7.32 / 0.68 |
| 4 | 0x1 | 0 | 5.71% | 5.96% | +0.24 [-1.21, +1.70] | 0.88 / 1.56 |
| 4 | 0x1 | 2 | 46.53% | 54.88% | +8.35 [+5.29, +11.38] | 6.54 / 3.12 |
| 4 | 0x2 | 0 | 6.54% | 6.45% | -0.10 [-1.62, +1.43] | 1.17 / 0.78 |
| 4 | 0x2 | 2 | 46.63% | 54.20% | +7.57 [+4.51, +10.60] | 4.59 / 1.56 |
| 4 | 0xB | 0 | 6.20% | 6.45% | +0.24 [-1.26, +1.75] | 0.88 / 0.98 |
| 4 | 0xB | 2 | 45.31% | 55.42% | +10.11 [+7.05, +13.13] | 2.54 / 2.44 |

### Repeatability across blocks

| Key | Rounds | Positive blocks | Mean contrast, pp | Range, pp | Block contrast SD, pp |
|---|---:|---:|---:|---:|---:|
| 0x1 | 0 | 4/4 | +0.38 | +0.20 to +0.63 | 0.20 |
| 0x1 | 2 | 3/4 | +3.60 | -0.54 to +8.35 | 3.76 |
| 0x2 | 0 | 0/4 | -0.35 | -1.12 to -0.10 | 0.51 |
| 0x2 | 2 | 3/4 | +3.14 | -0.44 to +7.57 | 3.31 |
| 0xB | 0 | 2/4 | -0.56 | -1.56 to +0.44 | 1.05 |
| 0xB | 2 | 4/4 | +5.97 | +2.34 to +10.11 | 3.19 |

## Interpretation

Each contrast gives equal weight to the two hardware jobs per DD setting. The approximate 95% intervals combine Wilson limits for independent binomial shot noise conditional on the jobs. They exclude hardware drift. The same-setting job gaps and the spread of block contrasts are descriptive and include shot noise. The summary averages block contrasts equally and supplies no pooled-shot or across-block interval. Four blocks cannot support a precise drift estimate. Keys in one job share hardware conditions and are not independent replications. Intervals are per comparison, with no multiple-testing adjustment.

The symmetric order balances job position against linear drift if time gaps are similar. In the legacy fixed-order protocol DD ON always occupies the inner slots; the optional alternating protocol counterbalances this across blocks. Unequal queue gaps, nonlinear drift, or systematic position effects can still confound the comparison. Compare server execution timestamps when supplied. A common calibration ID does not establish stationary hardware. These data can characterize repeatability under the tested conditions. Broader claims need more blocks across days and layouts.

[Two-round contrasts](round_2_dd_difference.png) · [Zero-round contrasts](round_0_dd_difference.png) · [Raw recovery by job](raw_by_job.png) · [Readout shifts](readout_shifts.png)
