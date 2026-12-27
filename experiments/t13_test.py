"""Step 6 T13 test: frozen check on held-out clips, with a development rehearsal mode.

Rule and clips come from a yaml config (default configs/t13_test_frozen.yaml).
Rehearsal runs the same tables on the development re-tilts; --out is required.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.t13_score import (  # noqa: E402
    CHECKS, RATE_KINDS, camera_lean, decision, level_spec, reader_leans,
    smallest_error, statistic, version_statistics)
from experiments.t3_common import score  # noqa: E402
from src.generation.attitude import body_rotation  # noqa: E402
from src.perception.frames import camera_to_body_pitched  # noqa: E402

DEFAULT_CONFIG = ROOT / "configs/t13_test_frozen.yaml"
R_CB = camera_to_body_pitched(0.0)
TILT_ROWS = ("gentle", "medium", "steep", "all")
ARMS = ("none", "mirrored", "half", "onehalf", "little5")


def _num(value) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return x if np.isfinite(x) else float("nan")


# ------------------------------------------------------------------ config
def _resolve(value, root: Path):
    if value is None:
        return None
    p = Path(str(value))
    return p if p.is_absolute() else root / p


def normalise_config(raw: dict, root: Path = ROOT) -> dict:
    """Read the exact frozen yaml layout; missing keys raise KeyError."""
    cfg = dict(raw)
    check = str(cfg["check"])
    if check.upper() in CHECKS:
        check = check.upper()
    elif check.lower() == "s3m":
        check = "S3m"
    else:
        raise ValueError(f"unknown check {check!r}")
    limits = dict(cfg["limits"])
    clips = cfg["clips"]
    if set(clips) != {"A", "B", "C"}:
        raise KeyError("clips must have exactly A, B, C")
    out = {
        "raw": cfg, "root": root, "check": check, "limits": limits,
        "reader_input": str(cfg["reader_input"]),
        "sizes": sorted({float(s) for s in cfg["sizes"]}),
        "groups": [int(g) for g in cfg["groups"]],
        "camera_runs": int(cfg["camera_runs"]),
        "bootstrap_draws": int(cfg["bootstrap_draws"]),
        "group_draws": int(cfg["group_draws"]),
        "seed": int(cfg["seed"]),
        "models": [str(m) for m in cfg["models"]],
        "eligibility": dict(cfg["eligibility"]),
        "paths_npz": _resolve(cfg["paths_npz"], root),
        "read_root": {part: _resolve(cfg["read_root"][part], root)
                      for part in ("A", "B", "C")},
        "motion_root": {part: _resolve(cfg["motion_root"][part], root)
                        for part in ("A", "B", "C")},
        "clips": clips,
    }
    for part in ("A", "B", "C"):
        if not isinstance(clips[part], list):
            raise TypeError(f"clips.{part} must be a list")
        for rec in clips[part]:
            for key in ("model", "tag", "path", "clip_id", "arm", "levels"):
                rec[key]
    return out


def load_config(path: Path, root: Path = ROOT) -> dict:
    path = Path(path)
    cfg = normalise_config(yaml.safe_load(path.read_text()), root)
    cfg["config_path"] = path
    return cfg


# ------------------------------------------------------------------ paths and levels
def load_path_arrays(paths_npz: Path) -> dict[str, dict[str, np.ndarray]]:
    npz = np.load(paths_npz)
    keys = ("lean_req", "tilt_req", "yaw", "roll", "pitch", "vel", "pos", "tilt_deg")
    prefixes = {}
    for key in npz.files:
        for suffix in keys:
            tail = f"__{suffix}"
            if key.endswith(tail):
                prefix = key[:-len(tail)]
                name = prefix.split("__")[-1]
                prefixes.setdefault(name, {})[suffix] = prefix
                break
    out = {}
    for name, mapping in prefixes.items():
        out[name] = {k: np.asarray(npz[f"{mapping[k]}__{k}"]) for k in mapping}
    return out


def path_level(arrays: dict[str, np.ndarray]) -> str:
    tilt = np.asarray(arrays["tilt_req"], dtype=float)
    peak = float(np.nanmax(tilt)) if np.isfinite(tilt).any() else float("nan")
    if not np.isfinite(peak):
        return "all"
    if peak < 10.0:
        return "gentle"
    if peak < 20.0:
        return "medium"
    return "steep"


def _lean_spread_deg(lean_req: np.ndarray) -> tuple[int, float]:
    ok = np.isfinite(lean_req).all(1)
    frames = int(ok.sum())
    if frames < 2:
        return frames, float("nan")
    ev = np.linalg.eigvalsh(np.cov(lean_req[ok].T))[-1]
    return frames, float(np.degrees(np.sqrt(max(ev, 0.0))))


# ------------------------------------------------------------------ eligibility helpers
def heading_error(pose_path: Path | None, arrays: dict[str, np.ndarray]) -> tuple[float, float]:
    """Heading error and commanded turn from the untouched clip's camera pose."""
    if pose_path is None or not pose_path.exists():
        return float("nan"), float("nan")
    try:
        with np.load(pose_path, allow_pickle=True) as d:
            c2w = np.asarray(d["c2w"], float)
    except (OSError, ValueError, KeyError):
        return float("nan"), float("nan")
    if c2w.ndim != 3 or len(c2w) < 2:
        return float("nan"), float("nan")
    R_est = c2w[:, :3, :3]
    try:
        R_cmd = body_rotation(np.asarray(arrays["yaw"], float),
                              np.asarray(arrays["pitch"], float),
                              np.asarray(arrays["roll"], float)) @ R_CB[None]
        speed = np.linalg.norm(np.asarray(arrays["vel"], float)[:, :2], axis=1)
    except KeyError:
        return float("nan"), float("nan")
    from experiments.t10_own_mistakes import heading_follow

    hf = heading_follow(R_est, R_cmd, speed)
    return _num(hf.get("heading_err_deg")), _num(hf.get("commanded_turn_deg"))


