"""Track Q shared helpers: the lean series, the three tiers, the start-error injection.

Conventions are the project's (``src/verdict/lean.py``): lean is the horizontal part of the
unit thrust axis in the yaw-aligned frame; tensors are (n, 2).

Nothing here writes outside ``results/q``; every input is a cached development artefact.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from src.perception.frames import camera_to_body_pitched
from src.verdict.lean import depicted_lean_from_gravity, world_to_yaw_frame

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/q"
G0 = 9.80665
E3 = np.array([0.0, 0.0, 1.0])
KD_GRID = np.round(np.arange(0.0, 0.401, 0.05), 3)
KD_FIXED = 0.295
TAU_CORR = 0.619653015661502
TAU_SIGN = 0.2921099290780138
N_BOOT = 5000


# ------------------------------------------------------------------ geometry
def axis_of(lean: np.ndarray) -> np.ndarray:
    lean = np.atleast_2d(np.asarray(lean, float))
    z = np.clip(1.0 - np.sum(lean ** 2, axis=-1), 0.0, 1.0)
    a = np.concatenate([lean, np.sqrt(z)[..., None]], axis=-1)
    return a / np.linalg.norm(a, axis=-1, keepdims=True)


def ang_lean(a, b):
    a = np.atleast_2d(np.asarray(a, float))
    b = np.atleast_2d(np.asarray(b, float))
    return np.degrees(np.arccos(np.clip(np.sum(axis_of(a) * axis_of(b), axis=-1), -1.0, 1.0)))


def rot_axis(axis: np.ndarray, angle_rad: float) -> np.ndarray:
    axis = np.asarray(axis, float)
    axis = axis / np.linalg.norm(axis)
    c, s = np.cos(angle_rad), np.sin(angle_rad)
    K = np.array([[0.0, -axis[2], axis[1]], [axis[2], 0.0, -axis[0]],
                  [-axis[1], axis[0], 0.0]])
    return np.eye(3) * c + s * K + (1.0 - c) * np.outer(axis, axis)


def body_up_with_error(tau_deg: float, phi_rad: float) -> np.ndarray:
    """The assumed body up when the start attitude is wrong by tau about azimuth phi."""
    axis = np.array([np.cos(phi_rad), np.sin(phi_rad), 0.0])
    return rot_axis(axis, np.deg2rad(tau_deg)) @ E3


def propagate(u0_cam: np.ndarray, R_cam: np.ndarray) -> np.ndarray:
    """u_cam(k) = (R_k^T R_0) u0 for a camera-to-world rotation stack R (n,3,3)."""
    w = R_cam[0] @ u0_cam                      # the start up, in world coordinates
    return np.einsum("nji,j->ni", R_cam, w)    # R_k^T w: world up in the camera at frame k


# ------------------------------------------------------------------ tiers
def f0_score(l_dep, l_req, vreg, mask):
    """F0: the fixed-calibration median residual, no offset.

    The required side ``l_req`` is already built with the frozen k_d = 0.295 (flatness lean
    ``u = unit(a + g e3 + k_d v)``), so no extra drag term is added here: adding one would
    double-count the drag.  This is J03's "F0_fixed" and N02b's ``f0_score``.
    """
    ok = mask & np.isfinite(l_dep).all(1) & np.isfinite(l_req).all(1)
    if ok.sum() < 8:
        return float("nan"), int(ok.sum())
    return float(np.median(ang_lean(l_dep[ok], l_req[ok]))), int(ok.sum())


def c2_score(l_dep, l_req, vreg, mask):
    ok = mask & np.isfinite(l_dep).all(1) & np.isfinite(l_req).all(1) & np.isfinite(vreg).all(1)
    if ok.sum() < 8:
        return float("nan"), int(ok.sum())
    ld, lr, vr = l_dep[ok], l_req[ok], vreg[ok]
    best = float("inf")
    for kd in KD_GRID:
        r = lr + kd * vr
        off = np.median(ld - r, axis=0)
        best = min(best, float(np.median(ang_lean(ld, r + off))))
    return best, int(ok.sum())


def coherence_parts(l_dep, l_req, mask):
    ok = mask & np.isfinite(l_dep).all(1) & np.isfinite(l_req).all(1)
    if ok.sum() < 8:
        return float("nan"), float("nan"), int(ok.sum())
    rs, ss = [], []
    for ax in range(2):
        a, b = l_dep[ok, ax], l_req[ok, ax]
        if np.std(a) < 1e-12 or np.std(b) < 1e-12:
            rs.append(0.0)
            ss.append(0.5)
        else:
            rs.append(float(np.corrcoef(a, b)[0, 1]))
            ss.append(float(np.mean(np.sign(a) == np.sign(b))))
    return 1.0 - min(rs), 1.0 - min(ss), int(ok.sum())


def all_tiers(l_dep, l_req, vreg, mask) -> dict:
    f0, n = f0_score(l_dep, l_req, vreg, mask)
    c2, _ = c2_score(l_dep, l_req, vreg, mask)
    r, s, _ = coherence_parts(l_dep, l_req, mask)
    return {"F0": f0, "C2": c2, "R": r, "Rsign": s, "n": n}


# ------------------------------------------------------------------ thresholds
def losso_thresholds(rows: list[dict], key: str, cluster: str, feasible: str = "feasible"):
    """Leave-one-cluster-out 95th percentile of the feasible scores, per row."""
    feas = [r for r in rows if r["condition"] == feasible and np.isfinite(r.get(key, np.nan))]
    out = {}
    for r in rows:
        other = [f[key] for f in feas if f[cluster] != r[cluster]]
        out[r["clip_id"]] = float(np.quantile(other, 0.95)) if other else float("nan")
    return out


def matched_threshold(rows: list[dict], key: str, k: int, feasible: str = "feasible") -> float:
    vals = sorted([r[key] for r in rows
                   if r["condition"] == feasible and np.isfinite(r.get(key, np.nan))],
                  reverse=True)
    if not vals:
        return float("nan")
    return float(vals[k]) if 0 <= k < len(vals) else float(vals[-1])


def flag_counts(rows, thr_map, key, cluster="scene_seed", mode="matched"):
    """k/n per condition at a matched scalar threshold or a per-row threshold map."""
    counts: dict[str, list[int]] = {}
    for r in rows:
        v = r.get(key, np.nan)
        thr = thr_map if isinstance(thr_map, float) else thr_map.get(r["clip_id"], np.nan)
        ok = np.isfinite(v) and np.isfinite(thr)
        c = counts.setdefault(r["condition"], [0, 0])
        if ok:
            c[1] += 1
            c[0] += int(v > thr)
    return {c: f"{k}/{n}" for c, (k, n) in counts.items()}


# ------------------------------------------------------------------ gain
def per_axis_slope(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Slope, its standard error and the intercept, per axis, on (n, 2) arrays."""
    slopes, ses, offs = [], [], []
    for ax in range(2):
        a, b = x[:, ax], y[:, ax]
        A = np.column_stack([a, np.ones_like(a)])
        beta, *_ = np.linalg.lstsq(A, b, rcond=None)
        resid = b - A @ beta
        dof = max(len(a) - 2, 1)
        s2 = float(resid @ resid) / dof
        ata = A.T @ A
        if np.linalg.cond(ata) > 1e12:      # constant regressor: the slope is not identified
            slopes.append(float("nan"))
            ses.append(float("inf"))
            offs.append(float(np.mean(b)))
            continue
        cov = s2 * np.linalg.inv(ata)
        slopes.append(float(beta[0]))
        ses.append(float(np.sqrt(max(cov[0, 0], 0.0))))
        offs.append(float(beta[1]))
    return np.array(slopes), np.array(ses), np.array(offs)


