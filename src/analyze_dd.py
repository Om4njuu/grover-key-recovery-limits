"""Compare explicitly paired IQM hardware-pilot count exports offline."""

import argparse
import csv
import json
from dataclasses import dataclass
from math import hypot, isclose, sqrt
from pathlib import Path

from .classical_search import encrypt
from .readout_mitigation import mitigate_readout, readout_matrix


@dataclass(frozen=True)
class Recovery:
    hits: int
    shots: int
    corrected: float

    @property
    def raw(self):
        return self.hits / self.shots


JOB_FIELDS = ("backend", "calibration_set_id", "use_metrics", "optimization_level",
              "transpiler_seed", "plaintext", "ciphertext", "matching_keys",
              "shots_per_circuit")
PAIR_FIELDS = JOB_FIELDS + ("readout_calibration_states",)
CIRCUIT_FIELDS = ("iteration", "layout", "implementation", "physical_key_qubits",
                  "circuit_depth", "r_gates", "cz_gates")


def count_hits(counts, keys):
    """Count matching outcomes and all recorded shots in Qiskit bit order."""
    hits = shots = 0
    for bits, count in counts.items():
        bits = bits.replace(" ", "")
        if len(bits) != 4 or set(bits) - {"0", "1"} or type(count) is not int or count < 0:
            raise ValueError(f"Invalid four-bit count entry: {bits!r}: {count!r}")
        shots += count
        if int(bits, 2) in keys:
            hits += count
    if not shots:
        raise ValueError("No recorded shots")
    return hits, shots


def wilson(hits, shots):
    """Two-sided 95% Wilson score interval for one binomial proportion."""
    p = hits / shots
    z = 1.959963984540054
    scale = 1 + z**2 / shots
    center = (p + z**2 / (2 * shots)) / scale
    radius = z * sqrt(p * (1 - p) / shots + z**2 / (4 * shots**2)) / scale
    return max(0, min(p, center - radius)), min(1, max(p, center + radius))


def raw_difference(off, on):
    """DD ON minus OFF in pp with a Newcombe 95% shot-noise interval."""
    off_low, off_high = wilson(off.hits, off.shots)
    on_low, on_high = wilson(on.hits, on.shots)
    delta = on.raw - off.raw
    return (100 * delta,
            100 * (delta - hypot(on.raw - on_low, off_high - off.raw)),
            100 * (delta + hypot(on_high - on.raw, off.raw - off_low)))