def compute_still(records: list[dict], cfg: dict) -> dict[tuple, bool | None]:
    """Still flag per clip key, measured from the clip video when not given."""
    out: dict[tuple, bool | None] = {}
    todo: list[tuple[tuple, Path]] = []
    for rec in records:
        key = (rec["model"], rec["tag"], rec["clip_id"])
        if "still" in rec and rec["still"] is not None:
            value = rec["still"]
            out[key] = (value.strip().lower() in ("true", "1", "yes")
                        if isinstance(value, str) else bool(value))
            continue
        clip_file = rec.get("clip_file")
        video = _resolve(clip_file, cfg["root"]) if clip_file else (
            cfg["root"] / "data/t13/clips" / rec["model"] / rec["tag"]
            / rec["clip_id"] / "clip.mp4")
        if video.exists():
            todo.append((key, video))
        else:
            out[key] = None
    if todo:
        from experiments.t10_own_mistakes import motion_for_paths

        motion = motion_for_paths([str(p) for _, p in todo])
        for key, p in todo:
            m = motion.get(str(p)) or {}
            out[key] = bool(m.get("still", False)) if m else None
    return out


def orig_pose_for(rec: dict, cfg: dict, motion_root: Path | None) -> Path | None:
    if rec.get("orig_pose"):
        return _resolve(rec["orig_pose"], cfg["root"])
    name = f"{rec['model']}__{rec['tag']}__{rec['clip_id']}__orig.npz"
    if motion_root is not None and (motion_root / name).exists():
        return motion_root / name
    return None


# ------------------------------------------------------------------ version rows
def _effective_check(cfg: dict) -> tuple[str, dict]:
    check = cfg["check"]
    # without reader_input the statistic would silently use the centre crop
    if check == "S3m":
        return "S3", {"S3": cfg["limits"]["S3m"], "reader_input": cfg["reader_input"]}
    return check, {check: cfg["limits"][check], "reader_input": cfg["reader_input"]}


def _read_and_motion(rec: dict, level: str, cfg: dict, part: str):
    read_root = cfg["read_root"][part]
    motion_root = cfg["motion_root"][part]
    stem = f"{rec['model']}__{rec['tag']}__{rec['clip_id']}__{level}"
    reader = reader_leans(read_root / f"{stem}.json") if read_root is not None else {}
    cam = None
    if motion_root is not None:
        base = motion_root / f"{stem}.npz"
        if cfg["check"] == "S3m":
            from experiments.t13_score import camera_lean_median

            runs = [base] + [motion_root / f"{stem}__r{k}.npz"
                             for k in range(1, cfg["camera_runs"])]
            cam = camera_lean_median(runs)
        else:
            cam = camera_lean(base)
    return reader, cam


def build_versions(records: list[dict], cfg: dict, part: str, path_arrays: dict,
                   still_map: dict, sizes: list[float]) -> list[dict]:
    rows = []
    for rec in records:
        arrays = path_arrays.get(rec["path"])
        if arrays is None:
            raise KeyError(f"path {rec['path']!r} is not in {cfg['paths_npz']}")
        lean = np.asarray(arrays["lean_req"], float)
        tilt = np.asarray(arrays["tilt_req"], float)
        frames, spread = _lean_spread_deg(lean)
        peak = float(np.nanmax(tilt)) if np.isfinite(tilt).any() else float("nan")
        still = still_map.get((rec["model"], rec["tag"], rec["clip_id"]))
        motion_root = cfg["motion_root"][part]
        pose = orig_pose_for(rec, cfg, motion_root)
        heading, turn = (heading_error(pose, arrays) if part in ("A", "C")
                         else (float("nan"), float("nan")))
        rules = cfg["eligibility"]
        base_ok = bool(frames >= rules["min_frames"] and np.isfinite(spread)
                       and spread >= rules["min_spread_deg"])
        eligible = bool(base_ok and still is False)
        heading_ok = bool(np.isfinite(heading) and heading <= rules["max_heading_err_deg"])
        correct = bool(eligible and heading_ok)
        old_ok = bool(base_ok and score(lean, lean, tilt).get("eligible", False))
        for level in [str(x) for x in rec["levels"]]:
            size, kind = ((float("nan"), "orig") if level == "orig"
                          else level_spec(level))
            reader, cam = _read_and_motion(rec, level, cfg, part)
            stats = version_statistics(reader, cam, lean, tilt)
            row = {
                "part": part, "model": rec["model"], "tag": rec["tag"],
                "path": rec["path"], "picture": rec.get("picture", ""),
                "clip_id": rec["clip_id"], "clip": rec["clip_id"],
                "level": level, "size": size, "kind": kind,
                "arm": rec["arm"],
                "required_tilt_deg": peak, "tilt_group": path_level(arrays),
                "frames": frames, "spread_deg": spread, "still": still,
                "heading_err_deg": heading, "commanded_turn_deg": turn,
                "base_eligible": base_ok, "eligible": eligible, "correct": correct,
                "old_eligible": old_ok, **stats,
            }
            check_key, check_limits = _effective_check(cfg)
            row["frozen_stat"] = statistic(row, check_key, check_limits)
            row["frozen_rejected"] = bool(decision(row, check_key, check_limits))
            row["s0_rejected"] = bool(decision(row, "S0", cfg["limits"]))
            rows.append(row)
    return rows


