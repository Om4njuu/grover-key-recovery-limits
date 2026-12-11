"""Analyze completed DD robustness blocks or render an empty report template."""

import argparse
import csv
import json
from datetime import datetime
from math import hypot, sqrt
from pathlib import Path
from statistics import mean, stdev

from .analyze_dd import count_hits, wilson
from .grover_dd_robustness import BLOCKS, DD_ORDER, KEYS, ROUNDS, job_plan
from .readout_mitigation import mitigate_readout, readout_matrix


def block_contrast(job_rows):
    """Equal-job ON minus OFF and conditional 95% Wilson-based shot interval."""
    if tuple(row["dd"] for row in job_rows) not in (DD_ORDER, tuple(not value for value in DD_ORDER)):
        raise ValueError("A block contrast needs a balanced symmetric four-job DD order")
    rates = [row["hits"] / row["shots"] for row in job_rows]
    intervals = [wilson(row["hits"], row["shots"]) for row in job_rows]
    weights = tuple(0.5 if row["dd"] else -0.5 for row in job_rows)
    delta = sum(weight * p for weight, p in zip(weights, rates))
    lower, upper = [], []
    for weight, p, (lo, hi) in zip(weights, rates, intervals):
        down, up = (p - lo, hi - p) if weight > 0 else (hi - p, p - lo)
        lower.append(weight * down)
        upper.append(weight * up)
    return 100 * delta, 100 * (delta - hypot(*lower)), 100 * (delta + hypot(*upper))


def load_study(directory):
    """Validate slot identity, circuit metadata and recorded histograms."""
    plan = json.loads((directory / "plan.json").read_text(encoding="utf-8"))
    if plan["jobs"] not in (job_plan(), job_plan(counterbalanced=True)):
        raise ValueError("Saved job plan differs from the balanced study design")
    entries = plan["circuits"]
    expected_data = [(key, rounds) for key in KEYS for rounds in ROUNDS]
    if ([(e["key"], e["rounds"]) for e in entries if e["kind"] == "grover"] != expected_data
            or [e["prepared"] for e in entries if e["kind"] == "calibration"] != ["0000", "1111"]
            or len(entries) != 8):
        raise ValueError("Saved circuit plan differs from the study design")
    rows, jobs, seen = [], {}, set()
    shots = plan["shots_per_circuit"]
    for slot in plan["jobs"]:
        path = directory / f"block{slot['block']:02d}_job{slot['position']:02d}.counts.json"
        if not path.is_file():
            continue
        job = json.loads(path.read_text(encoding="utf-8"))
        if (any(job[field] != value for field, value in slot.items()) or job["job_id"] in seen
                or not job["job_id"] or job["circuits"] != entries
                or job["requested_calibration_set_id"] != plan["requested_calibration_set_id"]
                or job["compiled_circuit_sha256"] != plan["compiled_circuit_sha256"]):
            raise ValueError(f"{path}: incompatible job metadata or reused job ID")
        counts = job["counts"]
        if len(counts) != len(entries) or any(count_hits(hist, ())[1] != shots for hist in counts):
            raise ValueError(f"{path}: incomplete or inconsistent shot counts")
        calibration = {entry["prepared"]: hist for entry, hist in zip(entries, counts)
                       if entry["kind"] == "calibration"}
        matrix = readout_matrix(calibration["0000"], calibration["1111"])
        ids = job["execution_calibration_set_ids"]
        jobs[slot["block"], slot["position"]] = ids
        seen.add(job["job_id"])
        for entry, hist in zip(entries, counts):
            if entry["kind"] != "grover":
                continue
            key = entry["key"]
            hits, _ = count_hits(hist, (key,))
            raw = hits / shots
            corrected = mitigate_readout(hist, matrix)[key]
            lo, hi = wilson(hits, shots)
            rows.append(dict(slot, job_id=job["job_id"], key=key, rounds=entry["rounds"],
                             hits=hits, shots=shots, raw_pct=100 * raw,
                             raw_ci_low_pct=100 * lo, raw_ci_high_pct=100 * hi,
                             corrected_pct=100 * corrected, readout_shift_pp=100 * (corrected - raw),
                             execution_calibration_ids=";".join(ids),
                             submitted_utc=job.get("submission_acknowledged_utc"),
                             execution_started_utc=job["timeline"].get("execution_started"),
                             execution_ended_utc=job["timeline"].get("execution_ended")))
    blocks, excluded = [], {}
    for block in range(1, BLOCKS + 1):
        members = [row for row in rows if row["block"] == block]
        starts = {row["position"]: row["execution_started_utc"] for row in members}
        ranks = {}
        if len(starts) == len(DD_ORDER) and all(starts.values()):
            try:
                times = {position: datetime.fromisoformat(value) for position, value in starts.items()}
                if all(time.utcoffset() is not None for time in times.values()) and len(set(times.values())) == len(DD_ORDER):
                    ranks = {position: rank for rank, position in enumerate(sorted(times, key=times.get), 1)}
            except ValueError:
                pass
        for row in members:
            row["execution_rank_within_block"] = ranks.get(row["position"])
        calibration_ids = [jobs.get((block, position)) for position in range(1, len(DD_ORDER) + 1)]
        if None in calibration_ids:
            excluded[block] = "Incomplete block"
        elif not plan["requested_calibration_set_id"] or any(
            ids != [plan["requested_calibration_set_id"]] for ids in calibration_ids
        ):
            excluded[block] = "Execution calibration missing or differs from the pinned calibration"
        else:
            blocks.append(block)
    return rows, blocks, excluded


