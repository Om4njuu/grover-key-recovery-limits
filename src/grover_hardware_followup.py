"""Run random-pair and explicit-placement follow-ups on live IQM Garnet.

Preview before submission. The random-pair mode samples pairs reproducibly;
the explicit-layout mode compares two user-specified 8-qubit starting maps.
"""

import argparse
import csv
import getpass
import json
import os
import random
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from qiskit import transpile
from qiskit import qpy
from iqm.qiskit_iqm import IQMProvider

from src.classical_search import CIPHERTEXT, PLAINTEXT, exhaustive_search
from src.grover_circuit import build_grover_circuit, ideal_success_probability
from src.quantum_oracle import NUM_BITS
from src.readout_mitigation import (
    build_readout_calibration_circuits,
    counts_to_probabilities,
    mitigate_readout,
    readout_matrix,
)
from grover_hardware_pilot import compile_calibrations, compile_experiments


def parse_pair(value):
    try:
        plaintext_text, ciphertext_text = value.split(":", 1)
        plaintext = int(plaintext_text, 16)
        ciphertext = int(ciphertext_text, 16)
    except (ValueError, TypeError) as exc:
        raise argparse.ArgumentTypeError("pair must use P:C hex format, such as 6:7") from exc
    if not (0 <= plaintext < 16 and 0 <= ciphertext < 16):
        raise argparse.ArgumentTypeError("pair values must each be one hex digit (0-F)")
    return plaintext, ciphertext


def parse_layout(value):
    try:
        name, values = value.split(":", 1)
        layout = [int(item) for item in values.split(",")]
    except (ValueError, TypeError) as exc:
        raise argparse.ArgumentTypeError(
            "layout must use NAME:q0,q1,...,q7 with zero-based physical qubits"
        ) from exc
    if not name or len(layout) != 8 or len(set(layout)) != 8:
        raise argparse.ArgumentTypeError("each named layout must contain 8 unique qubit indices")
    if any(qubit < 0 or qubit >= 20 for qubit in layout):
        raise argparse.ArgumentTypeError("Garnet physical qubit indices must be from 0 to 19")
    return name, layout


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plaintext", type=lambda x: int(x, 16), default=PLAINTEXT)
    parser.add_argument("--ciphertext", type=lambda x: int(x, 16), default=CIPHERTEXT)
    parser.add_argument("--pairs", type=parse_pair, nargs="+",
                        help="explicit pairs in P:C hex format; e.g. 0:4 2:0")
    parser.add_argument("--random-pairs", type=int,
                        help="sample this many pairs from all 256, excluding --exclude-pairs")
    parser.add_argument("--pair-seed", type=int, default=20261209,
                        help="seed for reproducible random pair selection (default: 20261209)")
    parser.add_argument("--exclude-pairs", type=parse_pair, nargs="*", default=[],
                        help="pairs omitted from random sampling, in P:C format")
    parser.add_argument("--iterations", type=int, nargs="+", default=[0, 2])
    parser.add_argument("--shots", type=int, default=4096)
    parser.add_argument("--compare-layouts", action="store_true",
                        help="compare auto placement with a shared transpiler starting map")
    parser.add_argument("--layout-maps", type=parse_layout, nargs="+",
                        help="compare explicit 8-qubit maps; e.g. good:0,1,... bad:...")
    parser.add_argument("--no-use-metrics", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=Path("docs/hardware_pilot/followup"))
    parser.add_argument("--use-timeslot", action="store_true")
    parser.add_argument("--submit", action="store_true",
                        help="submit the compiled experiment and readout calibrations")
    args = parser.parse_args()

    if args.random_pairs is not None and args.pairs:
        parser.error("choose either --random-pairs or --pairs")
    if args.random_pairs is not None and args.random_pairs < 1:
        parser.error("--random-pairs must be positive")
    if args.layout_maps and args.compare_layouts:
        parser.error("use --layout-maps or --compare-layouts, not both")
    if args.layout_maps and len(args.layout_maps) < 2:
        parser.error("--layout-maps requires at least two named layouts")
    if args.layout_maps and len({name for name, _ in args.layout_maps}) != len(args.layout_maps):
        parser.error("layout names must be unique")
    if args.layout_maps and args.random_pairs is not None:
        parser.error("use explicit layout maps for a single pair, not random-pair mode")
    if not (0 <= args.plaintext < 16 and 0 <= args.ciphertext < 16):
        parser.error("plaintext and ciphertext must each be one hex digit (0-F)")
    if args.shots < 1 or any(iteration < 0 for iteration in args.iterations):
        parser.error("shots must be positive and iterations nonnegative")
    args.iterations = sorted(set(args.iterations))

    if args.random_pairs is not None:
        excluded = set(args.exclude_pairs)
        candidates = [
            (plaintext, ciphertext)
            for plaintext in range(16)
            for ciphertext in range(16)
            if (plaintext, ciphertext) not in excluded
        ]
        if args.random_pairs > len(candidates):
            parser.error("requested more random pairs than remain after exclusions")
        args.selected_pairs = random.Random(args.pair_seed).sample(
            candidates, args.random_pairs
        )
    else:
        args.selected_pairs = list(dict.fromkeys(
            args.pairs or [(args.plaintext, args.ciphertext)]
        ))
    return args


