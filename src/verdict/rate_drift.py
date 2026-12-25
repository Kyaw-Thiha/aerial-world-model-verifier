"""Drift-robust gauges for the body-rate consistency check (Track S).

The P1 check fits one rotation ``G`` per clip that maps the thrust axis implied by the video to
the required thrust axis.  DPVO's world attitude drifts at the 30/45 deg camera mounts, so that
constant gauge is wrong by a slowly varying rotation and the rate vector is rotated with it.

This module adds the two tools the S1 pre-registration names:

* a Procrustes fit on angular-rate vectors (increments), instead of on axis positions;
* a gauge fitted per time segment, so a smooth drift is absorbed locally.

Everything is radians internally where a rate is involved; stored outputs use degrees.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation

from src.verdict.rate import E3, kabsch_unit

__all__ = [
    "kabsch_vectors", "axis_in_video", "axis_rate_in_video", "rate_gauge_fit",
    "segments", "segment_id", "fit_segment_gauges", "apply_segment_gauges",
    "increment_jit", "mount_refit",
]


def kabsch_vectors(a: np.ndarray, b: np.ndarray, w: np.ndarray | None = None) -> np.ndarray:
    """Rotation ``G`` minimising ``sum_i w_i |G a_i - b_i|^2`` for general vectors.

    The analogue of :func:`src.verdict.rate.kabsch_unit` for angular-rate vectors: a rate has a
    magnitude, so the outer-product fit is magnitude weighted, which is the physical weighting
    (fast moments carry the signal).
    """
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    good = np.isfinite(a).all(1) & np.isfinite(b).all(1)
    a, b = a[good], b[good]
    if w is not None:
        w = np.asarray(w, float)[good]
    else:
        w = np.ones(len(a))
    if len(a) < 3 or np.sum(w) <= 0:
        return np.full((3, 3), np.nan)
    H = (a * w[:, None]).T @ b
    if not np.isfinite(H).all():
        return np.full((3, 3), np.nan)
    U, S, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    D = np.diag([1.0, 1.0, d])
    return Vt.T @ D @ U.T


def axis_in_video(R_est: np.ndarray, R_cb: np.ndarray) -> np.ndarray:
    """Body thrust axis ``c_k = R_est[k] R_cb^T e3`` in the video's own frame."""
    R_est = np.asarray(R_est, float)
    a = np.asarray(R_cb, float).T @ E3
    return np.einsum("nij,j->ni", R_est, a)


def axis_rate_in_video(c: np.ndarray, t: np.ndarray) -> np.ndarray:
    """``dc/dt`` by the same 3-point central difference the path side uses (increments only)."""
    c = np.asarray(c, float)
    t = np.asarray(t, float)
    n = len(c)
    out = np.full((n, 3), np.nan)
    if n < 2:
        return out
    lo = np.maximum(np.arange(n) - 1, 0)
    hi = np.minimum(np.arange(n) + 1, n - 1)
    dt = t[hi] - t[lo]
    ok = (dt > 0) & np.isfinite(c[lo]).all(1) & np.isfinite(c[hi]).all(1)
    out[ok] = (c[hi][ok] - c[lo][ok]) / dt[ok, None]
    return out


