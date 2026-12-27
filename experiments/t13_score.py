"""T13 sensitivity checks S0 to S5: series, statistics, limits and decisions.

Implements configs/t13_sensitivity_prereg.yaml; the functions take a table of versions
(model, path, clip, level, size, kind, statistics) and a limits dict.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

from experiments.t3_common import score
from src.depicted.retilt import error_deg, target_lean
from src.perception.frames import camera_to_body_pitched
from src.verdict.lean import depicted_lean_from_gravity

INPUTS = ("center", "whole", "mirror")
CHECKS = ("S0", "S1", "S2", "S3", "S4", "S5")
SIZES = (0.0, 2.0, 5.0, 10.0)
RATE_KINDS = ("zero", "little", "much")
SIGMA_FRAMES = 16.0
S0_BAND = (0.5, 1.5)
N_BOOT = 5000
SEED = 1
R_CB = camera_to_body_pitched(0.0)
E3 = np.array([0.0, 0.0, 1.0])


def _num(value) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return x if np.isfinite(x) else float("nan")


# ------------------------------------------------------------------ series
def reader_leans(path: Path | str) -> dict[str, np.ndarray]:
    """Reader lean per input from one reading json; missing or empty inputs are omitted."""
    try:
        rec = json.loads(Path(path).read_text())
    except (OSError, ValueError, EOFError):
        return {}
    out = {}
    for name in INPUTS:
        g = rec.get(name)
        if not g:
            continue
        arr = np.asarray(g, dtype=float)
        if arr.ndim != 2 or arr.shape[1] != 3:
            continue
        out[name] = depicted_lean_from_gravity(arr, R_CB)
    return out


def camera_lean(path: Path | str) -> np.ndarray | None:
    """Camera-motion lean from a DPVO pose npz; fewer than 90% poses is unusable."""
    try:
        d = np.load(path)
        c2w = np.asarray(d["c2w"], dtype=float)
        n_input = int(np.asarray(d["n_input"]).reshape(-1)[0])
        n_pose = int(np.asarray(d["n_pose"]).reshape(-1)[0])
    except (OSError, ValueError, KeyError, EOFError):
        return None
    if n_pose < 0.9 * n_input or c2w.ndim != 3 or len(c2w) == 0:
        return None
    R = c2w[:, :3, :3]
    # world up carried from a level start by the camera-to-world rotations
    u0_cam = R_CB.T @ E3
    w = R[0] @ u0_cam
    ups = np.einsum("nji,j->ni", R, w)
    return depicted_lean_from_gravity(ups, R_CB)


def camera_lean_median(paths) -> np.ndarray | None:
    """Per-frame median camera lean over usable DPVO runs; needs at least 5 runs."""
    if isinstance(paths, (str, Path)):
        paths = [paths]
    runs = []
    for p in paths:
        y = camera_lean(p)
        if y is not None:
            runs.append(np.asarray(y, dtype=float))
    if len(runs) < 5:
        return None
    n = max(len(y) for y in runs)
    stack = np.full((len(runs), n, 2), np.nan)
    for i, y in enumerate(runs):
        stack[i, :len(y)] = y
    with np.errstate(all="ignore"):
        out = np.nanmedian(stack, axis=0)
    return out


def combined_stats(reader: np.ndarray | None, camera: np.ndarray | None,
                   lean_req: np.ndarray, tilt_req: np.ndarray) -> dict:
    """S3 gain and S4 RMS (degrees) of camera + smooth(reader - camera)."""
    nan = float("nan")
    if reader is None or camera is None:
        return {"s3_gain": nan, "s4_rms": nan}
    n = min(len(reader), len(camera), len(lean_req), len(tilt_req))
    if n < 2:
        return {"s3_gain": nan, "s4_rms": nan}
    rd = np.array(reader[:n], dtype=float, copy=True)
    cam = np.array(camera[:n], dtype=float, copy=True)
    idx = np.arange(n)
    ok = np.isfinite(rd).all(1) & np.isfinite(cam).all(1)
    if ok.sum() < 2:
        return {"s3_gain": nan, "s4_rms": nan}
    if not ok.all():
        for col in range(2):
            rd[:, col] = np.interp(idx, idx[ok], rd[ok, col])
            cam[:, col] = np.interp(idx, idx[ok], cam[ok, col])
    smooth = gaussian_filter1d(rd - cam, sigma=SIGMA_FRAMES, axis=0, mode="reflect")
    s3 = cam + smooth
    gain = float(score(lean_req[:n], s3, tilt_req[:n]).get("gain", nan))
    use = np.isfinite(lean_req[:n]).all(1) & np.isfinite(s3).all(1)
    s4 = nan
    if use.any():
        diff = s3[use] - lean_req[:n][use]
        diff = diff - diff.mean(0)
        ang = np.degrees(np.arcsin(np.clip(np.hypot(diff[:, 0], diff[:, 1]), 0.0, 1.0)))
        s4 = float(np.sqrt(np.mean(ang ** 2)))
    return {"s3_gain": _num(gain), "s4_rms": _num(s4)}


def version_statistics(reader: dict[str, np.ndarray],
                       camera: np.ndarray | None,
                       lean_req: np.ndarray, tilt_req: np.ndarray) -> dict:
    """Gains and S3/S4 statistics for one version, keyed as in versions.csv."""
    out = {}
    for name in INPUTS:
        y = reader.get(name)
        gain = float(score(lean_req, y, tilt_req).get("gain", np.nan)) if y is not None else np.nan
        out[f"reader_gain_{name}"] = _num(gain)
    out["camera_gain"] = _num(score(lean_req, camera, tilt_req).get("gain", np.nan)) \
        if camera is not None else float("nan")
    for name in INPUTS:
        comb = combined_stats(reader.get(name), camera, lean_req, tilt_req)
        out[f"s3_gain_{name}"] = comb["s3_gain"]
        out[f"s4_rms_{name}"] = comb["s4_rms"]
    return out


# ------------------------------------------------------------------ version metadata
def level_spec(level: str) -> tuple[float, str]:
    """Nominal error size in degrees and kind for one level name."""
    if level == "orig":
        return float("nan"), "orig"
    if level == "zero_0":
        return 0.0, "zero"
    if level.startswith("little_"):
        return float(level[7:]), "little"
    if level.startswith("much_"):
        return float(level[5:]), "much"
    for prefix, kind in (("late_", "late"), ("constp_", "constp"), ("constr_", "constr")):
        if level.startswith(prefix):
            return float("nan"), kind
    raise ValueError(f"unknown level {level!r}")


def realized_error_deg(lean_req: np.ndarray, level: str) -> float:
    """Largest angle between the shown and required tilt for one level, in degrees."""
    if level == "orig":
        return float("nan")
    lr = np.asarray(lean_req, dtype=float)
    # the re-tilt job sets non-finite hover rows to level
    lr = np.where(np.isfinite(lr), lr, 0.0)
    err = error_deg(lr, target_lean(lr, level))
    return float(np.max(err)) if np.isfinite(err).any() else float("nan")


def tilt_group(peak_deg: float) -> str:
    """Required-tilt band of a clip peak; medium is [10, 20) and steep starts at 20."""
    p = _num(peak_deg)
    if not np.isfinite(p):
        return ""
    if p < 10.0:
        return "gentle"
    if p < 20.0:
        return "medium"
    return "steep"


# ------------------------------------------------------------------ reader input
def reader_input_choice(rows: list[dict]) -> tuple[str, dict]:
    """Smallest gain standard deviation over zero-size correct flights, both models together."""
    stats = {}
    for name in INPUTS:
        g = np.array([_num(r.get(f"reader_gain_{name}")) for r in rows], dtype=float)
        g = g[np.isfinite(g)]
        stats[name] = {"n": int(len(g)), "std": float(np.std(g)) if len(g) else float("nan")}
    usable = [name for name in INPUTS if np.isfinite(stats[name]["std"])]
    chosen = min(usable, key=lambda name: (stats[name]["std"], INPUTS.index(name))) \
        if usable else "center"
    return chosen, stats


# ------------------------------------------------------------------ limits
def _band(values: np.ndarray, n_total: int) -> tuple[float, float]:
    """Median and smallest symmetric width rejecting at most floor(0.05 n_total) clips."""
    vals = np.asarray(values, dtype=float)
    ok = np.isfinite(vals)
    if not ok.any():
        return float("nan"), float("nan")
    m = float(np.median(vals[ok]))
    allowed = max(0, int(np.floor(0.05 * n_total)) - int((~ok).sum()))
    d = np.sort(np.abs(vals[ok] - m))
    allowed = min(allowed, len(d) - 1)
    return m, float(d[len(d) - 1 - allowed])


def _upper(values: np.ndarray, n_total: int) -> float:
    """Smallest upper limit rejecting at most floor(0.05 n_total) clips."""
    vals = np.asarray(values, dtype=float)
    ok = np.isfinite(vals)
    if not ok.any():
        return float("nan")
    allowed = max(0, int(np.floor(0.05 * n_total)) - int((~ok).sum()))
    s = np.sort(vals[ok])
    allowed = min(allowed, len(s) - 1)
    return float(s[len(s) - 1 - allowed])


def _ratio(values: np.ndarray, q: float) -> np.ndarray:
    if q > 0:
        return values / q
    return np.where(values > 0, np.inf, 0.0)


def fit_limits(rows: list[dict], reader_input: str = "center") -> dict:
    """Fit S0..S5 limits on a set of zero-size correct flights."""
    rows = list(rows)
    n = len(rows)
    rg = np.array([_num(r.get(f"reader_gain_{reader_input}")) for r in rows], dtype=float)
    cg = np.array([_num(r.get("camera_gain")) for r in rows], dtype=float)
    sg = np.array([_num(r.get(f"s3_gain_{reader_input}")) for r in rows], dtype=float)
    s4 = np.array([_num(r.get(f"s4_rms_{reader_input}")) for r in rows], dtype=float)

    # S2 weight from the variance of camera and reader gains in the fit
    pair = np.isfinite(rg) & np.isfinite(cg)
    a = float("nan")
    if pair.sum() >= 2:
        vr, vc = float(np.var(rg[pair])), float(np.var(cg[pair]))
        if vr + vc > 0:
            a = vc / (vr + vc)
    s2 = np.full(n, np.nan)
    if np.isfinite(a):
        s2[pair] = a * rg[pair] + (1.0 - a) * cg[pair]

    m1, w1 = _band(cg, n)
    m2, w2 = _band(s2, n)
    m3, w3 = _band(sg, n)
    l4 = _upper(s4, n)

    # S5 scales the S3 gain deviation and S4 by their 90th percentiles in the fit
    ok3, ok4 = np.isfinite(sg), np.isfinite(s4)
    m5 = float(np.median(sg[ok3])) if ok3.any() else float("nan")
    q3 = float(np.percentile(np.abs(sg[ok3] - m5), 90)) if ok3.any() else float("nan")
    q4 = float(np.percentile(s4[ok4], 90)) if ok4.any() else float("nan")
    s5 = np.full(n, np.nan)
    if np.isfinite(m5) and np.isfinite(q3) and np.isfinite(q4):
        both = ok3 & ok4
        s5[both] = np.maximum(_ratio(np.abs(sg[both] - m5), q3), _ratio(s4[both], q4))
    l5 = _upper(s5, n)
    return {
        "reader_input": reader_input,
        "S0": {"lo": S0_BAND[0], "hi": S0_BAND[1]},
        "S1": {"m": m1, "w": w1},
        "S2": {"a": a, "m": m2, "w": w2},
        "S3": {"m": m3, "w": w3},
        "S4": {"L": l4},
        "S5": {"m": m5, "q3": q3, "q4": q4, "limit": l5},
    }


# ------------------------------------------------------------------ decisions
def statistic(row: dict, check: str, limits: dict) -> float:
    """The statistic of one version for one check; NaN when the reading is missing."""
    ri = limits.get("reader_input", "center")
    if check == "S0":
        return _num(row.get("reader_gain_center"))
    if check == "S1":
        return _num(row.get("camera_gain"))
    if check == "S2":
        a = _num(limits.get("S2", {}).get("a"))
        rg = _num(row.get(f"reader_gain_{ri}"))
        cg = _num(row.get("camera_gain"))
        if not (np.isfinite(a) and np.isfinite(rg) and np.isfinite(cg)):
            return float("nan")
        return a * rg + (1.0 - a) * cg
    if check == "S3":
        return _num(row.get(f"s3_gain_{ri}"))
    if check == "S4":
        return _num(row.get(f"s4_rms_{ri}"))
    if check == "S5":
        lim = limits.get("S5", {})
        m, q3, q4 = _num(lim.get("m")), _num(lim.get("q3")), _num(lim.get("q4"))
        g = _num(row.get(f"s3_gain_{ri}"))
        s4 = _num(row.get(f"s4_rms_{ri}"))
        if not (np.isfinite(m) and np.isfinite(q3) and np.isfinite(q4)
                and np.isfinite(g) and np.isfinite(s4)):
            return float("nan")
        r3 = abs(g - m) / q3 if q3 > 0 else (np.inf if abs(g - m) > 0 else 0.0)
        r4 = s4 / q4 if q4 > 0 else (np.inf if s4 > 0 else 0.0)
        return float(max(r3, r4))
    raise ValueError(f"unknown check {check!r}")


def decision(row: dict, check: str, limits: dict) -> bool:
    """True when the check rejects the version; a missing reading rejects only at size 0."""
    st = statistic(row, check, limits)
    if not np.isfinite(st):
        return bool(_num(row.get("size")) == 0.0)
    if check == "S0":
        lo, hi = limits["S0"]["lo"], limits["S0"]["hi"]
        return bool(st < lo or st > hi)
    if check in ("S1", "S2", "S3"):
        m, w = _num(limits[check].get("m")), _num(limits[check].get("w"))
        return bool(np.isfinite(m) and np.isfinite(w) and abs(st - m) > w)
    if check == "S4":
        lim = _num(limits["S4"].get("L"))
        return bool(np.isfinite(lim) and st > lim)
    if check == "S5":
        lim = _num(limits["S5"].get("limit"))
        return bool(np.isfinite(lim) and st > lim)
    raise ValueError(f"unknown check {check!r}")


def decisions(rows: list[dict], check: str, limits: dict) -> np.ndarray:
    return np.array([decision(r, check, limits) for r in rows], dtype=bool)


def lopo_limits(rows: list[dict], reader_input: str,
                correct_key: str = "correct") -> dict[str, dict]:
    """One limits dict per left-out path, fitted on the zero-size correct flights of the rest."""
    rows = list(rows)
    paths = sorted({str(r["path"]) for r in rows})
    fit_idx = [i for i, r in enumerate(rows)
               if bool(r.get(correct_key)) and _num(r.get("size")) == 0.0]
    out = {}
    for path in paths:
        fit_rows = [rows[i] for i in fit_idx if str(rows[i]["path"]) != path]
        out[path] = fit_limits(fit_rows, reader_input)
    return out


def lopo_decisions(rows: list[dict], reader_input: str,
                   checks: tuple[str, ...] = CHECKS,
                   correct_key: str = "correct") -> dict[str, np.ndarray]:
    """Left-one-path-out decisions of every check, aligned with rows."""
    rows = list(rows)
    by_path = lopo_limits(rows, reader_input, correct_key)
    out = {}
    for check in checks:
        out[check] = np.array([decision(r, check, by_path[str(r["path"])])
                               for r in rows], dtype=bool)
    return out


# ------------------------------------------------------------------ rates and smallest error
def rejection_shares(rows: list[dict], dec: np.ndarray, sizes: tuple = SIZES) -> dict:
    """Rejection share at each error size over the rate rows (zero/little/much)."""
    rows = list(rows)
    dec = np.asarray(dec, dtype=bool)
    out = {}
    for size in sizes:
        idx = [i for i, r in enumerate(rows)
               if r.get("kind") in RATE_KINDS and _num(r.get("size")) == float(size)]
        n = len(idx)
        k = int(sum(bool(dec[i]) for i in idx)) if n else 0
        out[float(size)] = {"n": n, "rejected": k,
                            "share": (k / n) if n else float("nan")}
    return out


def smallest_error(rates: dict, at: float = 0.8) -> float | None:
    """First error size where straight lines between the rejection shares reach ``at``."""
    pts = []
    for size in sorted(rates):
        val = rates[size]
        y = float(val.get("share", float("nan"))) if isinstance(val, dict) else float(val)
        if not np.isfinite(y):
            y = 0.0
        pts.append((float(size), y))
    if not pts:
        return None
    if pts[0][1] >= at:
        return pts[0][0]
    for (s0, y0), (s1, y1) in zip(pts, pts[1:]):
        if y0 < at <= y1:
            return float(s0 + (at - y0) / (y1 - y0) * (s1 - s0))
    return None


# ------------------------------------------------------------------ path bootstrap
def bootstrap_rejection_shares(rows: list[dict], dec: np.ndarray,
                               sizes: tuple = SIZES, n_boot: int = N_BOOT,
                               seed: int = SEED) -> tuple[np.ndarray, np.ndarray]:
    """Path-bootstrap rejection shares (n_boot, len(sizes)) and the unique paths."""
    rows = list(rows)
    dec = np.asarray(dec, dtype=bool)
    rate_idx = [i for i, r in enumerate(rows) if r.get("kind") in RATE_KINDS]
    if not rate_idx:
        return np.full((n_boot, len(sizes)), np.nan), np.array([], dtype=object)
    paths = np.array([str(rows[i]["path"]) for i in rate_idx], dtype=object)
    unique, inv = np.unique(paths, return_inverse=True)
    n_paths = len(unique)
    tot = np.zeros((n_paths, len(sizes)))
    rej = np.zeros_like(tot)
    for j, size in enumerate(sizes):
        for k, i in enumerate(rate_idx):
            if _num(rows[i].get("size")) == float(size):
                p = int(inv[k])
                tot[p, j] += 1.0
                if dec[i]:
                    rej[p, j] += 1.0
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_paths, size=(n_boot, n_paths))
    counts = np.zeros((n_boot, n_paths))
    np.add.at(counts, (np.repeat(np.arange(n_boot), n_paths), draws.ravel()), 1.0)
    denom = counts @ tot
    numer = counts @ rej
    shares = np.where(denom > 0, numer / np.where(denom > 0, denom, 1.0), np.nan)
    return shares, unique


def _boot_interval(vals: np.ndarray, cap: float = 10.0) -> tuple[float, float]:
    """95% interval with over-cap resamples treated as missing ends."""
    if not np.isfinite(vals).any():
        return float("nan"), float("nan")
    v = np.where(np.isfinite(vals), vals, 1e6)
    lo, hi = np.percentile(v, [2.5, 97.5])
    return (float(lo) if lo <= cap else float("nan"),
            float(hi) if hi <= cap else float("nan"))


def bootstrap_smallest_error(rows: list[dict], dec: np.ndarray,
                             sizes: tuple = SIZES, n_boot: int = N_BOOT,
                             seed: int = SEED) -> dict:
    """Path-bootstrap 95% interval of the smallest error at 80%."""
    shares, unique = bootstrap_rejection_shares(rows, dec, sizes, n_boot, seed)
    vals = np.full(len(shares), np.nan)
    for b in range(len(shares)):
        got = smallest_error({float(s): float(shares[b, j]) for j, s in enumerate(sizes)})
        if got is not None:
            vals[b] = got
    lo, hi = _boot_interval(vals, max(sizes))
    return {"lo": lo, "hi": hi, "n_none": int((~np.isfinite(vals)).sum()),
            "n_paths": int(len(unique)), "n_boot": int(n_boot)}


def bootstrap_summary(rows: list[dict], dec: np.ndarray,
                      sizes: tuple = SIZES, n_boot: int = N_BOOT,
                      seed: int = SEED) -> dict:
    """Rate intervals at each size and the smallest-error interval from one path bootstrap."""
    shares, unique = bootstrap_rejection_shares(rows, dec, sizes, n_boot, seed)
    sizes_out = {}
    for j, size in enumerate(sizes):
        col = shares[:, j]
        ok = np.isfinite(col)
        sizes_out[float(size)] = {
            "lo": float(np.percentile(col[ok], 2.5)) if ok.any() else float("nan"),
            "hi": float(np.percentile(col[ok], 97.5)) if ok.any() else float("nan")}
    vals = np.full(len(shares), np.nan)
    for b in range(len(shares)):
        got = smallest_error({float(s): float(shares[b, j]) for j, s in enumerate(sizes)})
        if got is not None:
            vals[b] = got
    lo, hi = _boot_interval(vals, max(sizes))
    return {
        "n_paths": int(len(unique)), "n_boot": int(n_boot),
        "sizes": sizes_out,
        "smallest_error": {"lo": lo, "hi": hi,
                           "n_none": int((~np.isfinite(vals)).sum())},
    }


# ------------------------------------------------------------------ H04 control
def h04_summary(rows: list[dict], limits: dict, checks: tuple[str, ...] = CHECKS,
                min_roll_deg: float = 5.0) -> dict:
    """H04 rejection shares per arm and both arms together for every check."""
    rows = list(rows)
    b_rows = [r for r in rows if r.get("arm") == "B_level"]
    c_all = [r for r in rows if r.get("arm") == "C_mirrored_roll"]
    # 5-degree paths achieve just under 5 degrees; keep them
    c_rows = [r for r in c_all if _num(r.get("roll_peak_deg")) >= min_roll_deg - 0.05]
    out = {"min_roll_deg": min_roll_deg, "checks": {}}
    for check in checks:
        def _share(sub):
            if not sub:
                return {"n": 0, "rejected": 0, "share": float("nan"), "pass": False}
            k = int(sum(bool(decision(r, check, limits)) for r in sub))
            return {"n": len(sub), "rejected": k, "share": k / len(sub),
                    "pass": bool(k / len(sub) >= 0.95)}
        both = _share(b_rows + c_rows)
        out["checks"][check] = {
            "B_level": _share(b_rows),
            "C_mirrored_roll": _share(c_rows),
            "C_mirrored_roll_all": _share(c_all),
            "both": both,
        }
    return out