def hardware_plots(rows, output_prefix):
    """Write plots with pair-level error bars for multi-pair live studies."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:
        print(f"Plots skipped because matplotlib is unavailable: {exc}")
        return []

    pairs = sorted({(row["plaintext"], row["ciphertext"]) for row in rows})
    modes = list(dict.fromkeys(row["layout"] for row in rows))
    iterations = sorted({int(row["iteration"]) for row in rows})
    values = defaultdict(list)
    ideals = defaultdict(list)
    binomial_errors = defaultdict(list)
    for row in rows:
        key = (row["plaintext"], row["ciphertext"], int(row["iteration"]), row["layout"])
        values[key].append(float(row["raw_success"]))
        ideals[int(row["iteration"])].append(float(row["ideal_success"]))
        binomial_errors[key].append(float(row["raw_se"]))

    plt.rcParams.update({"font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False})
    colors = plt.get_cmap("tab10")
    fig, ax = plt.subplots(figsize=(8.6, 5.3))
    ax.axhline(6.25, color="#777777", linestyle="--", linewidth=1.2,
               label="Guessing baseline (6.25%)")
    ax.plot(iterations,
            [100 * statistics.fmean(ideals[i]) for i in iterations],
            color="#222222", marker="D", linestyle="--", label="Ideal")
    for mode_index, mode in enumerate(modes):
        means, errors = [], []
        for iteration in iterations:
            pair_values = [
                statistics.fmean(values[(p, c, iteration, mode)])
                for p, c in pairs if values[(p, c, iteration, mode)]
            ]
            if not pair_values:
                means.append(float("nan")); errors.append(0.0)
            else:
                means.append(100 * statistics.fmean(pair_values))
                if len(pair_values) > 1:
                    errors.append(100 * statistics.stdev(pair_values) / len(pair_values) ** 0.5)
                else:
                    only_pair = next(p for p in pairs
                                     if values[(p[0], p[1], iteration, mode)])
                    errors.append(100 * statistics.fmean(
                        binomial_errors[(only_pair[0], only_pair[1], iteration, mode)]
                    ))
        ax.errorbar(iterations, means, yerr=errors, marker="o", capsize=3,
                    linewidth=1.8, color=colors(mode_index), label=mode)
        if len(pairs) > 1:
            for iteration in iterations:
                for pair_index, (plaintext, ciphertext) in enumerate(pairs):
                    pair_values = values[(plaintext, ciphertext, iteration, mode)]
                    if pair_values:
                        ax.scatter(iteration + (pair_index - (len(pairs)-1)/2) * 0.018,
                                   100 * statistics.fmean(pair_values), s=15,
                                   color=colors(mode_index), alpha=0.28)
    ax.set_xticks(iterations)
    ax.set_xlabel("Grover iterations")
    ax.set_ylabel("Correct-key success (%)")
    ax.set_title(f"Live Garnet success ({len(pairs)} pair{'s' if len(pairs) != 1 else ''})")
    ax.grid(axis="y", alpha=0.25)
    ax.legend(frameon=False)
    error_note = ("Error bars: standard error across sampled pairs."
                  if len(pairs) > 1 else "Error bars: binomial standard error from shots.")
    fig.text(0.5, 0.015, error_note, ha="center", fontsize=8, color="#555555")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    output_prefix = Path(output_prefix)
    output_prefix.parent.mkdir(parents=True, exist_ok=True)
    written = []
    for extension in ("png", "svg"):
        path = output_prefix.with_name(f"{output_prefix.name}_success_by_iteration.{extension}")
        fig.savefig(path, bbox_inches="tight", facecolor="white",
                    dpi=240 if extension == "png" else None)
        written.append(path)
    plt.close(fig)

    if len(modes) >= 2:
        paired = defaultdict(list)
        for plaintext, ciphertext in pairs:
            for iteration in iterations:
                mode_means = {
                    mode: statistics.fmean(values[(plaintext, ciphertext, iteration, mode)])
                    for mode in modes if values[(plaintext, ciphertext, iteration, mode)]
                }
                if len(mode_means) >= 2:
                    paired[iteration].append((plaintext, ciphertext,
                                              mode_means[modes[1]] - mode_means[modes[0]]))
        if any(paired.values()):
            fig, ax = plt.subplots(figsize=(8.6, 5.3))
            for index, iteration in enumerate(iterations):
                diffs = paired[iteration]
                if not diffs:
                    continue
                x = [index + (j - (len(diffs)-1)/2) * 0.035 for j in range(len(diffs))]
                ax.scatter(x, [100 * item[2] for item in diffs],
                           color=colors(index), alpha=0.72, s=28)
                ax.scatter([index], [100 * statistics.fmean(item[2] for item in diffs)],
                           marker="D", color="#222222", s=42, zorder=4)
            ax.axhline(0, color="#555555", linestyle="--", linewidth=1.1)
            ax.set_xticks(range(len(iterations)), [str(i) for i in iterations])
            ax.set_xlabel("Grover iterations")
            ax.set_ylabel(f"{modes[1]} minus {modes[0]} success (percentage points)")
            ax.set_title("Paired placement comparison")
            ax.grid(axis="y", alpha=0.25)
            fig.tight_layout()
            for extension in ("png", "svg"):
                path = output_prefix.with_name(
                    f"{output_prefix.name}_placement_difference.{extension}"
                )
                fig.savefig(path, bbox_inches="tight", facecolor="white",
                            dpi=240 if extension == "png" else None)
                written.append(path)
            plt.close(fig)
    print("Updated experiment plots: " + ", ".join(str(path) for path in written))
    return written


def compiled_circuit_metadata(circuit, backend, logical_names=None):
    """Capture the complete logical-to-physical map and native gate loci."""
    if circuit.layout is None:
        raise RuntimeError(f"Compiled circuit {circuit.name!r} has no layout metadata")
    final_layout = [int(index) for index in circuit.layout.final_index_layout()]
    logical_names = logical_names or ["key0", "key1", "key2", "key3",
                                      "work0", "work1", "work2", "work3"]
    if len(final_layout) < len(logical_names):
        raise RuntimeError(
            f"Expected at least 8 mapped logical qubits, got {len(final_layout)}"
        )

    logical_to_physical = [
        {
            "logical_qubit": logical_names[index],
            "qiskit_physical_index": physical_index,
            "iqm_qubit_name": backend.index_to_qubit_name(physical_index),
        }
        for index, physical_index in enumerate(final_layout[:len(logical_names)])
    ]

    # Backend-width transpiled circuits use physical wire indices directly.
    # A compact circuit instead keeps its logical wire order, so translate each
    # operation's qargs through the saved final layout.
    physical_gate_loci = {}
    for instruction in circuit.data:
        gate = instruction.operation.name
        if gate not in {"r", "cz"}:
            continue
        wire_indices = [circuit.find_bit(qubit).index for qubit in instruction.qubits]
        if circuit.num_qubits > len(final_layout):
            physical_indices = wire_indices
        else:
            physical_indices = [final_layout[index] for index in wire_indices]
        physical_names = [backend.index_to_qubit_name(index) for index in physical_indices]
        locus = f"{gate}:" + "__".join(physical_names)
        physical_gate_loci[locus] = physical_gate_loci.get(locus, 0) + 1

    return {
        "circuit_name": circuit.name,
        "circuit_width": circuit.num_qubits,
        "depth": circuit.depth(),
        "operation_counts": {name: int(count) for name, count in circuit.count_ops().items()},
        "logical_to_physical": logical_to_physical,
        "native_gate_locus_counts": physical_gate_loci,
    }


def save_compiled_artifacts(
    args, backend, calibration_set_id, modes, data_items, calibration_items,
    submission_circuits, prefix,
):
    """Save transpiled circuits and mappings even when previewing only."""
    args.output_dir.mkdir(parents=True, exist_ok=True)
    qpy_path = args.output_dir / f"{prefix}_compiled_circuits.qpy"
    metadata_path = args.output_dir / f"{prefix}_compiled_metadata.json"
    with qpy_path.open("wb") as handle:
        qpy.dump(submission_circuits, handle)

    circuits = []
    for index, (plaintext, ciphertext, matching_keys, mode, iteration, circuit) in enumerate(data_items):
        record = {
            "qpy_index": index,
            "purpose": "grover_data",
            "plaintext": f"0x{plaintext:X}",
            "ciphertext": f"0x{ciphertext:X}",
            "matching_keys": [f"0x{value:X}" for value in matching_keys],
            "layout_mode": mode,
            "iteration": iteration,
            "physical_key_qubit_indices": [
                int(value) for value in circuit.layout.final_index_layout()[:NUM_BITS]
            ],
        }
        record.update(compiled_circuit_metadata(circuit, backend))
        circuits.append(record)

    for offset, (layout, state_index, circuit) in enumerate(calibration_items, start=len(data_items)):
        record = {
            "qpy_index": offset,
            "purpose": "readout_calibration",
            "physical_key_qubit_indices": list(layout),
            "prepared_key_state": "0" * NUM_BITS if state_index == 0 else "1" * NUM_BITS,
        }
        record.update(compiled_circuit_metadata(
            circuit, backend, [f"key{index}" for index in range(NUM_BITS)]
        ))
        circuits.append(record)

    metadata = {
        "backend": backend.name,
        "calibration_set_id": calibration_set_id,
        "use_metrics": not args.no_use_metrics,
        "iterations": args.iterations,
        "layouts": modes,
        "shots_per_circuit": args.shots,
        "pair_selection_seed": args.pair_seed if args.random_pairs is not None else None,
        "random_pair_count": args.random_pairs,
        "excluded_pairs": ([
            {"plaintext": f"0x{p:X}", "ciphertext": f"0x{c:X}"}
            for p, c in args.exclude_pairs
        ] if args.random_pairs is not None else []),
        "pairs": [
            {"plaintext": f"0x{p:X}", "ciphertext": f"0x{c:X}"}
            for p, c in args.selected_pairs
        ],
        "compiled_circuits_qpy": qpy_path.name,
        "circuits": circuits,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata, qpy_path, metadata_path


def main():
    args = arguments()
    token = os.environ.get("IQM_RESONANCE_TOKEN") or getpass.getpass(
        "IQM Resonance access token: "
    )
    provider = IQMProvider("https://resonance.iqm.tech/",
                           quantum_computer="garnet", token=token)
    backend = provider.get_backend(use_metrics=not args.no_use_metrics)
    calibration_set_id = str(getattr(
        backend, "calibration_set_id", getattr(backend, "_calibration_set_id", "unknown")
    ))

    modes = ([name for name, _ in args.layout_maps] if args.layout_maps
             else ["auto", "fixed"] if args.compare_layouts else ["auto"])
    data_items = []
    key_layouts = {}
    shared_layouts = {}
    for plaintext, ciphertext in args.selected_pairs:
        matching_keys = exhaustive_search(plaintext, ciphertext)
        if not matching_keys:
            raise SystemExit(f"No matching key for P=0x{plaintext:X}, C=0x{ciphertext:X}.")
        if args.layout_maps:
            base_circuits = [build_grover_circuit(plaintext, ciphertext, i, measure=True)
                             for i in args.iterations]
            compiled = {
                name: list(transpile(base_circuits, backend=backend,
                                     initial_layout=layout, optimization_level=1,
                                     seed_transpiler=7))
                for name, layout in args.layout_maps
            }
            shared_layouts[(plaintext, ciphertext)] = {
                name: layout for name, layout in args.layout_maps
            }
        else:
            compiled, shared = compile_experiments(
                plaintext, ciphertext, args.iterations, backend, args.compare_layouts
            )
            if shared is not None:
                shared_layouts[(plaintext, ciphertext)] = shared
        for mode, circuits in compiled.items():
            for iteration, circuit in zip(args.iterations, circuits):
                key = (plaintext, ciphertext, mode, iteration)
                key_layouts[key] = tuple(circuit.layout.final_index_layout()[:NUM_BITS])
                data_items.append((plaintext, ciphertext, matching_keys,
                                   mode, iteration, circuit))

    calibrations = compile_calibrations(backend, key_layouts)
    calibration_items = [
        (layout, state_index, circuit)
        for layout, circuits in calibrations.items()
        for state_index, circuit in enumerate(circuits)
    ]
    submission_circuits = [item[5] for item in data_items] + [
        item[2] for item in calibration_items
    ]

    print("IQM Garnet Grover follow-up")
    print("Pairs:", ", ".join(
        f"0x{p:X}->0x{c:X} (key 0x{exhaustive_search(p,c)[0]:X})"
        for p, c in args.selected_pairs
    ))
    if args.random_pairs is not None:
        print(f"Pair selection: {args.random_pairs} sampled from remaining pairs; seed={args.pair_seed}")
    print("Iterations:", args.iterations)
    print("Layouts:", ", ".join(modes))
    print(f"Backend: {backend.name}; calibration set: {calibration_set_id}")
    print("Current IQM quality metrics used:", not args.no_use_metrics)
    for pair, layouts in shared_layouts.items():
        print(f"Starting layouts for P=0x{pair[0]:X}, C=0x{pair[1]:X}: {layouts}")
    print(f"Data circuits: {len(data_items)}; distinct readout layouts: {len(calibrations)}; "
          f"calibration circuits: {len(calibration_items)}")
    print(f"Shots per circuit: {args.shots}; total planned shots: "
          f"{len(submission_circuits) * args.shots}")
    max_circuits = getattr(backend, "max_circuits", None)
    if max_circuits is not None and len(submission_circuits) > max_circuits:
        raise SystemExit(f"Plan has {len(submission_circuits)} circuits, exceeding backend limit {max_circuits}.")
    for plaintext, ciphertext, _, mode, iteration, circuit in data_items:
        print(f"  P=0x{plaintext:X}, C=0x{ciphertext:X}, {mode} iter {iteration}: "
              f"depth={circuit.depth()}, CZ={circuit.count_ops().get('cz', 0)}, "
              f"key qubits={key_layouts[(plaintext,ciphertext,mode,iteration)]}")
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    prefix = f"hardware_followup_{timestamp}"
    _, qpy_path, metadata_path = save_compiled_artifacts(
        args, backend, calibration_set_id, modes, data_items, calibration_items,
        submission_circuits, prefix,
    )
    print("Saved compiled circuits:", qpy_path)
    print("Saved full mapping and gate-locus metadata:", metadata_path)
    if not args.submit:
        print("Nothing submitted. Review the plan, then rerun with --submit.")
        return

    job = backend.run(submission_circuits, shots=args.shots, use_timeslot=args.use_timeslot)
    job_id = job.job_id()
    print("Submitted job:", job_id)
    result = job.result()
    calibration_counts = {}
    for index, (layout, state_index, _) in enumerate(calibration_items):
        calibration_counts.setdefault(layout, [None, None])[state_index] = result.get_counts(
            len(data_items) + index
        )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    prefix = f"{prefix}_results"
    csv_path = args.output_dir / f"{prefix}.csv"
    counts_path = args.output_dir / f"{prefix}_counts.json"
    fields = ["job_id", "backend", "calibration_set_id", "use_metrics",
              "plaintext", "ciphertext", "matching_keys", "iteration", "layout",
              "shots", "ideal_success", "raw_success", "raw_se", "mitigated_success",
              "physical_key_qubits", "circuit_depth", "r_gates", "cz_gates"]
    plot_rows = []
    experiment_counts = []
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for index, (plaintext, ciphertext, matching_keys, mode, iteration, circuit) in enumerate(data_items):
            counts = result.get_counts(index)
            key_layout = key_layouts[(plaintext, ciphertext, mode, iteration)]
            zero_counts, one_counts = calibration_counts[key_layout]
            probabilities = counts_to_probabilities(counts)
            raw = sum(probabilities[key] for key in matching_keys)
            corrected = mitigate_readout(counts, readout_matrix(zero_counts, one_counts))
            mitigated = sum(corrected[key] for key in matching_keys)
            raw_se = (raw * (1 - raw) / args.shots) ** 0.5
            ideal = ideal_success_probability(plaintext, ciphertext, iteration, matching_keys)
            operations = circuit.count_ops()
            writer.writerow({
                "job_id": job_id, "backend": backend.name,
                "calibration_set_id": calibration_set_id,
                "use_metrics": not args.no_use_metrics,
                "plaintext": f"0x{plaintext:X}", "ciphertext": f"0x{ciphertext:X}",
                "matching_keys": ";".join(f"0x{k:X}" for k in matching_keys),
                "iteration": iteration, "layout": mode, "shots": args.shots,
                "ideal_success": ideal, "raw_success": raw, "raw_se": raw_se,
                "mitigated_success": mitigated,
                "physical_key_qubits": ";".join(map(str, key_layout)),
                "circuit_depth": circuit.depth(), "r_gates": operations.get("r", 0),
                "cz_gates": operations.get("cz", 0),
            })
            plot_rows.append({"plaintext": f"0x{plaintext:X}",
                              "ciphertext": f"0x{ciphertext:X}", "iteration": iteration,
                              "layout": mode, "shots": args.shots,
                              "ideal_success": ideal, "raw_success": raw, "raw_se": raw_se})
            experiment_counts.append({
                "plaintext": f"0x{plaintext:X}", "ciphertext": f"0x{ciphertext:X}",
                "matching_keys": [f"0x{k:X}" for k in matching_keys],
                "layout": mode, "iteration": iteration, "counts": counts,
            })
            print(f"P=0x{plaintext:X}, C=0x{ciphertext:X}, {mode} iter {iteration}: "
                  f"raw={raw:.4f} +/- {raw_se:.4f}, mitigated={mitigated:.4f}, ideal={ideal:.4f}")

    counts_payload = {
        "job_id": job_id, "backend": backend.name,
        "calibration_set_id": calibration_set_id,
        "use_metrics": not args.no_use_metrics,
        "iterations": args.iterations,
        "layouts": modes,
        "pair_selection_seed": args.pair_seed if args.random_pairs is not None else None,
        "excluded_pairs": ([{"plaintext": f"0x{p:X}", "ciphertext": f"0x{c:X}"}
                            for p, c in args.exclude_pairs]
                           if args.random_pairs is not None else []),
        "pairs": [{"plaintext": f"0x{p:X}", "ciphertext": f"0x{c:X}"}
                  for p, c in args.selected_pairs],
        "starting_layouts": {
            f"0x{p:X}->0x{c:X}": layouts
            for (p, c), layouts in shared_layouts.items()
        },
        "shots_per_circuit": args.shots, "experiment_counts": experiment_counts,
        "readout_calibration_counts": {
            ",".join(map(str, layout)): {"zero": counts[0], "one": counts[1]}
            for layout, counts in calibration_counts.items()
        },
    }
    counts_path.write_text(json.dumps(counts_payload, indent=2), encoding="utf-8")
    print("Saved:", csv_path)
    print("Saved raw counts:", counts_path)
    hardware_plots(plot_rows, args.output_dir / prefix)


if __name__ == "__main__":
    main()
