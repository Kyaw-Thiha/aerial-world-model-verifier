"""T14 check: S3 gain limits per model, unsure verdicts, held-out evaluation and tables.

Implements configs/t14_check_prereg.yaml with amendment 1 (still when mad_median < 1.0).
The reusable functions work on row dicts in memory.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]

RATE_KINDS = ("zero", "little", "much")
ALPHAS = (0.05, 0.025, 0.0)
VARIANTS = ("a", "b", "c")
DISAGREEMENT_OPTIONS = ("none", "p95", "p90", "p80")
SHARE_EDGES = (0.0, 7.5, 15.0, 22.5, 30.0, 45.0, 60.0, 80.0, 100.0, math.inf)
MIN_FRAMES = 24
OLD_LIMITS = {"m": 0.8104684988368249, "w": 0.2600507310152309,
              "reader_input": "whole"}
SUSPECT_PATHS = ("m1", "s2")
NEAR_STILL_MAD = 1.0
DEV_STILL_CACHE = ROOT / "results/t14/check_v2/still_mad.csv"


def _num(value) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return x if math.isfinite(x) else float("nan")


def _truth(value) -> bool | None:
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, float, np.integer, np.floating)):
        return bool(value) if math.isfinite(float(value)) else None
    s = str(value).strip().lower()
    if s in ("true", "1", "yes"):
        return True
    if s in ("false", "0", "no"):
        return False
    return None


def is_rate(row: dict) -> bool:
    return row.get("kind") in RATE_KINDS and math.isfinite(_num(row.get("size")))


def is_zero(row: dict) -> bool:
    return row.get("kind") == "zero" and _num(row.get("size")) == 0.0


def is_correct(row: dict) -> bool:
    return _truth(row.get("correct")) is True


def is_eligible(row: dict) -> bool:
    return _truth(row.get("eligible")) is True


def share_pct(row: dict) -> float:
    """Error size as a percentage of the clip's peak required tilt; zero for zero-size versions."""
    if is_zero(row):
        return 0.0
    size, tilt = _num(row.get("size")), _num(row.get("required_tilt_deg"))
    if not (math.isfinite(size) and math.isfinite(tilt) and tilt > 0):
        return float("nan")
    return 100.0 * size / tilt


# ------------------------------------------------------------------ limits and verdicts
def _width(deviations: list[float], n_total: int, alpha: float) -> float:
    """Smallest symmetric width keeping at most floor(alpha n_total) fit clips outside it."""
    d = np.sort(np.asarray([v for v in deviations if math.isfinite(v)], dtype=float))
    if len(d) == 0:
        return float("nan")
    allowed = int(math.floor(alpha * n_total + 1e-12))
    if allowed >= len(d):
        return 0.0
    return float(d[len(d) - 1 - allowed])


def _median_gain(rows: list[dict]) -> float:
    g = [_num(r.get("s3_gain_whole")) for r in rows]
    g = [x for x in g if math.isfinite(x)]
    return float(np.median(g)) if g else float("nan")


def fit_limits(rows: list[dict], variant: str = "a", alpha: float = 0.05,
               disagreement: str = "none", few_frames: bool = False,
               hardly_moves: bool = False) -> dict:
    """Fit centres, widths and the disagreement limit on the correct zero-size fit clips."""
    fit = [r for r in rows if is_correct(r) and is_zero(r)]
    models = sorted({str(r.get("model")) for r in fit})
    by_model = {m: [r for r in fit if str(r.get("model")) == m] for m in models}
    limits = {
        "variant": variant, "alpha": float(alpha), "disagreement": disagreement,
        "disagreement_limit": None, "few_frames": bool(few_frames),
        "hardly_moves": bool(hardly_moves), "min_frames": MIN_FRAMES,
    }
    if variant == "a":
        c = _median_gain(fit)
        dev = [abs(_num(r.get("s3_gain_whole")) - c) for r in fit
               if math.isfinite(_num(r.get("s3_gain_whole")))]
        limits["centre"] = c
        limits["width"] = _width(dev, len(fit), alpha)
    elif variant == "b":
        limits["centres"] = {m: _median_gain(by_model[m]) for m in models}
        limits["widths"] = {
            m: _width([abs(_num(r.get("s3_gain_whole")) - limits["centres"][m])
                       for r in by_model[m]
                       if math.isfinite(_num(r.get("s3_gain_whole")))],
                      len(by_model[m]), alpha)
            for m in models}
    elif variant == "c":
        centres = {m: _median_gain(by_model[m]) for m in models}
        dev = []
        for m in models:
            dev.extend(abs(_num(r.get("s3_gain_whole")) - centres[m])
                       for r in by_model[m]
                       if math.isfinite(_num(r.get("s3_gain_whole"))))
        limits["centres"] = centres
        limits["width"] = _width(dev, len(fit), alpha)
    else:
        raise ValueError(f"unknown limits variant {variant!r}")
    if disagreement != "none":
        q = {"p95": 95.0, "p90": 90.0, "p80": 80.0}[disagreement]
        diffs = []
        for r in fit:
            rg = _num(r.get("reader_gain_whole"))
            cg = _num(r.get("camera_gain"))
            if math.isfinite(rg) and math.isfinite(cg):
                diffs.append(abs(rg - cg))
        limits["disagreement_limit"] = float(np.percentile(diffs, q)) if diffs else math.inf
    return limits


def centre_for(limits: dict, model: str) -> float:
    if limits.get("variant") == "a":
        return _num(limits.get("centre"))
    return _num((limits.get("centres") or {}).get(str(model)))


def width_for(limits: dict, model: str) -> float:
    if limits.get("variant") == "b":
        return _num((limits.get("widths") or {}).get(str(model)))
    return _num(limits.get("width"))


def usable_frames(row: dict) -> int:
    """Number of frames with finite reader and camera readings in the overlapping span."""
    gain = _num(row.get("s3_gain_whole"))
    if not math.isfinite(gain):
        return 0
    raw = row.get("usable_frames")
    if raw is None:
        raw = row.get("frames")
    n = _num(raw)
    return int(n) if math.isfinite(n) else 0


def verdict(row: dict, limits: dict, model: str) -> str:
    """Return pass, fail, unsure or path not followed for one version row."""
    if _truth(row.get("path_not_followed")) is True:
        return "path not followed"
    gain = _num(row.get("s3_gain_whole"))
    if not math.isfinite(gain):
        return "unsure"
    if limits.get("disagreement", "none") != "none":
        rg = _num(row.get("reader_gain_whole"))
        cg = _num(row.get("camera_gain"))
        lim = _num(limits.get("disagreement_limit"))
        if math.isfinite(rg) and math.isfinite(cg) and math.isfinite(lim) \
                and abs(rg - cg) > lim:
            return "unsure"
    if limits.get("few_frames") and usable_frames(row) < int(limits.get("min_frames", MIN_FRAMES)):
        return "unsure"
    if limits.get("hardly_moves") and _truth(row.get("still")) is True:
        return "unsure"
    c, w = centre_for(limits, model), width_for(limits, model)
    if not (math.isfinite(c) and math.isfinite(w)):
        return "unsure"
    return "fail" if abs(gain - c) > w else "pass"


def old_verdict(row: dict) -> str:
    """Night 3 frozen S3 check; missing reading rejects at size 0 and misses at an error."""
    if _truth(row.get("path_not_followed")) is True:
        return "path not followed"
    gain = _num(row.get("s3_gain_whole"))
    if not math.isfinite(gain):
        return "fail" if is_zero(row) else "pass"
    return "fail" if abs(gain - OLD_LIMITS["m"]) > OLD_LIMITS["w"] else "pass"


def held_out_limits(rows: list[dict], variant: str = "a", alpha: float = 0.05,
                    disagreement: str = "none", few_frames: bool = False,
                    hardly_moves: bool = False) -> dict[str, dict]:
    """One fitted limits dict per held-out path, fitted on the correct zero rows of other paths."""
    fit = [r for r in rows if is_rate(r)]
    paths = sorted({str(r.get("path")) for r in fit})
    fit_rows = [r for r in fit if is_correct(r) and is_zero(r)]
    return {p: fit_limits([r for r in fit_rows if str(r.get("path")) != p],
                          variant, alpha, disagreement, few_frames, hardly_moves)
            for p in paths}


def held_out_verdicts(rows: list[dict], variant: str = "a", alpha: float = 0.05,
                      disagreement: str = "none", few_frames: bool = False,
                      hardly_moves: bool = False) -> list[str]:
    by_path = held_out_limits(rows, variant, alpha, disagreement, few_frames, hardly_moves)
    return [verdict(r, by_path.get(str(r.get("path")), fit_limits(rows, variant, alpha,
                                                                  disagreement, few_frames,
                                                                  hardly_moves)),
                    r.get("model")) for r in rows]


# ------------------------------------------------------------------ rates and curves
def _cross(points: list[tuple[float, float]], at: float = 0.8) -> float | None:
    pts = [(float(x), float(y)) for x, y in points
           if math.isfinite(x) and math.isfinite(y)]
    if not pts:
        return None
    pts.sort()
    if pts[0][1] >= at:
        return pts[0][0]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if y0 < at <= y1 and x1 != x0:
            return float(x0 + (at - y0) / (y1 - y0) * (x1 - x0))
    return None