def _reasons_for_exclusion(row: dict, cfg: dict) -> list[str]:
    reasons = []
    rules = cfg["eligibility"]
    if row["frames"] < rules["min_frames"]:
        reasons.append(f"fewer than {rules['min_frames']} frames")
    spread = _num(row["spread_deg"])
    if not np.isfinite(spread) or spread < rules["min_spread_deg"]:
        reasons.append(f"required-tilt spread below {rules['min_spread_deg']:g} degrees")
    if row["still"] is True:
        reasons.append("still picture")
    if row["still"] is None:
        reasons.append("no clip video for the still check")
    heading = _num(row["heading_err_deg"])
    max_head = rules["max_heading_err_deg"]
    if not np.isfinite(heading):
        reasons.append("heading error unavailable")
    elif heading > max_head:
        reasons.append(f"heading error {heading:.1f} deg above {max_head:g} deg")
    return reasons


# ------------------------------------------------------------------ bootstrap helpers
def _boot_weights(n_paths: int, n_draws: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_paths, size=(n_draws, n_paths))
    weights = np.zeros((n_draws, n_paths), dtype=float)
    np.add.at(weights, (np.repeat(np.arange(n_draws), n_paths), draws.ravel()), 1.0)
    return weights


def _ci_interval(values: np.ndarray) -> tuple[float | None, float | None]:
    vals = np.asarray(values, dtype=float)
    ok = np.isfinite(vals)
    if not ok.any():
        return None, None
    v = vals[ok]
    return float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))


def _smallest_ci(sizes: list[float], matrix: np.ndarray) -> tuple[float | None, float | None, int]:
    vals = []
    for b in range(matrix.shape[0]):
        rates = {}
        for j, s in enumerate(sizes):
            if np.isfinite(matrix[b, j]):
                rates[float(s)] = float(matrix[b, j])
        got = smallest_error(rates)
        if got is not None:
            vals.append(got)
    vals = np.asarray(vals, dtype=float)
    if not len(vals):
        return None, None, matrix.shape[0]
    lo, hi = _ci_interval(vals)
    return lo, hi, int(matrix.shape[0] - len(vals))


def _row_rejected(row: dict, decision_key: str) -> bool:
    return bool(row.get(decision_key, False))


def table_for_rows(rows: list[dict], sizes: list[float], decision_key: str,
                   n_draws: int, seed: int, total_paths: list[str] | None = None) -> dict:
    """Caught counts, path-bootstrap intervals and 80% error for one row of table A."""
    rate_rows = [r for r in rows if r.get("kind") in RATE_KINDS and r.get("size") is not None
                 and np.isfinite(_num(r.get("size")))]
    paths = total_paths or sorted({str(r["path"]) for r in rate_rows})
    path_to_i = {p: i for i, p in enumerate(paths)}
    n_paths = len(paths)
    cells = []
    point_rates = {}
    boot = np.full((n_draws, len(sizes)), np.nan)
    weights = _boot_weights(n_paths, n_draws, seed) if n_paths else None
    for j, size in enumerate(sizes):
        sub = [r for r in rate_rows if abs(_num(r.get("size")) - float(size)) < 1e-9]
        n = len(sub)
        caught = sum(1 for r in sub if _row_rejected(r, decision_key))
        share = (caught / n) if n else None
        if n:
            point_rates[float(size)] = float(share)
        lo = hi = None
        if n and weights is not None:
            cnt = np.zeros(n_paths)
            hit = np.zeros(n_paths)
            for r in sub:
                i = path_to_i.get(str(r["path"]))
                if i is None:
                    continue
                cnt[i] += 1
                if _row_rejected(r, decision_key):
                    hit[i] += 1
            denom = weights @ cnt
            numer = weights @ hit
            ok = denom > 0
            shares = np.where(ok, numer / np.where(ok, denom, 1.0), np.nan)
            boot[:, j] = shares
            lo, hi = _ci_interval(shares[ok])
        cells.append({"size": float(size), "caught": caught, "total": n,
                      "share": share, "ci_lo": lo, "ci_hi": hi})
    sm = smallest_error(point_rates) if point_rates else None
    sm_lo, sm_hi, n_over = _smallest_ci(sizes, boot) if weights is not None else (None, None, n_draws)
    false = next((c for c in cells if abs(c["size"] - 0.0) < 1e-9), None)
    return {
        "sizes": [float(s) for s in sizes], "cells": cells,
        "false_rejections": false,
        "smallest_error_deg": None if sm is None else float(sm),
        "smallest_error_lo_deg": sm_lo, "smallest_error_hi_deg": sm_hi,
        "smallest_error_boot_over": int(n_over), "n_paths": n_paths,
    }


def build_table(rows: list[dict], sizes: list[float], decision_key: str,
                n_draws: int, seed: int, row_names: tuple = TILT_ROWS) -> dict:
    out = {"sizes": [float(s) for s in sizes]}
    for name in row_names:
        sub = [r for r in rows if name == "all" or r.get("tilt_group") == name]
        out[name] = table_for_rows(sub, sizes, decision_key, n_draws, seed)
    return out


def _binary_table(rows: list[dict], decision_key: str, n_draws: int, seed: int) -> dict:
    if not rows:
        return {"caught": 0, "total": 0, "share": None,
                "ci_lo": None, "ci_hi": None, "n_paths": 0}
    paths = sorted({str(r["path"]) for r in rows})
    idx = {p: i for i, p in enumerate(paths)}
    n_paths = len(paths)
    n = len(rows)
    caught = sum(1 for r in rows if _row_rejected(r, decision_key))
    share = caught / n
    weights = _boot_weights(n_paths, n_draws, seed)
    cnt = np.zeros(n_paths)
    hit = np.zeros(n_paths)
    for r in rows:
        i = idx.get(str(r["path"]))
        if i is None:
            continue
        cnt[i] += 1
        if _row_rejected(r, decision_key):
            hit[i] += 1
    denom = weights @ cnt
    numer = weights @ hit
    ok = denom > 0
    shares = np.where(ok, numer / np.where(ok, denom, 1.0), np.nan)
    lo, hi = _ci_interval(shares[ok])
    return {"caught": caught, "total": n, "share": share,
            "ci_lo": lo, "ci_hi": hi, "n_paths": n_paths}