def summarize_blocks(rows, blocks):
    results = []
    for block in blocks:
        for key in KEYS:
            for rounds in ROUNDS:
                group = sorted((row for row in rows if (row["block"], row["key"], row["rounds"])
                                == (block, key, rounds)), key=lambda row: row["position"])
                delta, lo, hi = block_contrast(group)
                off, on = ([row for row in group if row["dd"] == flag] for flag in (False, True))
                results.append(dict(block=block, key=key, rounds=rounds,
                                    raw_off_pct=mean(row["raw_pct"] for row in off),
                                    raw_on_pct=mean(row["raw_pct"] for row in on),
                                    dd_raw_pp=delta, shot_ci_low_pp=lo, shot_ci_high_pp=hi,
                                    off_job_gap_pp=abs(off[0]["raw_pct"] - off[1]["raw_pct"]),
                                    on_job_gap_pp=abs(on[0]["raw_pct"] - on[1]["raw_pct"]),
                                    off_readout_shift_pp=mean(row["readout_shift_pp"] for row in off),
                                    on_readout_shift_pp=mean(row["readout_shift_pp"] for row in on)))
    return results


def write_table(path, rows):
    if rows:
        with path.open("x", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def plot_results(output, rows, results):
    import matplotlib.pyplot as plt

    colors = {False: "#386cb0", True: "#bd5429"}
    for rounds in ROUNDS:
        fig, axes = plt.subplots(1, len(KEYS), figsize=(11, 4), sharey=True, layout="constrained")
        for key, axis in zip(KEYS, axes):
            group = [r for r in results if r["key"] == key and r["rounds"] == rounds]
            axis.axhline(0, color="0.55", linewidth=1)
            for row in group:
                p = row["dd_raw_pp"]
                axis.errorbar(row["block"], p, yerr=[[p - row["shot_ci_low_pp"]],
                              [row["shot_ci_high_pp"] - p]], fmt="o", color="#323744", capsize=4)
            axis.set(xticks=range(1, BLOCKS + 1), xlim=(0.6, BLOCKS + 0.4), xlabel="Block", title=f"Key 0x{key:X}")
            if not group:
                axis.text(0.5, 0.82, "No verified complete blocks", ha="center", transform=axis.transAxes)
        axes[0].set_ylabel("Raw ON minus OFF (pp)\n95% shot-noise intervals")
        fig.suptitle("Two-round DD comparison" if rounds else "Zero-round DD comparison")
        fig.savefig(output / f"round_{rounds}_dd_difference.png", dpi=160)
        plt.close(fig)

    for secondary in (False, True):
        fig, axes = plt.subplots(2, len(KEYS), figsize=(12, 6), sharex=True, sharey=True,
                                 layout="constrained")
        for rounds, panels in zip(ROUNDS, axes):
            for key, axis in zip(KEYS, panels):
                if secondary or rounds == 0:
                    axis.axhline(0 if secondary else 6.25, color="0.55", linewidth=1)
                group = [r for r in rows if r["key"] == key and r["rounds"] == rounds]
                for row in group:
                    x = (row["block"] - 1) * len(DD_ORDER) + row["position"]
                    color = colors[row["dd"]]
                    if secondary:
                        axis.scatter(x, row["readout_shift_pp"], color=color, s=22)
                    else:
                        p = row["raw_pct"]
                        axis.errorbar(x, p, yerr=[[max(0, p - row["raw_ci_low_pct"])],
                                      [max(0, row["raw_ci_high_pct"] - p)]], fmt="o", color=color, capsize=2)
                axis.set_title(f"Key 0x{key:X} · {rounds} rounds")
                axis.set_xlim(0.5, BLOCKS * len(DD_ORDER) + 0.5)
                if not secondary:
                    axis.set_ylim(0, 100)
                if not group:
                    axis.text(0.5, 0.72, "Awaiting measurements", ha="center", transform=axis.transAxes)
        for axis in axes[-1, :]:
            axis.set_xlabel("Planned job sequence")
        for axis in axes[:, 0]:
            axis.set_ylabel("Estimate shift (pp)" if secondary else "Raw recovery (%)")
        from matplotlib.lines import Line2D

        fig.legend([Line2D([], [], marker="o", linestyle="none", color=colors[state]) for state in colors],
                   ["DD OFF", "DD ON"], loc="outside lower center", ncols=2)
        fig.suptitle("Readout calibration shifts estimates from the same counts" if secondary else
                     "Raw recovery by hardware job · Wilson 95% shot intervals · control baseline 6.25%")
        fig.savefig(output / ("readout_shifts.png" if secondary else "raw_by_job.png"), dpi=160)
        plt.close(fig)


def write_report(output, rows, results, excluded):
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / "per_job.csv", rows)
    write_table(output / "per_block_key.csv", results)
    text = ["# Garnet DD robustness study\n",
            "Six-qubit `parallel_scratch`, keys `0x1`, `0x2`, and `0xB`, and 1,024 shots per circuit. "
            "The primary endpoint is raw two-round recovery. DD ordering is recorded in plan.json; "
            "the study supports fixed or alternating symmetric orders. "
            "Zero-round circuits check the 6.25% ideal guessing baseline. Readout calibration uses "
            "the same measured outcomes to adjust an estimate. It cannot change any shot.\n",
            "## Results\n"]
    if not results:
        text.append("No verified complete blocks are available. No DD effect is estimated.\n")
    for block, reason in excluded.items():
        text.append(f"- Block {block}: {reason}.")
    if excluded:
        text.append("")
    if results:
        text.extend(["| Block | Key | Rounds | Raw OFF | Raw ON | Difference (95% shot interval), pp | OFF / ON job gap, pp |",
                     "|---|---|---:|---:|---:|---:|---:|"])
        for row in results:
            text.append("| {block} | 0x{key:X} | {rounds} | {raw_off_pct:.2f}% | {raw_on_pct:.2f}% | "
                        "{dd_raw_pp:+.2f} [{shot_ci_low_pp:+.2f}, {shot_ci_high_pp:+.2f}] | "
                        "{off_job_gap_pp:.2f} / {on_job_gap_pp:.2f} |".format(**row))
        text.extend(["", "### Repeatability across blocks\n",
                     "| Key | Rounds | Positive blocks | Mean contrast, pp | Range, pp | Block contrast SD, pp |",
                     "|---|---:|---:|---:|---:|---:|"])
        for key in KEYS:
            for rounds in ROUNDS:
                effects = [row["dd_raw_pp"] for row in results if (row["key"], row["rounds"]) == (key, rounds)]
                sd = f"{stdev(effects):.2f}" if len(effects) > 1 else "—"
                text.append(f"| 0x{key:X} | {rounds} | {sum(p > 0 for p in effects)}/{len(effects)} | "
                            f"{mean(effects):+.2f} | {min(effects):+.2f} to {max(effects):+.2f} | {sd} |")
        text.append("")
    text.extend(["## Interpretation\n",
                 "Each contrast gives equal weight to the two hardware jobs per DD setting. "
                 "The approximate 95% intervals combine Wilson limits for independent binomial shot noise "
                 "conditional on the jobs. They exclude hardware drift. The same-setting job gaps "
                 "and the spread of block contrasts are descriptive and include shot noise. The summary "
                 "averages block contrasts equally and supplies no pooled-shot or across-block interval. "
                 "Four blocks cannot support a precise drift estimate. Keys in one job share hardware "
                 "conditions and are not independent replications. Intervals are per comparison, with no "
                 "multiple-testing adjustment.\n",
                 "The symmetric order balances job position against linear drift if time gaps are similar. "
                 "In the legacy fixed-order protocol DD ON always occupies the inner slots; the optional "
                 "alternating protocol counterbalances this across blocks. Unequal queue gaps, nonlinear drift, or "
                 "systematic position effects can still confound the "
                 "comparison. Compare server execution timestamps when supplied. A common calibration ID "
                 "does not establish stationary hardware. These data can characterize repeatability under "
                 "the tested conditions. Broader claims need more blocks across days and layouts.\n",
                 "[Two-round contrasts](round_2_dd_difference.png) · [Zero-round contrasts](round_0_dd_difference.png) · "
                 "[Raw recovery by job](raw_by_job.png) · [Readout shifts](readout_shifts.png)\n"])
    (output / "summary.md").write_text("\n".join(text), encoding="utf-8")
    plot_results(output, rows, results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run-dir", type=Path)
    mode.add_argument("--template", action="store_true", help="make empty figures and report without measurements")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        rows, blocks, excluded = ([], [], {}) if args.template else load_study(args.run_dir)
        write_report(args.output_dir, rows, summarize_blocks(rows, blocks), excluded)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(f"Wrote report for {len(blocks)} verified complete blocks to {args.output_dir}")


if __name__ == "__main__":
    main()
