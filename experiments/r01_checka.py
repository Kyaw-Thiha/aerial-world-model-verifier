"""Track R, R01: Check A's three arms on the development populations.

Pre-registration ``configs/r01_baselines_prereg.yaml`` (sha256 ``dc791e68…``) fixes every
choice here.  Frozen inputs are read, never edited:

* ``configs/coherence_frozen.yaml`` -- the coherence window statistic and its threshold;
* ``configs/g06_eval_frozen.yaml``  -- the clip-level BH q = 0.10 rule;
* ``configs/x_final_frozen.yaml``   -- the pipeline that names Check A.

Arms
----
``A_reader``       reader per-frame lean (G06/G07's frozen record) -- also baseline B2
``A_prop_anchor``  the frozen start rule with the hover-start protocol: propagate from the
                   midpoint of the earliest 12-frame window whose maximum required tilt is
                   <= 6 deg, u_cam(k0) = R_cb^T e3; ABSTAIN when no anchor exists
``A_prop_level``   N05's level-body start at frame 0 (exploratory)

    PYTHONPATH=. pixi run python experiments/r01_checka.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.g3_extra import bh_reject, empirical_p  # noqa: E402
from src.verdict.lean import depicted_lean_from_gravity  # noqa: E402
from src.verdict.segments import (  # noqa: E402
    MIN_SIGNAL_FRAMES, SIGNAL_TILT_DEG, WindowStat, window_statistics)

OUT = ROOT / "results/r"
TAU = 0.619653015661502          # configs/coherence_frozen.yaml, frozen 2026-11-14
Q = 0.10                          # configs/g06_eval_frozen.yaml
LENGTH, HOP = 12, 4
ANCHOR_MAX_TILT_DEG = 6.0
E3 = np.array([0.0, 0.0, 1.0])

MANIFEST = ROOT / "results/i02/manifest.csv"
N05_CLIPS = ROOT / "results/n05/clips.csv"   # adds the frozen mount label (5 columns)
GT = ROOT / "data/n05/gt"
POSES = ROOT / "data/n05/poses/sim200/scale1"
G06 = ROOT / "results/g06/scores"
REAL = ROOT / "data/processed/track_d/clips"
DEV_FLIGHTS = ["flight-01a-ellipse", "flight-04a-ellipse", "flight-13a-trackRATM",
               "flight-01p-ellipse", "flight-07p-lemniscate", "flight-16p-trackRATM"]


class C:
    """The window code's duck type."""

    def __init__(self, lean_dep, lean_req, tilt_req, t, truth, yaw=None, clip_id=""):
        self.lean_dep = np.asarray(lean_dep, float)
        self.lean_req = np.asarray(lean_req, float)
        self.tilt_req_deg = np.asarray(tilt_req, float)
        self.t = np.asarray(t, float)
        self.truth = np.asarray(truth, bool)
        self._yaw = np.zeros(len(self.t)) if yaw is None else np.asarray(yaw, float)
        self.clip_id = clip_id

    def __len__(self):
        return len(self.t)

    @property
    def depicted_lean(self):
        return self.lean_dep

    @property
    def yaw(self):
        return self._yaw


def window_values(stats):
    return np.asarray([w.coherence for w in stats
                       if not w.abstained and np.isfinite(w.coherence)], float)


