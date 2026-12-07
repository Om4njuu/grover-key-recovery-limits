"""Create success and layout-comparison plots from experiment result rows."""

import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Iterable, Mapping


def write_experiment_plots(
    rows: Iterable[Mapping[str, object]],
    output_prefix: Path,
) -> list[Path]:
    """Write success-by-iteration and, when possible, layout-difference plots.

    Rows may come from a single interactive run or from the batch CSV. Success
    estimates are averaged over pairs within each simulator seed, then over
    seeds. The layout plot shows fixed-minus-auto success for each pair after
    averaging its available seeds.
    """
    data = rows if isinstance(rows, list) else list(rows)
    if not data:
        print("No result rows available; skipping plots.")
        return []

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:
        print(f"Plots skipped because matplotlib is unavailable: {exc}")
        return []

    iteration_set = set()
    pair_set = set()
    seed_set = set()
    shot_set = set()
    output_prefix = Path(output_prefix)
    output_prefix.parent.mkdir(parents=True, exist_ok=True)

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 12,
        "axes.labelsize": 10,
        "figure.titlesize": 15,
        "axes.spines.top": False,
        "axes.spines.right": False,
    })

    # Average pairs within each seed first, so repeated pairs are not treated
    # as extra independent simulator seeds in the confidence interval.
    seed_values = defaultdict(list)
    ideal_values = defaultdict(list)
    pair_values = defaultdict(list)
    raw_errors = defaultdict(list)
    for row in data:
        seed = int(row["seed"])
        iteration = int(row["iteration"])
        layout = str(row["layout"])
        plaintext = str(row.get("plaintext", "0x0"))
        ciphertext = str(row.get("ciphertext", "0x0"))
        shot_count = int(row.get("shots", 0))
        ideal_success = float(row["ideal_success"])
        raw_success = float(row["raw_success"])
        raw_se = float(row.get("raw_se", 0.0))
        iteration_set.add(iteration)
        pair_set.add((plaintext, ciphertext))
        seed_set.add(seed)
        if shot_count > 0:
            shot_set.add(shot_count)
        seed_values[(seed, iteration, layout)].append(raw_success)
        ideal_values[iteration].append(ideal_success)
        pair_values[(plaintext, ciphertext, iteration, layout)].append(raw_success)
        raw_errors[(iteration, layout)].append(raw_se)

    iterations = sorted(iteration_set)
    pairs = sorted(pair_set)
    seeds = sorted(seed_set)
    shots = sorted(shot_set)

    success_means = {}
    success_errors = {}
    for iteration in iterations:
        for layout in ("auto", "fixed"):
            seed_means = [
                statistics.fmean(seed_values[(seed, iteration, layout)])
                for seed in seeds
                if (seed, iteration, layout) in seed_values
            ]
            if not seed_means:
                continue
            success_means[(iteration, layout)] = statistics.fmean(seed_means)
            if len(seed_means) > 1:
                sem = statistics.stdev(seed_means) / math.sqrt(len(seed_means))
                success_errors[(iteration, layout)] = 1.984 * sem
            else:
                # A single run has a binomial standard error in its detail row.
                success_errors[(iteration, layout)] = statistics.fmean(
                    raw_errors[(iteration, layout)]
                )

    baseline = 1 / 16
    x_values = iterations
    ideal_means = [statistics.fmean(ideal_values[i]) for i in iterations]
    blue, orange, dark, gray = "#0072B2", "#D55E00", "#222222", "#777777"

    fig, (ax_full, ax_zoom) = plt.subplots(
        1, 2, figsize=(11.2, 5.4), gridspec_kw={"width_ratios": [1, 1]}
    )
    pair_title = (
        f"P={pairs[0][0]}, C={pairs[0][1]}"
        if len(pairs) == 1 else f"{len(pairs)} plaintext/ciphertext pairs"
    )
    fig.suptitle(f"Grover success by iteration ({pair_title})", y=0.98)
    shots_note = f"{shots[0]} shots/circuit" if len(shots) == 1 else "multiple shot settings"
    fig.text(
        0.5, 0.925,
        f"{len(pairs)} pairs; {len(seeds)} simulator seeds; {shots_note}",
        ha="center", color="#444444",
    )
    for ax in (ax_full, ax_zoom):
        ax.axhline(
            baseline * 100, color=gray, linestyle=(0, (3, 2)), linewidth=1.3,
            label="Random-guess baseline (6.25%)", zorder=1,
        )
        ax.set_xticks(x_values, [str(i) for i in iterations])
        ax.set_xlabel("Grover iterations")
        ax.grid(axis="y", color="#D9DDE2", linewidth=0.7)

    ax_full.plot(
        x_values, [value * 100 for value in ideal_means], color=dark,
        linestyle="--", marker="D", markersize=5, linewidth=1.8,
        label="Ideal (no noise)", zorder=4,
    )
    for layout, color, marker, label in (
        ("auto", blue, "o", "Auto layout"),
        ("fixed", orange, "s", "Fixed-start layout"),
    ):
        if not any((i, layout) in success_means for i in iterations):
            continue
        x = [i for i in iterations if (i, layout) in success_means]
        y = [success_means[(i, layout)] * 100 for i in x]
        err = [success_errors[(i, layout)] * 100 for i in x]
        for ax in (ax_full, ax_zoom):
            ax.errorbar(
                x, y, yerr=err, color=color, marker=marker, markersize=6,
                linewidth=2, capsize=3, label=label, zorder=5,
            )

    ax_full.set_title("Full probability range")
    ax_full.set_ylabel("Correct-key success (%)")
    ax_full.set_ylim(0, 103)
    ax_full.legend(frameon=False, loc="upper left", fontsize=8.5)
    ax_zoom.set_title("Noisy results, enlarged")
    ax_zoom.set_ylim(4.5, 25)
    ax_zoom.set_ylabel("Correct-key success (%)")
    ax_zoom.legend(frameon=False, loc="upper right", fontsize=8.5)
    if len(seeds) > 1:
        ci_note = (
            "Error bars: approximate 95% confidence intervals across seed-level means; "
            "each seed mean averages the available pairs."
        )
    else:
        ci_note = "Error bars: binomial standard errors for this run."
    fig.text(0.5, 0.045, ci_note, ha="center", fontsize=8, color="#555555")
    fig.tight_layout(rect=(0.02, 0.085, 0.98, 0.90))

    written = []
    for extension in ("png", "svg"):
        path = output_prefix.with_name(
            f"{output_prefix.name}_success_by_iteration.{extension}"
        )
        fig.savefig(
            path, dpi=240 if extension == "png" else None,
            bbox_inches="tight", facecolor="white",
        )
        written.append(path)
    plt.close(fig)

    # The layout comparison needs paired auto and fixed data for each pair,
    # iteration, and seed. It still works for a single-pair experiment.
    layout_differences = defaultdict(dict)
    for (plaintext, ciphertext, iteration, layout), values in pair_values.items():
        layout_differences[(plaintext, ciphertext, iteration)][layout] = statistics.fmean(values)
    differences = defaultdict(list)
    for (plaintext, ciphertext, iteration), layout_values in layout_differences.items():
        if "auto" in layout_values and "fixed" in layout_values:
            differences[iteration].append(
                (plaintext, ciphertext, layout_values["fixed"] - layout_values["auto"])
            )

    if all(differences.get(i) for i in iterations):
        fig, ax = plt.subplots(figsize=(10.5, 6.1))
        fig.suptitle("Fixed versus auto placement, pair by pair", y=0.98, fontsize=15)
        fig.text(
            0.5, 0.925,
            "Positive values favor fixed placement; each point is one pair averaged over available seeds",
            ha="center", color="#444444",
        )
        positions = list(range(1, len(iterations) + 1))
        preferred_colors = {0: "#777777", 1: blue, 3: "#009E73"}
        palette = plt.get_cmap("tab10")
        colors = [
            preferred_colors.get(iteration, palette(index % 10))
            for index, iteration in enumerate(iterations)
        ]
        values_by_iteration = [
            [entry[2] * 100 for entry in differences[i]] for i in iterations
        ]
        if len(pairs) > 1:
            box = ax.boxplot(
                values_by_iteration, positions=positions, widths=0.48,
                patch_artist=True, showfliers=False,
                medianprops={"color": dark, "linewidth": 1.5},
                whiskerprops={"color": "#555555"},
                capprops={"color": "#555555"},
            )
            for patch, color in zip(box["boxes"], colors):
                patch.set_facecolor(color)
                patch.set_alpha(0.22)
                patch.set_edgecolor(color)
                patch.set_linewidth(1.5)

        rng = random.Random(20261207)
        for xpos, iteration, color, values in zip(
            positions, iterations, colors, values_by_iteration
        ):
            jittered_x = [xpos + rng.uniform(-0.18, 0.18) for _ in values]
            ax.scatter(
                jittered_x, values, s=12, color=color, alpha=0.38,
                linewidths=0, zorder=2,
            )
            mean_difference = statistics.fmean(values)
            ax.scatter(
                [xpos], [mean_difference], marker="D", s=42, color=color,
                edgecolor="white", linewidth=0.7, zorder=4,
            )
            fixed_higher = sum(value > 0 for value in values)
            if len(pairs) == 1:
                note = "fixed higher" if mean_difference > 0 else "auto higher" if mean_difference < 0 else "same mean"
                label = f"mean {mean_difference:+.2f} pp\n{note}"
            elif iteration == 0:
                label = f"mean {mean_difference:+.2f} pp\nno consistent edge"
            else:
                label = f"mean {mean_difference:+.2f} pp\nfixed higher: {fixed_higher}/{len(values)}"
            ax.text(
                xpos, max(values) + 0.28, label, ha="center", va="bottom",
                fontsize=8.5, color=dark,
            )

        ax.axhline(
            0, color=dark, linestyle=(0, (4, 2)), linewidth=1.2,
            label="No difference",
        )
        ax.set_xticks(positions, [str(i) for i in iterations])
        ax.set_xlabel("Grover iterations")
        ax.set_ylabel("Fixed minus auto success (percentage points)")
        ax.grid(axis="y", color="#D9DDE2", linewidth=0.7)
        ax.set_xlim(0.45, len(iterations) + 0.55)
        ax.legend(frameon=False, loc="lower right")
        if len(pairs) > 1:
            note = "Boxes show the middle 50% of pair differences; diamonds mark the all-pair mean."
        else:
            note = "Each point compares the two layouts for this pair and iteration count."
        fig.text(0.5, 0.035, note, ha="center", fontsize=8.5, color="#555555")
        fig.tight_layout(rect=(0.03, 0.075, 0.97, 0.89))
        for extension in ("png", "svg"):
            path = output_prefix.with_name(
                f"{output_prefix.name}_fixed_vs_auto_by_pair.{extension}"
            )
            fig.savefig(
                path, dpi=240 if extension == "png" else None,
                bbox_inches="tight", facecolor="white",
            )
            written.append(path)
        plt.close(fig)

    print("Updated experiment plots: " + ", ".join(str(path) for path in written))
    return written
