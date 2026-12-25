"""Track Q, Part C (realistic-noise arm): power of the tilt gain on generated video.

The simulated development set is noise-limited only by a near-perfect reader (0.5 deg), so its
power is saturated.  This script repeats the campaign-level power calculation on the H04
arm-A SolarWM clips, where the per-clip gains of `results/q/q2/generated_gain.csv` carry the
scatter generated video actually has.  Detection is of a CHANGE from the population's own
baseline gain (a generator comparison question), at a 5 % false-alarm rate.

    PYTHONPATH=. pixi run python experiments/q3b_generated_power.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.q_common import OUT, write_json  # noqa: E402
from experiments.q3_gain_power import median_ci  # noqa: E402

DELTAS = (-0.3, -0.25, -0.2, -0.15, -0.1, -0.05, 0.0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3)
REPLICATES = 200


def main() -> int:
    rows = [r for r in csv.DictReader(open(OUT / "q2/generated_gain.csv"))
            if r["arm"] == "truth_start"]   # one start per clip; the hover arm is not a replicate
    vals = np.array([float(r["gain"]) for r in rows])
    clusters = np.array([r["path"] for r in rows])
    uniq = np.unique(clusters)
    idx = {c: np.where(clusters == c)[0] for c in uniq}
    rng = np.random.default_rng(1)
    base = float(np.median(vals))
    # the baseline interval for the observed (unshifted) population
    base_ci = median_ci(vals, clusters, rng)
    out = {"n_clips": len(vals), "n_paths": int(len(uniq)), "baseline": base,
           "baseline_ci": base_ci, "half_width": (base_ci["hi"] - base_ci["lo"]) / 2,
           "cells": {}}
    for d in DELTAS:
        v = vals + d
        det = cov = 0
        ests, widths = [], []
        for r in range(REPLICATES):
            pick = rng.choice(uniq, size=len(uniq), replace=True)
            sel = np.concatenate([idx[c] for c in pick])
            res = median_ci(v[sel], clusters[sel], rng, n_boot=300)
            ests.append(res["est"])
            widths.append(res["hi"] - res["lo"])
            det += int(res["lo"] > base_ci["hi"] or res["hi"] < base_ci["lo"])
            cov += int(res["lo"] <= base + d <= res["hi"])
        out["cells"][f"{d:+.2f}"] = {"power": det / REPLICATES,
                                     "coverage": cov / REPLICATES,
                                     "mean_est": float(np.mean(ests)),
                                     "mean_width": float(np.mean(widths))}
    # the deviation at 80 % power
    best = None
    for d in sorted(DELTAS, key=abs):
        if d == 0.0:
            continue
        if out["cells"][f"{d:+.2f}"]["power"] >= 0.8:
            best = abs(d)
            break
    out["mdd80"] = best
    write_json(OUT / "q3/generated_power.json", out)
    print(f"clips {out['n_clips']} paths {out['n_paths']} baseline {base:.3f} "
          f"CI [{base_ci['lo']:.3f},{base_ci['hi']:.3f}]")
    for d, c in out["cells"].items():
        print(d, f"power {c['power']:.2f} coverage {c['coverage']:.2f} "
                 f"est {c['mean_est']:.3f} width {c['mean_width']:.3f}")
    print("mdd80", out["mdd80"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