def clip_verdict(clip, fit_sorted):
    """BH within the clip over window empirical p-values (q = 0.10)."""
    st = window_statistics(clip, length=LENGTH, hop=HOP)
    vals = window_values(st)
    if len(vals) == 0:
        return {"stat": float("nan"), "flagged": False, "testable": False,
                "n_windows": 0, "n_signal_windows": 0, "coverage": 0.0,
                "abstain": "no_signal"}
    ps, keep = [], []
    for w in st:
        if w.abstained or not np.isfinite(w.coherence):
            continue
        ps.append(empirical_p(w.coherence, fit_sorted))
        keep.append(w)
    rej = bh_reject(ps, Q)
    n = len(np.asarray(clip.t, float))
    mask = np.zeros(n, bool)
    for w, r in zip(keep, rej):
        if r:
            mask[w.start:w.stop] = True
    covered = np.zeros(n, bool)
    for w in st:
        if not w.abstained and np.isfinite(w.coherence):
            covered[w.start:w.stop] = True
    return {"stat": float(max(vals)), "flagged": bool(mask.any()), "testable": True,
            "n_windows": len(st), "n_signal_windows": len(keep),
            "coverage": float(covered.sum() / n), "abstain": "",
            "mask": mask, "stats": st}


# ------------------------------------------------------------------ sim
def interp_cols(t, tg, arr):
    return np.column_stack([np.interp(t, tg, arr[:, k]) for k in range(arr.shape[1])])


def sim_clips(row):
    """Return the three arms' Clip objects and the truth mask for one sim clip."""
    from src.perception.frames import camera_to_body_pitched

    cid = row["clip_id"]
    gt = np.load(GT / f"{cid}.npz")
    tg = np.asarray(gt["t"], float)
    tilt_req_g = np.asarray(gt["tilt_req"], float)
    yaw_g = np.asarray(gt["yaw"], float)
    active = np.asarray(gt["active"], int) > 0
    R_cb = camera_to_body_pitched(np.deg2rad(float(row["mount"])))
    assert np.max(np.abs(R_cb - np.asarray(gt["R_cb"], float))) < 1e-9

    sc = json.loads((G06 / f"{cid}_score.json").read_text())
    rows = sc["rows"]
    fidx = np.asarray([r["frame"] for r in rows], int)
    t = fidx / 30.0
    lean_est = np.column_stack([[r["lean_est_x"] for r in rows],
                                [r["lean_est_y"] for r in rows]]).astype(float)
    lean_req = np.column_stack([[r["lean_req_x"] for r in rows],
                                [r["lean_req_y"] for r in rows]]).astype(float)
    tilt_req = np.interp(t, tg, tilt_req_g)
    yaw = np.interp(t, tg, yaw_g)
    n = len(t)
    truth = np.zeros(n, bool)
    for i, f in enumerate(fidx):
        if 0 <= f < len(active):
            truth[i] = active[f]

    arms = {"A_reader": C(lean_est, lean_req, tilt_req, t, truth, yaw, cid)}

    d = np.load(POSES / f"{cid}.npz")
    R = np.asarray(d["c2w"], float)[:, :3, :3]
    ok = fidx < len(R)
    lean_level = np.full((n, 2), np.nan)
    lean_anchor = np.full((n, 2), np.nan)
    anchor = None
    if ok.any():
        base = int(fidx[0])
        u0 = R_cb.T @ E3
        ups = np.array([(R[int(f) if int(f) < len(R) else len(R) - 1].T
                         @ R[base]) @ u0 for f in fidx[ok]])
        lean_level[ok] = depicted_lean_from_gravity(ups, R_cb)
        # path anchor: earliest midpoint of a 12-frame window with max tilt <= 6 deg
        for k in range(0, n - LENGTH + 1, HOP):
            if np.nanmax(tilt_req[k:k + LENGTH]) <= ANCHOR_MAX_TILT_DEG:
                anchor = k + LENGTH // 2
                break
        if anchor is not None and anchor < len(R):
            ups_a = np.array([(R[int(f) if int(f) < len(R) else len(R) - 1].T
                               @ R[anchor]) @ (R_cb.T @ E3) for f in fidx[ok]])
            lean_anchor[ok] = depicted_lean_from_gravity(ups_a, R_cb)
    arms["A_prop_level"] = C(lean_level, lean_req, tilt_req, t, truth, yaw, cid)
    arms["A_prop_anchor"] = C(lean_anchor, lean_req, tilt_req, t, truth, yaw, cid)
    return arms, anchor


