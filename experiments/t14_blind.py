"""T14 blind spots: late tilt from stored series and constant offset from reader lean.

Implements configs/t14_blind_prereg.yaml. The reusable scoring functions delay_s and
offset_deg take arrays only; the rest builds error variants on stored series, fits
held-out path limits and writes tables.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.t3_common import score  # noqa: E402
from experiments.t13_score import camera_lean, reader_leans, SIGMA_FRAMES  # noqa: E402
from experiments.t13_test import load_path_arrays  # noqa: E402
from experiments.t14_check import (  # noqa: E402
    RATE_KINDS, _load_dev_rows, is_correct, smallest_share_at_80,
)
from src.depicted.retilt import error_deg, target_lean  # noqa: E402

RULE = ROOT / "configs/t14_blind_prereg.yaml"
OUT_DIR = ROOT / "results/t14/blind"
REPORT = ROOT / "reports/T14_blind_dev.md"
JOB_DIR = ROOT / "data/t14/jobs"

GRID_STEP_S = 0.005
SEARCH_S = 1.0
LATE_SIZES = (0.12, 0.25, 0.5)
OFFSET_SIZES = (3.0, 5.0, 8.0, 10.0)
OFFSET_AXES = ("roll", "pitch")
VARIANTS = ("shared", "per_model", "centre_per_model")
LATE_NAMES = ("camera", "s3", "reader")
ALPHAS = (0.05, 0.04, 0.03, 0.025, 0.02, 0.015, 0.01, 0.005, 0.0)
TILT_GROUPS = ("gentle", "medium", "steep")
SIGMA = SIGMA_FRAMES


def _num(value) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return x if math.isfinite(x) else float("nan")


def _filled(series) -> np.ndarray | None:
    """Linear interpolation over frame index with endpoint hold; None under 2 finite rows."""
    a = np.asarray(series, dtype=float)
    if a.ndim != 2 or a.shape[1] != 2 or len(a) < 2:
        return None
    out = np.array(a, dtype=float, copy=True)
    ok = np.isfinite(out).all(axis=1)
    if ok.sum() < 2:
        return None
    if not ok.all():
        idx = np.arange(len(out))
        for col in range(2):
            out[:, col] = np.interp(idx, idx[ok], out[ok, col])
    return out


def _sample_at(series: np.ndarray, shift_frames: float) -> np.ndarray:
    """Sample series at t + shift_frames, linearly inside and endpoint-held outside."""
    n = len(series)
    idx = np.arange(n, dtype=float) + float(shift_frames)
    out = np.empty_like(series, dtype=float)
    for col in range(2):
        out[:, col] = np.interp(idx, np.arange(n, dtype=float), series[:, col])
    return out


def delay_s(required, shown, fps: float, search_s: float = SEARCH_S,
            step_s: float = GRID_STEP_S) -> float:
    """Best centred-correlation delay in seconds; positive means shown is late."""
    if not (math.isfinite(float(fps)) and float(fps) > 0.0):
        return float("nan")
    req = _filled(required)
    sh = _filled(shown)
    if req is None or sh is None:
        return float("nan")
    n = min(len(req), len(sh))
    req, sh = req[:n], sh[:n]
    a = req - req.mean(axis=0)
    aa = float(np.sum(a * a))
    if aa <= 0.0:
        return float("nan")
    grid = np.round(np.arange(-search_s, search_s + step_s * 0.5, step_s), 9)
    best_r = -np.inf
    best_d = float("nan")
    for d in grid:
        b = _sample_at(sh, d * fps)
        b = b - b.mean(axis=0)
        bb = float(np.sum(b * b))
        r = float(np.sum(a * b) / math.sqrt(aa * bb)) if bb > 0.0 else 0.0
        if (r > best_r + 1e-12
                or (abs(r - best_r) <= 1e-12
                    and math.isfinite(best_d) and abs(d) < abs(best_d))):
            best_r, best_d = r, float(d)
    return best_d


def shift_error_series(shown, seconds: float, fps: float) -> np.ndarray:
    """Apply a late (+seconds) or early (-seconds) error to a stored shown series."""
    a = np.asarray(shown, dtype=float)
    return _sample_at(a, -float(seconds) * float(fps))


def _roll_pitch_deg(lean: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    roll = -np.arcsin(np.clip(lean[:, 1], -1.0, 1.0))
    cos_roll = np.cos(roll)
    denom = np.where(np.abs(cos_roll) > 1e-9, cos_roll, np.nan)
    pitch = np.arcsin(np.clip(lean[:, 0] / denom, -1.0, 1.0))
    return np.degrees(roll), np.degrees(pitch)


def offset_deg(required, shown) -> tuple[float, float]:
    """Mean shown minus mean required roll and pitch in degrees, over common finite rows."""
    req = np.asarray(required, dtype=float)
    sh = np.asarray(shown, dtype=float)
    if req.ndim != 2 or sh.ndim != 2 or req.shape[1] != 2 or sh.shape[1] != 2:
        raise ValueError(f"required and shown must be (n, 2), got {req.shape} and {sh.shape}")
    n = min(len(req), len(sh))
    if n == 0:
        return float("nan"), float("nan")
    req, sh = req[:n], sh[:n]
    ok = np.isfinite(req).all(1) & np.isfinite(sh).all(1)
    if not ok.any():
        return float("nan"), float("nan")
    r_roll, r_pitch = _roll_pitch_deg(req[ok])
    s_roll, s_pitch = _roll_pitch_deg(sh[ok])
    good = np.isfinite(r_roll) & np.isfinite(r_pitch) & np.isfinite(s_roll) & np.isfinite(s_pitch)
    if not good.any():
        return float("nan"), float("nan")
    return (float(np.mean(s_roll[good] - r_roll[good])),
            float(np.mean(s_pitch[good] - r_pitch[good])))


def s3_series(reader, camera) -> np.ndarray | None:
    """Camera plus sigma-16 smoothed reader-minus-camera, matching combined_stats."""
    if reader is None or camera is None:
        return None
    rd = np.array(reader, dtype=float, copy=True)
    cam = np.array(camera, dtype=float, copy=True)
    n = min(len(rd), len(cam))
    if n < 2:
        return None
    rd, cam = rd[:n], cam[:n]
    ok = np.isfinite(rd).all(1) & np.isfinite(cam).all(1)
    if ok.sum() < 2:
        return None
    if not ok.all():
        idx = np.arange(n)
        for col in range(2):
            rd[:, col] = np.interp(idx, idx[ok], rd[ok, col])
            cam[:, col] = np.interp(idx, idx[ok], cam[ok, col])
    smooth = gaussian_filter1d(rd - cam, sigma=SIGMA, axis=0, mode="reflect")
    return cam + smooth


def _pose_fps(path: Path) -> float:
    try:
        with np.load(path, allow_pickle=True) as d:
            return float(np.asarray(d["fps"]).reshape(-1)[0]) if "fps" in d.files else 16.0
    except (OSError, ValueError, KeyError):
        return 16.0


def _required_for(path_arrays: dict, path: str) -> np.ndarray | None:
    arr = path_arrays.get(path)
    if arr is None:
        return None
    lean = np.asarray(arr["lean_req"], dtype=float)
    return np.where(np.isfinite(lean), lean, 0.0)


def _series_for_stem(read_root: Path, motion_root: Path, model: str, tag: str,
                     clip_id: str, level: str, required: np.ndarray):
    stem = f"{model}__{tag}__{clip_id}__{level}"
    reader_all = reader_leans(read_root / f"{stem}.json")
    reader = reader_all.get("whole")
    pose = motion_root / f"{stem}.npz"
    cam = camera_lean(pose)
    fps = _pose_fps(pose)
    s3 = s3_series(reader, cam)
    return {"required": required, "reader": reader, "camera": cam, "s3": s3,
            "fps": fps, "pose": pose}


def _base_statistics(series: dict) -> dict:
    req = series["required"]
    fps = series["fps"]
    out = {
        "delay_camera": delay_s(req, series["camera"], fps) if series["camera"] is not None else float("nan"),
        "delay_s3": delay_s(req, series["s3"], fps) if series["s3"] is not None else float("nan"),
        "delay_reader": delay_s(req, series["reader"], fps) if series["reader"] is not None else float("nan"),
    }
    ro, po = offset_deg(req, series["reader"]) if series["reader"] is not None else (float("nan"), float("nan"))
    out["offset_roll_deg"] = ro
    out["offset_pitch_deg"] = po
    return out


def _gain(required: np.ndarray, shown: np.ndarray | None, tilt: np.ndarray) -> float:
    if shown is None:
        return float("nan")
    n = min(len(required), len(shown), len(tilt))
    if n < 2:
        return float("nan")
    return _num(score(required[:n], shown[:n], tilt[:n]).get("gain"))


def _peak_tilt(path_arrays: dict, path: str) -> float:
    arr = path_arrays.get(path)
    if arr is None:
        return float("nan")
    tilt = np.asarray(arr["tilt_req"], dtype=float)
    return float(np.nanmax(tilt)) if np.isfinite(tilt).any() else float("nan")


def _realized_late_deg(required: np.ndarray, seconds: float, fps: float) -> float:
    shifted = shift_error_series(required, seconds, fps)
    err = error_deg(required, shifted)
    return float(np.nanmax(err)) if np.isfinite(err).any() else float("nan")


def _base_row(row: dict, series: dict, tilt_req: np.ndarray) -> dict:
    stats = _base_statistics(series)
    peak = float(np.nanmax(tilt_req)) if np.isfinite(tilt_req).any() else float("nan")
    out = {
        "model": row.get("model", ""), "job": row.get("job", ""),
        "tag": row.get("tag", ""), "path": row.get("path", ""),
        "clip_id": row.get("clip_id", ""), "clip": row.get("clip_id", ""),
        "tilt_group": row.get("tilt_group", ""),
        "required_tilt_deg": peak if math.isfinite(peak) else _num(row.get("required_tilt_deg")),
        "kind": "zero", "size": 0.0, "sign": "zero", "axis": "",
        "level": "zero_0",
        "degrees": 0.0, "share_pct": 0.0,
        "s3_gain": _num(row.get("s3_gain_whole")),
        "fps": series["fps"],
        **stats,
    }
    return out


def _late_rows(base_row: dict, series: dict) -> list[dict]:
    rows = []
    req = series["required"]
    fps = series["fps"]
    for seconds in LATE_SIZES:
        for sign, signed in (("early", -seconds), ("late", seconds)):
            cam = shift_error_series(series["camera"], signed, fps) if series["camera"] is not None else None
            rd = shift_error_series(series["reader"], signed, fps) if series["reader"] is not None else None
            s3 = shift_error_series(series["s3"], signed, fps) if series["s3"] is not None else None
            deg = _realized_late_deg(req, signed, fps)
            share = 100.0 * deg / base_row["required_tilt_deg"] \
                if math.isfinite(deg) and base_row["required_tilt_deg"] > 0 else float("nan")
            ro, po = offset_deg(req, rd) if rd is not None else (float("nan"), float("nan"))
            rows.append({
                **base_row, "kind": "late", "size": float(seconds), "sign": sign,
                "level": f"late_{sign}_{seconds:g}",
                "degrees": deg, "share_pct": share,
                "s3_gain": _gain(req, s3, np.asarray(series["tilt"], dtype=float)),
                "delay_camera": delay_s(req, cam, fps) if cam is not None else float("nan"),
                "delay_s3": delay_s(req, s3, fps) if s3 is not None else float("nan"),
                "delay_reader": delay_s(req, rd, fps) if rd is not None else float("nan"),
                "offset_roll_deg": ro, "offset_pitch_deg": po,
            })
    return rows


def _offset_rows(base_row: dict, series: dict) -> list[dict]:
    rows = []
    req = series["required"]
    fps = series["fps"]
    tilt = np.asarray(series["tilt"], dtype=float)
    ridge = series["reader"]
    cam = series["camera"]
    for axis in OFFSET_AXES:
        for size in OFFSET_SIZES:
            for sign, signed in (("plus", size), ("minus", -size)):
                rd = None
                if ridge is not None:
                    level = f"{'constr' if axis == 'roll' else 'constp'}_{signed:g}"
                    rd = target_lean(ridge, level)
                s3 = s3_series(rd, cam) if rd is not None and cam is not None else None
                ro, po = offset_deg(req, rd) if rd is not None else (float("nan"), float("nan"))
                share = 100.0 * size / base_row["required_tilt_deg"] \
                    if base_row["required_tilt_deg"] > 0 else float("nan")
                rows.append({
                    **base_row, "kind": "offset", "size": float(size), "sign": sign,
                    "axis": axis, "level": f"{'constr' if axis == 'roll' else 'constp'}_{signed:g}",
                    "degrees": float(size), "share_pct": share,
                    "s3_gain": _gain(req, s3, tilt),
                    "delay_camera": delay_s(req, cam, fps) if cam is not None else float("nan"),
                    "delay_s3": delay_s(req, s3, fps) if s3 is not None else float("nan"),
                    "delay_reader": delay_s(req, rd, fps) if rd is not None else float("nan"),
                    "offset_roll_deg": ro, "offset_pitch_deg": po,
                })
    return rows


def build_rows(rows: list[dict] | None = None) -> list[dict]:
    """All zero, late and offset variants from the correct zero_0 development clips."""
    t12 = load_path_arrays(ROOT / "results/t12/paths.npz")
    t13 = load_path_arrays(ROOT / "results/t13/paths.npz")
    if rows is None:
        rows = _load_dev_rows()
    zero_rows = [r for r in rows if is_correct(r) and r.get("level") == "zero_0"]
    out = []
    for row in zero_rows:
        job = str(row.get("job", ""))
        arrs = t12 if job == "dev" else t13
        req = _required_for(arrs, row["path"])
        if req is None:
            continue
        tilt = np.asarray(arrs[row["path"]]["tilt_req"], dtype=float)
        read_root = ROOT / f"results/t13/read/{job}"
        motion_root = ROOT / f"data/t13/motion/{job}"
        series = _series_for_stem(read_root, motion_root, row["model"], row.get("tag", ""),
                                  row.get("clip_id", ""), row.get("level", "zero_0"), req)
        series["tilt"] = tilt
        base = _base_row(row, series, tilt)
        out.append(base)
        out.extend(_late_rows(base, series))
        out.extend(_offset_rows(base, series))
    return out


# ------------------------------------------------------------------ limits
def _width(deviations: list[float], n_total: int, alpha: float) -> float:
    d = np.sort(np.asarray([v for v in deviations if math.isfinite(v)], dtype=float))
    if len(d) == 0:
        return float("nan")
    allowed = int(math.floor(float(alpha) * n_total + 1e-12))
    if allowed >= len(d):
        return 0.0
    return float(d[len(d) - 1 - allowed])


def fit_scalar(fit_rows: list[dict], stat: str, variant: str, alpha: float) -> dict:
    """Centre and width for one scalar statistic over zero_0 fit rows."""
    models = sorted({str(r.get("model")) for r in fit_rows})
    by_model = {m: [r for r in fit_rows if str(r.get("model")) == m] for m in models}
    vals = [_num(r.get(stat)) for r in fit_rows]
    limits = {"stat": stat, "variant": variant, "alpha": float(alpha)}
    if variant == "shared":
        ok = [v for v in vals if math.isfinite(v)]
        c = float(np.median(ok)) if ok else float("nan")
        limits["centre"] = c
        limits["width"] = _width([abs(v - c) for v in ok], len(fit_rows), alpha)
    elif variant == "per_model":
        limits["centres"] = {}
        limits["widths"] = {}
        for m in models:
            mv = [_num(r.get(stat)) for r in by_model[m]]
            ok = [v for v in mv if math.isfinite(v)]
            c = float(np.median(ok)) if ok else float("nan")
            limits["centres"][m] = c
            limits["widths"][m] = _width([abs(v - c) for v in ok],
                                         len(by_model[m]), alpha)
    elif variant == "centre_per_model":
        centres = {}
        dev = []
        for m in models:
            mv = [_num(r.get(stat)) for r in by_model[m]]
            ok = [v for v in mv if math.isfinite(v)]
            c = float(np.median(ok)) if ok else float("nan")
            centres[m] = c
            dev.extend(abs(v - c) for v in ok)
        limits["centres"] = centres
        limits["width"] = _width(dev, len(fit_rows), alpha)
    else:
        raise ValueError(f"unknown variant {variant!r}")
    return limits


def centre_for(limits: dict, model: str) -> float:
    if limits.get("variant") == "shared":
        return _num(limits.get("centre"))
    return _num((limits.get("centres") or {}).get(str(model)))


def width_for(limits: dict, model: str) -> float:
    if limits.get("variant") == "per_model":
        return _num((limits.get("widths") or {}).get(str(model)))
    return _num(limits.get("width"))


def scalar_rejected(value: float, limits: dict, model: str) -> bool:
    v = _num(value)
    if not math.isfinite(v):
        return False
    c, w = centre_for(limits, model), width_for(limits, model)
    return bool(math.isfinite(c) and math.isfinite(w) and abs(v - c) > w)


def fit_offsets(fit_rows: list[dict], variant: str, alpha: float) -> dict:
    return {"roll": fit_scalar(fit_rows, "offset_roll_deg", variant, alpha / 2.0),
            "pitch": fit_scalar(fit_rows, "offset_pitch_deg", variant, alpha / 2.0)}


def offset_rejected(row: dict, limits: dict) -> bool:
    model = str(row.get("model"))
    return (scalar_rejected(row.get("offset_roll_deg"), limits["roll"], model)
            or scalar_rejected(row.get("offset_pitch_deg"), limits["pitch"], model))


def _check_limits(fit_zero: list[dict], which: str, variant: str, alpha: float) -> dict:
    if which == "s3":
        return fit_scalar(fit_zero, "s3_gain", variant, alpha)
    if which.startswith("late_"):
        return fit_scalar(fit_zero, f"delay_{which[5:]}", variant, alpha)
    if which == "offset":
        return fit_offsets(fit_zero, variant, alpha)
    raise ValueError(f"unknown check {which!r}")


def _check_reject(row: dict, which: str, limits: dict) -> bool:
    if which == "s3":
        return scalar_rejected(row.get("s3_gain"), limits, str(row.get("model")))
    if which.startswith("late_"):
        return scalar_rejected(row.get(f"delay_{which[5:]}"), limits,
                               str(row.get("model")))
    if which == "offset":
        return offset_rejected(row, limits)
    raise ValueError(f"unknown check {which!r}")


def held_out_decisions(rows: list[dict], which: str, variant: str,
                       alpha: float) -> list[bool]:
    zero = [r for r in rows if r.get("kind") == "zero"]
    paths = sorted({str(r.get("path")) for r in zero})
    by_path = {}
    for p in paths:
        fit_zero = [r for r in zero if str(r.get("path")) != p]
        by_path[p] = _check_limits(fit_zero, which, variant, alpha)
    return [_check_reject(r, which, by_path[str(r["path"])])
            if str(r.get("path")) in by_path else False for r in rows]


def union_decisions(rows: list[dict], variant: str, alpha: float, late_name: str,
                    members: tuple[str, ...] = ("s3", "late", "offset")) -> list[bool]:
    zero = [r for r in rows if r.get("kind") == "zero"]
    paths = sorted({str(r.get("path")) for r in zero})
    names = []
    if "s3" in members:
        names.append("s3")
    if "late" in members:
        names.append(f"late_{late_name}")
    if "offset" in members:
        names.append("offset")
    by_path = {}
    for p in paths:
        fit_zero = [r for r in zero if str(r.get("path")) != p]
        by_path[p] = {name: _check_limits(fit_zero, name, variant, alpha) for name in names}
    out = []
    for r in rows:
        lims = by_path.get(str(r.get("path")))
        if lims is None:
            out.append(False)
            continue
        out.append(any(_check_reject(r, name, lims[name]) for name in names))
    return out


def choose_joint_alpha(rows: list[dict], variant: str, late_name: str,
                       members: tuple[str, ...] = ("s3", "late", "offset")):
    zero = [r for r in rows if r.get("kind") == "zero"]
    n_zero = len(zero)
    limit = int(math.floor(0.05 * n_zero + 1e-12))
    last = None
    for alpha in ALPHAS:
        dec = union_decisions(rows, variant, alpha, late_name, members)
        wrong = sum(1 for i, r in enumerate(rows) if r.get("kind") == "zero" and dec[i])
        last = (alpha, dec, wrong, n_zero, wrong <= limit)
        if wrong <= limit:
            return last
    return last


# ------------------------------------------------------------------ rates and tables
def _rate_cells(rows: list[dict], decisions: list[bool], kind: str,
                size: float, sign: str | None = None, axis: str | None = None,
                pop_filter=None) -> dict:
    idx = []
    for i, r in enumerate(rows):
        if r.get("kind") != kind:
            continue
        if abs(_num(r.get("size")) - float(size)) > 1e-9:
            continue
        if sign is not None and str(r.get("sign")) != sign:
            continue
        if axis is not None and str(r.get("axis")) != axis:
            continue
        if pop_filter is not None and not pop_filter(r):
            continue
        idx.append(i)
    n = len(idx)
    k = sum(1 for i in idx if decisions[i])
    degs = [_num(rows[i].get("degrees")) for i in idx]
    shares = [_num(rows[i].get("share_pct")) for i in idx]
    degs = [x for x in degs if math.isfinite(x)]
    shares = [x for x in shares if math.isfinite(x)]
    return {"n": n, "caught": k, "rate": k / n if n else float("nan"),
            "mean_deg": float(np.mean(degs)) if degs else float("nan"),
            "median_deg": float(np.median(degs)) if degs else float("nan"),
            "mean_share_pct": float(np.mean(shares)) if shares else float("nan"),
            "median_share_pct": float(np.median(shares)) if shares else float("nan")}


def _populations(rows: list[dict]) -> list[tuple[str, str, callable]]:
    pops = [("all", "all", lambda r: True)]
    for model in sorted({str(r.get("model")) for r in rows}):
        pops.append(("model", model, lambda r, m=model: str(r.get("model")) == m))
    for grp in TILT_GROUPS:
        pops.append(("group", grp, lambda r, g=grp: str(r.get("tilt_group")) == g))
    return pops


def _correct_zero_wrong(rows: list[dict], decisions: list[bool]) -> dict:
    idx = [i for i, r in enumerate(rows) if r.get("kind") == "zero"]
    n = len(idx)
    k = sum(1 for i in idx if decisions[i])
    missing = sum(1 for i in idx
                  if not any(math.isfinite(_num(rows[i].get(f)))
                             for f in ("delay_camera", "delay_s3", "delay_reader",
                                       "offset_roll_deg", "s3_gain")
                             if f in rows[i]) and not decisions[i])
    return {"n": n, "wrong": k, "wrong_rate": k / n if n else float("nan"),
            "missing": missing}


def _s3_price(rows: list[dict], variant: str, alpha: float) -> float | None:
    """Smallest error share caught in 80% by the S3 check at alpha, using all t13 rate rows."""
    all_rows = _load_dev_rows()
    rate_rows = [r for r in all_rows
                 if is_correct(r) and r.get("kind") in RATE_KINDS
                 and math.isfinite(_num(r.get("size")))]
    # Attach the same series rows to zero rate rows? S3 price only needs scalar s3_gain_whole.
    zero = [r for r in rate_rows if r.get("kind") == "zero"]
    paths = sorted({str(r.get("path")) for r in zero})
    by_path = {}
    for p in paths:
        fit_zero = [r for r in zero if str(r.get("path")) != p]
        by_path[p] = fit_scalar(fit_zero, "s3_gain_whole", variant, alpha)
    verdicts = []
    for r in rate_rows:
        lim = by_path.get(str(r.get("path")))
        bad = False
        if lim is not None:
            bad = scalar_rejected(r.get("s3_gain_whole"), lim, str(r.get("model")))
        verdicts.append("fail" if bad else "pass")
    got, _ = smallest_share_at_80(rate_rows, verdicts)
    return None if got is None else float(got)


def evaluate(rows: list[dict]) -> dict:
    zero_rows = [r for r in rows if r.get("kind") == "zero"]
    tables: dict = {"solo": [], "late": [], "offset": [], "joint": [], "reading": []}

    # Solo checks at alpha 0.05.
    for variant in VARIANTS:
        for which in ("s3", "late_camera", "late_s3", "late_reader", "offset"):
            dec = held_out_decisions(rows, which, variant, 0.05)
            zero = _correct_zero_wrong(rows, dec)
            kind = "late" if which.startswith("late_") else (
                "offset" if which == "offset" else "")
            if kind == "late":
                sizes, signs = LATE_SIZES, (None, "early", "late")
            elif kind == "offset":
                sizes, signs = OFFSET_SIZES, (None, "plus", "minus")
            else:
                sizes, signs = (0.0,), (None,)
            for size in sizes:
                for sign in signs:
                    for pop_kind, pop_name, filt in _populations(rows):
                        cell = _rate_cells(rows, dec, kind or "zero", size, sign,
                                           None, filt) if kind else {
                            "n": zero["n"], "caught": 0, "rate": float("nan"),
                            "mean_deg": 0.0, "median_deg": 0.0,
                            "mean_share_pct": 0.0, "median_share_pct": 0.0}
                        tables["solo"].append({
                            "variant": variant, "check": which, "alpha": 0.05,
                            "size": float(size), "sign": sign or "both",
                            "axis": "", "population": pop_name,
                            "n": cell["n"], "caught": cell["caught"], "rate": cell["rate"],
                            "mean_deg": cell["mean_deg"], "median_deg": cell["median_deg"],
                            "mean_share_pct": cell["mean_share_pct"],
                            "median_share_pct": cell["median_share_pct"],
                            "wrong_correct": zero["wrong"], "n_correct": zero["n"],
                            "wrong_rate": zero["wrong_rate"],
                        })

    # Late and offset rates for each solo check at alpha 0.05, all sizes/signs/axes.
    for variant in VARIANTS:
        for late_name in LATE_NAMES:
            which = f"late_{late_name}"
            dec = held_out_decisions(rows, which, variant, 0.05)
            for size in LATE_SIZES:
                for sign in ("both", "early", "late"):
                    for pop_kind, pop_name, filt in _populations(rows):
                        cell = _rate_cells(rows, dec, "late", size,
                                           None if sign == "both" else sign, None, filt)
                        tables["late"].append({
                            "variant": variant, "method": late_name, "alpha": 0.05,
                            "size_s": float(size), "sign": sign,
                            "population": pop_name, **cell})
        dec_off = held_out_decisions(rows, "offset", variant, 0.05)
        for axis in OFFSET_AXES:
            for size in OFFSET_SIZES:
                for sign in ("both", "plus", "minus"):
                    for pop_kind, pop_name, filt in _populations(rows):
                        cell = _rate_cells(rows, dec_off, "offset", size,
                                           None if sign == "both" else sign, axis, filt)
                        tables["offset"].append({
                            "variant": variant, "axis": axis, "alpha": 0.05,
                            "size_deg": float(size), "sign": sign,
                            "population": pop_name, **cell})

    # Joint rules: every variant, late method, member set, plus S3 price.
    for variant in VARIANTS:
        price_before = _s3_price(rows, variant, 0.05)
        for late_name in LATE_NAMES:
            for members in (("s3", "late", "offset"), ("s3", "late"), ("s3", "offset")):
                alpha, dec, wrong, n_zero, met = choose_joint_alpha(
                    rows, variant, late_name, members)
                price_after = _s3_price(rows, variant, alpha)
                tables["joint"].append({
                    "variant": variant, "late_method": late_name,
                    "members": "+".join(members), "alpha": float(alpha),
                    "wrong_correct": wrong, "n_correct": n_zero,
                    "wrong_rate": wrong / n_zero if n_zero else float("nan"),
                    "meets_5pct": bool(met),
                    "s3_price_before": price_before, "s3_price_after": price_after,
                })
                for size in LATE_SIZES:
                    for sign in ("both", "early", "late"):
                        for pop_kind, pop_name, filt in _populations(rows):
                            cell = _rate_cells(rows, dec, "late", size,
                                               None if sign == "both" else sign, None, filt)
                            tables["joint"].append({
                                "variant": variant, "late_method": late_name,
                                "members": "+".join(members), "alpha": float(alpha),
                                "wrong_correct": wrong, "n_correct": n_zero,
                                "wrong_rate": wrong / n_zero if n_zero else float("nan"),
                                "meets_5pct": bool(met),
                                "s3_price_before": price_before,
                                "s3_price_after": price_after,
                                "error_family": "late", "size": float(size),
                                "sign": sign, "axis": "", "population": pop_name,
                                **cell})
                for axis in OFFSET_AXES:
                    for size in OFFSET_SIZES:
                        for sign in ("both", "plus", "minus"):
                            for pop_kind, pop_name, filt in _populations(rows):
                                cell = _rate_cells(rows, dec, "offset", size,
                                                   None if sign == "both" else sign,
                                                   axis, filt)
                                tables["joint"].append({
                                    "variant": variant, "late_method": late_name,
                                    "members": "+".join(members), "alpha": float(alpha),
                                    "wrong_correct": wrong, "n_correct": n_zero,
                                    "wrong_rate": wrong / n_zero if n_zero else float("nan"),
                                    "meets_5pct": bool(met),
                                    "s3_price_before": price_before,
                                    "s3_price_after": price_after,
                                    "error_family": "offset", "size": float(size),
                                    "sign": sign, "axis": axis, "population": pop_name,
                                    **cell})

    # Reading classification.
    for variant in VARIANTS:
        for check in ("late_camera", "late_s3", "late_reader", "offset"):
            solo = held_out_decisions(rows, check, variant, 0.05)
            family = "late" if check.startswith("late_") else "offset"
            sizes = LATE_SIZES if family == "late" else OFFSET_SIZES
            best_size = None
            best_rate = None
            for size in sizes:
                cells = []
                for sign in (("early", "late") if family == "late" else ("plus", "minus")):
                    axis = None if family == "late" else None
                    cells.append(_rate_cells(rows, solo, family, size, sign, axis,
                                             lambda r: True))
                n = sum(c["n"] for c in cells)
                k = sum(c["caught"] for c in cells)
                rate = k / n if n else float("nan")
                if math.isfinite(rate) and rate >= 0.8:
                    best_size, best_rate = float(size), float(rate)
                    break
            late_methods = (check[5:],) if check.startswith("late_") else LATE_NAMES
            for late_name in late_methods:
                alpha, dec, wrong, n_zero, met = choose_joint_alpha(
                    rows, variant, late_name, ("s3", "late", "offset"))
                if best_size is None:
                    cat = "limit"
                elif met:
                    cat = "added"
                else:
                    cat = "note"
                tables["reading"].append({
                    "variant": variant, "check": check, "late_method": late_name,
                    "smallest_size_at_80": best_size, "caught_at_size": best_rate,
                    "joint_alpha": float(alpha), "joint_wrong_correct": wrong,
                    "joint_n_correct": n_zero,
                    "joint_wrong_rate": wrong / n_zero if n_zero else float("nan"),
                    "joint_meets_5pct": bool(met), "category": cat,
                })
    return tables


# ------------------------------------------------------------------ confirmation jobs and check
def confirmation_jobs() -> tuple[list[dict], list[dict]]:
    """Build read and motion job lists for the 10 confirmation clips."""
    from experiments.t13_inputs import MODELS
    from experiments.t14_check import load_versions

    rows = load_versions(ROOT / "results/t13/test/versions.csv", "testA", "A")
    zero = [r for r in rows
            if r.get("part", "A") == "A" and r.get("level") == "zero_0"
            and is_correct(r)]
    chosen = {
        "solarwm": ["g1__p03__correct", "g2__p04__correct", "m1__p08__correct",
                    "m2__p10__correct", "s1__p12__correct"],
        "sana": ["g1__p03__correct", "g2__p04__correct", "m1__p08__correct",
                 "m3__p12__correct", "s3__p17__correct"],
    }
    by_clip = {(r["model"], r["clip_id"]): r for r in zero}
    paths = load_path_arrays(ROOT / "results/t13/paths.npz")
    levels = ["zero_0", "late_4", "constr_5", "constp_5", "constr_8", "constp_8"]
    read_jobs, motion_jobs = [], []
    for model, clip_ids in chosen.items():
        for clip_id in clip_ids:
            row = by_clip.get((model, clip_id))
            if row is None:
                raise KeyError(f"confirmation clip {model} {clip_id} is not a correct zero_0 row")
            lean = _required_for(paths, row["path"])
            if lean is None:
                raise KeyError(f"confirmation path {row['path']} missing from paths.npz")
            base = {
                "job": "t14_blind", "model": model, "tag": "testA",
                "clip_id": clip_id, "f_px": float(MODELS[model]["f_px"]),
                "src": f"t13/{model}/testA/{clip_id}", "src_volume": "r",
                "lean_req": lean.tolist(),
            }
            read_jobs.append({**base, "levels": levels, "inputs": ["center", "whole"]})
            motion_jobs.append({**base, "levels": levels})
    return read_jobs, motion_jobs


def write_jobs(out_dir: Path = JOB_DIR) -> dict:
    read_jobs, motion_jobs = confirmation_jobs()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "blind_read.json").write_text(json.dumps(read_jobs, indent=1))
    (out_dir / "blind_motion.json").write_text(json.dumps(motion_jobs, indent=1))
    return {"read_jobs": len(read_jobs), "motion_jobs": len(motion_jobs),
            "clips": [f"{j['model']}__{j['clip_id']}" for j in read_jobs]}


def _load_confirmation_series(model: str, clip_id: str, level: str, required: np.ndarray,
                              read_root: Path, motion_root: Path):
    return _series_for_stem(read_root, motion_root, model, "testA", clip_id, level, required)


def confirmation_table(read_root: Path | None = None,
                       motion_root: Path | None = None) -> list[dict]:
    """Compare late and offset changes measured on real re-tilted frames with stored-series changes."""
    read_root = read_root or (ROOT / "results/t14/read/blind")
    motion_root = motion_root or (ROOT / "data/t14/motion/blind")
    if not read_root.exists() or not motion_root.exists():
        return []
    chosen = {
        "solarwm": ["g1__p03__correct", "g2__p04__correct", "m1__p08__correct",
                    "m2__p10__correct", "s1__p12__correct"],
        "sana": ["g1__p03__correct", "g2__p04__correct", "m1__p08__correct",
                 "m3__p12__correct", "s3__p17__correct"],
    }
    from experiments.t14_check import load_versions

    rows = load_versions(ROOT / "results/t13/test/versions.csv", "testA", "A")
    paths = load_path_arrays(ROOT / "results/t13/paths.npz")
    row_by = {(r["model"], r["clip_id"]): r for r in rows if r.get("level") == "zero_0"}
    out = []
    for model, clip_ids in chosen.items():
        for clip_id in clip_ids:
            row = row_by[(model, clip_id)]
            req = _required_for(paths, row["path"])
            if req is None:
                continue
            def _has(level: str) -> bool:
                stem = f"{model}__testA__{clip_id}__{level}"
                return (read_root / f"{stem}.json").exists() and \
                    (motion_root / f"{stem}.npz").exists()

            if not _has("zero_0"):
                continue
            base_real = _load_confirmation_series(
                model, clip_id, "zero_0", req, read_root, motion_root)
            base_stat = _base_statistics(base_real)
            stored_base = _series_for_stem(ROOT / "results/t13/read/testA",
                                           ROOT / "data/t13/motion/testA",
                                           model, "testA", clip_id, "zero_0", req)
            stored_stat = _base_statistics(stored_base)
            fps = stored_base["fps"]
            for level in ("late_4", "constr_5", "constp_5", "constr_8", "constp_8"):
                if not _has(level):
                    continue
                real = _load_confirmation_series(model, clip_id, level, req,
                                                 read_root, motion_root)
                real_stat = _base_statistics(real)
                if level == "late_4":
                    for method in LATE_NAMES:
                        key = f"delay_{method}"
                        measured = real_stat[key] - base_stat[key]
                        shifted = shift_error_series(stored_base[method], 4.0 / fps, fps)
                        expected = (delay_s(req, shifted, fps)
                                    - delay_s(req, stored_base[method], fps))
                        diff = measured - expected
                        out.append({
                            "model": model, "clip_id": clip_id, "level": level,
                            "kind": "late", "method": method, "axis": "",
                            "measured_change": measured, "expected_change": expected,
                            "difference": diff, "tolerance": 0.02,
                            "within": bool(math.isfinite(diff) and abs(diff) <= 0.02),
                        })
                else:
                    axis = "roll" if level.startswith("constr") else "pitch"
                    key = f"offset_{axis}_deg"
                    measured = real_stat[key] - base_stat[key]
                    target = target_lean(stored_base["reader"], level)
                    expected = offset_deg(req, target)[0 if axis == "roll" else 1] \
                        - stored_stat[key]
                    diff = measured - expected
                    out.append({
                        "model": model, "clip_id": clip_id, "level": level,
                        "kind": "offset", "method": "reader", "axis": axis,
                        "measured_change": measured, "expected_change": expected,
                        "difference": diff, "tolerance": 0.2,
                        "within": bool(math.isfinite(diff) and abs(diff) <= 0.2),
                    })
    return out


def confirmation_summary(conf_rows: list[dict]) -> list[dict]:
    summary = []
    groups = {}
    for r in conf_rows:
        key = (r["level"], r["kind"], r["method"], r["axis"])
        groups.setdefault(key, []).append(r)
    for (level, kind, method, axis), items in sorted(groups.items()):
        signed = [_num(r["difference"]) for r in items]
        signed = [d for d in signed if math.isfinite(d)]
        diffs = [abs(d) for d in signed]
        summary.append({
            "level": level, "kind": kind, "method": method, "axis": axis,
            "n": len(items), "within": sum(1 for r in items if r["within"]),
            "tolerance": items[0]["tolerance"],
            "mean_difference": float(np.mean(signed)) if signed else float("nan"),
            "median_difference": float(np.median(signed)) if signed else float("nan"),
            "median_abs_difference": float(np.median(diffs)) if diffs else float("nan"),
            "max_abs_difference": float(np.max(diffs)) if diffs else float("nan"),
        })
    return summary


# ------------------------------------------------------------------ output
def _clean_json(obj):
    if isinstance(obj, dict):
        return {str(k): _clean_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_json(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return None if not math.isfinite(v) else v
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    return obj


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    if not rows:
        return
    names = fieldnames or list(rows[0].keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=names, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in names})


def _summary_counts(rows: list[dict]) -> dict:
    zero = [r for r in rows if r.get("kind") == "zero"]
    by = {}
    for model in sorted({str(r.get("model")) for r in zero}):
        sub = [r for r in zero if str(r.get("model")) == model]
        by[model] = {
            "n": len(sub),
            "groups": {g: sum(1 for r in sub if r.get("tilt_group") == g)
                       for g in TILT_GROUPS},
        }
    return {"n_zero": len(zero), "n_rows": len(rows),
            "models": by,
            "paths": len({str(r.get("path")) for r in zero})}


def _cell(rates: list[dict], variant: str, key: str, value, size_key: str,
          size_value: float, pop: str) -> str:
    for r in rates:
        if (r["variant"] != variant or r.get(key) != value
                or r.get("population") != pop or r.get("sign", "both") != "both"):
            continue
        if abs(_num(r.get(size_key)) - float(size_value)) > 1e-9:
            continue
        return f"{r['caught']} of {r['n']} ({r['rate']:.3f})"
    return "-"


def render_report(rows: list[dict], tables: dict, conf_rows: list[dict],
                  conf_summary: list[dict], counts: dict) -> str:
    lines = ["# T14 blind spots: late tilt and constant offset", "",
             "Development clips only. Rule: configs/t14_blind_prereg.yaml.", "",
             "## Counts", "",
             f"Correct zero_0 clips: {counts['n_zero']}, paths: {counts['paths']}."]
    for model, info in counts["models"].items():
        lines.append(f"- {model}: {info['n']} clips; gentle {info['groups']['gentle']}, "
                     f"medium {info['groups']['medium']}, steep {info['groups']['steep']}.")
    lines += ["", "## Findings", ""]
    joint_summary = [r for r in tables["joint"] if "error_family" not in r]
    met = [r for r in joint_summary if r["meets_5pct"]]
    lines.append(f"Joint rules that meet at most 5% wrong rejections: {len(met)} of "
                 f"{len(joint_summary)} variants.")
    for members in ("s3+late+offset", "s3+late", "s3+offset"):
        rows = [r for r in joint_summary if r["members"] == members]
        ok = [r for r in rows if r["meets_5pct"]]
        if ok:
            alphas = sorted({r["alpha"] for r in ok})
            lines.append(f"- {members}: meets in {len(ok)} of {len(rows)} variants; "
                         f"alphas {', '.join(f'{a:g}' for a in alphas)}.")
        else:
            lines.append(f"- {members}: meets in 0 of {len(rows)} variants.")
    for variant in VARIANTS:
        cats = {}
        for r in tables["reading"]:
            if r["variant"] == variant:
                cats.setdefault(r["check"], r["category"])
        lines.append(f"- {variant} reading: " + "; ".join(
            f"{k} {v}" for k, v in cats.items()) + ".")
    lines += ["", "## Solo checks at 5%", ""]
    lines.append("| variant | check | correct rejected | rate |")
    lines.append("|---|---|---|---|")
    seen = set()
    for r in tables["solo"]:
        key = (r["variant"], r["check"])
        if key in seen:
            continue
        seen.add(key)
        lines.append(f"| {r['variant']} | {r['check']} | {r['wrong_correct']} of "
                     f"{r['n_correct']} | {r['wrong_rate']:.3f} |")
    lines += ["", "## Late tilt rates", "",
              "Rates are held-out by path at alpha 0.05. Early and late signs are together. "
              "Each population cell is caught of n (rate).", "",
              "| variant | method | size s | mean deg | share % | all | solarwm | sana | "
              "gentle | medium | steep |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    pops = ("all", "solarwm", "sana", "gentle", "medium", "steep")
    for r in tables["late"]:
        if r["sign"] != "both" or r["population"] != "all":
            continue
        cells = [_cell(tables["late"], r["variant"], "method", r["method"],
                       "size_s", r["size_s"], p) for p in pops]
        lines.append(f"| {r['variant']} | {r['method']} | {r['size_s']:g} | "
                     f"{r['mean_deg']:.2f} | {r['mean_share_pct']:.1f} | " +
                     " | ".join(cells) + " |")
    lines += ["", "## Constant offset rates", "",
              "Rates are held-out by path at alpha 0.05. Both signs are together.", "",
              "| variant | axis | size deg | share % | all | solarwm | sana | gentle | "
              "medium | steep |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for r in tables["offset"]:
        if r["sign"] != "both" or r["population"] != "all":
            continue
        cells = [_cell(tables["offset"], r["variant"], "axis", r["axis"],
                       "size_deg", r["size_deg"], p) for p in pops]
        lines.append(f"| {r['variant']} | {r['axis']} | {r['size_deg']:g} | "
                     f"{r['mean_share_pct']:.1f} | " + " | ".join(cells) + " |")
    lines += ["", "Early and late signs apart, and every population, are in late_rates.csv; "
              "offset signs apart in offset_rates.csv.", ""]
    lines += ["", "## Joint rules", "",
              "| variant | late method | members | alpha | correct rejected | rate | "
              "S3 share at 80 before | after | meets 5% |",
              "|---|---|---|---|---|---|---|---|---|"]
    seen = set()
    for r in tables["joint"]:
        if "error_family" in r:
            continue
        key = (r["variant"], r["late_method"], r["members"])
        if key in seen:
            continue
        seen.add(key)
        before = "none" if r["s3_price_before"] is None else f"{r['s3_price_before']:.1f}"
        after = "none" if r["s3_price_after"] is None else f"{r['s3_price_after']:.1f}"
        lines.append(f"| {r['variant']} | {r['late_method']} | {r['members']} | "
                     f"{r['alpha']:g} | {r['wrong_correct']} of {r['n_correct']} | "
                     f"{r['wrong_rate']:.3f} | {before} | {after} | {r['meets_5pct']} |")
    lines += ["", "## Reading", "",
              "| variant | check | late method | size at 80% | joint alpha | "
              "joint wrong | category |",
              "|---|---|---|---|---|---|---|"]
    for r in tables["reading"]:
        size = "none" if r["smallest_size_at_80"] is None else f"{r['smallest_size_at_80']:g}"
        lines.append(f"| {r['variant']} | {r['check']} | {r['late_method']} | {size} | "
                     f"{r['joint_alpha']:g} | {r['joint_wrong_correct']} of "
                     f"{r['joint_n_correct']} | {r['category']} |")
    lines += ["", "## Confirmation on real frames", ""]
    if not conf_summary:
        lines.append("No confirmation readings found under results/t14/read/blind "
                     "and data/t14/motion/blind yet.")
    else:
        lines += ["| level | method | axis | within | median signed diff | "
                  "median abs diff | max abs diff |",
                  "|---|---|---|---|---|---|---|"]
        for r in conf_summary:
            lines.append(f"| {r['level']} | {r['method']} | {r['axis']} | "
                         f"{r['within']} of {r['n']} | {r['median_difference']:.4f} | "
                         f"{r['median_abs_difference']:.4f} | "
                         f"{r['max_abs_difference']:.4f} |")
        lines.append("")
        lines.append("Differences are measured minus expected. Per clip numbers are in "
                     "results/t14/blind/confirmation.csv.")
    lines += ["", "## Files", "",
              "- results/t14/blind/solo_checks.csv",
              "- results/t14/blind/late_rates.csv",
              "- results/t14/blind/offset_rates.csv",
              "- results/t14/blind/joint.csv",
              "- results/t14/blind/reading.csv",
              "- results/t14/blind/confirmation.csv",
              "- results/t14/blind/summary.json",
              "- reports/T14_blind_dev.md", ""]
    return "\n".join(lines)


def run_dev(out_dir: Path = OUT_DIR, report_path: Path = REPORT) -> dict:
    rows = build_rows()
    tables = evaluate(rows)
    conf_rows = confirmation_table()
    conf_summary = confirmation_summary(conf_rows)
    counts = _summary_counts(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "solo_checks.csv", tables["solo"])
    _write_csv(out_dir / "late_rates.csv", tables["late"])
    _write_csv(out_dir / "offset_rates.csv", tables["offset"])
    _write_csv(out_dir / "joint.csv", tables["joint"])
    _write_csv(out_dir / "reading.csv", tables["reading"])
    _write_csv(out_dir / "confirmation.csv", conf_rows)
    _write_csv(out_dir / "confirmation_summary.csv", conf_summary)
    (out_dir / "summary.json").write_text(json.dumps(_clean_json({
        "counts": counts, **tables, "confirmation": conf_rows,
        "confirmation_summary": conf_summary}), indent=1))
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_report(rows, tables, conf_rows, conf_summary, counts))
    return {"counts": counts, "tables": tables, "confirmation": conf_rows,
            "confirmation_summary": conf_summary}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", nargs="?", default="run",
                    choices=("run", "jobs"))
    args = ap.parse_args(argv)
    if args.command == "jobs":
        info = write_jobs()
        print(json.dumps(info, indent=1))
        return 0
    result = run_dev()
    print("correct zero clips", result["counts"]["n_zero"])
    for row in result["tables"]["joint"]:
        if "error_family" in row:
            continue
        print(row["variant"], row["late_method"], row["members"],
              "alpha", row["alpha"], "wrong", row["wrong_correct"],
              "of", row["n_correct"])
    for row in result["tables"]["reading"]:
        print(row["variant"], row["check"], row["late_method"],
              "size", row["smallest_size_at_80"], row["category"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