def gain_stats(x: np.ndarray, y: np.ndarray) -> dict:
    """X01's two-parameter per-axis slope statistic (amendment 1) plus its SE."""
    g, se, off = per_axis_slope(x, y)
    good_ax = np.isfinite(g)
    resid = y[:, good_ax] - (x[:, good_ax] * g[good_ax] + off[good_ax])
    total = y[:, good_ax] - y[:, good_ax].mean(axis=0)
    ss_t = float(np.nansum(total ** 2))
    r2 = float(1.0 - np.nansum(resid ** 2) / ss_t) if ss_t > 0 else float("nan")
    good = np.isfinite(g) & np.isfinite(se)
    gain = float(np.mean(g[good])) if good.any() else float("nan")
    se_gain = (float(0.5 * np.sqrt(np.nansum(se[good] ** 2))) if good.any() else float("nan"))
    return {"gain": gain, "gx": float(g[0]), "gy": float(g[1]),
            "se_gain": se_gain, "se_x": float(se[0]), "se_y": float(se[1]),
            "r2": r2, "offset": off.tolist(), "n_axes": int(good.sum())}


def spread_deg(x: np.ndarray) -> float:
    """Principal spread (sqrt of the largest covariance eigenvalue), in degrees."""
    if len(x) < 3:
        return float("nan")
    ev = np.linalg.eigvalsh(np.cov(x.T))
    return float(np.degrees(np.sqrt(max(ev[-1], 0.0))))