# ------------------------------------------------------------------ B commanded errors
def _pair_correct(rec: dict, a_records: list[dict]) -> dict | None:
    if rec.get("pair"):
        for a in a_records:
            if a["clip_id"] == rec["pair"] and a["model"] == rec["model"]:
                return a
        return None
    cands = [a for a in a_records
             if a["model"] == rec["model"] and a["path"] == rec["path"]
             and (not rec.get("picture") or not a.get("picture")
                  or a.get("picture") == rec.get("picture"))]
    return cands[0] if cands else None


def _command_lean(path_arrays: dict, arm: str) -> np.ndarray:
    from experiments.t13_inputs import arm_roll_pitch, commanded_lean

    roll, pitch = arm_roll_pitch(path_arrays["roll"], path_arrays["pitch"], arm)
    return commanded_lean(roll, pitch)


def _shown_change(cmd_diff: np.ndarray, shown_diff: np.ndarray | None,
                  tilt: np.ndarray) -> float:
    if shown_diff is None or len(cmd_diff) < 2:
        return float("nan")
    n = min(len(cmd_diff), len(shown_diff))
    return _num(score(np.asarray(cmd_diff, float)[:n], np.asarray(shown_diff, float)[:n],
                      np.asarray(tilt, float)[:n]).get("gain"))


def build_b_rows(b_records: list[dict], a_records: list[dict], cfg: dict,
                 path_arrays: dict, a_rows: list[dict]) -> list[dict]:
    a_rows_by = {(r["model"], r["clip_id"], r["level"]): r for r in a_rows}
    out = []
    for rec in b_records:
        arrays = path_arrays[rec["path"]]
        lean = np.asarray(arrays["lean_req"], float)
        tilt = np.asarray(arrays["tilt_req"], float)
        level = str(rec["levels"][0])
        size, kind = ((float("nan"), "orig") if level == "orig"
                      else level_spec(level))
        reader, cam = _read_and_motion(rec, level, cfg, "B")
        stats = version_statistics(reader, cam, lean, tilt)
        row = {
            "part": "B", "model": rec["model"], "tag": rec["tag"], "path": rec["path"],
            "picture": rec.get("picture", ""), "clip_id": rec["clip_id"],
            "clip": rec["clip_id"], "level": level, "size": size, "kind": kind,
            "arm": rec["arm"],
            "required_tilt_deg": float(np.nanmax(tilt)), "tilt_group": path_level(arrays),
            "still": rec.get("still"), "frames": len(lean),
            "spread_deg": _lean_spread_deg(lean)[1],
            "heading_err_deg": float("nan"), "eligible": True, "correct": True,
            "old_eligible": False, **stats,
        }
        check_key, check_limits = _effective_check(cfg)
        row["frozen_stat"] = statistic(row, check_key, check_limits)
        row["frozen_rejected"] = bool(decision(row, check_key, check_limits))
        row["s0_rejected"] = bool(decision(row, "S0", cfg["limits"]))
        correct_rec = _pair_correct(rec, a_records)
        correct_reader = {}
        correct_cam = None
        if correct_rec is not None:
            correct_reader, correct_cam = _read_and_motion(correct_rec, "zero_0", cfg, "A")
        arm_lean = _command_lean(arrays, rec["arm"])
        cmd_correct = lean
        cmd_diff = arm_lean[:len(lean)] - cmd_correct[:len(lean)]
        shown_wrong_reader = reader.get(cfg["reader_input"])
        shown_correct_reader = correct_reader.get(cfg["reader_input"])
        shown_wrong_cam = cam
        reader_diff = None
        cam_diff = None
        if shown_wrong_reader is not None and shown_correct_reader is not None:
            n = min(len(shown_wrong_reader), len(shown_correct_reader), len(cmd_diff))
            reader_diff = shown_wrong_reader[:n] - shown_correct_reader[:n]
        if shown_wrong_cam is not None and correct_cam is not None:
            n = min(len(shown_wrong_cam), len(correct_cam), len(cmd_diff))
            cam_diff = shown_wrong_cam[:n] - correct_cam[:n]
        row["commanded_change_gain_cam"] = _shown_change(cmd_diff, cam_diff, tilt)
        row["commanded_change_gain_reader"] = _shown_change(cmd_diff, reader_diff, tilt)
        row["camera_shows_change"] = bool(np.isfinite(row["commanded_change_gain_cam"])
                                          and row["commanded_change_gain_cam"] >= 0.5)
        row["reader_shows_change"] = bool(np.isfinite(row["commanded_change_gain_reader"])
                                          and row["commanded_change_gain_reader"] >= 0.5)
        if row["frozen_rejected"]:
            row["b_outcome"] = "caught"
        elif row["camera_shows_change"]:
            row["b_outcome"] = "missed_shown"
        else:
            row["b_outcome"] = "missed_not_shown"
        out.append(row)
    return out