def rate_by_size(rows: list[dict], verdicts: list[str]) -> list[dict]:
    """Caught, unsure and pass counts at each nominal error size present in rows."""
    sizes = sorted({float(_num(r.get("size"))) for r in rows
                    if math.isfinite(_num(r.get("size")))})
    out = []
    for size in sizes:
        idx = [i for i, r in enumerate(rows)
               if abs(_num(r.get("size")) - size) < 1e-9]
        n = len(idx)
        fail = sum(verdicts[i] == "fail" for i in idx)
        unsure = sum(verdicts[i] == "unsure" for i in idx)
        out.append({"size": float(size), "n": n, "caught": fail, "unsure": unsure,
                    "pass": n - fail - unsure,
                    "rate": fail / n if n else float("nan"),
                    "unsure_rate": unsure / n if n else float("nan")})
    return out


def rate_by_share(rows: list[dict], verdicts: list[str]) -> list[dict]:
    """Caught, unsure and pass counts in the preregistered share bins."""
    out = []
    for i, (lo, hi) in enumerate(zip(SHARE_EDGES, SHARE_EDGES[1:])):
        idx = []
        for j, r in enumerate(rows):
            sh = share_pct(r)
            if math.isfinite(sh) and lo <= sh < hi:
                idx.append(j)
        if not idx:
            continue
        n = len(idx)
        fail = sum(verdicts[j] == "fail" for j in idx)
        unsure = sum(verdicts[j] == "unsure" for j in idx)
        out.append({
            "bin": i, "lo": float(lo), "hi": float(hi),
            "mean_share": float(np.mean([share_pct(rows[j]) for j in idx])),
            "n": n, "caught": fail, "unsure": unsure, "pass": n - fail - unsure,
            "rate": fail / n, "unsure_rate": unsure / n,
        })
    return out


def smallest_share_at_80(rows: list[dict], verdicts: list[str],
                         at: float = 0.8) -> tuple[float | None, list[dict]]:
    """First share where straight lines between bin points reach 80% caught."""
    bins = rate_by_share(rows, verdicts)
    pts = [(b["mean_share"], b["rate"]) for b in bins]
    return _cross(pts, at), bins


def smallest_size_at_80(rows: list[dict], verdicts: list[str],
                        at: float = 0.8) -> tuple[float | None, list[dict]]:
    """First size in degrees where straight lines between size rates reach 80% caught."""
    rates = rate_by_size(rows, verdicts)
    pts = [(c["size"], c["rate"]) for c in rates]
    return _cross(pts, at), rates


def confusion(rows: list[dict], verdicts: list[str]) -> dict:
    """Rejection and unsure shares on the correct zero-size versions of rows."""
    idx = [i for i, r in enumerate(rows) if is_zero(r) and is_correct(r)]
    n = len(idx)
    fail = sum(verdicts[i] == "fail" for i in idx)
    unsure = sum(verdicts[i] == "unsure" for i in idx)
    return {"n": n, "fail": fail, "unsure": unsure, "pass": n - fail - unsure,
            "rejected_rate": fail / n if n else float("nan"),
            "unsure_rate": unsure / n if n else float("nan")}


def choice_metrics(rows: list[dict], verdicts: list[str]) -> dict:
    """Correct-flight rejection, unsure share and smallest caught error for the choice rule."""
    conf = confusion(rows, verdicts)
    sm_share, bins = smallest_share_at_80(rows, verdicts)
    sm_deg, sizes = smallest_size_at_80(rows, verdicts)
    feasible = bool(conf["n"] > 0
                    and conf["rejected_rate"] <= 0.05 + 1e-12
                    and conf["unsure_rate"] <= 0.25 + 1e-12
                    and sm_share is not None)
    return {
        "n_correct": conf["n"], "rejected": conf["fail"],
        "rejected_rate": conf["rejected_rate"], "unsure": conf["unsure"],
        "unsure_rate": conf["unsure_rate"], "smallest_share": sm_share,
        "smallest_size_deg": sm_deg, "feasible": feasible,
        "share_bins": bins, "size_rates": sizes,
    }


def simplicity_key(variant: str, alpha: float, disagreement: str,
                   few_frames: bool, hardly_moves: bool) -> tuple:
    """Lower is simpler: shared limits, then fewer unsure parts, then wider alpha."""
    variant_order = {"a": 0, "c": 1, "b": 2}[variant]
    parts = int(disagreement != "none") + int(bool(few_frames)) + int(bool(hardly_moves))
    disagree_order = {"none": 0, "p95": 1, "p90": 2, "p80": 3}[disagreement]
    alpha_order = {0.05: 0, 0.025: 1, 0.0: 2}[float(alpha)]
    return (variant_order, parts, disagree_order, int(bool(few_frames)),
            int(bool(hardly_moves)), alpha_order)


def evaluate_variants(rows: list[dict]) -> list[dict]:
    """Held-out choice metrics for every limits, alpha and unsure combination."""
    paths = sorted({str(r.get("path")) for r in rows if is_rate(r)})
    fit_all = [r for r in rows if is_correct(r) and is_zero(r)]
    out = []
    for variant in VARIANTS:
        for alpha in ALPHAS:
            for disagreement in DISAGREEMENT_OPTIONS:
                by_path = {
                    p: fit_limits([r for r in fit_all if str(r.get("path")) != p],
                                  variant, alpha, disagreement, False, False)
                    for p in paths}
                for few_frames in (False, True):
                    for hardly_moves in (False, True):
                        limits_by_path = {
                            p: {**lim, "few_frames": few_frames,
                                "hardly_moves": hardly_moves}
                            for p, lim in by_path.items()}
                        verdicts = [verdict(r, limits_by_path[str(r.get("path"))],
                                            r.get("model")) for r in rows]
                        met = choice_metrics(rows, verdicts)
                        out.append({
                            "config": {"variant": variant, "alpha": float(alpha),
                                       "disagreement": disagreement,
                                       "few_frames": bool(few_frames),
                                       "hardly_moves": bool(hardly_moves)},
                            **met,
                        })
    return out


def select_rule(candidates: list[dict]) -> tuple[dict | None, bool]:
    """Best feasible rule; ties within 0.5 share points go to the simpler rule."""
    feasible = [c for c in candidates if c["feasible"]]
    if not feasible:
        return None, True
    best = min(c["smallest_share"] for c in feasible)
    tied = [c for c in feasible if c["smallest_share"] <= best + 0.5 + 1e-9]
    return min(tied, key=lambda c: simplicity_key(
        c["config"]["variant"], c["config"]["alpha"], c["config"]["disagreement"],
        c["config"]["few_frames"], c["config"]["hardly_moves"])), False


# ------------------------------------------------------------------ bootstrap
def _path_weights(rows: list[dict], n_boot: int, seed: int) -> tuple[np.ndarray, dict]:
    paths = sorted({str(r.get("path")) for r in rows})
    idx = {p: i for i, p in enumerate(paths)}
    n = len(paths)
    if n == 0:
        return np.zeros((n_boot, 0)), idx
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n, size=(n_boot, n))
    w = np.zeros((n_boot, n), dtype=float)
    np.add.at(w, (np.repeat(np.arange(n_boot), n), draws.ravel()), 1.0)
    return w, idx


def _interval(vals: np.ndarray) -> tuple[float | None, float | None]:
    v = np.asarray(vals, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) == 0:
        return None, None
    return float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))