def read_job(path):
    """Read the pilot schema and reconstruct the default two-state estimate."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        settings = {field: payload[field] for field in JOB_FIELDS}
        if any(value is None or value == "" for value in settings.values()):
            raise ValueError("Missing job settings")
        if settings["calibration_set_id"].lower() in {"unknown", "none"}:
            raise ValueError("Expected a recorded hardware calibration-set ID")
        settings["readout_calibration_states"] = (
            16 if payload.get("full_readout_calibration_counts") else 2
        )
        job_id = payload["job_id"]
        dd = payload["dynamical_decoupling"]
        if not job_id or type(dd) is not bool:
            raise ValueError("Expected job ID and Boolean DD setting")
        plaintext, ciphertext = settings["plaintext"], settings["ciphertext"]
        if not all(type(value) is int and 0 <= value < 16 for value in (plaintext, ciphertext)):
            raise ValueError("Expected four-bit plaintext and ciphertext")
        keys = sorted(set(settings["matching_keys"]))
        if keys != [key for key in range(16) if encrypt(key, plaintext) == ciphertext]:
            raise ValueError("Saved target keys disagree with the toy cipher")
        settings["matching_keys"] = ";".join(f"0x{key:X}" for key in keys)

        circuits = {}
        matrices = {}
        for entry in payload["experiment_counts"]:
            layout = entry["physical_key_qubits"]
            if len(layout) != 4 or len(set(layout)) != 4:
                raise ValueError("Expected an ordered layout of four distinct measured qubits")
            signature = tuple(entry[field] if field != "physical_key_qubits"
                              else ";".join(map(str, layout)) for field in CIRCUIT_FIELDS)
            if any(value is None or value == "" for value in signature) or signature in circuits:
                raise ValueError("Missing or duplicate circuit settings")
            counts = entry["counts"]
            hits, shots = count_hits(counts, keys)
            layout_key = ",".join(map(str, layout))
            if layout_key not in matrices:
                calibration = payload["readout_calibration_counts"][layout_key]
                zero, one = calibration["zero"], calibration["one"]
                for endpoint in (zero, one):
                    if count_hits(endpoint, ())[1] != settings["shots_per_circuit"]:
                        raise ValueError("Readout calibration shot count differs from the job settings")
                matrices[layout_key] = readout_matrix(zero, one)
            if shots != settings["shots_per_circuit"]:
                raise ValueError("Recorded shot count differs from the job settings")
            corrected = mitigate_readout(counts, matrices[layout_key])
            circuits[signature] = Recovery(hits, shots, sum(corrected[key] for key in keys))
        if not circuits:
            raise ValueError("No experiment circuits")
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as error:
        raise ValueError(f"{path}: {error}") from error
    return job_id, dd, settings, circuits


def compare_pair(off_path, on_path, pair_number=1):
    off_id, off_dd, settings, off_circuits = read_job(off_path)
    on_id, on_dd, on_settings, on_circuits = read_job(on_path)
    if off_dd or not on_dd or off_id == on_id:
        raise ValueError("Supply distinct jobs in DD-OFF, DD-ON order")
    mismatches = [field for field in PAIR_FIELDS if settings[field] != on_settings[field]]
    if mismatches:
        raise ValueError(f"Incompatible jobs {off_id} and {on_id}: {', '.join(mismatches)}")
    if off_circuits.keys() != on_circuits.keys():
        raise ValueError(f"Incompatible circuit settings for jobs {off_id} and {on_id}; "
                         "check rounds, implementation, physical layout, depth and gate counts")

    rows = []
    for signature, off in sorted(off_circuits.items()):
        on = on_circuits[signature]
        delta, low, high = raw_difference(off, on)
        rows.append(dict(settings, **dict(zip(CIRCUIT_FIELDS, signature)), pair=pair_number,
                         off_job=off_id, on_job=on_id, off_hits=off.hits, on_hits=on.hits,
                         off_raw_pct=100 * off.raw, on_raw_pct=100 * on.raw,
                         dd_raw_pp=delta, dd_ci_low_pp=low, dd_ci_high_pp=high,
                         off_corrected_pct=100 * off.corrected,
                         on_corrected_pct=100 * on.corrected,
                         off_readout_pp=100 * (off.corrected - off.raw),
                         on_readout_pp=100 * (on.corrected - on.raw)))
    return rows


def verify_csv(path, rows, state):
    """Check reconstructed counts and estimates against the pilot CSV sidecar."""
    signature = ("iteration", "layout", "implementation", "physical_key_qubits")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        records = list(csv.DictReader(handle))
    indexed = {tuple(record[field] for field in signature): record for record in records}
    if len(indexed) != len(records) or len(indexed) != len(rows):
        raise ValueError(f"{path}: missing or duplicate circuit rows")
    for row in rows:
        key = tuple(str(row[field]) for field in signature)
        record = indexed.get(key)
        if record is None:
            raise ValueError(f"{path}: missing circuit {key}")
        expected = {
            "job_id": row[f"{state}_job"], "dynamical_decoupling": str(state == "on"),
            "shots": str(row["shots_per_circuit"]),
            "plaintext": f"0x{row['plaintext']:X}", "ciphertext": f"0x{row['ciphertext']:X}",
        }
        for field in ("backend", "calibration_set_id", "use_metrics", "optimization_level",
                      "transpiler_seed", "matching_keys", "circuit_depth", "r_gates", "cz_gates"):
            expected[field] = str(row[field])
        for field, value in expected.items():
            if record.get(field) != value:
                raise ValueError(f"{path}: CSV {field} disagrees with JSON for circuit {key}")
        for field, metric in (("raw_success", "raw"), ("mitigated_success", "corrected")):
            if not isclose(float(record[field]), row[f"{state}_{metric}_pct"] / 100,
                           rel_tol=0, abs_tol=1e-10):
                raise ValueError(f"{path}: CSV {field} disagrees with JSON for circuit {key}")


def row_label(row):
    qubits = row["physical_key_qubits"].replace(";", ",")
    return (f"Pair {row['pair']} · {row['matching_keys']} · {row['iteration']} rounds\n"
            f"{row['implementation']} · qubits {qubits}")


def write_plots(output, groups):
    import matplotlib.pyplot as plt

    adjustment_limit = 1.15 * max(1, max(abs(row[f"{state}_readout_pp"])
                                         for _, rows in groups for row in rows
                                         for state in ("off", "on")))
    effect_limit = 1.15 * max(1, max(abs(row[field]) for _, rows in groups for row in rows
                                     for field in ("dd_ci_low_pp", "dd_ci_high_pp")))
    for kind, filename, heading in (
        ("raw", "raw_recovery.png", "Raw key recovery"),
        ("effect", "dd_difference.png", "Raw recovery difference with DD"),
        ("readout", "readout_adjustment.png", "Readout calibration adjusts the estimate\nMeasured outcomes stay the same"),
    ):
        heights = [max(1.7, len(rows) * 0.9) for _, rows in groups]
        fig, axes = plt.subplots(len(groups), 1, squeeze=False, layout="constrained",
                                 figsize=(9, sum(heights) + 1.7),
                                 gridspec_kw={"height_ratios": heights})
        for axis, (title, rows) in zip(axes[:, 0], groups):
            for i, row in enumerate(rows):
                if kind == "effect":
                    delta = row["dd_raw_pp"]
                    axis.errorbar(delta, i, xerr=[[delta - row["dd_ci_low_pp"]],
                                                  [row["dd_ci_high_pp"] - delta]],
                                  fmt="o", color="#323744", capsize=4)
                    continue
                for state, offset, color in (("off", -0.15, "#386cb0"),
                                             ("on", 0.15, "#bd5429")):
                    position = i + offset
                    label = f"DD {state.upper()}" if i == 0 else None
                    if kind == "raw":
                        percent = row[f"{state}_raw_pct"]
                        low, high = wilson(row[f"{state}_hits"], row["shots_per_circuit"])
                        axis.errorbar(percent, position, xerr=[[max(0, percent - 100 * low)],
                                                               [max(0, 100 * high - percent)]],
                                      fmt="o", color=color, capsize=3, label=label)
                    else:
                        axis.scatter(row[f"{state}_readout_pp"], position, color=color, label=label)
            axis.set_yticks(range(len(rows)), [row_label(row) for row in rows])
            axis.set_ylim(len(rows) - 0.5, -0.5)
            axis.grid(axis="x", alpha=0.25)
            axis.set_title(title, loc="left")
            if kind == "raw":
                axis.set_xlim(0, 100)
                axis.set_xlabel("Observed correct outcomes (%) · 95% Wilson shot intervals")
            else:
                axis.axvline(0, color="0.5", linewidth=1)
                if kind == "effect":
                    axis.set_xlim(-effect_limit, effect_limit)
                    axis.set_xlabel("Raw DD ON minus DD OFF (pp) · 95% Newcombe shot intervals")
                else:
                    axis.set_xlim(-adjustment_limit, adjustment_limit)
                    axis.set_xlabel("Adjusted estimate minus raw recovery (pp) · point estimates")
        if kind != "effect":
            handles, labels = axes[0, 0].get_legend_handles_labels()
            fig.legend(handles, labels, loc="outside lower center", ncols=2)
        fig.suptitle(heading)
        fig.savefig(output / filename, dpi=160)
        plt.close(fig)


def write_report(output, rows):
    groups = [(title, group) for title, group in (
        ("Grover circuits", [row for row in rows if row["iteration"] > 0]),
        ("Zero-round controls", [row for row in rows if row["iteration"] == 0]),
    ) if group]
    output.mkdir(parents=True, exist_ok=True)
    with (output / "dd_comparison.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    text = ["# Dynamical decoupling and readout mitigation\n",
            "Raw recovery counts every shot and is the observed probability of measuring a correct "
            "key. DD changes the executed pulse schedule. Readout mitigation uses the same shots "
            "and the job's own two-state calibration to adjust the estimated probability. It cannot "
            "change an observed outcome. The target key is used only to score outcomes.\n"]
    for title, group in groups:
        text.extend([f"## {title}\n",
                     "| Pair | Key | Rounds | Measured qubits | Raw OFF | Raw ON | Raw ON−OFF (95% interval), pp | Corrected OFF | Corrected ON | Readout shift OFF / ON, pp |",
                     "|---|---|---:|---|---:|---:|---:|---:|---:|---:|"])
        for row in group:
            text.append("| {pair} | {matching_keys} | {iteration} | {physical_key_qubits} | "
                        "{off_hits}/{shots_per_circuit} ({off_raw_pct:.2f}%) | "
                        "{on_hits}/{shots_per_circuit} ({on_raw_pct:.2f}%) | {dd_raw_pp:+.2f} "
                        "[{dd_ci_low_pp:+.2f}, {dd_ci_high_pp:+.2f}] | {off_corrected_pct:.2f}% | "
                        "{on_corrected_pct:.2f}% | {off_readout_pp:+.2f} / {on_readout_pp:+.2f} |".format(**row))
        text.append("")
    pair_count = len({row["pair"] for row in rows})
    text.extend(["## Interpretation\n",
                 f"Number of distinct job pairs: {pair_count}. The comparisons provide preliminary "
                 "evidence for the tested conditions. Each pair matches distinct jobs on recorded settings. The "
                 "95% Newcombe intervals assume independent binomial shots and quantify shot "
                 "noise only. A shared calibration-set ID does not rule out temporal drift or "
                 "differences in the job-local readout calibrations. Matching gate counts and "
                 "measured qubits cannot establish pulse-schedule equivalence. Repeats and "
                 "targets are shown individually. Pooling shots would assume that each DD setting "
                 "has a stable recovery probability across jobs. A between-job variance model "
                 "needs more independent repeats. The readout shift is descriptive and has "
                 "calibration and shot uncertainty.\n",
                 "The counts exports identify jobs and recorded circuit settings. Export "
                 "filenames give save times. They cannot establish hardware execution order "
                 "or whether jobs were interleaved.\n",
                 "Zero-round controls check recovery near the ideal uniform-guess baseline "
                 "(6.25% for one correct key among 16). They are shallower circuits and do "
                 "not measure drift in a deeper circuit directly.\n",
                 "## What we can tell the professor\n",
                 "DD acts while the computer runs, so it can change how often it returns the "
                 "right key. Readout calibration uses the same answers to improve our estimate "
                 "of recovery before measurement error. The DD comparison covers only the jobs "
                 "listed above. Repeat the test with randomized DD order within time blocks, "
                 "across more keys and calibration periods, and record execution timestamps.\n",
                 "[Raw recovery plot](raw_recovery.png) · "
                 "[DD difference plot](dd_difference.png) · "
                 "[Readout adjustment plot](readout_adjustment.png) · [Full table](dd_comparison.csv)\n"])
    (output / "summary.md").write_text("\n".join(text), encoding="utf-8")
    write_plots(output, groups)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", nargs=2, type=Path, action="append", required=True,
                        metavar=("OFF_JSON", "ON_JSON"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--verify-csv", action="store_true",
                        help="cross-check each input against its sibling hardware-pilot CSV")
    args = parser.parse_args()
    rows = []
    seen_jobs = set()
    try:
        for number, (off, on) in enumerate(args.pair, start=1):
            pair_rows = compare_pair(off, on, number)
            job_ids = {pair_rows[0]["off_job"], pair_rows[0]["on_job"]}
            if seen_jobs & job_ids:
                raise ValueError("An input job was used in more than one pair")
            if args.verify_csv:
                for path, state in ((off, "off"), (on, "on")):
                    sidecar = path.with_name(path.stem.removesuffix("_counts") + ".csv")
                    verify_csv(sidecar, pair_rows, state)
            seen_jobs.update(job_ids)
            rows.extend(pair_rows)
    except (ValueError, KeyError, OSError) as error:
        parser.error(str(error))
    write_report(args.output_dir, rows)
    print(f"Wrote {len(rows)} circuit comparisons to {args.output_dir}")


if __name__ == "__main__":
    main()