def summarise_b(rows: list[dict], cfg: dict) -> dict:
    arms = [a for a in ARMS if any(r.get("arm") == a for r in rows)]
    for a in sorted({r.get("arm", "") for r in rows}):
        if a and a not in arms:
            arms.append(a)
    models = [m for m in cfg["models"] if any(r.get("model") == m for r in rows)]
    for m in sorted({r.get("model", "") for r in rows}):
        if m and m not in models:
            models.append(m)
    out = {"rows": [], "missed_shown": [], "missed_not_shown": []}
    for arm in arms:
        for model in models:
            sub = [r for r in rows if r["arm"] == arm and r["model"] == model
                   and r["part"] == "B"]
            if not sub:
                continue
            caught = _binary_table(sub, "frozen_rejected", cfg["bootstrap_draws"], cfg["seed"])
            s0 = _binary_table(sub, "s0_rejected", cfg["bootstrap_draws"], cfg["seed"])
            cam = np.array([_num(r["commanded_change_gain_cam"]) for r in sub])
            rd = np.array([_num(r["commanded_change_gain_reader"]) for r in sub])
            out["rows"].append({
                "arm": arm, "model": model, **caught,
                "s0_caught": s0["caught"], "s0_total": s0["total"],
                "camera_gain_median": float(np.nanmedian(cam)) if np.isfinite(cam).any() else None,
                "reader_gain_median": float(np.nanmedian(rd)) if np.isfinite(rd).any() else None,
                "camera_shows_fraction": float(np.mean(cam >= 0.5)) if len(cam) else None,
                "reader_shows_fraction": float(np.mean(rd >= 0.5)) if len(rd) else None,
                "missed_shown": [r["clip_id"] for r in sub if r["b_outcome"] == "missed_shown"],
                "missed_not_shown": [r["clip_id"] for r in sub
                                     if r["b_outcome"] == "missed_not_shown"],
            })
    out["missed_shown"] = [r["clip_id"] for r in rows if r["b_outcome"] == "missed_shown"]
    out["missed_not_shown"] = [r["clip_id"] for r in rows
                               if r["b_outcome"] == "missed_not_shown"]
    return out


# ------------------------------------------------------------------ group table
def _signed_deviation(row: dict, cfg: dict, path_kind: str | None = None) -> float:
    check = cfg["check"]
    stat = _num(row.get("frozen_stat"))
    if not np.isfinite(stat):
        return float("nan")
    if check in ("S4", "S5"):
        return float(stat)
    middle = 1.0 if check == "S0" else _num(cfg["limits"][check]["m"])
    kind = row.get("kind")
    if kind not in ("little", "much"):
        kind = path_kind if kind == "zero" or row.get("size") == 0.0 else None
    if kind == "little":
        return middle - stat
    if kind == "much":
        return stat - middle
    return float("nan")


def _group_draw_stat(path_sum: np.ndarray, path_cnt: np.ndarray,
                     n_draws: int, group_n: int, seed: int) -> np.ndarray:
    n_paths = len(path_sum)
    if n_paths == 0:
        return np.full(n_draws, np.nan)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_paths, size=(n_draws, group_n))
    numer = path_sum[idx].sum(axis=1)
    denom = path_cnt[idx].sum(axis=1)
    return np.where(denom > 0, numer / np.where(denom > 0, denom, 1.0), np.nan)


def _path_stats(rows: list[dict], cfg: dict,
                path_kind: dict[str, str]) -> tuple[np.ndarray, np.ndarray, list[str]]:
    paths = sorted({str(r["path"]) for r in rows})
    idx = {p: i for i, p in enumerate(paths)}
    sums = np.zeros(len(paths))
    cnt = np.zeros(len(paths))
    for r in rows:
        d = _signed_deviation(r, cfg, path_kind.get(r["path"]))
        if not np.isfinite(d):
            continue
        i = idx[str(r["path"])]
        sums[i] += d
        cnt[i] += 1.0
    return sums, cnt, paths


def group_table(rows: list[dict], cfg: dict) -> dict:
    correct = [r for r in rows if r["part"] == "A" and r["correct"]
               and r.get("kind") in RATE_KINDS]
    sizes = [float(s) for s in cfg["sizes"]]
    out = {"sizes": sizes, "groups": []}
    path_kind: dict[str, str] = {}
    for r in correct:
        if r["kind"] in ("little", "much"):
            path = r["path"]
            if path in path_kind and path_kind[path] != r["kind"]:
                raise ValueError(f"path {path!r} has both error kinds")
            path_kind[path] = r["kind"]
    subsets = [("both", correct)] + [(m, [r for r in correct if r["model"] == m])
                                     for m in cfg["models"]]
    for label, sub in subsets:
        if not sub:
            continue
        for group_n in cfg["groups"]:
            zero_rows = [r for r in sub if abs(_num(r["size"])) < 1e-9]
            zsum, zcnt, zpaths = _path_stats(zero_rows, cfg, path_kind)
            if len(zpaths) == 0:
                continue
            draws0 = _group_draw_stat(zsum, zcnt, cfg["group_draws"], group_n,
                                      cfg["seed"] + group_n)
            ok0 = np.isfinite(draws0)
            limit = float(np.percentile(draws0[ok0], 95)) if ok0.any() else float("nan")
            cells = []
            point_rates = {}
            for size in sizes:
                sub_s = [r for r in sub if abs(_num(r.get("size")) - size) < 1e-9]
                psum, pcnt, _ = _path_stats(sub_s, cfg, path_kind)
                if len(psum) == 0 or not np.isfinite(limit):
                    cells.append({"size": size, "share": None, "n_paths": 0})
                    continue
                draws = _group_draw_stat(psum, pcnt, cfg["group_draws"], group_n,
                                         cfg["seed"] + group_n + int(size * 100))
                ok = np.isfinite(draws)
                share = float(np.mean(draws[ok] > limit)) if ok.any() else None
                if share is not None:
                    point_rates[size] = share
                cells.append({"size": size, "share": share,
                              "n_paths": int(len(psum))})
            sm = smallest_error(point_rates) if point_rates else None
            out["groups"].append({
                "subsets": label, "group_size": int(group_n), "limit": limit,
                "cells": cells, "smallest_shared_error_deg":
                    None if sm is None else float(sm)})
    return out