def boot_median(values, clusters, rng, n_boot=N_BOOT):
    uniq = np.unique(clusters)
    vals = np.asarray(values, float)
    ok = np.isfinite(vals)
    vals, clusters = vals[ok], np.asarray(clusters)[ok]
    if len(vals) == 0 or len(np.unique(clusters)) < 2:
        return {"median": float(np.nanmedian(vals)) if len(vals) else float("nan"),
                "lo": None, "hi": None, "n_clusters": int(len(np.unique(clusters)))}
    uniq = np.unique(clusters)
    idx = {c: np.where(clusters == c)[0] for c in uniq}
    draws = np.empty(n_boot)
    for b in range(n_boot):
        pick = rng.choice(uniq, size=len(uniq), replace=True)
        v = np.concatenate([vals[idx[c]] for c in pick])
        draws[b] = np.median(v)
    return {"median": float(np.median(vals)), "lo": float(np.percentile(draws, 2.5)),
            "hi": float(np.percentile(draws, 97.5)), "n_clusters": int(len(uniq)),
            "descriptive": bool(len(uniq) < 10)}


# ------------------------------------------------------------------ populations
def sim_rows() -> list[dict]:
    """The 200 dev clips as N05 saw them, with the manifest's maneuver joined on."""
    clips = list(csv.DictReader(open(ROOT / "results/n05/clips.csv")))
    man = {r["clip_id"]: r for r in csv.DictReader(open(ROOT / "results/i02/manifest.csv"))
           if r["split"] == "dev"}
    out = []
    for r in clips:
        m = man[r["clip_id"]]
        r = dict(r)
        r["maneuver"] = m["maneuver"]
        r["cluster"] = f"{m['family']}|{m['maneuver']}"
        r["peak_tilt_req_deg"] = float(m["peak_tilt_req_deg"] or 0.0)
        r["median_tilt_req_deg"] = float(m["median_tilt_req_deg"] or 0.0)
        out.append(r)
    return out


def sim_clip(row: dict) -> dict:
    """Required side, cached DPVO rotations, reader lean and truth lean for one dev clip."""
    cid = row["clip_id"]
    gt = np.load(ROOT / f"data/n05/gt/{cid}.npz")
    tgt = np.asarray(gt["t"], float)
    sc = np.load(ROOT / f"data/n05/scores/{cid}.npz")
    fidx = np.asarray(sc["frame"], int)
    t = fidx / 30.0
    lr = np.column_stack([np.interp(t, tgt, gt["lean_req"][:, k]) for k in range(2)])
    vr3 = np.column_stack([np.interp(t, tgt, gt["vel"][:, 0]),
                           np.interp(t, tgt, gt["vel"][:, 1]),
                           np.interp(t, tgt, gt["yaw"])])
    c, s = np.cos(-vr3[:, 2]), np.sin(-vr3[:, 2])
    vreg = np.column_stack([c * vr3[:, 0] / G0 + s * vr3[:, 1] / G0,
                            -s * vr3[:, 0] / G0 + c * vr3[:, 1] / G0])
    R_cb = camera_to_body_pitched(np.deg2rad(float(row["mount"])))
    assert np.max(np.abs(R_cb - np.asarray(gt["R_cb"], float))) < 1e-9
    d = np.load(ROOT / f"data/n05/poses/sim200/scale1/{cid}.npz")
    R = np.asarray(d["c2w"], float)[:, :3, :3]
    # the reader rows sit on every second video frame; the rotations are indexed by frame
    ok_idx = fidx[fidx < len(R)]
    n = len(ok_idx)
    up_true = np.asarray(sc["up_gt"], float)
    lean_true = depicted_lean_from_gravity(up_true, R_cb)
    lean_reader = np.asarray(sc["lean_est"], float)
    mask = np.zeros(len(fidx), bool)
    mask[:n] = True
    mask &= np.isfinite(lean_reader).all(1) & np.isfinite(lr).all(1) & np.isfinite(vreg).all(1)
    return {"clip_id": cid, "R_cb": R_cb, "R": R, "fidx": fidx, "ok_idx": ok_idx,
            "lr": lr[:n], "vreg": vreg[:n],
            "lean_reader": lean_reader[:n], "lean_true": lean_true[:n],
            "mask": mask[:n], "n": int(n),
            "tilt_deg": float(np.degrees(np.arcsin(np.clip(
                np.linalg.norm(lr[:n][mask[:n]], axis=1), 0, 1).max())))
            if mask.any() else float("nan")}


def propagated_lean(clip: dict, tau_deg: float, phi_rad: float,
                    rotations: np.ndarray | None = None) -> np.ndarray:
    """Depicted lean propagated from a body-up start that is wrong by (tau, phi).

    ``rotations`` (n,3,3) replaces the cached stack on the reader's frames (the oracle arm).
    """
    if rotations is None:
        R = clip["R"][clip["ok_idx"]]
    else:
        R = np.asarray(rotations, float)
    u0 = clip["R_cb"].T @ body_up_with_error(tau_deg, phi_rad)
    ups = propagate(u0, R)
    return depicted_lean_from_gravity(ups, clip["R_cb"])


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=float))
