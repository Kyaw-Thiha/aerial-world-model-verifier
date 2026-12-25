"""Draw the two paper figures as vector PDFs from files in results/.

    pixi run python paper/figures/make_figures.py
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
    fig, ax = plt.subplots(figsize=(3.4, 2.15))
    for i, (arm, label) in enumerate(arms):
        vals = np.array([float(r["gain"]) for r in rows
                         if r["arm"] == arm and r["eligible"] == "True"])
        x = i + 0.12 * np.sin(np.arange(len(vals)) * 2.399963229728653)
        ax.scatter(x, vals, s=5, color=colors[i], alpha=0.55, linewidths=0)
        med = float(np.median(vals))
        ax.hlines(med, i - 0.24, i + 0.24, color="black", lw=1.2)
        ax.text(i, 2.02, f"{med:.2f}", ha="center", va="bottom", fontsize=7)
    ax.axhline(0, color="0.5", lw=0.6, ls=":")
    ax.axhline(1, color="0.5", lw=0.6, ls="--")
    ax.set_xticks(range(len(arms)), [label for _, label in arms])
    ax.set_xlim(-0.5, 2.5)
    ax.set_ylim(-0.55, 2.15)
    ax.set_ylabel("Tilt gain")
    ax.spines[["top", "right"]].set_visible(False)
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


fig_h04_arms()
fig_t01_methods()