# ------------------------------------------------------------------ helpers for tables A/C
def _row_reasons(rows: list[dict], cfg: dict, part: str = "A") -> list[dict]:
    seen = {}
    for r in rows:
        if r["part"] != part:
            continue
        key = (r["model"], r["clip_id"])
        if key in seen or r["correct"]:
            continue
        reasons = _reasons_for_exclusion(r, cfg)
        seen[key] = {"model": r["model"], "path": r["path"], "clip_id": r["clip_id"],
                     "eligible": bool(r["eligible"]), "correct": False,
                     "reasons": reasons}
    return sorted(seen.values(), key=lambda x: (x["model"], x["path"], x["clip_id"]))


def _old_eligible(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r.get("old_eligible") and r["correct"]
            and r.get("kind") in RATE_KINDS]


def build_a_section(rows: list[dict], cfg: dict) -> dict:
    sizes = [float(s) for s in cfg["sizes"]]
    all_rows = [r for r in rows if r["part"] == "A"]
    rate_rows = [r for r in all_rows if r.get("kind") in RATE_KINDS
                 and np.isfinite(_num(r.get("size")))]
    correct = [r for r in rate_rows if r["correct"]]
    eligible = [r for r in rate_rows if r["eligible"]]
    old = [r for r in rate_rows if r["correct"] and r["old_eligible"]]
    main = build_table(correct, sizes, "frozen_rejected", cfg["bootstrap_draws"], cfg["seed"])
    eligible_t = build_table(eligible, sizes, "frozen_rejected",
                             cfg["bootstrap_draws"], cfg["seed"])
    old_t = build_table(old, sizes, "frozen_rejected", cfg["bootstrap_draws"], cfg["seed"])
    s0_t = build_table(correct, sizes, "s0_rejected", cfg["bootstrap_draws"], cfg["seed"])
    models = []
    for m in cfg["models"]:
        if any(r["model"] == m for r in correct) and m not in models:
            models.append(m)
    for m in sorted({r["model"] for r in correct}):
        if m not in models:
            models.append(m)
    by_model = {m: build_table([r for r in correct if r["model"] == m], sizes,
                               "frozen_rejected", cfg["bootstrap_draws"], cfg["seed"])
                for m in models}
    by_kind = {}
    for kind in ("little", "much"):
        # size 0 comes from the same paths as the errors of this kind
        paths = {r["path"] for r in correct if r["kind"] == kind}
        sub = [r for r in correct if r["kind"] in ("zero", kind) and r["path"] in paths]
        by_kind[kind] = build_table(sub, sizes, "frozen_rejected",
                                    cfg["bootstrap_draws"], cfg["seed"])
    excluded = _row_reasons(all_rows, cfg)
    return {
        "main": main, "eligible": eligible_t, "old_eligible": old_t,
        "s0": s0_t, "by_model": by_model, "by_kind": by_kind,
        "excluded": excluded,
        "counts": {
            "clips": len({(r["model"], r["clip_id"]) for r in all_rows}),
            "correct": len({(r["model"], r["clip_id"]) for r in correct}),
            "eligible": len({(r["model"], r["clip_id"]) for r in eligible}),
            "old_eligible": len({(r["model"], r["clip_id"]) for r in old}),
        },
    }


def build_c_section(rows: list[dict], cfg: dict) -> dict:
    c_rows = [r for r in rows if r["part"] == "C"]
    if not c_rows:
        return {"available": False, "reason": "no real-flight readings"}
    sizes = [float(s) for s in cfg["sizes"]]
    rate = [r for r in c_rows if r.get("kind") in RATE_KINDS]
    correct = [r for r in rate if r["correct"]]
    eligible = [r for r in rate if r["eligible"]]
    if not correct and not eligible:
        return {"available": False, "reason": "real-flight clips are not eligible"}
    sizes_c = [s for s in sizes if any(abs(_num(r["size"]) - s) < 1e-9 for r in rate)] or sizes
    # same table rule, collapsed to one real-flight row
    main = table_for_rows(correct, sizes_c, "frozen_rejected",
                          cfg["bootstrap_draws"], cfg["seed"])
    eligible_t = table_for_rows(eligible, sizes_c, "frozen_rejected",
                                cfg["bootstrap_draws"], cfg["seed"])
    s0_t = table_for_rows(correct, sizes_c, "s0_rejected",
                          cfg["bootstrap_draws"], cfg["seed"])
    return {"available": True, "sizes": sizes_c, "main": main,
            "eligible": eligible_t, "s0": s0_t,
            "excluded": _row_reasons(c_rows, cfg, "C")}


# ------------------------------------------------------------------ report
def _pct_count(cell: dict | None, with_ci: bool = True, n_draws: int = 5000) -> str:
    if not cell or not cell.get("total"):
        return "—"
    text = f"{cell['caught']}/{cell['total']}"
    if with_ci and cell.get("ci_lo") is not None and cell.get("ci_hi") is not None:
        text += f" ({100.0 * cell['ci_lo']:.0f}–{100.0 * cell['ci_hi']:.0f}%)"
    return text


def _smallest_text(value, lo, hi) -> str:
    if value is None:
        return "over 10"
    text = f"{value:.1f}"
    if lo is not None and hi is not None:
        text += f" [{lo:.1f}, {hi:.1f}]"
    return text


def _table_a_lines(table: dict, title: str, with_false: bool = True) -> list[str]:
    sizes = table.get("sizes") or []
    lines = [f"| {title} | " + " | ".join(f"{s:g} deg" for s in sizes)
             + (" | Wrongly rejected at 0 deg" if with_false else "")
             + " | Smallest error at 80% (deg) |",
             "|---|" + "---|" * (len(sizes) + (1 if with_false else 0) + 1)]
    for row_name in TILT_ROWS:
        row = table.get(row_name)
        if row is None:
            continue
        cells = [cell for cell in row["cells"]]
        vals = [_pct_count(cell) for cell in cells]
        if with_false:
            fr = row.get("false_rejections")
            vals.append(_pct_count(fr))
        vals.append(_smallest_text(row.get("smallest_error_deg"),
                                   row.get("smallest_error_lo_deg"),
                                   row.get("smallest_error_hi_deg")))
        lines.append(f"| {row_name} | " + " | ".join(vals) + " |")
    return lines