def bootstrap_metrics(rows: list[dict], verdicts: list[str], n_boot: int = 5000,
                      seed: int = 1) -> dict:
    """Path-bootstrap 95% intervals for rates and both smallest-error numbers."""
    rows = list(rows)
    verdicts = list(verdicts)
    if not rows:
        return {"n_paths": 0, "n_boot": int(n_boot), "zero": {},
                "by_size": [], "by_share": [], "smallest_share": {},
                "smallest_size_deg": {}}
    weights, path_idx = _path_weights(rows, n_boot, seed)
    n_paths = weights.shape[1]

    def _mat(selector):
        cnt = np.zeros(n_paths)
        hit = np.zeros(n_paths)
        uns = np.zeros(n_paths)
        for i, r in enumerate(rows):
            if not selector(i, r):
                continue
            p = path_idx.get(str(r.get("path")))
            if p is None:
                continue
            cnt[p] += 1.0
            if verdicts[i] == "fail":
                hit[p] += 1.0
            elif verdicts[i] == "unsure":
                uns[p] += 1.0
        den = weights @ cnt
        ok = den > 0
        rate = np.where(ok, (weights @ hit) / np.where(ok, den, 1.0), np.nan)
        urate = np.where(ok, (weights @ uns) / np.where(ok, den, 1.0), np.nan)
        return int(cnt.sum()), int(hit.sum()), int(uns.sum()), rate, urate

    n_z, k_z, u_z, z_rate, z_unsure = _mat(
        lambda i, r: is_zero(r) and is_correct(r))
    zero_lo, zero_hi = _interval(z_rate)
    uns_lo, uns_hi = _interval(z_unsure)

    point_sizes = rate_by_size(rows, verdicts)
    size_boot = {}
    size_order = []
    size_rate_mat = np.full((n_boot, len(point_sizes)), np.nan)
    for j, cell in enumerate(point_sizes):
        size = float(cell["size"])
        size_order.append(size)
        cnt = np.zeros(n_paths)
        hit = np.zeros(n_paths)
        uns = np.zeros(n_paths)
        for i, r in enumerate(rows):
            if abs(_num(r.get("size")) - size) >= 1e-9:
                continue
            p = path_idx.get(str(r.get("path")))
            if p is None:
                continue
            cnt[p] += 1.0
            if verdicts[i] == "fail":
                hit[p] += 1.0
            elif verdicts[i] == "unsure":
                uns[p] += 1.0
        den = weights @ cnt
        ok = den > 0
        rate_b = np.where(ok, (weights @ hit) / np.where(ok, den, 1.0), np.nan)
        size_rate_mat[:, j] = rate_b
        lo, hi = _interval(rate_b)
        size_boot[size] = {"size": size, "n": int(cnt.sum()),
                           "caught": int(hit.sum()), "unsure": int(uns.sum()),
                           "rate": cell["rate"], "lo": lo, "hi": hi}

    point_bins = rate_by_share(rows, verdicts)
    share_boot = []
    boot_bin_x, boot_bin_y = [], []
    for cell in point_bins:
        lo_edge, hi_edge = cell["lo"], cell["hi"]
        cnt = np.zeros(n_paths)
        hit = np.zeros(n_paths)
        ssum = np.zeros(n_paths)
        for i, r in enumerate(rows):
            sh = share_pct(r)
            if not (math.isfinite(sh) and lo_edge <= sh < hi_edge):
                continue
            p = path_idx.get(str(r.get("path")))
            if p is None:
                continue
            cnt[p] += 1.0
            ssum[p] += sh
            if verdicts[i] == "fail":
                hit[p] += 1.0
        den = weights @ cnt
        ok = den > 0
        x_b = np.where(ok, (weights @ ssum) / np.where(ok, den, 1.0), np.nan)
        y_b = np.where(ok, (weights @ hit) / np.where(ok, den, 1.0), np.nan)
        boot_bin_x.append(x_b)
        boot_bin_y.append(y_b)
        lo, hi = _interval(y_b)
        share_boot.append({**cell, "ci_lo": lo, "ci_hi": hi})

    sm_share_vals = np.full(n_boot, np.nan)
    sm_size_vals = np.full(n_boot, np.nan)
    for b in range(n_boot):
        pts = []
        for j, cell in enumerate(point_bins):
            x = float(boot_bin_x[j][b])
            y = float(boot_bin_y[j][b])
            if math.isfinite(x) and math.isfinite(y):
                pts.append((x, y))
        got = _cross(pts)
        if got is not None:
            sm_share_vals[b] = got
        pts = [(size_order[j], float(size_rate_mat[b, j]))
               for j in range(len(size_order))
               if math.isfinite(size_rate_mat[b, j])]
        got = _cross(pts)
        if got is not None:
            sm_size_vals[b] = got

    point_share, _ = smallest_share_at_80(rows, verdicts)
    point_size, _ = smallest_size_at_80(rows, verdicts)
    sh_lo, sh_hi = _interval(sm_share_vals)
    sz_lo, sz_hi = _interval(sm_size_vals)
    return {
        "n_paths": int(n_paths), "n_boot": int(n_boot),
        "zero": {"n": n_z, "caught": k_z, "unsure": u_z,
                 "rate": k_z / n_z if n_z else None, "lo": zero_lo, "hi": zero_hi,
                 "unsure_rate": u_z / n_z if n_z else None,
                 "unsure_lo": uns_lo, "unsure_hi": uns_hi},
        "by_size": [size_boot[s] for s in size_order],
        "by_share": share_boot,
        "smallest_share": {"value": point_share, "lo": sh_lo, "hi": sh_hi,
                           "n_none": int((~np.isfinite(sm_share_vals)).sum())},
        "smallest_size_deg": {"value": point_size, "lo": sz_lo, "hi": sz_hi,
                              "n_none": int((~np.isfinite(sm_size_vals)).sum())},
    }


# ------------------------------------------------------------------ model nobody calibrated
def cross_model_eval(rows: list[dict], alpha: float = 0.05, disagreement: str = "none",
                     few_frames: bool = False, hardly_moves: bool = False) -> list[dict]:
    """Shared limits fitted on one model and tested on the other, both ways."""
    correct = [r for r in rows if is_correct(r) and is_rate(r)]
    models = sorted({str(r.get("model")) for r in correct})
    out = []
    for source in models:
        fit_rows = [r for r in correct if str(r.get("model")) == source]
        lim = fit_limits(fit_rows, "a", alpha, disagreement, few_frames, hardly_moves)
        for target in models:
            if target == source:
                continue
            test = [r for r in correct if str(r.get("model")) == target]
            vs = [verdict(r, lim, target) for r in test]
            met = choice_metrics(test, vs)
            out.append({"source": source, "target": target, "limits": lim, **met})
    return out


# ------------------------------------------------------------------ groups of clips
def _bin_index(share: float) -> int | None:
    for i, (lo, hi) in enumerate(zip(SHARE_EDGES, SHARE_EDGES[1:])):
        if math.isfinite(share) and lo <= share < hi:
            return i
    return None


def _model_zero_paths(rows: list[dict], model: str) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for r in rows:
        if str(r.get("model")) != model or not (is_correct(r) and is_zero(r)):
            continue
        g = _num(r.get("s3_gain_whole"))
        if not math.isfinite(g):
            continue
        out.setdefault(str(r.get("path")), []).append(g)
    return out


def _group_classes(rows: list[dict], model: str) -> list[dict]:
    mr = [r for r in rows if str(r.get("model")) == model and is_correct(r) and is_rate(r)]
    classes = []
    # zero class appears in both the degree and share tables
    zero_map = {}
    for r in mr:
        if is_zero(r):
            g = _num(r.get("s3_gain_whole"))
            if math.isfinite(g):
                zero_map.setdefault(str(r.get("path")), []).append(g)
    if zero_map:
        classes.append({"measure": "size", "kind": "zero", "size": 0.0,
                        "bin": 0, "mean_share": 0.0, "paths": zero_map})
        classes.append({"measure": "share", "kind": "zero", "size": 0.0,
                        "bin": 0, "mean_share": 0.0, "paths": zero_map})
    for kind in ("little", "much"):
        sub = [r for r in mr if r.get("kind") == kind]
        by_size: dict[float, dict[str, list[float]]] = {}
        by_bin: dict[int, dict[str, list[float]]] = {}
        shares: dict[int, list[float]] = {}
        for r in sub:
            g = _num(r.get("s3_gain_whole"))
            if not math.isfinite(g):
                continue
            p = str(r.get("path"))
            size = _num(r.get("size"))
            if math.isfinite(size):
                by_size.setdefault(size, {}).setdefault(p, []).append(g)
            b = _bin_index(share_pct(r))
            if b is not None:
                by_bin.setdefault(b, {}).setdefault(p, []).append(g)
                shares.setdefault(b, []).append(share_pct(r))
        for size in sorted(by_size):
            classes.append({"measure": "size", "kind": kind, "size": float(size),
                            "bin": None, "mean_share": None, "paths": by_size[size]})
        for b in sorted(by_bin):
            classes.append({"measure": "share", "kind": kind, "size": None,
                            "bin": int(b), "mean_share": float(np.mean(shares[b])),
                            "paths": by_bin[b]})
    return classes


def _path_sum_cnt(gains_by_path: dict[str, list[float]]) -> dict[str, tuple[float, int]]:
    return {p: (float(np.sum(v)), int(len(v))) for p, v in gains_by_path.items() if v}


def _group_limit(centre: float, zero_stats: dict[str, tuple[float, int]],
                 fit_paths: list[str], group_size: int, limit_draws: int,
                 inner_rng: np.random.Generator) -> float:
    """95th percentile of |mean deviation| for correct draws from the fit paths."""
    n = len(fit_paths)
    if n == 0:
        return float("nan")
    sums = np.array([zero_stats[p][0] - zero_stats[p][1] * centre for p in fit_paths])
    cnts = np.array([zero_stats[p][1] for p in fit_paths], dtype=float)
    idx = inner_rng.integers(0, n, size=(limit_draws, group_size))
    numer = sums[idx].sum(axis=1)
    denom = cnts[idx].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        means = np.where(denom > 0, numer / denom, np.nan)
    ok = np.isfinite(means)
    if not ok.any():
        return float("nan")
    return float(np.percentile(np.abs(means[ok]), 95.0))