def _angle_deg(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    na = np.linalg.norm(a, axis=1)
    nb = np.linalg.norm(b, axis=1)
    good = np.isfinite(na) & np.isfinite(nb) & (na > 0) & (nb > 0)
    out = np.full(len(a), np.nan)
    out[good] = np.degrees(np.arccos(np.clip(
        np.sum(a[good] * b[good], axis=1) / (na[good] * nb[good]), -1.0, 1.0)))
    return out


def rate_gauge_fit(u: np.ndarray, rb: np.ndarray, min_rate_deg_s: float = 0.0) -> dict:
    """Fit ``G`` on angular-rate vectors ``u -> rb``; report the rate-weighted fit error.

    ``min_rate_deg_s`` optionally drops near-still frames from the *reported* diagnostic only;
    the fit itself uses every finite pair (so it is the pre-registered unweighted Procrustes).
    """
    u = np.asarray(u, float)
    rb = np.asarray(rb, float)
    G = kabsch_vectors(u, rb)
    good = np.isfinite(u).all(1) & np.isfinite(rb).all(1)
    fit_deg = float("nan")
    fit_deg_active = float("nan")
    if np.isfinite(G).all() and good.sum():
        e = _angle_deg(u[good] @ G.T, rb[good])
        if np.isfinite(e).any():
            fit_deg = float(np.nanmean(e))
        active = good & (np.degrees(np.linalg.norm(rb, axis=1)) >= min_rate_deg_s)
        ea = _angle_deg(u[active] @ G.T, rb[active]) if active.sum() else np.array([])
        if len(ea) and np.isfinite(ea).any():
            fit_deg_active = float(np.nanmean(ea))
    return {"G": G, "fit_deg": fit_deg, "fit_deg_active": fit_deg_active,
            "n_fit": int(good.sum())}


def segments(t: np.ndarray, seconds: float, min_tail_s: float = 0.5
             ) -> list[tuple[int, int]]:
    """Frame index segments ``[lo, hi)`` of a fixed duration, plus a usable final tail.

    Segments run from the first frame.  A final segment shorter than ``seconds`` is kept when it
    is at least ``min_tail_s`` long, and dropped otherwise (pre-registration S1).
    """
    t = np.asarray(t, float)
    if len(t) < 2:
        return []
    out = []
    t0, tend = float(t[0]), float(t[-1])
    lo_t = t0
    while lo_t < tend - 1e-9:
        hi_t = min(lo_t + seconds, tend + 1e-9)
        lo = int(np.searchsorted(t, lo_t - 1e-9, side="left"))
        hi = int(np.searchsorted(t, hi_t - 1e-9, side="right"))
        if hi - lo >= 3 and (hi_t - lo_t >= min_tail_s - 1e-9):
            out.append((lo, hi))
        lo_t += seconds
    return out


def segment_id(t: np.ndarray, seconds: float, min_tail_s: float = 0.5) -> np.ndarray:
    """Segment index of every frame under :func:`segments` (``-1`` outside any segment)."""
    t = np.asarray(t, float)
    segs = segments(t, seconds, min_tail_s)
    out = np.full(len(t), -1, int)
    for k, (lo, hi) in enumerate(segs):
        out[lo:hi] = k
    return out


def _fit_axis_segment(c: np.ndarray, b3: np.ndarray) -> dict:
    G = kabsch_unit(c, b3)
    good = np.isfinite(c).all(1) & np.isfinite(b3).all(1)
    fit_deg = float("nan")
    spread = float("nan")
    if np.isfinite(G).all() and good.sum():
        fit_deg = float(np.nanmean(_angle_deg(c[good] @ G.T, b3[good])))
        bb = b3[good]
        if len(bb) >= 3:
            m = bb.mean(0)
            m /= max(np.linalg.norm(m), 1e-12)
            spread = float(np.degrees(np.arccos(np.clip(bb @ m, -1, 1))).max())
    return {"G": G, "fit_deg": fit_deg, "spread_deg": spread, "n_fit": int(good.sum())}


def fit_segment_gauges(c: np.ndarray, u: np.ndarray, b3: np.ndarray, rb: np.ndarray,
                       t: np.ndarray, seconds: float, mode: str = "axis",
                       min_rate_deg_s: float = 0.0) -> list[dict]:
    """One gauge per time segment, fitted on axes (``axis``) or rate vectors (``rate``)."""
    if mode not in ("axis", "rate"):
        raise ValueError(mode)
    out = []
    for lo, hi in segments(t, seconds):
        if mode == "axis":
            rec = _fit_axis_segment(c[lo:hi], b3[lo:hi])
        else:
            rec = rate_gauge_fit(u[lo:hi], rb[lo:hi], min_rate_deg_s=min_rate_deg_s)
        rec.update({"lo": int(lo), "hi": int(hi),
                    "t0": float(t[lo]), "t1": float(t[hi - 1])})
        out.append(rec)
    return out


def apply_segment_gauges(u: np.ndarray, gauges: list[dict], t: np.ndarray,
                         seconds: float, min_tail_s: float = 0.5) -> tuple[np.ndarray, np.ndarray]:
    """Per-frame ``G_segment u`` and the segment index used (diagnostic helper)."""
    sid = segment_id(t, seconds, min_tail_s)
    rd = np.full_like(np.asarray(u, float), np.nan)
    for k, g in enumerate(gauges):
        m = sid == k
        if m.any() and np.isfinite(g["G"]).all():
            rd[m] = u[m] @ np.asarray(g["G"], float).T
    return rd, sid


def window_rows_with_gauge(u: np.ndarray, rb: np.ndarray, t: np.ndarray,
                           gauges: list[dict], seconds_window: float,
                           hop_fraction: float = 0.5, min_frac: float = 0.6,
                           min_req_deg_s: float = 0.0) -> list[dict]:
    """0.5 s window statistics where the whole window uses its midpoint segment's gauge.

    This is the pre-registered rule: a window borrows exactly one gauge, the one fitted on the
    segment that contains the window midpoint.  Frame-level residuals are computed with that
    gauge, then the window statistic is the median over finite frames, as in P1.
    """
    from src.verdict.rate import residuals, windows

    u = np.asarray(u, float)
    rb = np.asarray(rb, float)
    t = np.asarray(t, float)
    n = len(u)
    fps = 1.0 / np.median(np.diff(t)) if n > 1 else 0.0
    rows = []
    for lo, hi in windows(n, seconds_window, fps, hop_fraction):
        mid = 0.5 * (t[lo] + t[hi - 1])
        gi = -1
        for k, g in enumerate(gauges):
            if g["t0"] - 1e-9 <= mid <= g["t1"] + 1e-9:
                gi = k
                break
        G = gauges[gi]["G"] if gi >= 0 else np.full((3, 3), np.nan)
        rd = u[lo:hi] @ G.T if np.isfinite(G).all() else np.full_like(u[lo:hi], np.nan)
        res = residuals(rb[lo:hi], rd)
        e, q, c = res["err_deg_s"], res["req_deg_s"], res["cos"]
        good = np.isfinite(e) & np.isfinite(q)
        frac = float(good.mean())
        testable = frac >= min_frac
        med_req = float(np.median(q[good])) if good.sum() else float("nan")
        if testable and not (med_req >= min_req_deg_s):
            testable = False
        cm = c[np.isfinite(c) & (np.abs(q) > max(0.5 * min_req_deg_s, 1e-9))]
        rows.append({
            "lo": int(lo), "hi": int(hi), "t_mid_s": float(mid), "segment": int(gi),
            "abs_deg_s": float(np.median(e[good])) if good.sum() else float("nan"),
            "rel": (float(np.median(e[good]) / med_req)
                    if good.sum() and med_req > 0 else float("nan")),
            "cos": float(np.median(cm)) if len(cm) else float("nan"),
            "req_deg_s": med_req, "dep_deg_s": float(np.median(res["dep_deg_s"][good]))
            if good.sum() else float("nan"),
            "frac_ok": frac, "testable": bool(testable),
            "gauge_fit_deg": float(gauges[gi]["fit_deg"]) if gi >= 0 else float("nan"),
        })
    return rows


def increment_jit(R: np.ndarray) -> float:
    """N3C's label-free jitter: p90 of |delta increment angle| between adjacent frames (deg)."""
    R = np.asarray(R, float)
    if len(R) < 4:
        return float("nan")
    rel = np.einsum("nij->nji", R[:-1]) @ R[1:]
    tr = np.clip((np.trace(rel, axis1=1, axis2=2) - 1.0) / 2.0, -1.0, 1.0)
    w = np.degrees(np.arccos(tr))
    return float(np.percentile(np.abs(np.diff(w)), 90))


def _rotvec_to_matrix(rv: np.ndarray) -> np.ndarray:
    return Rotation.from_rotvec(np.asarray(rv, float)).as_matrix()


def mount_refit(c_fn, b3: np.ndarray, x0: np.ndarray | None = None) -> dict:
    """Fit a constant camera-side mount correction ``E`` jointly with the gauge.

    ``c_fn(rv)`` returns the thrust axis in the video frame for the correction
    ``E = exp([rv]x)``.  For each ``E`` a constant gauge is profiled out by Kabsch; the returned
    residual is the mean angle between the gauged axis and the required axis.  A constant mount
    error is undone by ``E``; a smooth drift is not, because it is time varying.
    """
    from scipy.optimize import minimize

    b3 = np.asarray(b3, float)
    rv0 = np.zeros(3) if x0 is None else np.asarray(x0, float)

    def objective(rv):
        c = c_fn(rv)
        good = np.isfinite(c).all(1) & np.isfinite(b3).all(1)
        if good.sum() < 3:
            return 1e6
        G = kabsch_unit(c[good], b3[good])
        if not np.isfinite(G).all():
            return 1e6
        e = _angle_deg(c[good] @ G.T, b3[good])
        return float(np.nanmean(e))

    res = minimize(objective, rv0, method="Powell",
                   options={"xtol": 1e-4, "ftol": 1e-4, "maxiter": 400})
    rv = np.asarray(res.x, float)
    c = c_fn(rv)
    good = np.isfinite(c).all(1) & np.isfinite(b3).all(1)
    G = kabsch_unit(c[good], b3[good])
    resid = _angle_deg(c[good] @ G.T, b3[good]) if np.isfinite(G).all() else np.array([])
    return {"rv": rv.tolist(), "E_deg": float(np.degrees(np.linalg.norm(rv))),
            "residual_deg": float(np.nanmean(resid)) if len(resid) else float("nan"),
            "residual_p90_deg": float(np.nanpercentile(resid, 90)) if len(resid) else float("nan"),
            "n": int(good.sum()), "success": bool(res.success)}
