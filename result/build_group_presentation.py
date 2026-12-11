"""Build the 10-minute, three-speaker Grover project presentation.

Run from the repository root with python-pptx and matplotlib installed:
    python docs/build_group_presentation.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUTPUT = DOCS / "Grover_10min_Group_Presentation.pptx"
W, H = 13.333, 7.5

NAVY = "14233B"
BLUE = "2674C8"
TEAL = "13A89E"
GOLD = "E5A93D"
RED = "D85B53"
INK = "243247"
MUTED = "65748A"
PAPER = "F4F7FB"
WHITE = "FFFFFF"
PALE_BLUE = "E6F0FC"
PALE_TEAL = "E3F5F2"
PALE_GOLD = "FBF2DF"
PALE_RED = "FBE9E7"


def rgb(hex_color):
    return RGBColor.from_string(hex_color)


def set_bg(slide, color=PAPER):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(color)


def textbox(slide, x, y, w, h, text, size=18, color=INK, bold=False,
            align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP, margin=0.06,
            font="Aptos", italic=False):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(margin)
    frame.margin_right = Inches(margin)
    frame.margin_top = Inches(margin)
    frame.margin_bottom = Inches(margin)
    frame.vertical_anchor = valign
    for i, line in enumerate(text.split("\n")):
        p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        p.text = line
        p.alignment = align
        p.space_after = Pt(4)
        for run in p.runs:
            run.font.name = font
            run.font.size = Pt(size)
            run.font.bold = bold
            run.font.italic = italic
            run.font.color.rgb = rgb(color)
    return shape


def rect(slide, x, y, w, h, fill, radius=True, line=None):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(fill)
    shape.line.fill.background() if line is None else None
    if line:
        shape.line.color.rgb = rgb(line)
        shape.line.width = Pt(1)
    return shape


def card(slide, x, y, w, h, title, body, accent=BLUE, fill=WHITE,
         title_size=17, body_size=13):
    rect(slide, x, y, w, h, fill)
    rect(slide, x, y, 0.09, h, accent, radius=False)
    textbox(slide, x + 0.2, y + 0.15, w - 0.35, 0.35, title,
            size=title_size, color=NAVY, bold=True)
    textbox(slide, x + 0.2, y + 0.55, w - 0.35, h - 0.65, body,
            size=body_size, color=INK)


def footer(slide, page, label="10-MIN GROUP PRESENTATION"):
    textbox(slide, 0.55, 7.12, 9.2, 0.2,
            f"{label}  •  Grover key-recovery limits  •  {page:02d}",
            size=9, color=MUTED)


def topic_slide(prs, speaker, topic, timing, title, subtitle=""):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    rect(slide, 0, 0, W, 0.15, BLUE, radius=False)
    textbox(slide, 0.55, 0.34, 8.8, 0.24,
            f"{speaker.upper()}  /  {topic.upper()}",
            size=10, color=TEAL, bold=True)
    textbox(slide, 11.2, 0.32, 1.55, 0.28, timing,
            size=10, color=BLUE, bold=True, align=PP_ALIGN.RIGHT)
    textbox(slide, 0.55, 0.73, 12.1, 0.55, title,
            size=27, color=NAVY, bold=True)
    if subtitle:
        textbox(slide, 0.58, 1.3, 12.0, 0.35, subtitle,
                size=12, color=MUTED)
    return slide


def make_charts():
    plt.rcParams.update({"font.size": 10, "axes.titlesize": 12,
                         "axes.labelsize": 10, "figure.facecolor": "white"})

    # Expanded Fake Garnet sweep: 256 pairs, 20 seeds, 512 shots/circuit.
    it = np.arange(6)
    ideal = [6.25, 47.27, 90.84, 96.13, 58.17, 12.55]
    fake_auto = [6.25, 18.40, 16.98, 12.88, 8.23, 8.45]
    fake_fixed = [6.25, 18.44, 16.21, 11.69, 8.86, 7.73]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.1), gridspec_kw={"width_ratios": [1, 1.25]})
    axes[0].plot(it, ideal, marker="o", linewidth=2.5, color="#2674C8")
    axes[0].set_title("Ideal statevector")
    axes[0].set_ylim(0, 105)
    axes[0].set_ylabel("Correct-key success (%)")
    axes[0].set_xticks(it)
    axes[0].set_xlabel("Grover rounds")
    axes[0].grid(axis="y", alpha=.22)
    axes[1].plot(it, fake_auto, marker="o", linewidth=2.2, label="Fake Garnet · auto", color="#2674C8")
    axes[1].plot(it, fake_fixed, marker="s", linewidth=2.2, label="Fake Garnet · fixed", color="#13A89E")
    axes[1].axhline(6.25, color="#7B8795", linestyle="--", linewidth=1.5, label="Guessing baseline")
    axes[1].set_title("Noisy simulation (zoomed)")
    axes[1].set_ylim(0, 23)
    axes[1].set_xticks(it)
    axes[1].set_xlabel("Grover rounds")
    axes[1].grid(axis="y", alpha=.22)
    axes[1].legend(frameon=False, loc="upper right", fontsize=8)
    fig.suptitle("More ideal amplification; larger circuits lose noisy success", fontsize=15, color="#14233B")
    fig.tight_layout(rect=[0, 0, 1, .92])
    fake_chart = DOCS / "all_pairs_0_5_presentation_chart.png"
    fig.savefig(fake_chart, dpi=180, bbox_inches="tight")
    plt.close(fig)

    # Direct model comparison on the same randomly sampled eight pairs.
    it3 = np.arange(3)
    ideal3 = [6.25, 47.27, 90.84]
    fake8 = [6.19, 18.48, 16.82]
    live8 = [5.52, 7.11, 12.76]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.1), gridspec_kw={"width_ratios": [1, 1.25]})
    axes[0].plot(it3, ideal3, marker="o", linewidth=2.5, color="#2674C8")
    axes[0].set_title("Ideal (no noise)")
    axes[0].set_ylim(0, 100)
    axes[0].set_ylabel("Mean correct-key success (%)")
    axes[0].set_xticks(it3)
    axes[0].set_xlabel("Grover rounds")
    axes[0].grid(axis="y", alpha=.22)
    axes[1].plot(it3, fake8, marker="o", linewidth=2.3, label="Fake Garnet · auto", color="#13A89E")
    axes[1].plot(it3, live8, marker="s", linewidth=2.3, label="Live Garnet · raw", color="#D85B53")
    axes[1].axhline(6.25, color="#7B8795", linestyle="--", linewidth=1.5, label="Guessing baseline")
    axes[1].set_title("Same 8 pairs (zoomed)")
    axes[1].set_ylim(0, 22)
    axes[1].set_xticks(it3)
    axes[1].set_xlabel("Grover rounds")
    axes[1].grid(axis="y", alpha=.22)
    axes[1].legend(frameon=False, loc="upper right", fontsize=8)
    fig.suptitle("Fake Garnet and live Garnet rank 1 vs 2 rounds differently", fontsize=14, color="#14233B")
    fig.tight_layout(rect=[0, 0, 1, .92])
    comparison_chart = DOCS / "hardware_pilot/random_sample/model_comparison_8_pairs.png"
    fig.savefig(comparison_chart, dpi=180, bbox_inches="tight")
    plt.close(fig)

    # Completed live Garnet 0–10 iteration sweep.
    data_path = DOCS / "hardware_pilot/iteration_sweep_0_10/hardware_study_20261208_124733_UTC.csv"
    import csv
    with data_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    iterations = [int(row["iteration"]) for row in rows]
    raw = [100 * float(row["raw_success"]) for row in rows]
    se = [100 * float(row["raw_se"]) for row in rows]
    ideal = [100 * float(row["ideal_success"]) for row in rows]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.1), gridspec_kw={"width_ratios": [1, 1.25]})
    axes[0].plot(iterations, ideal, marker="o", linewidth=2.3, label="Ideal", color="#2674C8")
    axes[0].errorbar(iterations, raw, yerr=se, marker="s", linewidth=2, capsize=3,
                     label="Live Garnet · raw", color="#D85B53")
    axes[0].set_title("Full probability range")
    axes[0].set_ylim(0, 105)
    axes[0].set_ylabel("Correct-key success (%)")
    axes[0].set_xticks(iterations)
    axes[0].set_xlabel("Grover rounds")
    axes[0].grid(axis="y", alpha=.22)
    axes[0].legend(frameon=False, fontsize=8)
    axes[1].errorbar(iterations, raw, yerr=se, marker="s", linewidth=2.2, capsize=3,
                     label="Live Garnet · raw", color="#D85B53")
    axes[1].axhline(6.25, color="#7B8795", linestyle="--", linewidth=1.5, label="Guessing baseline")
    axes[1].set_title("Measured results (zoomed)")
    axes[1].set_ylim(0, 15)
    axes[1].set_xticks(iterations)
    axes[1].set_xlabel("Grover rounds")
    axes[1].grid(axis="y", alpha=.22)
    axes[1].legend(frameon=False, fontsize=8)
    fig.suptitle("One pair, one calibration set, 2,048 shots per circuit", fontsize=14, color="#14233B")
    fig.tight_layout(rect=[0, 0, 1, .92])
    hw_chart = DOCS / "hardware_pilot/iteration_sweep_0_10/presentation_iteration_sweep.png"
    fig.savefig(hw_chart, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return fake_chart, comparison_chart, hw_chart


def build_deck():
    fake_chart, comparison_chart, hw_chart = make_charts()
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)

    # Cover
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide, NAVY)
    rect(slide, 0, 0, 0.18, H, TEAL, radius=False)
    textbox(slide, 0.8, 0.72, 10.8, 0.35, "10-MINUTE GROUP PRESENTATION",
            size=13, color="8EE1D5", bold=True)
    textbox(slide, 0.8, 1.32, 11.3, 1.5,
            "Grover search under noise", size=38, color=WHITE, bold=True)
    textbox(slide, 0.84, 2.85, 10.8, 0.8,
            "What an 8-pair hardware sample reveals about toy-cipher key recovery",
            size=21, color="D5DFEC")
    rect(slide, 0.84, 4.15, 11.7, 1.55, "1E3453")
    textbox(slide, 1.1, 4.42, 3.3, 0.35, "SPEAKER 1  ·  3 MIN", size=15, color="8EE1D5", bold=True)
    textbox(slide, 1.1, 4.88, 3.3, 0.55, "Problem + code", size=18, color=WHITE)
    textbox(slide, 5.0, 4.42, 3.3, 0.35, "SPEAKER 2  ·  3 MIN", size=15, color="8EE1D5", bold=True)
    textbox(slide, 5.0, 4.88, 3.3, 0.55, "Simulation + mitigation", size=18, color=WHITE)
    textbox(slide, 8.9, 4.42, 3.3, 0.35, "SPEAKER 3  ·  3 MIN", size=15, color="8EE1D5", bold=True)
    textbox(slide, 8.9, 4.88, 3.3, 0.55, "Hardware + comparison", size=18, color=WHITE)
    textbox(slide, 0.85, 6.55, 11.5, 0.35,
            "9 minutes of speaking  +  1 minute for questions / transitions",
            size=13, color="D5DFEC")

    # Speaker 1, topic 1: problem
    slide = topic_slide(prs, "Speaker 1", "Topic 1 · Intro to the problem", "1:30",
                        "Can a quantum search find the key through a noisy circuit?",
                        "We use a small cipher so we can measure every part of the search.")
    card(slide, 0.65, 1.9, 3.8, 1.35, "Known plaintext", "P = 0x6", BLUE, PALE_BLUE, 16, 23)
    card(slide, 4.75, 1.9, 3.8, 1.35, "Known ciphertext", "C = 0x7", TEAL, PALE_TEAL, 16, 23)
    card(slide, 8.85, 1.9, 3.8, 1.35, "Find the matching key", "K = 0xB", GOLD, PALE_GOLD, 16, 23)
    textbox(slide, 0.8, 3.62, 11.8, 0.5,
            "Eₖ(P) = S(P XOR K)    •    4-bit key space = 16 candidates",
            size=22, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    card(slide, 1.0, 4.55, 3.45, 1.15, "Baseline", "Random guess: 1/16 = 6.25%", MUTED, WHITE, 15, 14)
    card(slide, 4.95, 4.55, 3.45, 1.15, "Oracle cost", "How deep and gate-heavy is the key check?", BLUE, WHITE, 15, 13)
    card(slide, 8.9, 4.55, 3.45, 1.15, "Noise + placement", "How do errors and qubit layout change success?", TEAL, WHITE, 15, 13)
    textbox(slide, 1.1, 6.1, 11.2, 0.45,
            "Scope: an educational resource study—not an attack on AES or real-world encryption.",
            size=14, color=MUTED, align=PP_ALIGN.CENTER)
    footer(slide, 2)

    # Speaker 1, topic 2: code
    slide = topic_slide(prs, "Speaker 1", "Topic 2 · Code created", "1:30",
                        "The oracle computes, marks, then uncomputes",
                        "Reversibility matters: leftover work data would interfere with the key search.")
    steps = [
        ("1  Prepare", "Put the 4 key qubits into an equal superposition.", BLUE, PALE_BLUE),
        ("2  Compute", "Use 4 work qubits to evaluate S(P XOR K).", TEAL, PALE_TEAL),
        ("3  Mark", "Flip the phase only when the output matches C.", GOLD, PALE_GOLD),
        ("4  Uncompute", "Reverse the cipher steps and clear the work qubits.", RED, PALE_RED),
    ]
    for i, (head, body, accent, fill) in enumerate(steps):
        card(slide, 0.65 + i * 3.18, 2.0, 2.85, 1.65, head, body, accent, fill, 16, 13)
    textbox(slide, 0.95, 4.05, 11.5, 0.6,
            "Example:  0x6 XOR 0xB = 0xD     →     S(0xD) = 0x7",
            size=20, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    card(slide, 1.0, 5.0, 4.9, 1.0, "Circuit", "8 logical qubits: 4 key + 4 work", BLUE, WHITE, 15, 14)
    card(slide, 7.1, 5.0, 4.9, 1.0, "Validation", "Classical search + exact check of all 16 keys", TEAL, WHITE, 15, 14)
    footer(slide, 3)

    # Speaker 2, topic 1: simulation comparisons
    slide = topic_slide(prs, "Speaker 2", "Topic 1 · Pairs, seeds, noise vs ideal", "2:00",
                        "Ideal amplification rises; Fake Garnet loses success as circuits grow",
                        "The simulator sweep varied plaintext/ciphertext cases and repeated sampling with 20 seeds.")
    slide.shapes.add_picture(str(fake_chart), Inches(0.55), Inches(1.75), width=Inches(8.2))
    card(slide, 8.95, 1.9, 3.75, 1.25, "Breadth", "256 P/C pairs for one cipher; one matching key per pair.", BLUE, WHITE, 15, 13)
    card(slide, 8.95, 3.35, 3.75, 1.25, "Repeated samples", "20 simulator seeds × 512 shots per circuit.", TEAL, WHITE, 15, 13)
    card(slide, 8.95, 4.8, 3.75, 1.25, "Main result", "Fake Garnet mean: 18.40% at 1 round; 12.88% at 3. Ideal reaches 96.13% at 3.", GOLD, WHITE, 15, 12)
    textbox(slide, 0.8, 6.42, 11.7, 0.28,
            "Seeds repeat simulator sampling; the 256 cases are not 256 different ciphers.",
            size=11, color=MUTED, italic=True, align=PP_ALIGN.CENTER)
    footer(slide, 4)

    # Speaker 2, topic 2: mitigation
    slide = topic_slide(prs, "Speaker 2", "Topic 2 · Error mitigation", "1:00",
                        "Readout mitigation helps a little; it cannot undo gate errors",
                        "Calibration estimates how often each measured key bit flips, then corrects the observed distribution.")
    card(slide, 0.8, 2.05, 3.55, 1.45, "1  Calibrate", "Measure |0000⟩ and |1111⟩ for the key-bit readout.", BLUE, PALE_BLUE, 16, 13)
    card(slide, 4.9, 2.05, 3.55, 1.45, "2  Correct", "Estimate independent bit errors and adjust probabilities.", TEAL, PALE_TEAL, 16, 13)
    card(slide, 9.0, 2.05, 3.55, 1.45, "3  Keep limits", "This does not correct errors from oracle or diffuser gates.", RED, PALE_RED, 16, 13)
    textbox(slide, 0.9, 4.12, 11.6, 0.35,
            "Eight-pair Garnet sample · raw → mitigated mean success",
            size=16, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    vals = [("0 rounds", "5.52% → 5.62%"), ("1 round", "7.11% → 7.14%"), ("2 rounds", "12.76% → 12.97%")]
    for i, (label, value) in enumerate(vals):
        card(slide, 1.15 + i * 4.0, 4.75, 3.55, 0.95, label, value, [BLUE, TEAL, GOLD][i], WHITE, 14, 17)
    footer(slide, 5)

    # Speaker 3, topic 1: hardware
    slide = topic_slide(prs, "Speaker 3", "Topic 1 · Run on real hardware", "1:30",
                        "Live IQM Garnet: a 0–10 curve and an eight-pair sample",
                        "Hardware jobs used current quality metrics and fresh readout calibration; this is physical-device data.")
    slide.shapes.add_picture(str(hw_chart), Inches(0.5), Inches(1.75), width=Inches(7.7))
    card(slide, 8.45, 1.95, 4.15, 1.05, "Reference-pair sweep", "P=0x6 → C=0x7 · 2,048 shots · one calibration set", BLUE, WHITE, 15, 12)
    card(slide, 8.45, 3.2, 4.15, 1.05, "Observed peak", "2 rounds: 11.23% raw vs 6.25% guessing baseline", GOLD, PALE_GOLD, 15, 13)
    card(slide, 8.45, 4.45, 4.15, 1.05, "Circuit cost", "At 10 rounds: depth 1,542; 979 CZ gates; success near baseline", RED, PALE_RED, 15, 12)
    textbox(slide, 8.55, 5.8, 4.0, 0.5,
            "The eight-pair follow-up tested 0, 1, and 2 rounds at 2,048 shots per circuit.",
            size=12, color=MUTED)
    footer(slide, 6)

    # Speaker 3, topic 2: same-pair-set comparison and take-away
    slide = topic_slide(prs, "Speaker 3", "Topic 2 · Compare real vs simulation", "1:30",
                        "On the same eight pairs, the simulator and hardware rank rounds differently",
                        "The sample is reproducible (seed 20261209) and excludes the three previously targeted pairs.")
    slide.shapes.add_picture(str(comparison_chart), Inches(0.55), Inches(1.8), width=Inches(8.0))
    card(slide, 8.8, 1.95, 3.9, 1.25, "Fake Garnet", "1 round: 18.48%\n2 rounds: 16.82%", TEAL, PALE_TEAL, 15, 15)
    card(slide, 8.8, 3.45, 3.9, 1.25, "Live Garnet", "1 round: 7.11%\n2 rounds: 12.76%", RED, PALE_RED, 15, 15)
    textbox(slide, 8.95, 5.05, 3.65, 0.85,
            "Two rounds beat zero rounds on all 8 pairs. Success stayed far below ideal.",
            size=14, color=NAVY, bold=True)
    textbox(slide, 1.0, 6.25, 11.3, 0.3,
            "Take-away: noise and compiled cost limit amplification; placement is suggestive, not isolated.",
            size=12, color=MUTED, italic=True, align=PP_ALIGN.CENTER)
    footer(slide, 7)

    # Q&A / one-minute buffer
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide, NAVY)
    textbox(slide, 0.8, 1.25, 11.7, 0.7, "Questions?", size=38, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    textbox(slide, 1.6, 2.35, 10.1, 1.2,
            "What did ideal Grover predict?\nWhat did live Garnet actually show?",
            size=23, color="D5DFEC", align=PP_ALIGN.CENTER)
    rect(slide, 3.5, 4.25, 6.3, 1.05, "1E3453")
    textbox(slide, 3.7, 4.55, 5.9, 0.35,
            "1 MINUTE  ·  Q&A / TRANSITIONS", size=15, color="8EE1D5", bold=True,
            align=PP_ALIGN.CENTER)
    textbox(slide, 1.4, 6.35, 10.5, 0.35,
            "A 4-bit educational study—not a claim about AES or practical cryptanalysis.",
            size=13, color="D5DFEC", align=PP_ALIGN.CENTER)

    prs.save(OUTPUT)
    print(f"Saved {OUTPUT}")
    print(f"Saved charts: {fake_chart}, {comparison_chart}, {hw_chart}")


if __name__ == "__main__":
    build_deck()
