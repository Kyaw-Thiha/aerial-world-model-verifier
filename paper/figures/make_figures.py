"""Draw the paper figures as vector PDFs from files in results/.
Usage: pixi run python paper/figures/make_figures.py
"""
import csv
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
plt.rcParams.update({"font.size": 8, "pdf.fonttype": 42, "ps.fonttype": 42})


def read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def fig_h04_arms():
    rows = read(ROOT / "results/t3/control.csv")
    arms = [("A_flatness", "Correct"), ("B_level", "Level"), ("C_mirrored_roll", "Mirrored roll")]
    colors = ["#1f77b4", "#7f7f7f", "#d62728"]
    fig, axes = plt.subplots(2, 1, figsize=(3.4, 3.8), sharex=True)
    for ax, col, ylabel, ylim, text_y in (
        (axes[0], "gain", "Combined gain", (-0.55, 2.2), 2.03),
        (axes[1], "roll_gain", "Roll gain", (-1.35, 2.1), 1.9),
    ):
        for i, (arm, label) in enumerate(arms):
            vals = np.array([float(r[col]) for r in rows
                             if r["arm"] == arm and r["eligible"] == "True"
                             and r[col] not in ("", "nan")])
            vals = vals[np.isfinite(vals)]
            x = i + 0.12 * np.sin(np.arange(len(vals)) * 2.399963229728653)  # golden-angle jitter
            ax.scatter(x, vals, s=5, color=colors[i], alpha=0.55, linewidths=0)
            med = float(np.median(vals))
            ax.hlines(med, i - 0.24, i + 0.24, color="black", lw=1.2)
            s = f"{med:.2f}"
            ax.text(i, text_y, "0.00" if s == "-0.00" else s, ha="center", va="bottom", fontsize=7)
        ax.axhline(0, color="0.5", lw=0.6, ls=":")
        ax.axhline(1, color="0.5", lw=0.6, ls="--")
        ax.set_xlim(-0.5, 2.5)
        ax.set_ylim(*ylim)
        ax.set_ylabel(ylabel)
        ax.spines[["top", "right"]].set_visible(False)
    axes[1].set_xticks(range(len(arms)), [label for _, label in arms])
    fig.tight_layout()
    fig.savefig(OUT / "fig_h04_arms.pdf")
    plt.close(fig)


def fig_t01_methods():
    reader = read(ROOT / "results/t01/tilt_gain.csv")
    camera = read(ROOT / "results/t3/t01_detail.csv")

    def key(r):
        return (r["model"], r["tag"], r["clip_id"])

    cam = {key(r): float(r["gain"]) for r in camera if r["eligible"] == "True"}
    styles = {"sana": ("#1f77b4", "SANA-WM"), "solarwm": ("#d62728", "SolarWM-5B")}
    fig, ax = plt.subplots(figsize=(3.4, 2.6))
    for model, (color, label) in styles.items():
        pts = [(float(r["gain"]), cam[key(r)]) for r in reader
               if r["eligible"] == "True" and r["model"] == model and key(r) in cam]
        ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=8, color=color,
                   alpha=0.65, linewidths=0, label=label)
    lim = [-0.35, 1.85]
    ax.plot(lim, lim, color="0.4", lw=0.7, ls="--")
    ax.set_xlim(lim)
    ax.set_ylim(lim)
    ax.set_xlabel("Reader tilt gain")
    ax.set_ylabel("Camera-motion tilt gain")
    ax.legend(frameon=False, fontsize=7, loc="upper left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "fig_t01_methods.pdf")
    plt.close(fig)


def fig_t5_h04():
    rows = read(ROOT / "results/t5/h04_auroc.csv")
    tilt = read(ROOT / "results/t5/tilt_only.csv")

    def auroc(contrast, score):
        r = next(r for r in rows if r["focal"] == "fov122"
                 and r["contrast"] == contrast and r["score"] == score)
        return [float(r[k]) for k in ("auroc", "lo", "hi")]

    def tilt_only(contrast, source):
        r = next(r for r in tilt if r["focal"] == "fov122"
                 and r["contrast"] == contrast and r["target"] == "required"
                 and r["source"] == source
                 and r["metric"] == "offset_removed_rms_lean_error_over_required_spread")
        return [float(r[k]) for k in ("auroc", "lo", "hi")]

    specs = [
        ("Rotation error vs command", lambda c: auroc(c, "a_rot_command")),
        ("AUC@30", lambda c: auroc(c, "b_auc30")),
        ("Rotation error vs required", lambda c: auroc(c, "c_rot_required")),
        ("Tilt-only norm, reader (post hoc)", lambda c: tilt_only(c, "reader")),
        ("Tilt-only norm, camera (post hoc)", lambda c: tilt_only(c, "camera")),
        ("Reader gain", lambda c: auroc(c, "d_reader_gain" if c == "correct_vs_level" else "d_reader_roll")),
        ("Camera gain", lambda c: auroc(c, "d_cam_gain" if c == "correct_vs_level" else "d_cam_roll")),
    ]
    fig, ax = plt.subplots(figsize=(3.6, 3.35))
    for i, (label, fn) in enumerate(specs):
        y = len(specs) - 1 - i
        for contrast, color, marker, dy in (
            ("correct_vs_level", "#1f77b4", "o", 0.12),
            ("correct_vs_mirrored", "#d62728", "s", -0.12),
        ):
            val, lo, hi = fn(contrast)
            ax.errorbar(val, y + dy, xerr=[[max(0.0, val - lo)], [max(0.0, hi - val)]],
                        fmt=marker, color=color, ms=4, capsize=1.5, lw=1.0)
    ax.axvline(0.5, color="0.5", lw=0.6, ls=":")
    ax.set_yticks(range(len(specs)), [s[0] for s in reversed(specs)])
    # Extra room below the two rotation-error rows and below the lowest row.
    ax.set_ylim(-0.85, len(specs) - 0.25)
    ax.set_xlim(0.0, 1.05)
    ax.set_xlabel("AUROC (higher is better)")
    handles = [
        plt.Line2D([], [], linestyle="none", marker="o", color="#1f77b4", ms=4, label="Level"),
        plt.Line2D([], [], linestyle="none", marker="s", color="#d62728", ms=4,
                   label="Mirrored roll"),
    ]
    ax.spines[["top", "right"]].set_visible(False)
    fig.subplots_adjust(left=0.57, right=0.98, top=0.97, bottom=0.27)
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.01),
               ncol=2, frameon=False, fontsize=7)
    fig.savefig(OUT / "fig_t5_h04_auroc.pdf")
    plt.close(fig)


fig_h04_arms()
fig_t01_methods()
fig_t5_h04()