def render_report(summary: dict) -> str:
    cfg = summary["config"]
    a = summary["A"]
    missing = summary["missing_readings"]
    lines = [
        "# T13 test results", "",
        f"Mode: {summary['mode']}. Frozen check: **{cfg['check']}**; reader input: "
        f"{cfg['reader_input']}; sizes: "
        + ", ".join(f"{s:g}" for s in cfg["sizes"]) + " degrees; group sizes: "
        + ", ".join(str(g) for g in cfg["groups"]) + ".", "",
        "Correct flights have at least 24 frames, at least 2 degrees of required-tilt spread, "
        "are not still pictures, and have heading error at most 15 degrees on the untouched "
        "clip from camera motion of level orig. Eligible clips use the same conditions "
        "without the heading check. Cells are caught / total; intervals are 95% from "
        f"{cfg['bootstrap_draws']} resamples of paths (seed {cfg['seed']}).", "",
        f"Size-0 or error versions with a missing reading: {missing['missing']} of "
        f"{missing['versions']} (reader {missing['reader_missing']}, "
        f"camera {missing['camera_missing']}).", "",
        "## A. Exact re-tilt errors", "",
        f"Correct flights: {a['counts']['correct']} clips; eligible clips: "
        f"{a['counts']['eligible']}; old 10-degree subset: {a['counts']['old_eligible']}.", "",
        "### Main table, correct flights", "",
    ]
    lines += _table_a_lines(a["main"], "Required tilt")
    lines += ["", "### All eligible clips", ""]
    lines += _table_a_lines(a["eligible"], "Required tilt")
    lines += ["", "### Today's rule S0 on the same correct flights", ""]
    lines += _table_a_lines(a["s0"], "Required tilt")
    lines += ["", "### Per model", ""]
    for model in a["by_model"]:
        lines += [f"**{model}**", ""] + _table_a_lines(a["by_model"][model], "Required tilt") + [""]
    lines += ["### Too little and too much apart", ""]
    for kind in ("little", "much"):
        lines += [f"**too little**" if kind == "little" else "**too much**", ""]
        lines += _table_a_lines(a["by_kind"][kind], "Required tilt") + [""]
    lines += ["### Old 10-degree subset", ""]
    lines += _table_a_lines(a["old_eligible"], "Required tilt")
    lines += ["", "Clips left out of the correct flights and why:", ""]
    if a["excluded"]:
        for item in a["excluded"]:
            lines.append(f"- {item['model']} {item['path']} ({item['clip_id']}): "
                         + "; ".join(item["reasons"]))
    else:
        lines.append("- none")
    lines += ["", "## B. Commanded errors", ""]
    b = summary["B"]
    if not b["rows"]:
        lines.append("No commanded-error clips were present in this run.")
    else:
        lines += ["| Arm | Model | Caught / total | S0 caught / total | "
                  "Camera change gain (median, shown) | Reader change gain (median) | "
                  "Missed, change shown | Missed, ignored |",
                  "|---|---|---|---|---|---|---|---|"]
        for r in b["rows"]:
            ci = r.get("ci_lo")
            ci_text = "" if ci is None else f" [{100.0 * ci:.0f}–{100.0 * r['ci_hi']:.0f}%]"
            cg = "—" if r["camera_gain_median"] is None else f"{r['camera_gain_median']:.2f}"
            rg = "—" if r["reader_gain_median"] is None else f"{r['reader_gain_median']:.2f}"
            cs = ("—" if r.get("camera_shows_fraction") is None
                  else f"{100.0 * r['camera_shows_fraction']:.0f}%")
            rs = ("—" if r.get("reader_shows_fraction") is None
                  else f"{100.0 * r['reader_shows_fraction']:.0f}%")
            lines.append(f"| {r['arm']} | {r['model']} | {r['caught']}/{r['total']}{ci_text} | "
                         f"{r['s0_caught']}/{r['s0_total']} | "
                         f"{cg} ({cs}) | {rg} ({rs}) | {len(r['missed_shown'])} | "
                         f"{len(r['missed_not_shown'])} |")
        lines += ["", "Missed, change shown (real misses): "
                  + (", ".join(b["missed_shown"]) if b["missed_shown"] else "none") + ".",
                  "Missed, change not shown (command ignored, counted apart): "
                  + (", ".join(b["missed_not_shown"]) if b["missed_not_shown"] else "none") + "."]
    lines += ["", "## C. Real flights (UZH windows)", ""]
    c = summary["C"]
    if not c.get("available"):
        lines.append(f"Real-flight readings are not available ({c.get('reason', 'missing')}); "
                     "this table is skipped.")
    else:
        lines += ["| Required tilt | " + " | ".join(f"{s:g} deg" for s in c["sizes"])
                  + " | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |",
                  "|---|" + "---|" * (len(c["sizes"]) + 2)]
        for label, tbl in (("correct", c["main"]), ("eligible", c["eligible"]),
                           ("S0", c["s0"])):
            vals = [_pct_count(cell) for cell in tbl["cells"]]
            vals.append(_pct_count(tbl["false_rejections"]))
            vals.append(_smallest_text(tbl["smallest_error_deg"],
                                       tbl["smallest_error_lo_deg"],
                                       tbl["smallest_error_hi_deg"]))
            lines.append(f"| {label} | " + " | ".join(vals) + " |")
    lines += ["", "## Groups of clips", "",
              "This table judges a set of clips together, not one clip.", "",
              "| Model | Group size | Limit at 0 deg | " + " | ".join(
                  f"{s:g} deg" for s in summary["groups"]["sizes"])
              + " | Smallest shared error at 80% (deg) |",
              "|---|---|---|" + "---|" * len(summary["groups"]["sizes"]) + "---|"]
    for g in summary["groups"]["groups"]:
        shares = [("—" if cell["share"] is None else f"{cell['share']:.2f}")
                  for cell in g["cells"]]
        sm = "over 10" if g["smallest_shared_error_deg"] is None \
            else f"{g['smallest_shared_error_deg']:.1f}"
        lines.append(f"| {g['subsets']} | {g['group_size']} | {g['limit']:.2f} | "
                     + " | ".join(shares) + f" | {sm} |")
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------ CLI
def check_frozen_git_clean(root: Path = ROOT) -> None:
    paths = ["configs/t13_test_frozen.yaml", "experiments/t13_score.py",
             "experiments/t13_test.py", "experiments/t13_inputs.py",
             "experiments/t3_common.py", "src/depicted/retilt.py"]
    cp = subprocess.run(["git", "status", "--porcelain", "--", *paths],
                        cwd=root, text=True, capture_output=True)
    if cp.returncode != 0:
        raise SystemExit(f"git status failed: {cp.stderr.strip()}")
    if cp.stdout.strip():
        raise SystemExit("frozen files differ from HEAD:\n" + cp.stdout.strip())


