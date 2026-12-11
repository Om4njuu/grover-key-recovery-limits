# Garnet DD robustness study

Six-qubit `parallel_scratch`, keys `0x1`, `0x2`, and `0xB`, and 1,024 shots per circuit. The primary endpoint is raw two-round recovery. Each block submits OFF, ON, ON, OFF. Zero-round circuits check the 6.25% ideal guessing baseline. Readout calibration uses the same measured outcomes to adjust an estimate. It cannot change any shot.

## Results

No verified complete blocks are available. No DD effect is estimated.

## Interpretation

Each contrast gives equal weight to the two hardware jobs per DD setting. The approximate 95% intervals combine Wilson limits for independent binomial shot noise conditional on the jobs. They exclude hardware drift. The same-setting job gaps and the spread of block contrasts are descriptive and include shot noise. The summary averages block contrasts equally and supplies no pooled-shot or across-block interval. Four blocks cannot support a precise drift estimate. Keys in one job share hardware conditions and are not independent replications. Intervals are per comparison, with no multiple-testing adjustment.

The symmetric order balances job position against linear drift if time gaps are similar. DD ON always occupies the inner slots. Unequal queue gaps, nonlinear drift, or systematic position effects can still confound the comparison. Compare server execution timestamps when supplied. A common calibration ID does not establish stationary hardware. These data can characterize repeatability under the tested conditions. Broader claims need more blocks across days and layouts.

[Two-round contrasts](round_2_dd_difference.png) · [Zero-round contrasts](round_0_dd_difference.png) · [Raw recovery by job](raw_by_job.png) · [Readout shifts](readout_shifts.png)