def group_detection(rows: list[dict], group_sizes=(3, 5, 10, 20), n_draws: int = 500,
                    limit_draws: int = 1000, seed: int = 1) -> list[dict]:
    """Share of draws caught for groups of paths with the same error kind and size."""
    models = sorted({str(r.get("model")) for r in rows if is_correct(r) and is_rate(r)})
    out = []
    for mi, model in enumerate(models):
        zero_paths = _model_zero_paths(rows, model)
        all_paths = sorted(zero_paths)
        if not all_paths:
            continue
        zero_stats = _path_sum_cnt(zero_paths)
        classes = _group_classes(rows, model)
        for gi, group_size in enumerate(group_sizes):
            cache = {}
            for ci, cls in enumerate(classes):
                cand = sorted(cls["paths"])
                if not cand:
                    continue
                stats = _path_sum_cnt(cls["paths"])
                rng = np.random.default_rng(seed + 100000 * mi + 1000 * gi + ci)
                caught = 0
                valid = 0
                for _ in range(n_draws):
                    picked = [cand[int(i)] for i in rng.integers(0, len(cand), size=group_size)]
                    drawn = set(picked)
                    fit_paths = [p for p in all_paths if p not in drawn]
                    if not fit_paths:
                        continue
                    key = frozenset(fit_paths)
                    if key not in cache:
                        fit_gains = [g for p in fit_paths for g in zero_paths[p]]
                        if not fit_gains:
                            cache[key] = None
                        else:
                            centre = float(np.median(fit_gains))
                            irng = np.random.default_rng(
                                seed + 7919 * len(fit_paths) + 13 * group_size
                                + 131 * mi + 17 * gi)
                            lim = _group_limit(centre, zero_stats, fit_paths,
                                               group_size, limit_draws, irng)
                            cache[key] = (centre, lim)
                    got = cache[key]
                    if got is None:
                        continue
                    centre, lim = got
                    if not math.isfinite(lim):
                        continue
                    numer = sum(stats.get(p, (0.0, 0))[0] - stats.get(p, (0.0, 0))[1] * centre
                                for p in picked)
                    denom = sum(stats.get(p, (0.0, 0))[1] for p in picked)
                    if denom <= 0:
                        continue
                    valid += 1
                    if abs(numer / denom) > lim:
                        caught += 1
                if valid:
                    out.append({
                        "model": model, "group_size": int(group_size),
                        "measure": cls["measure"], "kind": cls["kind"],
                        "size": cls["size"], "share_bin": cls["bin"],
                        "mean_share": cls["mean_share"],
                        "n_draws": valid, "caught": caught,
                        "caught_share": caught / valid,
                    })
    return out


# ------------------------------------------------------------------ new model sample size
def new_model_clips(rows: list[dict], counts=(3, 5, 8, 10, 15, 20),
                    calibration_draws: int = 1000, alpha: float = 0.05,
                    seed: int = 1) -> tuple[list[dict], list[dict]]:
    """Wrong rejections and caught error shares against calibration path count for (b) and (c)."""
    correct = [r for r in rows if is_correct(r) and is_rate(r)]
    models = sorted({str(r.get("model")) for r in correct})
    summary_rows: list[dict] = []
    cell_rows: list[dict] = []
    for mi, model in enumerate(models):
        mr = [r for r in correct if str(r.get("model")) == model]
        paths = sorted({str(r.get("path")) for r in mr if is_zero(r)})
        zero_paths = {p for p in paths if any(is_zero(r) and str(r.get("path")) == p for r in mr)}
        paths = sorted(zero_paths)
        for ni, n_cal in enumerate(counts):
            for vi, variant in enumerate(("b", "c")):
                rng = np.random.default_rng(seed + 100000 * mi + 1000 * ni + 100 * vi)
                if n_cal > len(paths):
                    summary_rows.append({
                        "model": model, "n_calibration_paths": int(n_cal),
                        "variant": variant, "n_paths_total": len(paths),
                        "valid_draws": 0, "mean_wrong_rejection": None,
                        "ci_lo": None, "ci_hi": None,
                    })
                    continue
                wrong_vals, caught_by_cell = [], {}
                for _ in range(calibration_draws):
                    cal = list(rng.choice(paths, size=n_cal, replace=False))
                    cal_set = set(cal)
                    fit_rows = [r for r in mr if str(r.get("path")) in cal_set]
                    lim = fit_limits(fit_rows, variant, alpha, "none", False, False)
                    test = [r for r in mr if str(r.get("path")) not in cal_set]
                    if not test:
                        continue
                    vs = [verdict(r, lim, model) for r in test]
                    zidx = [i for i, r in enumerate(test) if is_zero(r)]
                    if not zidx:
                        continue
                    wrong_vals.append(sum(vs[i] == "fail" for i in zidx) / len(zidx))
                    for i, r in enumerate(test):
                        if r.get("kind") not in ("little", "much"):
                            continue
                        for measure, key in (
                            ("size", _num(r.get("size"))),
                            ("share", _bin_index(share_pct(r))),
                        ):
                            if key is None or (isinstance(key, float) and not math.isfinite(key)):
                                continue
                            ck = (measure, key)
                            caught_by_cell.setdefault(ck, []).append(1.0 if vs[i] == "fail" else 0.0)
                if wrong_vals:
                    w = np.asarray(wrong_vals, float)
                    lo, hi = _interval(w)
                    summary_rows.append({
                        "model": model, "n_calibration_paths": int(n_cal),
                        "variant": variant, "n_paths_total": len(paths),
                        "valid_draws": len(wrong_vals),
                        "mean_wrong_rejection": float(np.mean(w)),
                        "ci_lo": lo, "ci_hi": hi,
                    })
                else:
                    summary_rows.append({
                        "model": model, "n_calibration_paths": int(n_cal),
                        "variant": variant, "n_paths_total": len(paths),
                        "valid_draws": 0, "mean_wrong_rejection": None,
                        "ci_lo": None, "ci_hi": None,
                    })
                for (measure, key), vals in sorted(caught_by_cell.items(),
                                                   key=lambda kv: (kv[0][0], str(kv[0][1]))):
                    v = np.asarray(vals, float)
                    cell_rows.append({
                        "model": model, "n_calibration_paths": int(n_cal),
                        "variant": variant, "measure": measure,
                        "value": float(key), "mean_caught": float(np.mean(v)),
                        "n": len(vals),
                    })
    return summary_rows, cell_rows


# ------------------------------------------------------------------ data loading
def load_versions(path: Path, job: str, part: str | None = None) -> list[dict]:
    """Read one t13 versions csv into normalised row dicts."""
    out = []
    with open(path, newline="") as f:
        for raw in csv.DictReader(f):
            if part is not None and raw.get("part", "A") != part:
                continue
            row = dict(raw)
            row["job"] = job
            row["part"] = raw.get("part", "A") if raw.get("part") else "A"
            if not row.get("clip_id"):
                row["clip_id"] = raw.get("clip", "")
            row["size"] = _num(raw.get("size"))
            row["required_tilt_deg"] = _num(raw.get("required_tilt_deg"))
            row["frames"] = _num(raw.get("frames"))
            row["spread_deg"] = _num(raw.get("spread_deg"))
            row["heading_err_deg"] = _num(raw.get("heading_err_deg"))
            row["still"] = _truth(raw.get("still"))
            row["correct"] = _truth(raw.get("correct"))
            row["eligible"] = _truth(raw.get("eligible"))
            for key in ("reader_gain_whole", "camera_gain", "s3_gain_whole",
                        "reader_gain_center", "s3_gain_center",
                        "reader_gain_mirror", "s3_gain_mirror",
                        "commanded_change_gain_cam", "commanded_change_gain_reader"):
                if key in row:
                    row[key] = _num(raw.get(key))
            for key in ("camera_shows_change", "reader_shows_change"):
                if key in row:
                    row[key] = _truth(raw.get(key))
            row["model"] = str(row.get("model", ""))
            row["path"] = str(row.get("path", ""))
            row["tag"] = str(row.get("tag", ""))
            row["kind"] = str(row.get("kind", ""))
            row["level"] = str(row.get("level", ""))
            row["arm"] = str(row.get("arm", "correct"))
            out.append(row)
    return out


def attach_usable_frames(rows: list[dict], read_roots: dict[str, Path],
                         motion_roots: dict[str, Path]) -> None:
    """Set usable_frames from the overlap of finite reader and camera series."""
    cache: dict[tuple[str, str], int | None] = {}
    for row in rows:
        job = row.get("job", "")
        stem = f"{row['model']}__{row.get('tag', '')}__{row['clip_id']}__{row['level']}"
        key = (job, stem)
        if key not in cache:
            cache[key] = _usable_frames(job, stem, _num(row.get("frames")),
                                        read_roots.get(job), motion_roots.get(job))
        got = cache[key]
        if got is None:
            row["usable_frames"] = int(_num(row.get("frames"))) \
                if math.isfinite(_num(row.get("s3_gain_whole"))) else 0
        else:
            row["usable_frames"] = int(got)


def _usable_frames(job: str, stem: str, frames: float,
                   read_root: Path | None, motion_root: Path | None) -> int | None:
    if read_root is None or motion_root is None:
        return None
    rp, mp = read_root / f"{stem}.json", motion_root / f"{stem}.npz"
    if not rp.exists() or not mp.exists():
        return None
    try:
        rec = json.loads(rp.read_text())
        arr = np.asarray(rec.get("whole") or [], dtype=float)
        if arr.ndim != 2 or arr.shape[1] != 3:
            return 0
        rmask = np.isfinite(arr).all(axis=1)
    except (OSError, ValueError, EOFError):
        return 0
    try:
        d = np.load(mp)
        c2w = np.asarray(d["c2w"], dtype=float)
        n_input = int(np.asarray(d["n_input"]).reshape(-1)[0])
        n_pose = int(np.asarray(d["n_pose"]).reshape(-1)[0])
    except (OSError, ValueError, KeyError, EOFError):
        return 0
    if n_pose < 0.9 * n_input or c2w.ndim != 3 or len(c2w) == 0:
        return 0
    cmask = np.isfinite(c2w[:, :3, :3]).all(axis=(1, 2))
    n = min(len(arr), len(c2w), int(frames) if math.isfinite(frames) else 0)
    if n <= 0:
        return 0
    return int(np.sum(rmask[:n] & cmask[:n]))