def _check_outputs_new(out: Path, report: Path) -> None:
    for p in (out, report):
        if p.exists():
            raise SystemExit(f"refusing to overwrite existing {p}")


def _write_csv(path: Path, rows: list[dict]) -> None:
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            out = {}
            for k in keys:
                v = r.get(k)
                if v is None or (isinstance(v, (float, np.floating)) and np.isnan(v)):
                    v = ""
                out[k] = v
            w.writerow(out)


def run(cfg: dict, out: Path, report: Path, rehearsal: bool = False) -> dict:
    _check_outputs_new(out, report)
    if not rehearsal:
        check_frozen_git_clean(ROOT)
    path_arrays = load_path_arrays(cfg["paths_npz"])
    a_records = [dict(r) for r in cfg["clips"]["A"]]
    b_records = [dict(r) for r in cfg["clips"]["B"]]
    c_records = [dict(r) for r in cfg["clips"]["C"]]
    still = compute_still(a_records + b_records + c_records, cfg)
    a_rows = build_versions(a_records, cfg, "A", path_arrays, still, cfg["sizes"])
    b_rows = build_b_rows(b_records, a_records, cfg, path_arrays, a_rows)
    # C is optional: skip when no listed level has a reading or motion file
    c_live = []
    c_root = cfg["read_root"].get("C")
    c_mroot = cfg["motion_root"].get("C")
    for rec in c_records:
        levels = [str(x) for x in rec["levels"]]
        exists = any((c_root / f"{rec['model']}__{rec['tag']}__{rec['clip_id']}__{lv}.json").exists()
                     for lv in levels) if c_root else False
        exists = exists or any(
            (c_mroot / f"{rec['model']}__{rec['tag']}__{rec['clip_id']}__{lv}.npz").exists()
            for lv in levels) if c_mroot else exists
        if exists:
            c_live.append(rec)
    c_rows = build_versions(c_live, cfg, "C", path_arrays, still, cfg["sizes"]) if c_live else []
    all_rows = a_rows + b_rows + c_rows
    rate_rows = [r for r in all_rows if r["kind"] in RATE_KINDS]
    reader_missing = [r for r in rate_rows
                      if not np.isfinite(_num(r[f"reader_gain_{cfg['reader_input']}"]))]
    camera_missing = [r for r in rate_rows
                      if not np.isfinite(_num(r["camera_gain"]))]
    missing = [r for r in rate_rows
               if not np.isfinite(_num(r[f"reader_gain_{cfg['reader_input']}"]))
               or not np.isfinite(_num(r["camera_gain"]))]
    summary = {
        "mode": "rehearsal" if rehearsal else "test",
        "missing_readings": {
            "versions": len(rate_rows), "missing": len(missing),
            "reader_missing": len(reader_missing),
            "camera_missing": len(camera_missing),
        },
        "config": {k: cfg[k] for k in ("check", "limits", "reader_input", "sizes",
                                       "groups", "bootstrap_draws", "group_draws", "seed",
                                       "models", "camera_runs")},
        "config_path": str(cfg.get("config_path", "")),
        "A": build_a_section(a_rows, cfg),
        "B": summarise_b(b_rows, cfg),
        "C": build_c_section(c_rows, cfg),
        "groups": group_table(all_rows, cfg),
    }
    summary["B"]["n_rows"] = len(b_rows)
    summary["versions_n"] = len(all_rows)
    out.mkdir(parents=True)
    _write_csv(out / "versions.csv", all_rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(render_report(summary))
    return summary


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--rehearsal", action="store_true")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.rehearsal and args.out is None:
        raise SystemExit("--rehearsal requires --out")
    if args.rehearsal:
        out = args.out
        report = args.report or out / "T13_test.md"
    else:
        out = args.out or ROOT / "results/t13/test"
        report = args.report or ROOT / "reports/T13_test.md"
    _check_outputs_new(out, report)
    config_path = args.config or DEFAULT_CONFIG
    if not config_path.exists():
        raise SystemExit(f"missing config {config_path}")
    cfg = load_config(config_path)
    summary = run(cfg, out, report, rehearsal=args.rehearsal)
    print(f"wrote {out} and {report}; check {cfg['check']}, "
          f"correct clips {summary['A']['counts']['correct']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
