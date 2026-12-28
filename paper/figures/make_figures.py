"""Draw the paper figures as vector PDFs from files in results/.
Usage: pixi run python paper/figures/make_figures.py
"""
import csv
import json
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


def fig_t12_agreement():
    rows = read(ROOT / "results/t12/full_clips.csv")
    # clips where the camera barely moved, marked with a cross
    nonmoving = {("t12f_own_s43", "fig8_10__S1"), ("t12f_own_s43", "slalom_16__S1")}
    panels = [("solarwm_own", "SolarWM-5B", "#d62728"), ("sana", "SANA-WM", "#1f77b4")]
    fig, axes = plt.subplots(1, 2, figsize=(3.5, 2.05), sharex=True, sharey=True)
    for ax, (group, label, color) in zip(axes, panels):
        sel = [r for r in rows if r["group"] == group and r["cond1"] == "True"
               and r["still"] != "True" and r["reader_eligible"] == "True"
               and r["cam_score_eligible"] == "True"]
        ax.axhspan(0.5, 1.5, color="0.85", alpha=0.55, lw=0)
        ax.axvspan(0.5, 1.5, color="0.85", alpha=0.55, lw=0)
        moving = [r for r in sel if (r["tag"], r["clip_id"]) not in nonmoving]
        crossed = [r for r in sel if (r["tag"], r["clip_id"]) in nonmoving]
        ax.scatter([float(r["reader_gain"]) for r in moving],
                   [float(r["cam_gain"]) for r in moving],
                   s=8, color=color, alpha=0.65, linewidths=0, label=label)
        if crossed:
            ax.scatter([float(r["reader_gain"]) for r in crossed],
                       [float(r["cam_gain"]) for r in crossed],
                       s=20, color="black", marker="x", linewidths=0.9,
                       label="Non-moving")
        lim = (-0.05, 1.55)
        ax.plot(lim, lim, color="0.4", lw=0.6, ls="--")
        ax.set_xlim(lim)
        ax.set_ylim(lim)
        ax.set_title(label, fontsize=8, pad=2)
        ax.set_xlabel("Reader gain")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Camera-motion gain")
    handles = [
        plt.Line2D([], [], linestyle="none", marker="o", color="#d62728", ms=4,
                   label="SolarWM-5B"),
        plt.Line2D([], [], linestyle="none", marker="o", color="#1f77b4", ms=4,
                   label="SANA-WM"),
        plt.Line2D([], [], linestyle="none", marker="x", color="black", ms=4,
                   label="Non-moving"),
        plt.Rectangle((0, 0), 1, 1, facecolor="0.85", edgecolor="none",
                      label="0.5 to 1.5"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False,
               fontsize=6.3, handletextpad=0.2, columnspacing=0.7)
    fig.subplots_adjust(left=0.12, right=0.98, top=0.90, bottom=0.29, wspace=0.13)
    fig.savefig(OUT / "fig_agreement.pdf")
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


def fig_t13_sensitivity():
    main = json.loads((ROOT / "results/t13/test/summary.json").read_text())["A"]["main"]
    fig, ax = plt.subplots(figsize=(3.4, 1.95))
    styles = [("gentle", "Gentle (5-10 deg)", "#2ca02c", "-"),
              ("medium", "Medium (10-20 deg)", "#ff7f0e", "-"),
              ("steep", "Steep (20-30 deg)", "#d62728", "-"),
              ("all", "All", "black", "--")]
    for key, label, color, ls in styles:
        cells = main[key]["cells"]
        x = [c["size"] for c in cells]
        y = [c["share"] for c in cells]
        ax.plot(x, y, color=color, ls=ls, marker="o", ms=3, lw=1.1, label=label)
    ax.axhline(0.8, color="0.5", lw=0.6, ls=":")
    ax.set_xlim(-0.4, 10.4)
    ax.set_ylim(-0.03, 1.03)
    ax.set_xlabel("Tilt error at the peak (degrees)")
    ax.set_ylabel("Share of clips caught")
    ax.spines[["top", "right"]].set_visible(False)
    fig.legend(loc="lower center", ncol=2, fontsize=6.2, frameon=False,
               handlelength=1.6, columnspacing=1.0, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.17, 1, 1))
    fig.savefig(OUT / "fig_first_sensitivity.pdf")
    plt.close(fig)


def fig_t14_share():
    pop = json.loads((ROOT / "results/t14/test/summary.json").read_text())["A"]["populations"]["correct"]["all"]
    fig, ax = plt.subplots(figsize=(3.4, 2.0))
    for check, label, color, marker, ls in (
        ("new", "New check", "#1f77b4", "o", "-"),
        ("old", "Old S3", "#d62728", "s", "--"),
    ):
        bins = [b for b in pop[check]["by_share"] if b["n"] > 0]
        ax.plot([b["mean_share"] for b in bins], [100 * b["rate"] for b in bins],
                color=color, ls=ls, marker=marker, ms=3, lw=1.1, label=label)
    ax.axhline(80, color="0.5", lw=0.6, ls=":")
    ax.set_xlim(-5, 145)
    ax.set_ylim(-3, 103)
    ax.set_xlabel("Tilt error as share of required tilt (%)")
    ax.set_ylabel("Share of clips caught (%)")
    ax.spines[["top", "right"]].set_visible(False)
    fig.legend(loc="center right", fontsize=6.5, frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "fig_second_share.pdf")
    plt.close(fig)


fig_h04_arms()
fig_t12_agreement()
fig_t5_h04()
fig_t13_sensitivity()
fig_t14_share()