def _clip_video_for(job: str, model: str, tag: str, clip_id: str) -> Path:
    root = ROOT / ("data/t12/clips" if job == "dev" else "data/t13/clips")
    return root / model / tag / clip_id / "clip.mp4"


def _mad_median_map(rows: list[dict], cache_path: Path | None = DEV_STILL_CACHE) -> dict:
    """Median frame change per clip from cw-own's table, the cache, or the clip videos."""
    out: dict[tuple, float] = {}
    for cand in (ROOT / "results/t14/own_path/clips.csv",
                 ROOT / "results/t14/own_path/run1/clips.csv"):
        if not cand.exists():
            continue
        with open(cand, newline="") as f:
            for raw in csv.DictReader(f):
                m = _num(raw.get("mad_median"))
                if math.isfinite(m):
                    out[(str(raw.get("job")), str(raw.get("model")),
                         str(raw.get("tag")), str(raw.get("clip")))] = m
        break
    if cache_path is not None and cache_path.exists():
        with open(cache_path, newline="") as f:
            for raw in csv.DictReader(f):
                m = _num(raw.get("mad_median"))
                if math.isfinite(m):
                    out.setdefault((str(raw.get("job")), str(raw.get("model")),
                                    str(raw.get("tag")), str(raw.get("clip_id"))), m)
    missing: dict[tuple, str] = {}
    for r in rows:
        key = (str(r.get("job")), str(r.get("model")), str(r.get("tag")),
               str(r.get("clip_id")))
        if key in out or key in missing:
            continue
        video = _clip_video_for(r["job"], r["model"], r["tag"], r["clip_id"])
        if video.exists():
            missing[key] = str(video)
    if missing:
        from experiments.t10_own_mistakes import motion_for_paths

        got = motion_for_paths(list(missing.values()))
        for key, path in missing.items():
            m = _num((got.get(path) or {}).get("mad_median"))
            if math.isfinite(m):
                out[key] = m
    return out


def apply_amendment1(rows: list[dict], mad_map: dict) -> list[dict]:
    """Apply amendment 1: still when mad_median < 1.0; still or heading over 15 deg is path not followed."""
    for r in rows:
        key = (str(r.get("job")), str(r.get("model")), str(r.get("tag")),
               str(r.get("clip_id")))
        mad = _num(mad_map.get(key))
        r["night3_still"] = _truth(r.get("still"))
        r["mad_median"] = mad
        still = bool(math.isfinite(mad) and mad < NEAR_STILL_MAD)
        if not math.isfinite(mad) and r["night3_still"] is True:
            still = True
        r["still"] = still
        frames = _num(r.get("frames"))
        spread = _num(r.get("spread_deg"))
        base_ok = bool(frames >= MIN_FRAMES and math.isfinite(spread) and spread >= 2.0)
        r["base_eligible"] = base_ok
        r["eligible"] = bool(base_ok and not still)
        heading = _num(r.get("heading_err_deg"))
        heading_ok = bool(math.isfinite(heading) and heading <= 15.0)
        r["correct"] = bool(r["eligible"] and heading_ok)
        r["path_not_followed"] = bool(still or not heading_ok)
    return rows


def _load_dev_rows():
    specs = [
        ("dev", ROOT / "results/t13/dev/versions.csv", None, "t12"),
        ("testA", ROOT / "results/t13/test/versions.csv", "A", "testA"),
        ("testA43", ROOT / "results/t13/test_seed43/versions.csv", "A", "testA43"),
    ]
    rows = []
    for job, path, part, _ in specs:
        rows.extend(load_versions(path, job, part))
    read_roots = {job: ROOT / f"results/t13/read/{job}" for job, *_ in specs}
    motion_roots = {job: ROOT / f"data/t13/motion/{job}" for job, *_ in specs}
    attach_usable_frames(rows, read_roots, motion_roots)
    apply_amendment1(rows, _mad_median_map(rows))
    return rows


def _load_b_rows():
    rows = load_versions(ROOT / "results/t13/test/versions.csv", "testA", "B")
    read_roots = {"testA": ROOT / "results/t13/read/testA"}
    motion_roots = {"testA": ROOT / "data/t13/motion/testA"}
    attach_usable_frames(rows, read_roots, motion_roots)
    return rows


# ------------------------------------------------------------------ B commanded errors
def _bootstrap_binary(rows: list[dict], verdicts: list[str], target: str = "fail",
                      n_boot: int = 5000, seed: int = 1) -> tuple[float | None, float | None]:
    if not rows:
        return None, None
    weights, idx = _path_weights(rows, n_boot, seed)
    n = weights.shape[1]
    cnt = np.zeros(n)
    hit = np.zeros(n)
    for i, r in enumerate(rows):
        p = idx.get(str(r.get("path")))
        if p is None:
            continue
        cnt[p] += 1.0
        if verdicts[i] == target:
            hit[p] += 1.0
    den = weights @ cnt
    ok = den > 0
    rates = np.where(ok, (weights @ hit) / np.where(ok, den, 1.0), np.nan)
    return _interval(rates)


def summarise_b(b_rows: list[dict], limits: dict) -> list[dict]:
    arms = sorted({str(r.get("arm")) for r in b_rows})
    models = sorted({str(r.get("model")) for r in b_rows})
    out = []
    for arm in arms:
        arm_rows = [r for r in b_rows if str(r.get("arm")) == arm]
        groups = [(m, [r for r in arm_rows if str(r.get("model")) == m]) for m in models]
        groups.append(("all", arm_rows))
        for model, sub in groups:
            if not sub:
                continue
            new_v = [verdict(r, limits, r.get("model")) for r in sub]
            old_v = [old_verdict(r) for r in sub]
            n = len(sub)
            old_c = sum(v == "fail" for v in old_v)
            new_c = sum(v == "fail" for v in new_v)
            new_u = sum(v == "unsure" for v in new_v)
            missed = sum(v == "pass" for v in new_v)
            shown = sum(1 for r, v in zip(sub, new_v)
                        if v == "pass" and _truth(r.get("camera_shows_change")) is True)
            ignored = missed - shown
            ci_lo, ci_hi = _bootstrap_binary(sub, new_v, "fail", 5000, 1)
            cam = np.asarray([_num(r.get("commanded_change_gain_cam")) for r in sub], float)
            rd = np.asarray([_num(r.get("commanded_change_gain_reader")) for r in sub], float)
            out.append({
                "arm": arm, "model": model, "n": n,
                "old_caught": old_c, "old_rate": old_c / n,
                "new_caught": new_c, "new_rate": new_c / n,
                "new_lo": ci_lo, "new_hi": ci_hi,
                "new_unsure": new_u, "new_unsure_rate": new_u / n,
                "missed": missed, "missed_shown": shown, "missed_ignored": ignored,
                "camera_gain_median": float(np.nanmedian(cam)) if np.isfinite(cam).any() else None,
                "reader_gain_median": float(np.nanmedian(rd)) if np.isfinite(rd).any() else None,
            })
    return out