def run_sim():
    man = {r["clip_id"]: r for r in csv.DictReader(open(MANIFEST))}
    mounts = {r["clip_id"]: r for r in csv.DictReader(open(N05_CLIPS))}
    dev = {c: dict(r, mount=mounts[c]["mount"], condition=mounts[c]["condition"],
                   defect_family=r["defect_family"],
                   interval_fraction=mounts[c]["interval_fraction"])
           for c, r in man.items() if r["split"] == "dev"}
    clips, anchors = {}, {}
    print(f"building {len(dev)} sim clips", flush=True)
    for i, (cid, row) in enumerate(sorted(dev.items())):
        arms, anchor = sim_clips(row)
        clips[cid] = arms
        anchors[cid] = anchor
        if i % 40 == 0:
            print(" ", i, flush=True)
    out = []
    for arm in ("A_reader", "A_prop_anchor", "A_prop_level"):
        feas = [c for c in dev if dev[c]["label"] == "feasible"]
        fit_sorted = np.sort(np.concatenate([window_values(
            window_statistics(clips[c][arm], length=LENGTH, hop=HOP)) for c in feas]))
        for cid in sorted(dev):
            v = clip_verdict(clips[cid][arm], fit_sorted)
            if arm == "A_prop_anchor" and anchors[cid] is None:
                v = dict(v, abstain="no_anchor", testable=False, stat=float("nan"),
                         flagged=False, coverage=0.0)
            out.append({"population": "sim", "arm": arm, "clip_id": cid,
                        "family": dev[cid]["family"], "seed": dev[cid]["scene_seed"],
                        "mount": dev[cid]["mount"], "condition": dev[cid]["condition"],
                        "defect_family": dev[cid]["defect_family"],
                        "interval_fraction": dev[cid]["interval_fraction"],
                        "label": dev[cid]["label"],
                        "anchor_frame": anchors[cid] if anchors[cid] is not None else -1,
                        "stat": v["stat"], "flagged": v["flagged"], "testable": v["testable"],
                        "n_windows": v["n_windows"], "n_signal_windows": v["n_signal_windows"],
                        "coverage": v["coverage"], "abstain": v["abstain"],
                        "stat_threshold": TAU})
    write_csv(OUT / "checka_sim.csv", out)
    print(f"sim: {len(out)} rows")


def run_real():
    from src.verdict.schema import load_clip

    conds = ["real", "tilt_removal", "mirror_roll", "scale_0.5", "scale_1.5",
             "yaw_control", "null_edit"]
    out = []
    clips = {}
    for f in DEV_FLIGHTS:
        for d in sorted((REAL / f).iterdir()):
            if not d.is_dir():
                continue
            name = d.name
            cid = name.split("__")[0]
            cond = name.split("__", 1)[1]
            if cond not in conds:
                continue
            clips[(cid, cond)] = load_clip(d)
    feas = {k: v for k, v in clips.items() if k[1] == "real"}
    fit_sorted = np.sort(np.concatenate([window_values(
        window_statistics(v, length=LENGTH, hop=HOP)) for v in feas.values()]))
    print(f"real: {len(clips)} clips, fit windows {len(fit_sorted)}")
    for (cid, cond), clip in sorted(clips.items()):
        v = clip_verdict(clip, fit_sorted)
        out.append({"population": "real", "arm": "A_reader", "clip_id": cid,
                    "flight": cid.split("#")[0], "condition": cond,
                    "stat": v["stat"], "flagged": v["flagged"], "testable": v["testable"],
                    "n_windows": v["n_windows"], "n_signal_windows": v["n_signal_windows"],
                    "coverage": v["coverage"], "abstain": v["abstain"],
                    "stat_threshold": TAU})
    write_csv(OUT / "checka_real.csv", out)
    print(f"real: {len(out)} rows")


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    run_sim()
    run_real()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
