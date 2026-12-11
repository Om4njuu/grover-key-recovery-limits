# DD robustness repository audit — 2026-12-11

## Scope

Reviewed the current `main` versions of `README.md`, `src/analyze_dd.py`, and `src/grover_dd_robustness.py` through the connected GitHub repository. This is a focused source review, **not** a full-repository test run or independent reproduction of every archived result.

## Findings

1. The README correctly distinguishes **raw recovery** (observed correct outcomes) from **readout-mitigated recovery** (a calibration-adjusted estimate). The latter does not change individual shots.
2. The offline paired analysis in `src/analyze_dd.py` reconstructs hit counts from four-bit counts, validates recorded settings, computes Wilson intervals, and uses Newcombe-style intervals for ON-minus-OFF raw differences. Its intervals describe **shot noise conditional on jobs**, not hardware drift.
3. The robustness runner in `src/grover_dd_robustness.py` uses a fixed `OFF → ON → ON → OFF` order in **every** block. This balances linear position within a block under similar time gaps, but **DD ON always occupies the inner positions**. A position-dependent effect or nonlinear drift remains a possible confound. A future study should counterbalance the order between blocks (for example, alternating `OFF ON ON OFF` with `ON OFF OFF ON`) and record server execution times when available.
4. The runner explicitly gates live submission behind `--submit`; its default is an offline preview. Its documented plan contains **16 jobs**, each with six Grover circuits and two readout calibration circuits at 1,024 shots each: **131,072 planned shots total** (98,304 Grover shots and 32,768 calibration shots), assuming no failed/retried jobs.
5. The runner records requested DD mode and pre-pulse-compiler circuit metrics, **not executed pulse schedules**. These records cannot prove pulse-level equivalence or exactly which idle windows received DD.
6. The repository `.gitignore` explicitly ignores `/result/archive/`, **not the entire `result/` directory**. Other result files may be tracked. GitHub contents access has not yet established a complete artifact inventory, so verify committed JSON/CSV/PNG/SVG coverage before claiming that every run is present.

## Recommended next actions

- Inventory committed experiment data separately from local/ignored archives; preserve originals and do not commit credentials or tokens.
- Reproduce the DD robustness summary from saved raw counts, verify job IDs and calibration identifiers, and run tests in a suitable environment.
- Add an optional **counterbalanced-order protocol for future runs**, while preserving the original fixed-order plan and its provenance for reproducibility.
- Summarize effects by independent job/block, with key-specific results and uncertainty that distinguishes shot noise from drift; do not pool all shots as if hardware conditions were constant.
- Do not submit new IQM jobs without explicit approval.

## Status

This audit documents source-level observations only. It does not assert that the full dataset is present in GitHub or that all tests pass.

## Follow-up implementation

- Added opt-in `--counterbalanced` to the robustness runner. Odd blocks retain `OFF ON ON OFF`; even blocks use `ON OFF OFF ON`. The default remains the original fixed design, so existing saved experiments are not reinterpreted.
- Updated the analyzer to accept either exact planned design and derive ON/OFF contrast weights from actual saved job settings.
- Added a unit test for counterbalanced order and contrast. **Tests have not been executed in this environment**; review and run them before live submissions.
- No new hardware jobs submitted, and no existing experimental files changed.