# ------------------------------------------------------------------ outputs and report
def _clean_json(obj):
    if isinstance(obj, dict):
        return {str(k): _clean_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_json(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        x = float(obj)
        return x if math.isfinite(x) else None
    if isinstance(obj, (np.integer, int)) and not isinstance(obj, bool):
        return int(obj)
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    return obj


def _write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(_clean_json(obj), indent=1))


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    rows = list(rows)
    if not rows:
        path.write_text("")
        return
    keys = list(fieldnames) if fieldnames else []
    if not keys:
        for r in rows:
            for k in r:
                if k not in keys:
                    keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            out = {}
            for k in keys:
                v = r.get(k)
                if isinstance(v, (float, np.floating)) and not math.isfinite(float(v)):
                    v = ""
                elif v is None:
                    v = ""
                out[k] = v
            w.writerow(out)


def _populations(rows: list[dict]) -> list[tuple[str, list[dict]]]:
    rate = [r for r in rows if is_rate(r)]
    correct = [r for r in rate if is_correct(r)]
    eligible = [r for r in rate if is_eligible(r)]
    no_suspect = [r for r in correct if str(r.get("path")) not in SUSPECT_PATHS]
    return [("correct", correct), ("eligible", eligible),
            ("correct_no_suspect", no_suspect)]


def build_dev_tables(rows: list[dict], new_verdicts: list[str]) -> tuple[list[dict], list[dict], list[dict]]:
    """Tables over populations and breakdowns, old check beside the chosen new check."""
    rate = [r for r in rows if is_rate(r)]
    vmap = {id(r): v for r, v in zip(rows, new_verdicts)}
    summary_rows: list[dict] = []
    cell_rows: list[dict] = []
    json_entries: list[dict] = []
    for pop_name, pop in _populations(rows):
        models = sorted({str(r.get("model")) for r in pop})
        subsets = [("all", "all", pop)]
        for g in ("gentle", "medium", "steep"):
            subsets.append(("tilt_group", g, [r for r in pop if r.get("tilt_group") == g]))
        for m in models:
            subsets.append(("model", m, [r for r in pop if str(r.get("model")) == m]))
        for breakdown, subgroup, sub in subsets:
            if not sub:
                continue
            new_v = [vmap[id(r)] for r in sub]
            old_v = [old_verdict(r) for r in sub]
            for check, vs in (("new", new_v), ("old", old_v)):
                boot = bootstrap_metrics(sub, vs, 5000, 1)
                z = boot["zero"]
                summary_rows.append({
                    "population": pop_name, "check": check, "breakdown": breakdown,
                    "subgroup": subgroup, "n_correct": z.get("n", 0),
                    "rejected": z.get("caught", 0),
                    "rejected_rate": z.get("rate"),
                    "rejected_lo": z.get("lo"), "rejected_hi": z.get("hi"),
                    "unsure": z.get("unsure", 0),
                    "unsure_rate": z.get("unsure_rate"),
                    "unsure_lo": z.get("unsure_lo"), "unsure_hi": z.get("unsure_hi"),
                    "smallest_share": boot["smallest_share"].get("value"),
                    "smallest_share_lo": boot["smallest_share"].get("lo"),
                    "smallest_share_hi": boot["smallest_share"].get("hi"),
                    "smallest_share_n_none": boot["smallest_share"].get("n_none"),
                    "smallest_size_deg": boot["smallest_size_deg"].get("value"),
                    "smallest_size_lo": boot["smallest_size_deg"].get("lo"),
                    "smallest_size_hi": boot["smallest_size_deg"].get("hi"),
                    "smallest_size_n_none": boot["smallest_size_deg"].get("n_none"),
                    "n_paths": boot["n_paths"],
                })
                for cell in boot["by_size"]:
                    cell_rows.append({
                        "population": pop_name, "check": check, "breakdown": breakdown,
                        "subgroup": subgroup, "measure": "size", "x": cell.get("size"),
                        "x_value": None, "n": cell.get("n", 0),
                        "caught": cell.get("caught", 0), "caught_rate": cell.get("rate"),
                        "caught_lo": cell.get("lo"), "caught_hi": cell.get("hi"),
                        "unsure": cell.get("unsure", 0),
                        "unsure_rate": (cell.get("unsure", 0) / cell["n"]) if cell.get("n") else None,
                    })
                for cell in boot["by_share"]:
                    cell_rows.append({
                        "population": pop_name, "check": check, "breakdown": breakdown,
                        "subgroup": subgroup, "measure": "share",
                        "x": None, "x_value": cell.get("mean_share"),
                        "bin_lo": cell.get("lo"), "bin_hi": cell.get("hi"),
                        "n": cell.get("n", 0), "caught": cell.get("caught", 0),
                        "caught_rate": cell.get("rate"),
                        "caught_lo": cell.get("ci_lo"), "caught_hi": cell.get("ci_hi"),
                        "unsure": cell.get("unsure", 0),
                        "unsure_rate": cell.get("unsure_rate"),
                    })
                json_entries.append({
                    "population": pop_name, "check": check, "breakdown": breakdown,
                    "subgroup": subgroup, **boot,
                })
    return summary_rows, cell_rows, json_entries


# ------------------------------------------------------------------ dev report
def _pct(x) -> str:
    if x is None:
        return "—"
    v = _num(x)
    return "—" if not math.isfinite(v) else f"{100.0 * v:.0f}%"


def _rate_cell(cell: dict | None) -> str:
    if not cell or not cell.get("n"):
        return "—"
    k, n = cell.get("caught", 0), cell.get("n", 0)
    text = f"{k}/{n}"
    lo = cell.get("lo", cell.get("caught_lo"))
    hi = cell.get("hi", cell.get("caught_hi"))
    if lo is not None and hi is not None:
        text += f" ({100.0 * lo:.0f}-{100.0 * hi:.0f}%)"
    return text


def _summary_cells(row: dict) -> list[str]:
    def rk(k, n, lo, hi):
        text = f"{k}/{n}" if n else "—"
        if n and lo is not None and hi is not None:
            text += f" ({100.0 * lo:.0f}-{100.0 * hi:.0f}%)"
        return text
    sm_share = "over 100%" if row.get("smallest_share") is None \
        else f"{row['smallest_share']:.1f}%"
    if row.get("smallest_share") is not None and row.get("smallest_share_lo") is not None:
        sm_share += f" [{row['smallest_share_lo']:.1f}, {row['smallest_share_hi']:.1f}]"
    sm_deg = "over 10" if row.get("smallest_size_deg") is None \
        else f"{row['smallest_size_deg']:.1f}"
    if row.get("smallest_size_deg") is not None and row.get("smallest_size_lo") is not None:
        sm_deg += f" [{row['smallest_size_lo']:.1f}, {row['smallest_size_hi']:.1f}]"
    return [
        str(row.get("subgroup")), str(row.get("check")),
        rk(row.get("rejected", 0), row.get("n_correct", 0),
           row.get("rejected_lo"), row.get("rejected_hi")),
        rk(row.get("unsure", 0), row.get("n_correct", 0),
           row.get("unsure_lo"), row.get("unsure_hi")),
        sm_share, sm_deg,
    ]


def _render_size_table(cell_rows: list[dict], population: str,
                       breakdown: str) -> list[str]:
    sub = [c for c in cell_rows if c["population"] == population
           and c["breakdown"] == breakdown and c["measure"] == "size"]
    if not sub:
        return []
    sizes = sorted({c["x"] for c in sub if c["x"] is not None})
    labels = sorted({(c["subgroup"], c["check"]) for c in sub},
                    key=lambda x: (x[1] != "old", x[0]))
    lines = ["| Group | Check | " + " | ".join(f"{s:g} deg" for s in sizes) + " |",
             "|---|---|" + "---|" * len(sizes)]
    for subgroup, check in labels:
        vals = []
        for size in sizes:
            hit = next((c for c in sub if c["subgroup"] == subgroup
                        and c["check"] == check and c["x"] == size), None)
            vals.append(_rate_cell(hit))
        lines.append(f"| {subgroup} | {check} | " + " | ".join(vals) + " |")
    return lines


def _render_share_table(cell_rows: list[dict], population: str,
                        breakdown: str) -> list[str]:
    sub = [c for c in cell_rows if c["population"] == population
           and c["breakdown"] == breakdown and c["measure"] == "share"]
    if not sub:
        return []
    bins = sorted({(c.get("bin_lo"), c.get("bin_hi")) for c in sub},
                  key=lambda x: (x[0] if x[0] is not None else 0))
    labels_b = []
    for lo, hi in bins:
        if lo is None:
            continue
        if math.isinf(hi):
            labels_b.append(f"{lo:g}+%")
        else:
            labels_b.append(f"{lo:g}-{hi:g}%")
    labels = sorted({(c["subgroup"], c["check"]) for c in sub},
                    key=lambda x: (x[1] != "old", x[0]))
    lines = ["| Group | Check | " + " | ".join(labels_b) + " |",
             "|---|---|" + "---|" * len(labels_b)]
    for subgroup, check in labels:
        vals = []
        for lo, hi in bins:
            hit = next((c for c in sub if c["subgroup"] == subgroup
                        and c["check"] == check and c.get("bin_lo") == lo
                        and c.get("bin_hi") == hi), None)
            vals.append(_rate_cell(hit))
        lines.append(f"| {subgroup} | {check} | " + " | ".join(vals) + " |")
    return lines


def _render_group_table(group_rows: list[dict], model: str,
                        measure: str) -> list[str]:
    sub = [g for g in group_rows if g["model"] == model and g["measure"] == measure]
    if not sub:
        return []
    if measure == "size":
        xs = sorted({g["size"] for g in sub if g.get("size") is not None})
        xlabels = [f"{x:g} deg" for x in xs]
    else:
        xs = sorted({g["share_bin"] for g in sub if g.get("share_bin") is not None})
        xlabels = []
        for b in xs:
            lo, hi = SHARE_EDGES[b], SHARE_EDGES[b + 1]
            xlabels.append(f"{lo:g}+%" if math.isinf(hi) else f"{lo:g}-{hi:g}%")
    kinds = sorted({g["kind"] for g in sub})
    lines = ["| Group size | Kind | " + " | ".join(xlabels) + " |",
             "|---|---|" + "---|" * len(xlabels)]
    for gs in sorted({g["group_size"] for g in sub}):
        for kind in kinds:
            vals = []
            for x in xs:
                hit = next((g for g in sub if g["group_size"] == gs
                            and g["kind"] == kind
                            and (g.get("size") if measure == "size"
                                 else g.get("share_bin")) == x), None)
                vals.append("—" if not hit else
                            f"{hit['caught']}/{hit['n_draws']} "
                            f"({100.0 * hit['caught_share']:.0f}%)")
            lines.append(f"| {gs} | {kind} | " + " | ".join(vals) + " |")
    return lines


def render_dev_report(state: dict) -> str:
    lines = ["# T14 check development results (run 2, amendment 1)", "",
             "All numbers use development clips only: job dev (T12), testA and testA43. "
             "Correct flights are the night 3 definition with amendment 1: a still picture is one "
             "whose median frame change (mad_median) is below 1.0. Rates below the main table use "
             "left-out path decisions; intervals are 95% from 5000 path resamples (seed 1).", "",
             "Amendment 1: a clip with heading error over 15 degrees or a still picture gets the "
             "outcome path not followed. It is not a correct flight and is never a wrong rejection "
             "or a catch.", ""]
    c = state["counts"]
    lines += [f"Correct flights: {c['correct']} clips ({c['correct_solarwm']} solarwm, "
              f"{c['correct_sana']} sana). Eligible clips: {c['eligible']}. "
              f"Correct fit clips: {c['fit_clips']} on {c['fit_paths']} paths. "
              f"Path not followed clips: {c.get('path_not_followed', 0)}.", ""]
    if state.get("path_not_followed"):
        lines += ["Clips with path not followed (heading error over 15 degrees or still):", ""]
        for item in state["path_not_followed"]:
            lines.append(f"- {item['model']} {item['path']} ({item['clip_id']}): "
                         + "; ".join(item["reasons"]))
        lines.append("")
    sc = state["selfcheck"]
    lines += ["## Old check on test A", "",
              f"Old S3 rejects {sc['zero_caught']} of {sc['zero_n']} correct flights at size 0 "
              f"and catches {sc['size10_caught']} of {sc['size10_n']} at 10 degrees "
              f"(night 3 numbers 6 of 36 and 24 of 29).", ""]
    sh = state["share_check"]
    lines += ["## Share definition check", "",
              "Share is 100 times error size divided by peak required tilt. "
              "Counts on testA correct flights with the old S3:", "",
              "| Tilt group | Share bin | Caught / total | Expected |",
              "|---|---|---|---|"]
    for row in sh:
        lines.append(f"| {row['tilt_group']} | {row['label']} | "
                     f"{row['caught']}/{row['n']} | {row['expected']} |")
    lines += ["", "## Chosen rule", ""]
    cfg = state["config"]
    lines += [f"Limits variant ({cfg['variant']}), alpha {cfg['alpha']:g}, "
              f"disagreement {cfg['disagreement']}, too few frames {cfg['few_frames']}, "
              f"hardly moves {cfg['hardly_moves']}. Fallback used: {state['fallback']}.", ""]
    lines += ["| Model | Centre | Width |", "|---|---|---|"]
    for m in state["models"]:
        lines.append(f"| {m} | {state['per_model'][m]['centre']:.3f} | "
                     f"{state['per_model'][m]['width']:.3f} |")
    if cfg["variant"] == "a":
        lines.append(f"| shared | {state['limits'].get('centre'):.3f} | "
                     f"{state['limits'].get('width'):.3f} |")
    if state["limits"].get("disagreement") != "none":
        lines.append(f"Disagreement limit: {state['limits'].get('disagreement_limit'):.3f}.")
    hm = state["chosen_metrics"]
    lines += ["", f"Chosen rule held-out: correct rejected {hm['rejected']}/{hm['n_correct']} "
              f"({_pct(hm['rejected_rate'])}), unsure {hm['unsure']}/{hm['n_correct']} "
              f"({_pct(hm['unsure_rate'])}), smallest share at 80% "
              f"{'over 100' if hm['smallest_share'] is None else f'{hm['smallest_share']:.1f}%'}, "
              f"smallest size at 80% "
              f"{'over 10' if hm['smallest_size_deg'] is None else f'{hm['smallest_size_deg']:.1f} deg'}.",
              ""]
    lines += ["## Old check and new check side by side", "",
              "| Population | Breakdown | Group | Check | Rejected at 0 deg | Unsure | "
              "Smallest share at 80% | Smallest size at 80% (deg) |",
              "|---|---|---|---|---|---|---|---|"]
    for row in state["summary_rows"]:
        cells = _summary_cells(row)
        lines.append(f"| {row['population']} | {row['breakdown']} | "
                     + " | ".join(cells) + " |")
    lines += ["", "### Error rates in degrees", ""]
    for pop in ("correct", "eligible", "correct_no_suspect"):
        for bd in ("all", "tilt_group", "model"):
            block = _render_size_table(state["cell_rows"], pop, bd)
            if block:
                lines += [f"Population: {pop}, breakdown: {bd}", ""] + block + [""]
    lines += ["### Error rates in shares of required tilt", ""]
    for pop in ("correct", "eligible", "correct_no_suspect"):
        for bd in ("all", "tilt_group", "model"):
            block = _render_share_table(state["cell_rows"], pop, bd)
            if block:
                lines += [f"Population: {pop}, breakdown: {bd}", ""] + block + [""]
    lines += ["## Every variant tried", "",
              "| Variant | Alpha | Disagreement | Few frames | Hardly moves | "
              "Rejected at 0 deg | Unsure | Smallest share at 80% | Smallest size (deg) | Feasible |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for v in state["variants"]:
        cf = v["config"]
        lines.append(
            f"| {cf['variant']} | {cf['alpha']:g} | {cf['disagreement']} | "
            f"{cf['few_frames']} | {cf['hardly_moves']} | "
            f"{v['rejected']}/{v['n_correct']} ({_pct(v['rejected_rate'])}) | "
            f"{v['unsure']}/{v['n_correct']} ({_pct(v['unsure_rate'])}) | "
            f"{'over 100' if v['smallest_share'] is None else f'{v['smallest_share']:.1f}%'} | "
            f"{'over 10' if v['smallest_size_deg'] is None else f'{v['smallest_size_deg']:.1f}'} | "
            f"{v['feasible']} |")
    lines += ["", "## Commanded errors (testB)", "",
              "| Arm | Model | n | Old caught | New caught | New unsure | New rate | "
              "Missed, change shown | Missed, ignored | Camera gain median | Reader gain median |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in state["b_rows"]:
        ci = "" if r["new_lo"] is None else f" ({100.0 * r['new_lo']:.0f}-{100.0 * r['new_hi']:.0f}%)"
        cg = "—" if r["camera_gain_median"] is None else f"{r['camera_gain_median']:.2f}"
        rg = "—" if r["reader_gain_median"] is None else f"{r['reader_gain_median']:.2f}"
        lines.append(f"| {r['arm']} | {r['model']} | {r['n']} | "
                     f"{r['old_caught']}/{r['n']} | {r['new_caught']}/{r['n']}{ci} | "
                     f"{r['new_unsure']}/{r['n']} | {_pct(r['new_rate'])} | "
                     f"{r['missed_shown']} | {r['missed_ignored']} | {cg} | {rg} |")
    lines += ["", "## Model nobody calibrated", "",
              "| Fit model | Test model | Correct rejected | Unsure | Smallest share at 80% | "
              "Smallest size at 80% (deg) |",
              "|---|---|---|---|---|---|"]
    for r in state["cross"]:
        sm = "over 100" if r["smallest_share"] is None else f"{r['smallest_share']:.1f}%"
        sd = "over 10" if r["smallest_size_deg"] is None else f"{r['smallest_size_deg']:.1f}"
        lines.append(f"| {r['source']} | {r['target']} | "
                     f"{r['rejected']}/{r['n_correct']} ({_pct(r['rejected_rate'])}) | "
                     f"{r['unsure']}/{r['n_correct']} ({_pct(r['unsure_rate'])}) | {sm} | {sd} |")
    lines += ["", "## Groups of clips", "",
              "Each draw uses paths of one model with the same error kind and size. "
              "The centre and limit never use the drawn paths.", ""]
    for model in sorted({g["model"] for g in state["group_rows"]}):
        lines += [f"### {model}, degrees", ""] + _render_group_table(state["group_rows"], model, "size") + [""]
        lines += [f"### {model}, shares", ""] + _render_group_table(state["group_rows"], model, "share") + [""]
    lines += ["## How many calibration clips a new model needs", "",
              "| Model | N paths | Variant | Mean wrong rejection | Interval |",
              "|---|---|---|---|---|"]
    for r in state["new_summary"]:
        if r.get("mean_wrong_rejection") is None:
            continue
        iv = "—" if r["ci_lo"] is None else f"[{100.0 * r['ci_lo']:.0f}%, {100.0 * r['ci_hi']:.0f}%]"
        lines.append(f"| {r['model']} | {r['n_calibration_paths']} | {r['variant']} | "
                     f"{100.0 * r['mean_wrong_rejection']:.0f}% | {iv} |")
    lines += ["", "Smallest N with mean wrong rejection at most 10%:", ""]
    for key, val in state["new_required"].items():
        lines.append(f"- {key}: {'none' if val is None else val}")
    lines += ["", "Error caught against N (mean share of error versions caught):", "",
              "| Model | N | Variant | Measure | Value | Mean caught | n |",
              "|---|---|---|---|---|---|---|"]
    for r in state["new_cells"]:
        lines.append(f"| {r['model']} | {r['n_calibration_paths']} | {r['variant']} | "
                     f"{r['measure']} | {r['value']:.1f} | {100.0 * r['mean_caught']:.0f}% | {r['n']} |")
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------ CLI
def _variant_summary(v: dict) -> dict:
    cf = v["config"]
    return {
        "variant": cf["variant"], "alpha": cf["alpha"],
        "disagreement": cf["disagreement"], "few_frames": cf["few_frames"],
        "hardly_moves": cf["hardly_moves"], "n_correct": v["n_correct"],
        "rejected": v["rejected"], "rejected_rate": v["rejected_rate"],
        "unsure": v["unsure"], "unsure_rate": v["unsure_rate"],
        "smallest_share": v["smallest_share"],
        "smallest_size_deg": v["smallest_size_deg"], "feasible": v["feasible"],
    }


def run_dev(out_dir: Path, report_path: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = _load_dev_rows()
    mad_rows = []
    seen_mad = set()
    for r in rows:
        key = (r["job"], r["model"], r["tag"], r["clip_id"])
        if key in seen_mad:
            continue
        seen_mad.add(key)
        mad_rows.append({"job": r["job"], "model": r["model"], "tag": r["tag"],
                         "clip_id": r["clip_id"], "mad_median": r.get("mad_median"),
                         "night3_still": r.get("night3_still"), "still": r.get("still"),
                         "path_not_followed": r.get("path_not_followed")})
    _write_csv(out_dir / "still_mad.csv", mad_rows)
    path_nf = {}
    for r in rows:
        if _truth(r.get("path_not_followed")) is not True:
            continue
        key = (r["model"], r["tag"], r["clip_id"])
        if key in path_nf:
            continue
        reasons = []
        if _truth(r.get("still")) is True:
            reasons.append(f"still picture (mad_median {r.get('mad_median'):.2f} below 1.0)")
        heading = _num(r.get("heading_err_deg"))
        if not (math.isfinite(heading) and heading <= 15.0):
            reasons.append("heading error unavailable" if not math.isfinite(heading)
                           else f"heading error {heading:.1f} deg above 15 deg")
        path_nf[key] = {"model": r["model"], "tag": r["tag"], "path": r["path"],
                        "clip_id": r["clip_id"], "reasons": reasons}
    path_not_followed = sorted(path_nf.values(),
                               key=lambda x: (x["model"], x["path"], x["clip_id"]))
    rate_rows = [r for r in rows if is_rate(r)]
    correct = [r for r in rate_rows if is_correct(r)]
    test_a = [r for r in rate_rows if r.get("tag") == "testA" and is_correct(r)]

    # old check validation on night 3 test A
    test_a_old = [old_verdict(r) for r in test_a]
    zero_idx = [i for i, r in enumerate(test_a) if is_zero(r)]
    size10_idx = [i for i, r in enumerate(test_a)
                  if r.get("kind") in ("little", "much") and abs(_num(r.get("size")) - 10.0) < 1e-9]
    selfcheck = {
        "zero_n": len(zero_idx),
        "zero_caught": sum(test_a_old[i] == "fail" for i in zero_idx),
        "size10_n": len(size10_idx),
        "size10_caught": sum(test_a_old[i] == "fail" for i in size10_idx),
    }
    expected = {("gentle", "15-30%"): "6/15", ("gentle", "30-45%"): "11/15",
                ("medium", "15-30%"): "8/20", ("medium", "30-45%"): "6/9",
                ("steep", "15-30%"): "5/15", ("steep", "30-45%"): "8/13"}
    share_check = []
    for group in ("gentle", "medium", "steep"):
        for lo, hi, label in ((15.0, 30.0, "15-30%"), (30.0, 45.0, "30-45%")):
            idx = [i for i, r in enumerate(test_a)
                   if r.get("tilt_group") == group and r.get("kind") in ("little", "much")
                   and lo <= share_pct(r) < hi]
            caught = sum(test_a_old[i] == "fail" for i in idx)
            share_check.append({"tilt_group": group, "label": label, "n": len(idx),
                                "caught": caught, "expected": expected[(group, label)]})
    _write_json(out_dir / "selfcheck.json", selfcheck)
    _write_json(out_dir / "share_check.json", share_check)

    variants = evaluate_variants(correct)
    chosen, fallback = select_rule(variants)
    if chosen is None:
        config = {"variant": "c", "alpha": 0.05, "disagreement": "none",
                  "few_frames": False, "hardly_moves": False}
    else:
        config = chosen["config"]
    _write_csv(out_dir / "variants.csv", [_variant_summary(v) for v in variants])
    _write_json(out_dir / "variants.json", [_variant_summary(v) for v in variants])

    new_verdicts = held_out_verdicts(rate_rows, config["variant"], config["alpha"],
                                     config["disagreement"], config["few_frames"],
                                     config["hardly_moves"])
    vmap = {id(r): v for r, v in zip(rate_rows, new_verdicts)}
    new_correct_v = [vmap[id(r)] for r in correct]
    chosen_metrics = choice_metrics(correct, new_correct_v)
    _write_json(out_dir / "chosen_metrics.json", chosen_metrics)

    final_limits = fit_limits(rows, config["variant"], config["alpha"],
                              config["disagreement"], config["few_frames"],
                              config["hardly_moves"])
    models = sorted({str(r.get("model")) for r in rows if is_correct(r) and is_zero(r)})
    fit_rows = [r for r in rows if is_correct(r) and is_zero(r)]
    fit_by_model = {m: [r for r in fit_rows if str(r.get("model")) == m] for m in models}
    choice_obj = {
        "config": config, "fallback": fallback, "limits": final_limits,
        "per_model": {m: {"centre": centre_for(final_limits, m),
                          "width": width_for(final_limits, m)} for m in models},
        "final_fit": {
            "clips": len(fit_rows),
            "paths": len({str(r.get("path")) for r in fit_rows}),
            "per_model": {m: {"clips": len(fit_by_model[m]),
                              "paths": len({str(r.get("path")) for r in fit_by_model[m]})}
                          for m in models},
        },
        "held_out": {k: chosen_metrics[k] for k in
                     ("n_correct", "rejected", "rejected_rate", "unsure",
                      "unsure_rate", "smallest_share", "smallest_size_deg", "feasible")},
        "old_check": OLD_LIMITS,
    }
    _write_json(out_dir / "choice.json", choice_obj)

    summary_rows, cell_rows, table_json = build_dev_tables(rate_rows, new_verdicts)
    _write_csv(out_dir / "summary.csv", summary_rows)
    _write_csv(out_dir / "tables.csv", cell_rows)
    _write_json(out_dir / "tables.json", table_json)

    b_rows = _load_b_rows()
    b_summary = summarise_b(b_rows, final_limits)
    _write_csv(out_dir / "commanded_testB.csv", b_summary)
    _write_json(out_dir / "commanded_testB.json", b_summary)

    cross = cross_model_eval(rows, config["alpha"], config["disagreement"],
                             config["few_frames"], config["hardly_moves"])
    cross_rows = [{k: v for k, v in r.items()
                   if k not in ("share_bins", "size_rates", "limits")}
                  for r in cross]
    _write_csv(out_dir / "model_unknown.csv", cross_rows)
    _write_json(out_dir / "model_unknown.json", cross)

    group_rows = group_detection(rows, (3, 5, 10, 20), 500, 1000, 1)
    _write_csv(out_dir / "groups.csv", group_rows)
    _write_json(out_dir / "groups.json", group_rows)

    new_summary, new_cells = new_model_clips(rows, (3, 5, 8, 10, 15, 20), 1000,
                                             config["alpha"], 1)
    new_required = {}
    for model in sorted({r["model"] for r in new_summary}):
        for variant in ("b", "c"):
            rows_m = [r for r in new_summary if r["model"] == model
                      and r["variant"] == variant]
            rows_m.sort(key=lambda x: x["n_calibration_paths"])
            got = next((r["n_calibration_paths"] for r in rows_m
                        if r.get("mean_wrong_rejection") is not None
                        and r["mean_wrong_rejection"] <= 0.10 + 1e-12), None)
            new_required[f"{model} {variant}"] = got
    _write_csv(out_dir / "new_model_clips.csv", new_summary)
    _write_csv(out_dir / "new_model_clips_cells.csv", new_cells)
    _write_json(out_dir / "new_model_clips.json",
                {"summary": new_summary, "cells": new_cells,
                 "required_n": new_required})

    counts = {
        "correct": len({(r["model"], r["tag"], r["clip_id"]) for r in correct}),
        "correct_solarwm": len({(r["tag"], r["clip_id"]) for r in correct
                                if r["model"] == "solarwm"}),
        "correct_sana": len({(r["tag"], r["clip_id"]) for r in correct
                             if r["model"] == "sana"}),
        "eligible": len({(r["model"], r["tag"], r["clip_id"]) for r in rate_rows
                         if is_eligible(r)}),
        "fit_clips": len(fit_rows),
        "fit_paths": len({str(r.get("path")) for r in fit_rows}),
        "path_not_followed": len(path_not_followed),
    }
    state = {
        "counts": counts, "path_not_followed": path_not_followed, "selfcheck": selfcheck, "share_check": share_check,
        "config": config, "fallback": fallback, "limits": final_limits,
        "models": models,
        "per_model": {m: {"centre": centre_for(final_limits, m),
                          "width": width_for(final_limits, m)} for m in models},
        "chosen_metrics": chosen_metrics, "variants": variants,
        "summary_rows": summary_rows, "cell_rows": cell_rows,
        "b_rows": b_summary, "cross": cross, "group_rows": group_rows,
        "new_summary": new_summary, "new_cells": new_cells,
        "new_required": new_required,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_dev_report(state))
    return state


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=ROOT / "results/t14/check_v2")
    ap.add_argument("--report", type=Path, default=ROOT / "reports/T14_check_dev_v2.md")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    state = run_dev(args.out_dir, args.report)
    print(f"wrote {args.out_dir} and {args.report}; "
          f"old testA {state['selfcheck']['zero_caught']}/{state['selfcheck']['zero_n']} "
          f"at 0 and {state['selfcheck']['size10_caught']}/{state['selfcheck']['size10_n']} "
          f"at 10 deg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
