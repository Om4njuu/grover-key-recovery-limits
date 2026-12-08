"""Recover and analyze a completed Grover ZNE job from saved result JSON."""

import argparse
import csv
import json
from pathlib import Path

from src.grover_circuit import ideal_success_probability
from src.readout_mitigation import counts_to_probabilities, mitigate_readout, readout_matrix
from src.grover_hardware_zne import bootstrap_zne


def load_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-json", type=Path, required=True,
                        help="IQM job-results-...-all.json export")
    parser.add_argument("--metadata", type=Path, required=True,
                        help="matching *_compiled_metadata.json from the ZNE run")
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--output-dir", type=Path,
                        default=Path("docs/hardware_pilot/zne"))
    return parser.parse_args()


def main():
    args = load_args()
    metadata = json.loads(args.metadata.read_text(encoding="utf-8"))
    provider_results = json.loads(args.result_json.read_text(encoding="utf-8"))
    circuits = metadata["circuits"]
    if len(provider_results) != len(circuits):
        raise SystemExit(
            f"Result file has {len(provider_results)} circuits but metadata has {len(circuits)}"
        )

    counts_by_index = {}
    for record in circuits:
        index = int(record["qpy_index"])
        counts = provider_results[index].get("sorted_counts")
        if counts is None:
            raise SystemExit(f"Result circuit {index} has no sorted_counts")
        counts_by_index[index] = {key: int(value) for key, value in counts.items()}
        expected = int(metadata["shots_per_circuit"])
        observed = int(round(provider_results[index].get("total_counts", 0)))
        if observed != expected:
            raise SystemExit(f"Circuit {index} has {observed} counts; expected {expected}")

    calibration_counts = {}
    for record in circuits:
        if record["purpose"] != "readout_calibration":
            continue
        layout = tuple(record["physical_key_qubit_indices"])
        state = record["prepared_key_state"]
        state_index = 0 if state == "0000" else 1
        calibration_counts.setdefault(layout, [None, None])[state_index] = counts_by_index[
            int(record["qpy_index"])
        ]
    if any(None in values for values in calibration_counts.values()):
        raise SystemExit("A readout layout is missing a zero or one calibration circuit")

    matching_keys = [int(value, 16) for value in metadata["matching_keys"]]
    shots = int(metadata["shots_per_circuit"])
    grouped = {}
    raw_counts = []
    for record in circuits:
        if record["purpose"] != "grover_data":
            continue
        index = int(record["qpy_index"])
        counts = counts_by_index[index]
        layout = tuple(record["physical_key_qubit_indices"])
        probabilities = counts_to_probabilities(counts)
        raw = sum(probabilities[key] for key in matching_keys)
        raw_se = (raw * (1 - raw) / shots) ** 0.5
        corrected = mitigate_readout(counts, readout_matrix(*calibration_counts[layout]))
        mitigated = sum(corrected[key] for key in matching_keys)
        mode = record["layout_mode"]
        iteration = int(record["iteration"])
        scale = int(record["noise_scale"])
        grouped.setdefault((mode, iteration), {})[scale] = {
            "raw_success": raw, "raw_se": raw_se,
            "mitigated_success": mitigated, "counts": counts,
            "key_layout": layout, "cz_count": int(record["cz_gates"]),
        }
        raw_counts.append({
            "layout": mode, "iteration": iteration,
            "noise_scale": scale, "counts": counts,
        })

    rows = []
    modes = list(metadata["layouts"])
    for (mode, iteration), values in grouped.items():
        if set(values) != {1, 3}:
            raise SystemExit(f"{mode} iteration {iteration} needs scales 1 and 3")
        one, three = values[1], values[3]
        if one["key_layout"] != three["key_layout"]:
            raise SystemExit(f"Readout layout differs across scales for {mode} iteration {iteration}")
        raw_zne = (3 * one["raw_success"] - three["raw_success"]) / 2
        raw_zne_se = ((1.5 * one["raw_se"]) ** 2 +
                      (0.5 * three["raw_se"]) ** 2) ** 0.5
        raw_zne_delta = raw_zne - one["raw_success"]
        raw_zne_delta_se = ((one["raw_se"] ** 2 + three["raw_se"] ** 2) ** 0.5) / 2
        mitigated_zne = (3 * one["mitigated_success"] -
                         three["mitigated_success"]) / 2
        bootstrap_errors = bootstrap_zne(
            one["counts"], three["counts"], calibration_counts[one["key_layout"]],
            matching_keys, seed=20261209 + iteration + modes.index(mode),
        )
        ideal = ideal_success_probability(
            int(metadata["plaintext"], 16), int(metadata["ciphertext"], 16),
            iteration, matching_keys,
        )
        rows.append({
            "job_id": args.job_id, "backend": metadata["backend"],
            "calibration_set_id": metadata["calibration_set_id"],
            "plaintext": metadata["plaintext"], "ciphertext": metadata["ciphertext"],
            "matching_keys": ";".join(f"0x{k:X}" for k in matching_keys),
            "layout": mode, "iteration": iteration, "shots_per_scale": shots,
            "ideal_success": ideal,
            "raw_success_scale_1": one["raw_success"],
            "raw_se_scale_1": one["raw_se"],
            "raw_success_scale_3": three["raw_success"],
            "raw_se_scale_3": three["raw_se"],
            "raw_zne_linear": raw_zne, "raw_zne_linear_se": raw_zne_se,
            "raw_zne_minus_scale_1": raw_zne_delta,
            "raw_zne_minus_scale_1_se": raw_zne_delta_se,
            "mitigated_success_scale_1": one["mitigated_success"],
            "mitigated_success_scale_3": three["mitigated_success"],
            "mitigated_zne_linear": mitigated_zne,
            "mitigated_zne_bootstrap_se": bootstrap_errors[2],
            "mitigated_zne_minus_scale_1": mitigated_zne - one["mitigated_success"],
            "mitigated_zne_minus_scale_1_bootstrap_se": bootstrap_errors[3],
            "cz_scale_1": one["cz_count"], "cz_scale_3": three["cz_count"],
        })
        print(f"{mode} iter {iteration}: raw c1={one['raw_success']:.4f} "
              f"+/- {one['raw_se']:.4f}, c3={three['raw_success']:.4f} "
              f"+/- {three['raw_se']:.4f}, raw ZNE={raw_zne:.4f} +/- {raw_zne_se:.4f}; "
              f"ZNE-scale1={raw_zne_delta:+.4f} +/- {raw_zne_delta_se:.4f}; "
              f"readout-mitigated ZNE={mitigated_zne:.4f} "
              f"+/- {bootstrap_errors[2]:.4f}, ideal={ideal:.4f}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    prefix = args.result_json.stem.replace("-all", "")
    csv_path = args.output_dir / f"{prefix}_zne_analysis.csv"
    counts_path = args.output_dir / f"{prefix}_zne_counts.json"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    counts_path.write_text(json.dumps({
        "job_id": args.job_id,
        "backend": metadata["backend"],
        "calibration_set_id": metadata["calibration_set_id"],
        "shots_per_circuit": shots,
        "experiment_counts": raw_counts,
        "readout_calibration_counts": {
            ",".join(map(str, layout)): {"zero": values[0], "one": values[1]}
            for layout, values in calibration_counts.items()
        },
    }, indent=2), encoding="utf-8")
    print("Saved:", csv_path)
    print("Saved recovered counts:", counts_path)


if __name__ == "__main__":
    main()
