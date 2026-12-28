"""T14 step 6 test: frozen check on the new paths and pictures, with a development rehearsal mode.

Rule and clips come from a frozen yaml config (default configs/t14_test_frozen.yaml).
Rehearsal runs the same tables on the development clips; its output defaults to
results/t14/dev_rehearsal.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.t13_score import (  # noqa: E402
    RATE_KINDS, camera_lean, level_spec, reader_leans, realized_error_deg,
    version_statistics)
from experiments.t13_test import (  # noqa: E402
    _boot_weights, _ci_interval, _command_lean, _lean_spread_deg, _num, _pair_correct,
    _shown_change, _smallest_ci, heading_error, load_path_arrays, orig_pose_for,
    path_level)
from experiments.t14_blind import _pose_fps, delay_s, offset_deg, s3_series  # noqa: E402
from experiments.t14_check import (  # noqa: E402
    OLD_LIMITS, _cross, _group_classes, _interval, _load_b_rows, bootstrap_metrics,
    choice_metrics, held_out_verdicts, old_verdict, _load_dev_rows,
    share_pct as check_share_pct)
from experiments.t3_common import score  # noqa: E402
from src.depicted.retilt import target_lean  # noqa: E402

DEFAULT_CONFIG = ROOT / "configs/t14_test_frozen.yaml"
DEFAULT_OUT = ROOT / "results/t14/test"
DEFAULT_REPORT = ROOT / "reports/T14_test.md"
REHEARSAL_OUT = ROOT / "results/t14/dev_rehearsal"
TILT_ROWS = ("gentle", "medium", "steep", "all")
ARMS = ("none", "mirrored")
VARIANT_CHECKS = ("old", "s0", "variant_b", "variant_a", "new")
CHECK_LABELS = {
    "new": "new check", "old": "old S3", "s0": "S0 reader only",
    "variant_b": "limits (b), alpha 0.05", "variant_a": "limits (a), alpha 0.025",
}


# ------------------------------------------------------------------ config
def _resolve(value, root: Path):
    if value is None:
        return None
    p = Path(str(value))
    return p if p.is_absolute() else root / p


def _share_edges(values) -> tuple[float, ...]:
    out = []
    for v in values:
        out.append(float("inf") if str(v).lower() in ("inf", ".inf", "infinity") else float(v))
    return tuple(out)


def normalise_config(raw: dict, root: Path = ROOT) -> dict:
    """Read the frozen yaml layout; missing required keys raise KeyError."""
    cfg = dict(raw)
    members_raw = dict(cfg["members"])
    members = {}
    pending = []
    for name in ("s3_gain", "late", "offset", "still", "path_not_followed"):
        spec = dict(members_raw[name])
        members[name] = spec
        if str(spec.get("status", "")).lower() == "pending":
            pending.append(name)
    s3 = members["s3_gain"]
    s3_limits = dict(s3["limits"])
    late_limits = dict(members["late"].get("limits") or {})
    variants = dict(cfg["variants_shown"])
    clips_raw = cfg["clips"]
    if not isinstance(clips_raw, dict) or "A" not in clips_raw or "B" not in clips_raw:
        raise KeyError("clips must have A and B")
    clips = {"A": [dict(r) for r in clips_raw["A"]],
             "B": [dict(r) for r in clips_raw["B"]]}
    for part in ("A", "B"):
        for rec in clips[part]:
            for key in ("model", "tag", "path", "clip_id", "arm", "levels"):
                rec[key]
    out = {
        "raw": cfg, "root": root, "members": members, "pending_members": pending,
        "s3_limits": s3_limits, "late_limits": late_limits,
        "late_on": bool(members["late"].get("on", False)),
        "late_role": str(members["late"].get("role", "note")),
        "late_statistic": str(members["late"].get("statistic", "delay_camera")),
        "offset_on": bool(members["offset"].get("on", False)),
        "offset_limits": dict(members["offset"].get("limits") or {}),
        "path_not_followed_on": bool(members["path_not_followed"].get("on", False)),
        "still_on": bool(members["still"].get("on", False)),
        "still_rule": dict(members["still"].get("rule") or {}),
        "variants": variants,
        "sizes": sorted({float(s) for s in cfg["sizes"]}),
        "share_edges": _share_edges(cfg["share_edges"]),
        "groups": [int(g) for g in cfg["groups"]],
        "group_limits": {str(m): {int(k): float(v) for k, v in d.items()}
                         for m, d in dict(cfg["group_limits"]).items()},
        "bootstrap_draws": int(cfg["bootstrap_draws"]),
        "group_draws": int(cfg["group_draws"]),
        "seed": int(cfg["seed"]),
        "models": [str(m) for m in cfg["models"]],
        "eligibility": dict(cfg["eligibility"]),
        "paths_npz": _resolve(cfg["paths_npz"], root),
        "paths_npz_sha256": str(cfg["paths_npz_sha256"]),
        "clip_root": _resolve(cfg["clip_root"], root),
        "read_root": {p: _resolve(cfg["read_root"][p], root) for p in ("A", "B")},
        "motion_root": {p: _resolve(cfg["motion_root"][p], root) for p in ("A", "B")},
        "clips": clips,
        "reading_rules": dict(cfg["reading_rules"]),
        "camera_runs": int(cfg.get("camera_runs", 1)),
    }
    ss = cfg.get("second_seed")
    if ss:
        models = [str(m) for m in ss.get("models", [])]
        if isinstance(ss.get("clips"), list):
            ss_clips = [dict(r) for r in ss["clips"]]
        else:
            tag = str(ss.get("tag", "second_seed"))
            levels = [str(x) for x in ss.get("levels", ["orig", "zero_0"])]
            ss_clips = [{"model": rec["model"], "tag": tag, "path": rec["path"],
                         "picture": rec.get("picture", ""), "clip_id": rec["clip_id"],
                         "arm": "correct", "levels": list(levels)}
                        for rec in clips["A"] if rec["model"] in models]
        out["second_seed"] = {
            "clips": ss_clips,
            "read_root": _resolve(ss.get("read_root"), root),
            "motion_root": _resolve(ss.get("motion_root"), root),
            "clip_root": _resolve(ss.get("clip_root", cfg.get("clip_root")), root),
        }
    else:
        out["second_seed"] = None
    reh = cfg.get("rehearsal")
    if reh:
        r = dict(reh)
        r["paths_npz"] = _resolve(r.get("paths_npz", cfg["paths_npz"]), root)
        r["read_root"] = {str(k): _resolve(v, root)
                          for k, v in dict(r.get("read_root") or {}).items()}
        r["motion_root"] = {str(k): _resolve(v, root)
                            for k, v in dict(r.get("motion_root") or {}).items()}
        out["rehearsal"] = r
    else:
        out["rehearsal"] = None
    return out


def load_config(path: Path, root: Path = ROOT) -> dict:
    path = Path(path)
    cfg = normalise_config(yaml.safe_load(path.read_text()), root)
    cfg["config_path"] = path
    return cfg


# ------------------------------------------------------------------ readings and clips
def _clip_file_for(rec: dict, cfg: dict, clip_root: Path | None = None) -> Path:
    if rec.get("clip_file"):
        return _resolve(rec["clip_file"], cfg["root"])
    root = clip_root or cfg.get("clip_root")
    return root / rec["model"] / rec["tag"] / rec["clip_id"] / "clip.mp4"


def compute_motion_map(records: list[dict], cfg: dict,
                       clip_root: Path | None = None) -> dict:
    """Image-motion numbers per clip: mad_median and moving_pair_fraction.

    Explicit values in the record win; otherwise the clip video is measured.
    """
    out: dict[tuple, dict] = {}
    todo: dict[tuple, str] = {}
    for rec in records:
        key = (rec["model"], rec["tag"], rec["clip_id"])
        if key in out or key in todo:
            continue
        if rec.get("mad_median") is not None:
            out[key] = {
                "mad_median": _num(rec["mad_median"]) if rec["mad_median"] is not None else None,
                "moving_pair_fraction": (None if rec.get("moving_pair_fraction") is None
                                         else _num(rec["moving_pair_fraction"])),
            }
            continue
        video = _clip_file_for(rec, cfg, clip_root)
        if video.exists():
            todo[key] = str(video)
        else:
            out[key] = {"mad_median": None, "moving_pair_fraction": None}
    if todo:
        from experiments.t10_own_mistakes import motion_for_paths

        got = motion_for_paths(list(todo.values()))
        for key, path in todo.items():
            m = got.get(path) or {}
            mad = _num(m.get("mad_median"))
            mov = _num(m.get("moving_pair_fraction"))
            out[key] = {
                "mad_median": mad if math.isfinite(mad) else None,
                "moving_pair_fraction": mov if math.isfinite(mov) else None,
            }
    return out


def compute_mad_map(records: list[dict], cfg: dict, clip_root: Path | None = None) -> dict:
    """Median frame change per clip as a plain number map (compatibility wrapper)."""
    motion = compute_motion_map(records, cfg, clip_root)
    return {k: v.get("mad_median") for k, v in motion.items()}


def _read_version(read_root: Path | None, motion_root: Path | None, model: str,
                  tag: str, clip_id: str, level: str):
    stem = f"{model}__{tag}__{clip_id}__{level}"
    reader = reader_leans(read_root / f"{stem}.json") if read_root is not None else {}
    cam = None
    fps = 16.0
    if motion_root is not None:
        pose = motion_root / f"{stem}.npz"
        if pose.exists():
            cam = camera_lean(pose)
            fps = _pose_fps(pose)
    return reader, cam, fps


def _excluded_reasons(info: dict, cfg: dict) -> list[str]:
    rules = cfg["eligibility"]
    reasons = []
    frames = _num(info.get("frames"))
    if not (math.isfinite(frames) and frames >= rules["min_frames"]):
        reasons.append(f"fewer than {rules['min_frames']} frames")
    spread = _num(info.get("spread_deg"))
    if not math.isfinite(spread) or spread < rules["min_spread_deg"]:
        reasons.append(f"required-tilt spread below {rules['min_spread_deg']:g} degrees")
    still = info.get("still")
    if still is True:
        mad = _num(info.get("mad_median"))
        reasons.append(f"still picture (mad_median {mad:.2f} below 1.0)")
    elif still is None:
        reasons.append("no clip video for the still check")
    heading = _num(info.get("heading_err_deg"))
    max_head = rules["max_heading_err_deg"]
    if not math.isfinite(heading):
        reasons.append("heading error unavailable")
    elif heading > max_head:
        reasons.append(f"heading error {heading:.1f} deg above {max_head:g} deg")
    return reasons


def build_rows(records: list[dict], cfg: dict, part: str, path_arrays: dict,
               mad_map: dict, read_root: Path | None, motion_root: Path | None):
    """One row per version plus clip-level info and refused levels."""
    rows = []
    clip_info = {}
    refused = []
    series_cache = {}
    for rec in records:
        arrays = path_arrays.get(rec["path"])
        if arrays is None:
            raise KeyError(f"path {rec['path']!r} is not in {cfg['paths_npz']}")
        lean = np.asarray(arrays["lean_req"], float)
        tilt = np.asarray(arrays["tilt_req"], float)
        lean0 = np.where(np.isfinite(lean), lean, 0.0)
        frames, spread = _lean_spread_deg(lean)
        peak = float(np.nanmax(tilt)) if np.isfinite(tilt).any() else float("nan")
        tilt_group = path_level(arrays)
        key = (rec["model"], rec["tag"], rec["clip_id"])
        entry = mad_map.get(key)
        if isinstance(entry, dict):
            mad = entry.get("mad_median")
            moving = entry.get("moving_pair_fraction")
        else:
            mad = entry
            moving = None
        mad_num = _num(mad)
        still = None if mad is None else bool(math.isfinite(mad_num) and mad_num < 1.0)
        moving_num = _num(moving)
        if math.isfinite(moving_num):
            night3_still = bool(math.isfinite(mad_num) and mad_num < 1.0
                                and moving_num < 0.25)
        else:
            night3_still = still
        pose = orig_pose_for(rec, cfg, motion_root)
        heading, turn = heading_error(pose, arrays)
        rules = cfg["eligibility"]
        heading_ok = bool(math.isfinite(heading) and heading <= rules["max_heading_err_deg"])
        heading_over = bool(math.isfinite(heading) and heading > rules["max_heading_err_deg"])
        base_ok = bool(math.isfinite(frames) and frames >= rules["min_frames"]
                       and math.isfinite(spread) and spread >= rules["min_spread_deg"])
        night3_heading_ok = bool(math.isfinite(heading)
                                 and heading <= rules["max_heading_err_deg"])
        night3_correct = bool(base_ok and night3_still is False and night3_heading_ok)
        if part == "B":
            eligible = True
            correct = True
        else:
            eligible = bool(base_ok and still is False)
            correct = bool(eligible and heading_ok)
        path_nf = bool(cfg["path_not_followed_on"] and (still is True or heading_over))
        info = {
            "part": part, "model": rec["model"], "tag": rec["tag"], "path": rec["path"],
            "picture": rec.get("picture", ""), "clip_id": rec["clip_id"],
            "arm": rec["arm"], "frames": frames, "spread_deg": spread,
            "still": still, "night3_still": night3_still, "mad_median": mad,
            "moving_pair_fraction": moving, "heading_err_deg": heading,
            "commanded_turn_deg": turn, "eligible": eligible, "correct": correct,
            "night3_correct": night3_correct,
            "path_not_followed": path_nf, "required_tilt_deg": peak,
            "tilt_group": tilt_group,
        }
        info["reasons"] = [] if correct else _excluded_reasons(info, cfg)
        clip_info[(rec["model"], rec["tag"], rec["clip_id"])] = info
        levels = [str(x) for x in rec["levels"]]
        if part == "B":
            levels = [lv for lv in levels if lv == "zero_0"]
        for level in levels:
            if level == "orig":
                continue
            try:
                target_lean(lean0, level)
            except ValueError as exc:
                refused.append({"model": rec["model"], "tag": rec["tag"],
                                "clip_id": rec["clip_id"], "level": level,
                                "reason": str(exc)})
                continue
            size, kind = level_spec(level)
            reader, cam, fps = _read_version(read_root, motion_root, rec["model"],
                                             rec["tag"], rec["clip_id"], level)
            series_cache[(part, rec["model"], rec["tag"], rec["clip_id"], level)] = (
                reader, cam, fps)
            stats = version_statistics(reader, cam, lean, tilt)
            whole = reader.get("whole")
            s3ser = s3_series(whole, cam)
            delays = {
                "delay_camera": delay_s(lean0, cam, fps) if cam is not None else float("nan"),
                "delay_s3": delay_s(lean0, s3ser, fps) if s3ser is not None else float("nan"),
                "delay_reader": delay_s(lean0, whole, fps) if whole is not None else float("nan"),
            }
            if whole is not None:
                ro, po = offset_deg(lean0, whole)
            else:
                ro, po = float("nan"), float("nan")
            realized = realized_error_deg(lean, level)
            if kind in RATE_KINDS:
                share = 0.0 if kind == "zero" else (
                    100.0 * size / peak if math.isfinite(peak) and peak > 0 else float("nan"))
            else:
                share = (100.0 * realized / peak
                         if math.isfinite(realized) and math.isfinite(peak) and peak > 0
                         else float("nan"))
            old_ok = bool(score(lean, lean, tilt).get("eligible", False)) if part == "A" \
                else False
            row = {
                "part": part, "model": rec["model"], "tag": rec["tag"],
                "path": rec["path"], "picture": rec.get("picture", ""),
                "clip_id": rec["clip_id"], "clip": rec["clip_id"],
                "level": level, "size": float(size), "kind": kind, "arm": rec["arm"],
                "required_tilt_deg": peak, "tilt_group": tilt_group,
                "frames": frames, "spread_deg": spread, "still": still,
                "night3_still": night3_still, "mad_median": mad,
                "moving_pair_fraction": moving, "heading_err_deg": heading,
                "commanded_turn_deg": turn, "base_eligible": base_ok,
                "eligible": eligible, "correct": correct,
                "night3_correct": night3_correct, "old_eligible": old_ok,
                "path_not_followed": path_nf, "realized_error_deg": realized,
                "share_pct": share, "fps": fps, **stats, **delays,
                "offset_roll_deg": ro, "offset_pitch_deg": po,
            }
            rows.append(row)
    return rows, clip_info, refused, series_cache


def _annotate_verdicts(row: dict, cfg: dict) -> None:
    """Set the new check verdict and the comparison rules on one version row."""
    path_nf = bool(row.get("path_not_followed"))
    zero = row["kind"] == "zero" or _num(row.get("size")) == 0.0
    gain = _num(row.get("s3_gain_whole"))
    missing = not math.isfinite(gain)
    row["missing_reading"] = missing
    model = str(row["model"])

    def band(g: float, centre: float, width: float) -> str:
        if path_nf:
            return "path not followed"
        if not math.isfinite(g):
            return "fail" if zero else "pass"
        if not (math.isfinite(centre) and math.isfinite(width)):
            return "pass"
        return "fail" if abs(g - centre) > width else "pass"

    # claim: S3 gain member with optional late/offset members
    s3_lim = cfg["s3_limits"]
    centre = _num((s3_lim.get("centres") or {}).get(model))
    width = _num(s3_lim.get("width"))
    verdict = band(gain, centre, width)
    if not path_nf and verdict == "fail":
        row["s3_gain_member_fail"] = True
    else:
        row["s3_gain_member_fail"] = verdict == "fail"
    if cfg["late_on"] and not path_nf:
        stat = _num(row.get(cfg["late_statistic"]))
        lc = _num((cfg["late_limits"].get("centres") or {}).get(model))
        lw = _num(cfg["late_limits"].get("width"))
        if math.isfinite(stat) and math.isfinite(lc) and math.isfinite(lw) \
                and abs(stat - lc) > lw:
            verdict = "fail"
    if cfg["offset_on"] and not path_nf:
        olim = cfg["offset_limits"]
        for axis, key in (("roll", "offset_roll_deg"), ("pitch", "offset_pitch_deg")):
            lim = olim.get(axis) or {}
            oc = _num((lim.get("centres") or {}).get(model))
            ow = _num(lim.get("width"))
            val = _num(row.get(key))
            if math.isfinite(val) and math.isfinite(oc) and math.isfinite(ow) \
                    and abs(val - oc) > ow:
                verdict = "fail"
    row["new_verdict"] = verdict
    row["old_verdict"] = old_verdict(row)
    row["old_rejected"] = row["old_verdict"] == "fail"
    row["new_rejected"] = verdict == "fail"
    row["new_unsure"] = verdict == "unsure"
    row["path_not_followed_counted"] = verdict == "path not followed"

    vs = cfg["variants"]
    s0 = vs["s0"]
    s0_gain = _num(row.get("reader_gain_center"))
    if path_nf:
        s0_v = "path not followed"
    elif not math.isfinite(s0_gain):
        s0_v = "fail" if zero else "pass"
    else:
        s0_v = "fail" if (s0_gain < float(s0["lo"]) or s0_gain > float(s0["hi"])) else "pass"
    row["s0_verdict"] = s0_v

    va = vs["limits_a_alpha_0_025"]
    row["variant_a_verdict"] = band(gain, _num(va.get("centre")), _num(va.get("width")))
    vb = vs["limits_b_alpha_0_05"]
    vc = _num((vb.get("centres") or {}).get(model))
    vw = _num((vb.get("widths") or {}).get(model))
    row["variant_b_verdict"] = band(gain, vc, vw)

    # late member shown as a note only
    if cfg["late_role"] == "note" and cfg["late_limits"]:
        stat = _num(row.get(cfg["late_statistic"]))
        lc = _num((cfg["late_limits"].get("centres") or {}).get(model))
        lw = _num(cfg["late_limits"].get("width"))
        if path_nf:
            row["note_late_verdict"] = "path not followed"
        elif math.isfinite(stat) and math.isfinite(lc) and math.isfinite(lw):
            row["note_late_verdict"] = "fail" if abs(stat - lc) > lw else "pass"
        else:
            row["note_late_verdict"] = "pass"
    else:
        row["note_late_verdict"] = "pass"


def verdict_row(row: dict, cfg: dict) -> str:
    """Full frozen verdict for one version row: pass, fail, unsure or path not followed."""
    base = {"kind": "zero", "size": 0.0, "path_not_followed": False}
    base.update(row)
    _annotate_verdicts(base, cfg)
    return base["new_verdict"]


# ------------------------------------------------------------------ commanded errors
def add_command_stats(b_rows: list[dict], a_records: list[dict], path_arrays: dict,
                      series_cache: dict) -> None:
    """Fill the shown-change gains and outcome of each commanded-error version."""
    for row in b_rows:
        if row["part"] != "B":
            continue
        pair_info = row.get("_pair")
        arm = row["arm"]
        arrays = path_arrays[row["path"]]
        lean = np.asarray(arrays["lean_req"], float)
        tilt = np.asarray(arrays["tilt_req"], float)
        arm_lean = _command_lean(arrays, arm)
        cmd_diff = arm_lean[:len(lean)] - lean[:len(lean)]
        wrong = series_cache.get(("B", row["model"], row["tag"], row["clip_id"], "zero_0"))
        correct = series_cache.get(pair_info) if pair_info else None
        cam_gain = float("nan")
        reader_gain = float("nan")
        if wrong is not None and correct is not None:
            w_reader, w_cam, _ = wrong
            c_reader, c_cam, _ = correct
            w_whole, c_whole = w_reader.get("whole"), c_reader.get("whole")
            if w_cam is not None and c_cam is not None:
                n = min(len(w_cam), len(c_cam), len(cmd_diff))
                cam_gain = _shown_change(cmd_diff[:n], w_cam[:n] - c_cam[:n], tilt[:n])
            if w_whole is not None and c_whole is not None:
                n = min(len(w_whole), len(c_whole), len(cmd_diff))
                reader_gain = _shown_change(cmd_diff[:n], w_whole[:n] - c_whole[:n],
                                            tilt[:n])
        row["commanded_change_gain_cam"] = cam_gain
        row["commanded_change_gain_reader"] = reader_gain
        row["camera_shows_change"] = bool(math.isfinite(cam_gain) and cam_gain >= 0.5)
        row["reader_shows_change"] = bool(math.isfinite(reader_gain) and reader_gain >= 0.5)
        verdict = row["new_verdict"]
        if verdict == "fail":
            row["b_outcome"] = "caught"
        elif verdict == "path not followed":
            row["b_outcome"] = "path_not_followed"
        elif verdict == "unsure":
            row["b_outcome"] = "unsure"
        elif row["camera_shows_change"]:
            row["b_outcome"] = "missed_shown"
        else:
            row["b_outcome"] = "missed_ignored"


def summarise_b(b_rows: list[dict], cfg: dict) -> dict:
    arms = [a for a in ARMS if any(r["arm"] == a for r in b_rows)]
    for a in sorted({r["arm"] for r in b_rows}):
        if a not in arms:
            arms.append(a)
    models = [m for m in cfg["models"] if any(r["model"] == m for r in b_rows)]
    for m in sorted({r["model"] for r in b_rows}):
        if m not in models:
            models.append(m)
    out = {"rows": [], "missed_shown": [], "missed_ignored": [],
           "path_not_followed": [], "unsure": []}
    for arm in arms:
        for model in models + ["all"]:
            if model == "all":
                sub = [r for r in b_rows if r["arm"] == arm]
            else:
                sub = [r for r in b_rows if r["arm"] == arm and r["model"] == model]
            if not sub:
                continue
            # Path-not-followed clips are counted apart, not in the denominator.
            pnf = [r for r in sub if r["new_verdict"] == "path not followed"]
            sub = [r for r in sub if r["new_verdict"] != "path not followed"]
            n = len(sub)
            new_c = sum(r["new_verdict"] == "fail" for r in sub)
            new_u = sum(r["new_verdict"] == "unsure" for r in sub)
            old_c = sum(r["old_rejected"] for r in sub)
            missed = [r for r in sub if r["new_verdict"] == "pass"]
            shown = [r for r in missed if r["b_outcome"] == "missed_shown"]
            ignored = [r for r in missed if r["b_outcome"] == "missed_ignored"]
            cam = np.asarray([_num(r.get("commanded_change_gain_cam")) for r in sub])
            rd = np.asarray([_num(r.get("commanded_change_gain_reader")) for r in sub])
            out["rows"].append({
                "arm": arm, "model": model, "n": n,
                "old_caught": old_c, "new_caught": new_c,
                "new_rate": (new_c / n) if n else None,
                "new_unsure": new_u, "new_path_not_followed": len(pnf),
                "missed": len(missed), "missed_shown": len(shown),
                "missed_ignored": len(ignored),
                "camera_gain_median": float(np.nanmedian(cam)) if np.isfinite(cam).any() else None,
                "reader_gain_median": float(np.nanmedian(rd)) if np.isfinite(rd).any() else None,
                "missed_shown_ids": [r["clip_id"] for r in shown],
                "missed_ignored_ids": [r["clip_id"] for r in ignored],
                "path_nf_ids": [r["clip_id"] for r in pnf],
            })
    out["missed_shown"] = [r["clip_id"] for r in b_rows if r["b_outcome"] == "missed_shown"]
    out["missed_ignored"] = [r["clip_id"] for r in b_rows if r["b_outcome"] == "missed_ignored"]
    out["path_not_followed"] = [r["clip_id"] for r in b_rows
                                if r["b_outcome"] == "path_not_followed"]
    out["unsure"] = [r["clip_id"] for r in b_rows if r["b_outcome"] == "unsure"]
    return out


# ------------------------------------------------------------------ tables
def _subset_rows(rows: list[dict], name: str) -> list[dict]:
    if name == "all":
        return list(rows)
    if name in ("solarwm", "sana", "sana_wm", "other"):
        return [r for r in rows if str(r["model"]) == name]
    return [r for r in rows if r["tilt_group"] == name]


def _with_correct_copy(rows: list[dict]) -> list[dict]:
    # bootstrap_metrics keys its zero block on correct; the subset is already the population
    return [{**r, "correct": True} for r in rows]



def table_for(rows: list[dict], verdict_key: str, sizes: list[float],
              cfg: dict) -> dict:
    """Path-bootstrap table for one check and one subset of rate rows."""
    rate_all = [r for r in rows if r.get("kind") in RATE_KINDS]
    if not rate_all:
        return {"empty": True, "sizes": sizes}
    # Path-not-followed clips are counted apart, never in the denominator of caught.
    rate = [r for r in rate_all if str(r.get(verdict_key, "pass")) != "path not followed"]
    if not rate:
        return {"empty": True, "sizes": sizes,
                "path_not_followed": sum(1 for r in rate_all
                                         if str(r.get(verdict_key)) == "path not followed")}
    verdicts = [str(r.get(verdict_key, "pass")) for r in rate]
    boot = bootstrap_metrics(_with_correct_copy(rate), verdicts,
                             cfg["bootstrap_draws"], cfg["seed"])
    cells = []
    by_size = {float(c["size"]): c for c in boot.get("by_size", [])}
    for s in sizes:
        c = by_size.get(float(s))
        n = c["n"] if c else 0
        caught = c["caught"] if c else 0
        unsure = c["unsure"] if c else 0
        pnf = sum(1 for r in rate_all if r["kind"] in RATE_KINDS
                  and abs(_num(r["size"]) - float(s)) < 1e-9
                  and r.get(verdict_key) == "path not followed")
        cells.append({"size": float(s), "n": n, "caught": caught, "unsure": unsure,
                      "path_not_followed": pnf,
                      "rate": (caught / n) if n else None,
                      "lo": c.get("lo") if c else None,
                      "hi": c.get("hi") if c else None})
    z = boot.get("zero", {})
    bin_rows = []
    for cell in boot.get("by_share", []):
        lo_edge, hi_edge = cell["lo"], cell["hi"]
        pnf = sum(1 for r in rate_all if r.get("kind") in RATE_KINDS
                  and math.isfinite(check_share_pct(r))
                  and lo_edge <= check_share_pct(r) < hi_edge
                  and r.get(verdict_key) == "path not followed")
        bin_rows.append({"lo": lo_edge, "hi": hi_edge, "mean_share": cell["mean_share"],
                         "n": cell["n"], "caught": cell["caught"],
                         "unsure": cell["unsure"], "path_not_followed": pnf,
                         "rate": cell["rate"], "lo_ci": cell.get("ci_lo"),
                         "hi_ci": cell.get("ci_hi")})
    return {
        "empty": False, "sizes": sizes,
        "zero": {"n": z.get("n", 0), "caught": z.get("caught", 0),
                 "unsure": z.get("unsure", 0), "rate": z.get("rate"),
                 "lo": z.get("lo"), "hi": z.get("hi"),
                 "path_not_followed": sum(1 for r in rate_all if r["kind"] == "zero"
                                          and r.get(verdict_key) == "path not followed")},
        "path_not_followed": sum(1 for r in rate_all
                                 if r.get(verdict_key) == "path not followed"),
        "cells": cells, "by_share": bin_rows,
        "smallest_size": boot.get("smallest_size_deg", {}),
        "smallest_share": boot.get("smallest_share", {}),
    }


def _rate_rows(rows: list[dict], correct: bool = True) -> list[dict]:
    main = [r for r in rows if r.get("part", "A") == "A" and r.get("kind") in RATE_KINDS]
    if correct:
        return [r for r in main if r.get("correct") is True]
    return [r for r in main if r.get("eligible") is True]


def _table_sizes(cfg: dict, rows: list[dict]) -> list[float]:
    present = {float(r["size"]) for r in rows
               if r.get("kind") in RATE_KINDS and math.isfinite(_num(r.get("size")))}
    return sorted(set(cfg["sizes"]) | present)


def build_a_tables(rows: list[dict], cfg: dict) -> dict:
    """Tables for correct flights, all eligible clips, by group and model."""
    correct_all = _rate_rows(rows, True)
    eligible_all = _rate_rows(rows, False)
    sizes = _table_sizes(cfg, correct_all + eligible_all)
    out = {"sizes": sizes, "populations": {}}
    for pop_name, pop in (("correct", correct_all), ("eligible", eligible_all)):
        subsets = {}
        names = list(TILT_ROWS) + [m for m in cfg["models"]]
        for name in names:
            sub = _subset_rows(pop, name)
            if not sub:
                continue
            entry = {}
            for check in ("new", "old"):
                entry[check] = table_for(sub, f"{check}_verdict", sizes, cfg)
            subsets[name] = entry
        out["populations"][pop_name] = subsets
    # too little and too much apart, correct flights
    by_kind = {}
    for kind in ("little", "much"):
        paths = {r["path"] for r in correct_all if r["kind"] == kind}
        sub_all = [r for r in correct_all if r["kind"] in ("zero", kind)
                   and r["path"] in paths]
        subsets = {}
        for name in list(TILT_ROWS):
            sub = _subset_rows(sub_all, name)
            if not sub:
                continue
            subsets[name] = {check: table_for(sub, f"{check}_verdict", sizes, cfg)
                             for check in ("new", "old")}
        by_kind[kind] = {"subsets": subsets,
                         "n": len({(r["model"], r["clip_id"], r["kind"], r["size"])
                                   for r in sub_all if r["kind"] == kind})}
    out["by_kind"] = by_kind
    # variants shown, not the claim, on all correct flights
    var_rows = {}
    for check, key in (("old", "old_verdict"), ("s0", "s0_verdict"),
                       ("variant_b", "variant_b_verdict"),
                       ("variant_a", "variant_a_verdict"), ("new", "new_verdict")):
        var_rows[check] = table_for(correct_all, key, sizes, cfg)
    out["variants"] = var_rows
    return out


def build_late_offset_tables(rows: list[dict], cfg: dict) -> dict:
    """Late levels and constant offset levels apart, degrees and share."""
    out = {"late": [], "offset": []}
    for label, kinds in (("late", ("late",)),
                         ("offset", ("constp", "constr"))):
        sub = [r for r in rows if r.get("part", "A") == "A"
               and r.get("kind") in kinds and r.get("eligible") is True]
        if not sub:
            continue
        models = cfg["models"] + ["all"]
        for model in models:
            mrows = sub if model == "all" else [r for r in sub if r["model"] == model]
            if not mrows:
                continue
            for grp in ("gentle", "medium", "steep", "all"):
                all_grows = mrows if grp == "all" else [r for r in mrows
                                                        if r["tilt_group"] == grp]
                if not all_grows:
                    continue
                # Path-not-followed clips are counted apart, not in the denominator.
                grows = [r for r in all_grows
                         if r["new_verdict"] != "path not followed"]
                degs = np.asarray([_num(r.get("realized_error_deg")) for r in grows],
                                  dtype=float)
                shs = np.asarray([_num(r.get("share_pct")) for r in grows], dtype=float)
                n = len(grows)
                out[label].append({
                    "model": model, "group": grp, "n": n,
                    "mean_deg": float(np.nanmean(degs)) if np.isfinite(degs).any() else None,
                    "median_deg": float(np.nanmedian(degs)) if np.isfinite(degs).any() else None,
                    "mean_share": float(np.nanmean(shs)) if np.isfinite(shs).any() else None,
                    "new_caught": sum(r["new_verdict"] == "fail" for r in grows),
                    "old_caught": sum(r["old_rejected"] for r in grows),
                    "note_late_caught": sum(r.get("note_late_verdict") == "fail"
                                            for r in grows),
                    "path_not_followed": sum(r["new_verdict"] == "path not followed"
                                             for r in all_grows),
                    "unsure": sum(r["new_verdict"] == "unsure" for r in grows),
                })
    return out


def _group_detection(rows: list[dict], cfg: dict) -> list[dict]:
    """Shared-error draws of paths per model and group size with frozen limits."""
    correct = [r for r in rows if r.get("part", "A") == "A"
               and r["kind"] in RATE_KINDS and r.get("correct") is True]
    out = []
    for mi, model in enumerate(cfg["models"]):
        mrows = [r for r in correct if r["model"] == model]
        if not mrows:
            continue
        centre = _num((cfg["s3_limits"].get("centres") or {}).get(model))
        classes = _group_classes(mrows, model)
        limits = cfg["group_limits"].get(model, {})
        for gi, n in enumerate(cfg["groups"]):
            if n not in limits:
                continue
            lim = float(limits[n])
            for ci, cls in enumerate(classes):
                paths = sorted(cls["paths"])
                if not paths:
                    continue
                rng = np.random.default_rng(cfg["seed"] + 100000 * mi + 1000 * gi + ci)
                sums = np.asarray([float(np.sum(cls["paths"][p])) for p in paths])
                cnts = np.asarray([float(len(cls["paths"][p])) for p in paths])
                idx = rng.integers(0, len(paths), size=(cfg["group_draws"], int(n)))
                numer = (sums[idx] - centre * cnts[idx]).sum(axis=1)
                denom = cnts[idx].sum(axis=1)
                means = np.where(denom > 0, numer / np.where(denom > 0, denom, 1.0), np.nan)
                ok = np.isfinite(means)
                caught = int(np.sum(np.abs(means[ok]) > lim)) if ok.any() else 0
                valid = int(ok.sum())
                out.append({
                    "model": model, "group_size": int(n), "limit": lim,
                    "measure": cls["measure"], "kind": cls["kind"],
                    "size": cls["size"], "share_bin": cls["bin"],
                    "mean_share": cls["mean_share"],
                    "n_draws": valid, "caught": caught,
                    "caught_share": caught / valid if valid else None,
                })
    return out


def dev_group_false_alarm(rows: list[dict], cfg: dict, draws: int = 2000) -> list[dict]:
    """Held-out false alarm on development paths for the frozen group limits."""
    correct = [r for r in rows if r.get("part", "A") == "A"
               and r["kind"] == "zero" and r.get("correct") is True]
    out = []
    for mi, model in enumerate(cfg["models"]):
        by_path: dict[str, list[float]] = {}
        for r in correct:
            if str(r["model"]) != model:
                continue
            g = _num(r.get("s3_gain_whole"))
            if math.isfinite(g):
                by_path.setdefault(str(r["path"]), []).append(g)
        paths = sorted(by_path)
        limits = cfg["group_limits"].get(model, {})
        if len(paths) < 4:
            continue
        for gi, n in enumerate(cfg["groups"]):
            if n not in limits:
                continue
            lim = float(limits[n])
            rng = np.random.default_rng(cfg["seed"] + 50000 * (mi + 1) + 100 * int(n))
            flagged = 0
            valid = 0
            half = len(paths) // 2
            for _ in range(draws):
                perm = rng.permutation(len(paths))
                fitp = [paths[i] for i in perm[:half]]
                drawp = [paths[i] for i in perm[half:]]
                fit_gains = [g for p in fitp for g in by_path[p]]
                if not fit_gains:
                    continue
                centre = float(np.median(fit_gains))
                idx = rng.integers(0, len(drawp), size=int(n))
                vals = [g for i in idx for g in by_path[drawp[i]]]
                if not vals:
                    continue
                valid += 1
                if abs(float(np.mean(vals)) - centre) > lim:
                    flagged += 1
            out.append({"model": model, "group_size": int(n), "limit": lim,
                        "draws": valid, "flagged": flagged,
                        "false_alarm": flagged / valid if valid else None})
    return out


# ------------------------------------------------------------------ rehearsal data
def load_rehearsal_rows(cfg: dict) -> tuple[list[dict], list[dict]]:
    """Development rows (jobs dev, testA, testA43) with delays and offsets filled in."""
    rows = _load_dev_rows()
    reh = cfg.get("rehearsal") or {}
    paths_t13 = load_path_arrays(reh.get("paths_npz", ROOT / "results/t13/paths.npz"))
    paths_t12 = load_path_arrays(ROOT / "results/t12/paths.npz")
    read_roots = reh.get("read_root") or {}
    motion_roots = reh.get("motion_root") or {}
    for r in rows:
        paths = paths_t12 if str(r.get("job")) == "dev" else paths_t13
        lean = np.asarray(paths[r["path"]]["lean_req"], float)
        lean0 = np.where(np.isfinite(lean), lean, 0.0)
        r["part"] = "A"
        r["share_pct"] = 0.0 if r["kind"] == "zero" else (
            100.0 * _num(r["size"]) / _num(r["required_tilt_deg"])
            if math.isfinite(_num(r["required_tilt_deg"]))
            and _num(r["required_tilt_deg"]) > 0 else float("nan"))
        r["realized_error_deg"] = realized_error_deg(lean, r["level"]) \
            if r["kind"] not in ("orig",) else float("nan")
        if r["kind"] == "zero":
            r["share_pct"] = 0.0
        r["note_late_verdict"] = "pass"
        r["s0_verdict"] = "pass"
        rules = cfg["eligibility"]
        night3_still = bool(r.get("night3_still", r.get("still")))
        frames = _num(r.get("frames"))
        spread = _num(r.get("spread_deg"))
        heading = _num(r.get("heading_err_deg"))
        r["night3_still"] = night3_still
        r["night3_correct"] = bool(
            frames >= rules["min_frames"] and math.isfinite(spread)
            and spread >= rules["min_spread_deg"] and not night3_still
            and math.isfinite(heading) and heading <= rules["max_heading_err_deg"])
        r["variant_a_verdict"] = "pass"
        r["variant_b_verdict"] = "pass"
        r["new_verdict"] = "pass"
        r["old_verdict"] = "pass"
        r["delay_camera"] = r["delay_s3"] = r["delay_reader"] = float("nan")
        r["offset_roll_deg"] = r["offset_pitch_deg"] = float("nan")
        if r["kind"] in ("late", "constp", "constr"):
            job = str(r.get("job", ""))
            reader, cam, fps = _read_version(read_roots.get(job), motion_roots.get(job),
                                             r["model"], r.get("tag", ""),
                                             r["clip_id"], r["level"])
            whole = reader.get("whole")
            s3ser = s3_series(whole, cam)
            r["fps"] = fps
            r["delay_camera"] = delay_s(lean0, cam, fps) if cam is not None else float("nan")
            r["delay_s3"] = delay_s(lean0, s3ser, fps) if s3ser is not None else float("nan")
            r["delay_reader"] = delay_s(lean0, whole, fps) if whole is not None else float("nan")
            ro, po = offset_deg(lean0, whole) if whole is not None else (float("nan"),
                                                                        float("nan"))
            r["offset_roll_deg"] = ro
            r["offset_pitch_deg"] = po
            realized = realized_error_deg(lean, r["level"])
            r["realized_error_deg"] = realized
            peak = _num(r["required_tilt_deg"])
            r["share_pct"] = (100.0 * realized / peak
                              if math.isfinite(realized) and math.isfinite(peak)
                              and peak > 0 else float("nan"))
    refused: list[dict] = []
    return rows, refused


# ------------------------------------------------------------------ evaluation
def evaluate(rows: list[dict], cfg: dict, clip_info: dict, refused: list[dict],
             mode: str, b_summary: dict, b_rows: list[dict],
             all_rows: list[dict] | None = None) -> dict:
    main_rows = [r for r in rows if r.get("part", "A") == "A"]
    rows = main_rows
    rate_rows = [r for r in main_rows if r.get("kind") in RATE_KINDS]
    missing = [r for r in rate_rows if r.get("missing_reading")]
    reader_missing = [r for r in rate_rows if not math.isfinite(_num(r.get("reader_gain_whole")))]
    camera_missing = [r for r in rate_rows if not math.isfinite(_num(r.get("camera_gain")))]
    excluded = []
    if clip_info:
        for info in clip_info.values():
            if info["part"] == "A" and not info["correct"]:
                excluded.append({"model": info["model"], "tag": info["tag"],
                                 "path": info["path"], "clip_id": info["clip_id"],
                                 "reasons": info["reasons"]})
    elif mode == "rehearsal":
        seen = {}
        for r in rows:
            key = (r["model"], r["tag"], r["clip_id"])
            if key in seen or r.get("correct") is True:
                continue
            reasons = _excluded_reasons(r, cfg)
            seen[key] = {"model": r["model"], "tag": r["tag"], "path": r["path"],
                         "clip_id": r["clip_id"], "reasons": reasons}
        excluded = list(seen.values())
    excluded.sort(key=lambda x: (x["model"], x["path"], x["clip_id"]))
    counts = {
        "correct": len({(r["model"], r["tag"], r["clip_id"]) for r in rate_rows
                        if r.get("correct") is True}),
        "correct_solarwm": len({(r["tag"], r["clip_id"]) for r in rate_rows
                                if r.get("correct") is True and r["model"] == "solarwm"}),
        "correct_sana": len({(r["tag"], r["clip_id"]) for r in rate_rows
                             if r.get("correct") is True and r["model"] == "sana"}),
        "eligible": len({(r["model"], r["tag"], r["clip_id"]) for r in rate_rows
                         if r.get("eligible") is True}),
        "path_not_followed": len({(r["model"], r["tag"], r["clip_id"]) for r in rate_rows
                                  if r.get("path_not_followed") is True}),
    }
    night3 = _old_night3_set_tables(main_rows, cfg)
    summary = {
        "mode": mode,
        "counts": counts,
        "missing_readings": {
            "versions": len(rate_rows), "missing": len(missing),
            "reader_missing": len(reader_missing),
            "camera_missing": len(camera_missing),
        },
        "refused": refused,
        "excluded": excluded,
        "A": build_a_tables(main_rows, cfg),
        "old_night3_correct": night3,
        "late_offset": build_late_offset_tables(main_rows, cfg),
        "B": b_summary,
        "groups": _group_detection(main_rows, cfg),
        "second_seed": build_second_seed(all_rows if all_rows is not None else main_rows,
                                         cfg, mode),
        "config": cfg,
    }
    if mode == "rehearsal":
        summary["dev_group_false_alarm"] = dev_group_false_alarm(rows, cfg)
        summary["rehearsal_check"] = rehearsal_crosscheck(rows, cfg)
    return summary


def _old_night3_set_tables(rows: list[dict], cfg: dict) -> dict:
    """Old S3 on night 3's own correct set, only when that set differs from amendment 1."""
    rate = [r for r in rows if r.get("part", "A") == "A" and r.get("kind") in RATE_KINDS]
    key = lambda r: (str(r["model"]), str(r["tag"]), str(r["clip_id"]))
    new_clips = {key(r) for r in rate if r.get("correct") is True}
    night3_clips = {key(r) for r in rate if r.get("night3_correct") is True}
    if new_clips == night3_clips:
        return {"differs": False}
    night3_rows = []
    for r in rate:
        if r.get("night3_correct") is not True:
            continue
        rr = dict(r)
        rr["path_not_followed"] = False
        rr["old_night3_verdict"] = old_verdict(rr)
        night3_rows.append(rr)
    sizes = _table_sizes(cfg, night3_rows)
    return {
        "differs": True,
        "only_new_correct": sorted("__".join(x) for x in (new_clips - night3_clips)),
        "only_night3_correct": sorted("__".join(x) for x in (night3_clips - new_clips)),
        "n_night3_correct": len(night3_clips),
        "table": table_for(night3_rows, "old_night3_verdict", sizes, cfg),
    }


def build_second_seed(rows: list[dict], cfg: dict, mode: str) -> dict:
    if mode == "rehearsal":
        sub = [r for r in rows if r.get("job") == "testA43" and r.get("level") == "zero_0"]
    else:
        sub = [r for r in rows if r.get("part") == "second_seed"
               and r.get("level") == "zero_0"]
    if not sub:
        return {"available": False, "reason": "no second-seed clips present"}
    sub_correct = [r for r in sub if r.get("correct") is True]
    out = {"available": True, "rows": []}
    for model in ["solarwm", "sana", "all"]:
        msub = sub_correct if model == "all" else [r for r in sub_correct
                                                   if r["model"] == model]
        if not msub:
            continue
        for grp in ("gentle", "medium", "steep", "all"):
            gsub = msub if grp == "all" else [r for r in msub if r["tilt_group"] == grp]
            if not gsub:
                continue
            n = len(gsub)
            out["rows"].append({
                "model": model, "group": grp, "n": n,
                "old_rejected": sum(r.get("old_rejected") for r in gsub),
                "new_rejected": sum(r.get("new_verdict") == "fail" for r in gsub),
                "unsure": sum(r.get("new_verdict") == "unsure" for r in gsub),
                "path_not_followed": sum(r.get("new_verdict") == "path not followed"
                                         for r in gsub),
            })
    return out


def rehearsal_crosscheck(rows: list[dict], cfg: dict) -> dict:
    """In-sample frozen limits and held-out-by-path numbers on the development rows."""
    rate = [r for r in rows if r.get("part", "A") == "A"
            and r.get("kind") in RATE_KINDS]
    correct = [r for r in rate if r.get("correct") is True]
    s3 = cfg["s3_limits"]
    variant = str(s3.get("variant", "c"))
    alpha = float(s3.get("alpha", 0.025))
    vs = held_out_verdicts(rate, variant, alpha, "none", False, False)
    vs_correct = [v for r, v in zip(rate, vs) if r.get("correct") is True]
    met = choice_metrics(correct, vs_correct)
    held_out = {
        "n_correct": met["n_correct"], "rejected": met["rejected"],
        "rejected_rate": met["rejected_rate"], "unsure": met["unsure"],
        "unsure_rate": met["unsure_rate"],
        "smallest_share": met["smallest_share"],
        "smallest_size_deg": met["smallest_size_deg"],
    }
    sizes = _table_sizes(cfg, correct)
    ins = {s: [0, 0] for s in sizes}
    for r in correct:
        s = float(r["size"])
        ins.setdefault(s, [0, 0])
        ins[s][1] += 1
        if r.get("new_verdict") == "fail":
            ins[s][0] += 1
    test_a = [r for r in rate if r.get("tag") == "testA" and r.get("correct") is True]
    old_t = [r.get("old_verdict", old_verdict(r)) for r in test_a]
    zero_a = [i for i, r in enumerate(test_a) if r["kind"] == "zero"]
    ten_a = [i for i, r in enumerate(test_a) if r["kind"] in ("little", "much")
             and abs(_num(r["size"]) - 10.0) < 1e-9]
    return {
        "in_sample": {str(k): {"caught": v[0], "n": v[1]} for k, v in sorted(ins.items())},
        "held_out": held_out,
        "old_testA_zero": (sum(old_t[i] == "fail" for i in zero_a), len(zero_a)),
        "old_testA_10": (sum(old_t[i] == "fail" for i in ten_a), len(ten_a)),
    }


# ------------------------------------------------------------------ reading rules
def reading_statements(summary: dict, cfg: dict) -> dict:
    """Evaluate the yaml reading rules on the main numbers."""
    a = summary["A"]
    correct_all = a["populations"].get("correct", {}).get("all")
    st = _group_statement(summary.get("groups") or [], cfg)
    if not correct_all:
        return {"abstract": ["No correct flights in this run."], "statements": [],
                "several_clips": st, "commanded_misses": {}}
    new = correct_all["new"]
    old = correct_all["old"]
    new_rate = (new["zero"]["caught"] / new["zero"]["n"]) if new["zero"]["n"] else float("nan")
    old_rate = (old["zero"]["caught"] / old["zero"]["n"]) if old["zero"]["n"] else float("nan")
    new_share = new["smallest_share"].get("value")
    old_share = old["smallest_share"].get("value")
    rules = cfg["reading_rules"]
    tol = float(rules.get("thresholds", {}).get("about_same_relative", 0.10))
    statements = []
    abstract = []
    # several clips statement
    if st["holds"]:
        abstract.append("Recommended use: compare two models with several clips. "
                        "Five paths catch a shared error of 5 degrees or less in at least "
                        "80% of draws.")
    note_small = str(rules.get("small_sample",
                               "24 correct clips per model cannot prove a 5% rate."))
    new_rej = int(new["zero"]["caught"])
    old_rej = int(old["zero"]["caught"])
    n_correct = int(new["zero"]["n"])
    if new_rate > 0.10:
        head = ("Wrong rejections over 10%: the limits do not carry over to new pictures. "
                "Recommend the check for comparing models with several clips, not single videos.")
        statements.append(head)
        abstract.append(head)
    else:
        improved = False
        clearly_less = False
        if new_share is not None and old_share is not None:
            base = max(abs(old_share), 1e-9)
            improved = new_share < old_share - tol * base
            clearly_less = new_share > old_share + tol * base
        elif old_share is None and new_share is not None:
            improved = True
        elif new_share is None and old_share is not None:
            clearly_less = True
        if clearly_less:
            if new_rej < old_rej:
                lead = "Lower wrong rejections"
            elif new_rej > old_rej:
                lead = "More wrong rejections"
            else:
                lead = "Same wrong rejections"
            text = (f"{lead}, but errors caught clearly less than the old check: "
                    f"new rejects {new_rej} of {n_correct} correct flights "
                    f"and reaches 80% at {_fmt_share(new_share)}; old rejects "
                    f"{old_rej} of {n_correct} and reaches 80% at {_fmt_share(old_share)}.")
            statements.append(text)
            abstract.append(text)
        elif improved:
            text = (f"Improved: wrong rejections {new_rej} of {n_correct} "
                    f"(old {old_rej} of {n_correct}), and 80% caught at "
                    f"{_fmt_share(new_share)} (old {_fmt_share(old_share)}).")
            statements.append(text)
            abstract.append(text)
        else:
            if new_rej < old_rej:
                lead = "Fewer wrong rejections at the same sensitivity"
            elif new_rej > old_rej:
                lead = "Wrong rejections at most 10% with errors caught about the same"
            else:
                lead = "Same wrong rejections at the same sensitivity"
            text = (f"{lead}: new rejects {new_rej} of {n_correct} correct flights "
                    f"(old {old_rej} of {n_correct}), 80% caught at "
                    f"{_fmt_share(new_share)} (old {_fmt_share(old_share)}).")
            statements.append(text)
            abstract.append(text)
    # commanded errors under 90%
    b = summary["B"]
    misses = {}
    for row in b["rows"]:
        if row["model"] == "all" and row["arm"] in ("none", "mirrored"):
            rate = row["new_caught"] / row["n"] if row["n"] else 0.0
            if rate < 0.90:
                misses[row["arm"]] = {"caught": row["new_caught"], "n": row["n"],
                                      "missed_shown": row["missed_shown_ids"],
                                      "missed_ignored": row["missed_ignored_ids"],
                                      "path_not_followed": row["path_nf_ids"]}
    if misses:
        text = "Commanded errors: none or mirrored caught under 90%."
        statements.append(text)
        for arm, m in misses.items():
            statements.append(f"- {arm}: {m['caught']} of {m['n']} caught; real misses "
                              f"{', '.join(m['missed_shown']) or 'none'}; ignored "
                              f"{', '.join(m['missed_ignored']) or 'none'}; path not "
                              f"followed {', '.join(m['path_not_followed']) or 'none'}.")
    else:
        statements.append("Commanded errors: none and mirrored caught in at least 90%.")
    statements.append(note_small)
    return {"abstract": abstract or [statements[0]], "statements": statements,
            "several_clips": st, "commanded_misses": misses}


def _fmt_share(v) -> str:
    return "over 100%" if v is None else f"{v:.1f}%"


def _group_statement(groups: list[dict], cfg: dict) -> dict:
    target = 5
    checks = []
    for g in groups:
        if g["group_size"] != target or g["measure"] != "size":
            continue
        if g["kind"] not in ("little", "much"):
            continue
        if g["size"] is not None and float(g["size"]) <= 5.0:
            checks.append({"model": g["model"], "kind": g["kind"], "size": g["size"],
                           "caught": g["caught"], "n": g["n_draws"],
                           "share": g["caught_share"]})
    if not checks:
        return {"holds": False, "reason": "no 5-path shared-error draws", "checks": []}
    holds = all(c["share"] is not None and c["share"] >= 0.80 for c in checks)
    return {"holds": bool(holds), "checks": checks,
            "statement": "5 paths catch a shared error of 5 degrees or less in at least "
                         "80% of draws."}


# ------------------------------------------------------------------ report
def _rate_cell(cell: dict, ci: bool = True) -> str:
    n = cell.get("n", 0)
    if not n:
        return "—"
    text = f"{cell['caught']}/{n}"
    if ci and cell.get("lo") is not None and cell.get("hi") is not None:
        text += f" ({100.0 * cell['lo']:.0f}-{100.0 * cell['hi']:.0f}%)"
    return text


def _size_text(d: dict) -> str:
    val = d.get("value")
    if val is None:
        return "over 10"
    text = f"{val:.1f}"
    if d.get("lo") is not None and d.get("hi") is not None:
        text += f" [{d['lo']:.1f}, {d['hi']:.1f}]"
    return text


def _share_text(d: dict) -> str:
    val = d.get("value")
    if val is None:
        return "over 100%"
    text = f"{val:.1f}%"
    if d.get("lo") is not None and d.get("hi") is not None:
        text += f" [{d['lo']:.1f}, {d['hi']:.1f}]"
    return text



def _table_a_lines(pop: dict, sizes: list[float], title: str) -> list[str]:
    lines = [f"| {title} | Check | Wrong rejections at 0 deg | Unsure at 0 deg | "
             "Path not followed | Smallest size at 80% (deg) | "
             + " | ".join(f"{s:g} deg" for s in sizes) + " |",
             "|---|---|---|---|---|---|" + "---|" * len(sizes)]
    for key in list(TILT_ROWS) + [k for k in pop if k not in TILT_ROWS]:
        entry = pop.get(key)
        if not entry:
            continue
        for check in ("new", "old"):
            t = entry.get(check)
            if not t or t.get("empty"):
                continue
            z = t["zero"]
            cells = [_rate_cell(c) for c in t["cells"]]
            lines.append(
                f"| {key} | {CHECK_LABELS[check]} | "
                f"{_rate_cell({'n': z['n'], 'caught': z['caught'], 'lo': z['lo'], 'hi': z['hi']})} | "
                f"{z['unsure']}/{z['n']} | {z['path_not_followed']} | "
                f"{_size_text(t['smallest_size'])} | "
                + " | ".join(cells) + " |")
    return lines


def _table_share_a_lines(pop: dict, cfg: dict, title: str) -> list[str]:
    edges = cfg["share_edges"]
    labels = []
    for lo_e, hi_e in zip(edges, edges[1:]):
        labels.append(f"{lo_e:g}+%" if math.isinf(hi_e) else f"{lo_e:g}-{hi_e:g}%")
    lines = [f"| {title} | Check | Wrong rejections at 0 deg | Unsure at 0 deg | "
             "Path not followed | Smallest share at 80% | "
             + " | ".join(labels) + " |",
             "|---|---|---|---|---|---|" + "---|" * len(labels)]
    names = list(TILT_ROWS) + [k for k in pop if k not in TILT_ROWS]
    for key in names:
        entry = pop.get(key)
        if not entry:
            continue
        for check in ("new", "old"):
            t = entry.get(check)
            if not t or t.get("empty"):
                continue
            z = t["zero"]
            by_bin = {(b["lo"], b["hi"]): b for b in t.get("by_share", [])}
            cells = []
            for lo_e, hi_e in zip(edges, edges[1:]):
                b = by_bin.get((lo_e, hi_e))
                if not b or not b["n"]:
                    cells.append("—")
                else:
                    cells.append(_rate_cell({"n": b["n"], "caught": b["caught"],
                                             "lo": b["lo_ci"], "hi": b["hi_ci"]}))
            lines.append(
                f"| {key} | {CHECK_LABELS[check]} | "
                f"{_rate_cell({'n': z['n'], 'caught': z['caught'], 'lo': z['lo'], 'hi': z['hi']})} | "
                f"{z['unsure']}/{z['n']} | {z['path_not_followed']} | "
                f"{_share_text(t['smallest_share'])} | " + " | ".join(cells) + " |")
    return lines



def _late_offset_lines(rows: list[dict], title: str, note_col: bool = False) -> list[str]:
    if not rows:
        return []
    head = ("| Model | Group | n | Mean error (deg) | Median error (deg) | "
            "Mean share | New caught | Old caught | Path not followed | Unsure"
            + (" | Note late caught" if note_col else "") + " |")
    lines = [f"### {title}", "", head,
             "|---|---|---|---|---|---|---|---|---|---|" + ("---|" if note_col else "")]
    for r in rows:
        mean_deg = "—" if r["mean_deg"] is None else f"{r['mean_deg']:.2f}"
        med_deg = "—" if r["median_deg"] is None else f"{r['median_deg']:.2f}"
        share = "—" if r["mean_share"] is None else f"{r['mean_share']:.1f}%"
        extra = f" | {r['note_late_caught']}/{r['n']}" if note_col else ""
        lines.append(
            f"| {r['model']} | {r['group']} | {r['n']} | {mean_deg} | {med_deg} | "
            f"{share} | {r['new_caught']}/{r['n']} | {r['old_caught']}/{r['n']} | "
            f"{r['path_not_followed']} | {r['unsure']}{extra} |")
    return lines


def render_report(summary: dict, cfg: dict) -> str:
    a = summary["A"]
    sizes = a["sizes"]
    rs = summary["reading"]
    lines = ["# T14 test results", "",
             f"Mode: {summary['mode']}. Frozen rule: S3 gain with limits variant (c), "
             f"alpha {_num(cfg['s3_limits'].get('alpha')):g}, reader input whole; "
             f"centres per model and one shared width. Sizes: "
             + ", ".join(f"{s:g}" for s in sizes) + " degrees; share bins: "
             + ", ".join(f"{s:g}" for s in cfg["share_edges"][:-1]) + " and above; group sizes: "
             + ", ".join(str(g) for g in cfg["groups"]) + ".", ""]
    lines += ["Recommended reading rules (evaluated below):", ""]
    for text in rs["abstract"]:
        lines.append(f"- {text}")
    lines.append("")
    lines += ["Correct flights: at least 24 frames, at least 2 degrees of required-tilt "
              "spread, not a still picture by the new rule (mad_median below 1.0), and heading "
              "error at most 15 degrees on the untouched clip. Eligible clips use the same "
              "conditions without the heading check. A clip with heading error over 15 degrees "
              "or a still picture gets the outcome path not followed; it is counted apart and "
              "is never a wrong rejection or a catch. Cells are caught / total; intervals are "
              f"95% from {cfg['bootstrap_draws']} resamples of paths (seed {cfg['seed']}).", ""]
    c = summary["counts"]
    lines += [f"Correct flights: {c['correct']} clips ({c['correct_solarwm']} solarwm, "
              f"{c['correct_sana']} sana); eligible clips: {c['eligible']}; path not followed "
              f"clips: {c['path_not_followed']}.", ""]
    mr = summary["missing_readings"]
    lines += [f"Size-0 or error versions with a missing reading: {mr['missing']} of "
              f"{mr['versions']} (reader {mr['reader_missing']}, camera "
              f"{mr['camera_missing']}). Missing readings are rejected at size 0 and missed "
              f"at other sizes.", ""]
    lines += ["Path-not-followed clips are not in the main correct-flights table; in the "
              "all-eligible table they are counted apart and not in the denominator of caught.",
              ""]
    if summary["refused"]:
        lines += [f"Versions that could not be made (re-tilt refused), not in the denominator: "
                  f"{len(summary['refused'])}.", ""]
        for item in summary["refused"]:
            lines.append(f"- {item['model']} {item['clip_id']} {item['level']}: {item['reason']}")
        lines.append("")
    else:
        lines += ["Versions that could not be made (re-tilt refused), not in the denominator: 0.", ""]
    # rehearsal specifics
    if summary["mode"] == "rehearsal":
        rc = summary["rehearsal_check"]
        ho = rc.get("held_out", {})
        ho_share = _fmt_share(ho.get("smallest_share"))
        ho_size = "over 10" if ho.get("smallest_size_deg") is None else f"{ho['smallest_size_deg']:.1f} deg"
        lines += ["## Rehearsal notes", "",
                  "The frozen limits were fitted on all development clips, so the new-check "
                  "numbers on these same clips are in-sample.", "",
                  f"In-sample caught by size (new check): "
                  + ", ".join(f"{k} deg {v['caught']}/{v['n']}"
                              for k, v in rc["in_sample"].items()) + ".", "",
                  f"Held out by path (refit for each left-out path, as in "
                  f"reports/T14_check_dev_v2.md): wrong rejections {ho.get('rejected')}/"
                  f"{ho.get('n_correct')}, unsure {ho.get('unsure')}/{ho.get('n_correct')}, "
                  f"smallest share at 80% {ho_share}, smallest size {ho_size}.", "",
                  f"Old check on night 3 test A correct flights: "
                  f"{rc['old_testA_zero'][0]} of {rc['old_testA_zero'][1]} at size 0 and "
                  f"{rc['old_testA_10'][0]} of {rc['old_testA_10'][1]} at 10 degrees.", ""]
    # A
    lines += ["## A. Exact re-tilt errors", ""]
    lines += ["### Main table, correct flights", ""]
    lines += _table_a_lines(a["populations"].get("correct", {}), sizes, "Required tilt")
    lines += ["", "### All eligible clips", ""]
    lines += _table_a_lines(a["populations"].get("eligible", {}), sizes, "Required tilt")
    lines += ["", "### Shares of required tilt, correct flights", ""]
    lines += _table_share_a_lines(a["populations"].get("correct", {}), cfg,
                                  "Required tilt")
    lines += ["", "### Shares of required tilt, all eligible clips", ""]
    lines += _table_share_a_lines(a["populations"].get("eligible", {}), cfg,
                                  "Required tilt")
    lines += ["### Too little and too much apart", ""]
    for kind, label in (("little", "too little"), ("much", "too much")):
        lines += [f"**{label}**", ""]
        bk = a["by_kind"].get(kind, {})
        lines += _table_a_lines(bk.get("subsets", {}), sizes, "Required tilt")
        lines.append("")
    n3 = summary.get("old_night3_correct") or {}
    if n3.get("differs"):
        t = n3["table"]
        z = t.get("zero", {"n": 0, "caught": 0, "lo": None, "hi": None})
        lines += ["### Old check on night 3's own correct set", "",
                  f"Night 3's own correct set differs from the amendment-1 correct set "
                  f"({n3['n_night3_correct']} clips): only new correct "
                  + (", ".join(n3["only_new_correct"]) or "none") + "; only night 3 correct "
                  + (", ".join(n3["only_night3_correct"]) or "none") + ".", "",
                  "| Check | Wrong rejections at 0 deg | Unsure at 0 deg | "
                  "Path not followed | Smallest size at 80% (deg) | "
                  + " | ".join(f"{s:g} deg" for s in sizes) + " |",
                  "|---|---|---|---|---|" + "---|" * len(sizes)]
        lines.append(
            f"| old S3 on night 3 set | "
            f"{_rate_cell({'n': z['n'], 'caught': z['caught'], 'lo': z['lo'], 'hi': z['hi']})} | "
            f"{z['unsure']}/{z['n']} | {z['path_not_followed']} | "
            f"{_size_text(t['smallest_size'])} | "
            + " | ".join(_rate_cell(c) for c in t["cells"]) + " |")
        lines.append("")
    lines += ["### Variants shown, not the claim", "",
              "All on the correct flights, same clips.", "",
              "| Check | Wrong rejections at 0 deg | Unsure at 0 deg | "
              + " | ".join(f"{s:g} deg" for s in sizes)
              + " | Smallest size at 80% (deg) | Smallest share at 80% |",
              "|---|---|---|" + "---|" * len(sizes) + "---|---|"]
    for check in VARIANT_CHECKS:
        t = a["variants"].get(check)
        if not t or t.get("empty"):
            continue
        z = t["zero"]
        lines.append(
            f"| {CHECK_LABELS[check]} | "
            f"{_rate_cell({'n': z['n'], 'caught': z['caught'], 'lo': z['lo'], 'hi': z['hi']})} | "
            f"{z['unsure']}/{z['n']} | " + " | ".join(_rate_cell(c) for c in t["cells"])
            + f" | {_size_text(t['smallest_size'])}"
            + f" | {_share_text(t['smallest_share'])} |")
    lines += ["", "Limits: old S3 "
              f"m {_num(cfg['variants']['old_s3']['m']):.6f} w {_num(cfg['variants']['old_s3']['w']):.6f}; "
              "S0 reader gain center between "
              f"{_num(cfg['variants']['s0']['lo']):g} and {_num(cfg['variants']['s0']['hi']):g}; "
              "variant (b) alpha 0.05 centres "
              + ", ".join(f"{m} {_num(c):.6f}" for m, c in cfg["variants"]["limits_b_alpha_0_05"]["centres"].items())
              + " widths "
              + ", ".join(f"{m} {_num(w):.6f}" for m, w in cfg["variants"]["limits_b_alpha_0_05"]["widths"].items())
              + "; variant (a) alpha 0.025 centre "
              f"{_num(cfg['variants']['limits_a_alpha_0_025']['centre']):.6f} width "
              f"{_num(cfg['variants']['limits_a_alpha_0_025']['width']):.6f}.", ""]
    lo = summary["late_offset"]
    lines += _late_offset_lines(lo.get("late", []), "Late level apart", note_col=True)
    if lo.get("late"):
        lines.append("")
    lines += _late_offset_lines(lo.get("offset", []), "Constant offset level apart", note_col=False)
    if lo.get("offset"):
        lines.append("")
    lines += ["Clips left out of the correct flights and why:", ""]
    if summary["excluded"]:
        for item in summary["excluded"]:
            lines.append(f"- {item['model']} {item['path']} ({item['clip_id']}): "
                         + "; ".join(item["reasons"]))
    else:
        lines.append("- none")
    # B
    lines += ["", "## B. Commanded errors (level zero_0)", ""]
    b = summary["B"]
    if not b["rows"]:
        lines.append("No commanded-error clips were present in this run.")
    else:
        lines += ["| Arm | Model | n | Old caught | New caught | New unsure | "
                  "Missed, change shown | Missed, command ignored | Path not followed | "
                  "Camera gain median | Reader gain median |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in b["rows"]:
            cg = "—" if r["camera_gain_median"] is None else f"{r['camera_gain_median']:.2f}"
            rg = "—" if r["reader_gain_median"] is None else f"{r['reader_gain_median']:.2f}"
            lines.append(
                f"| {r['arm']} | {r['model']} | {r['n']} | {r['old_caught']}/{r['n']} | "
                f"{r['new_caught']}/{r['n']} | {r['new_unsure']}/{r['n']} | "
                f"{r['missed_shown']} | {r['missed_ignored']} | {r['new_path_not_followed']} | "
                f"{cg} | {rg} |")
        lines += ["", "Missed, change shown (real misses): "
                  + (", ".join(b["missed_shown"]) if b["missed_shown"] else "none") + ".",
                  "Missed, command ignored (camera change shows less than half): "
                  + (", ".join(b["missed_ignored"]) if b["missed_ignored"] else "none") + ".",
                  "Path not followed (heading error over 15 degrees or still): "
                  + (", ".join(b["path_not_followed"]) if b["path_not_followed"] else "none")
                  + ".", ""]
    # C second seed
    lines += ["## C. Second seed (level zero_0 only)", ""]
    ss = summary["second_seed"]
    if not ss.get("available"):
        lines.append(f"Second-seed clips: skipped ({ss.get('reason', 'not present')}).")
    else:
        lines += ["| Model | Group | n | Old rejected | New rejected | Unsure | Path not followed |",
                  "|---|---|---|---|---|---|---|"]
        for r in ss["rows"]:
            lines.append(f"| {r['model']} | {r['group']} | {r['n']} | "
                         f"{r['old_rejected']}/{r['n']} | {r['new_rejected']}/{r['n']} | "
                         f"{r['unsure']}/{r['n']} | {r['path_not_followed']} |")
    # groups
    lines += ["", "## Several clips", "",
              "Groups of 3, 5, 10 and 20 paths of one model with a shared error. The centre "
              "and limit are frozen from development clips; the limit is the 95th percentile "
              "of the absolute mean deviation when the centre is fitted on one random half "
              "of the model's development paths and the draws come from the other half.", ""]
    st = rs["several_clips"]
    lines += [f"Statement: {st.get('statement', '5 paths catch a shared error of 5 degrees or less in at least 80% of draws.')} "
              f"Result: {'holds' if st['holds'] else 'does not hold'}.", ""]
    for g in summary["groups"]:
        if g["measure"] != "size":
            continue
        pass
    models = [m for m in cfg["models"] if any(g["model"] == m for g in summary["groups"])]
    for model in models:
        lines += [f"### {model}, degrees", "",
                  "| Group size | Limit | Kind | "
                  + " | ".join(f"{s:g} deg" for s in sizes) + " |",
                  "|---|---|---|" + "---|" * len(sizes)]
        for n in cfg["groups"]:
            lim = cfg["group_limits"].get(model, {}).get(n)
            for kind in ("zero", "little", "much"):
                vals = []
                for s in sizes:
                    hit = next((g for g in summary["groups"]
                                if g["model"] == model and g["group_size"] == n
                                and g["measure"] == "size"
                                and (g["kind"] == kind)
                                and abs(_num(g["size"]) - float(s)) < 1e-9), None)
                    vals.append("—" if not hit else
                                f"{hit['caught']}/{hit['n_draws']} "
                                f"({100.0 * hit['caught_share']:.0f}%)")
                lines.append(f"| {n} | {'—' if lim is None else f'{lim:.3f}'} | {kind} | "
                             + " | ".join(vals) + " |")
        lines.append("")
        lines += [f"### {model}, shares of required tilt", ""]
        bin_ids = sorted({g["share_bin"] for g in summary["groups"]
                          if g["model"] == model and g["measure"] == "share"
                          and g.get("share_bin") is not None})
        if bin_ids:
            def _bin_label(b):
                lo_e, hi_e = cfg["share_edges"][b], cfg["share_edges"][b + 1]
                return f"{lo_e:g}+%" if math.isinf(hi_e) else f"{lo_e:g}-{hi_e:g}%"
            lines += ["| Group size | Limit | Kind | "
                      + " | ".join(_bin_label(b) for b in bin_ids) + " |",
                      "|---|---|---|" + "---|" * len(bin_ids)]
            for n in cfg["groups"]:
                lim = cfg["group_limits"].get(model, {}).get(n)
                for kind in ("zero", "little", "much"):
                    vals = []
                    for b in bin_ids:
                        hit = next((g for g in summary["groups"]
                                    if g["model"] == model and g["group_size"] == n
                                    and g["measure"] == "share" and g["kind"] == kind
                                    and g.get("share_bin") == b), None)
                        vals.append("—" if not hit else
                                    f"{hit['caught']}/{hit['n_draws']} "
                                    f"({100.0 * hit['caught_share']:.0f}%)")
                    lines.append(f"| {n} | {'—' if lim is None else f'{lim:.3f}'} | {kind} | "
                                 + " | ".join(vals) + " |")
            lines.append("")
    if summary.get("dev_group_false_alarm"):
        lines += ["### False alarm on development in a held-out way", "",
                  "Centre fitted on one random half of development paths, draws from the "
                  "other half, judged by the frozen limit.", "",
                  "| Model | Group size | Limit | Flagged / draws | Share |",
                  "|---|---|---|---|---|"]
        for r in summary["dev_group_false_alarm"]:
            lines.append(f"| {r['model']} | {r['group_size']} | {r['limit']:.3f} | "
                         f"{r['flagged']}/{r['draws']} | "
                         f"{'—' if r['false_alarm'] is None else f'{100.0 * r['false_alarm']:.1f}%'} |")
        lines.append("")
    # reading rules
    lines += ["## Reading rules applied", ""]
    for text in rs["statements"]:
        lines.append(f"- {text}")
    lines += ["", "Limits of the frozen claim:", "",
              f"- S3 gain: centres "
              + ", ".join(f"{m} {_num(c):.6f}" for m, c in cfg["s3_limits"].get("centres", {}).items())
              + f", shared width {_num(cfg['s3_limits'].get('width')):.6f}.",
              "- Constant offset: off, a limit of the method (80% at no tested size in "
              "development)."]
    if cfg["late_limits"]:
        lines.append(
            "- Late tilt: note only, not in the verdict. Camera delay limits (centres "
            + ", ".join(f"{m} {_num(c):.2f} s" for m, c in cfg["late_limits"].get("centres", {}).items())
            + f", shared width {_num(cfg['late_limits'].get('width')):.2f} s); 80% reached at "
            "0.5 s in development.")
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------ CLI
def check_frozen_git_clean(root: Path = ROOT) -> None:
    paths = [
        "configs/t14_test_frozen.yaml", "experiments/t14_test.py",
        "experiments/t14_check.py", "experiments/t14_blind.py",
        "experiments/t13_test.py", "experiments/t13_score.py",
        "experiments/t13_inputs.py", "experiments/t14_inputs.py",
        "experiments/t3_common.py", "src/depicted/retilt.py",
    ]
    cp = subprocess.run(["git", "status", "--porcelain", "--", *paths],
                        cwd=root, text=True, capture_output=True)
    if cp.returncode != 0:
        raise SystemExit(f"git status failed: {cp.stderr.strip()}")
    if cp.stdout.strip():
        raise SystemExit("frozen files differ from HEAD:\n" + cp.stdout.strip())


def verify_paths_sha(cfg: dict) -> None:
    path = cfg["paths_npz"]
    if not path.exists():
        raise SystemExit(f"missing paths npz {path}")
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != cfg["paths_npz_sha256"]:
        raise SystemExit(f"paths npz sha256 {got} differs from yaml "
                         f"{cfg['paths_npz_sha256']}")


def _check_outputs_new(out: Path, report: Path) -> None:
    for p in (out, report):
        if p.exists():
            raise SystemExit(f"refusing to overwrite existing {p}")


def _clean_json(obj):
    if isinstance(obj, Path):
        return str(obj)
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


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("")
        return
    keys = []
    for r in rows:
        for k in r:
            if k not in keys and not str(k).startswith("_"):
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
                elif isinstance(v, (list, dict)):
                    v = json.dumps(_clean_json(v))
                out[k] = v
            w.writerow(out)


def build_config_rows(cfg: dict, part: str, path_arrays: dict, mad_map: dict):
    records = cfg["clips"][part]
    read_root = cfg["read_root"].get(part)
    motion_root = cfg["motion_root"].get(part)
    rows, clip_info, refused, cache = build_rows(records, cfg, part, path_arrays,
                                                 mad_map, read_root, motion_root)
    return records, rows, clip_info, refused, cache


def run(cfg: dict, out: Path, report: Path, rehearsal: bool = False) -> dict:
    _check_outputs_new(out, report)
    if not rehearsal:
        if cfg["pending_members"]:
            raise SystemExit("frozen config still has pending members: "
                             + ", ".join(cfg["pending_members"]))
        verify_paths_sha(cfg)
        check_frozen_git_clean(ROOT)
    clip_info_all: dict = {}
    refused_all: list[dict] = []
    a_records = [dict(r) for r in cfg["clips"]["A"]]
    b_records = [dict(r) for r in cfg["clips"]["B"]]
    if rehearsal and cfg.get("rehearsal") and not cfg.get("synthetic_clips"):
        rows, refused_all = load_rehearsal_rows(cfg)
        rows = [r for r in rows if r.get("kind") not in ("orig",)]
        for r in rows:
            _annotate_verdicts(r, cfg)
        b_rows = _load_b_rows()
        for r in b_rows:
            r["part"] = "B"
            r["path_not_followed"] = False
            _annotate_verdicts(r, cfg)
            v = r["new_verdict"]
            if v == "fail":
                r["b_outcome"] = "caught"
            elif v == "path not followed":
                r["b_outcome"] = "path_not_followed"
            elif v == "unsure":
                r["b_outcome"] = "unsure"
            elif r.get("camera_shows_change") is True:
                r["b_outcome"] = "missed_shown"
            else:
                r["b_outcome"] = "missed_ignored"
        series_cache = {}
    else:
        path_arrays = load_path_arrays(cfg["paths_npz"])
        mad_map = compute_motion_map(a_records + b_records, cfg)
        _, a_rows, a_info, a_ref, a_cache = build_config_rows(
            cfg, "A", path_arrays, mad_map)
        clip_info_all.update(a_info)
        refused_all.extend(a_ref)
        _, b_rows_raw, b_info, b_ref, b_cache = build_config_rows(
            cfg, "B", path_arrays, mad_map)
        refused_all.extend(b_ref)
        clip_info_all.update(b_info)
        series_cache = {**a_cache, **b_cache}
        # pair each B row with the A zero_0 version of its correct clip
        for row in b_rows_raw:
            rec = {"model": row["model"], "path": row["path"],
                   "picture": row.get("picture", ""), "clip_id": row["clip_id"]}
            pair = _pair_correct(rec, a_records)
            if pair is not None:
                row["_pair"] = ("A", pair["model"], pair["tag"], pair["clip_id"], "zero_0")
        for r in a_rows + b_rows_raw:
            _annotate_verdicts(r, cfg)
        add_command_stats(b_rows_raw, a_records, path_arrays, series_cache)
        rows = a_rows + b_rows_raw
        b_rows = b_rows_raw
        # optional second seed
        if cfg.get("second_seed") and cfg["second_seed"].get("clips"):
            ss = cfg["second_seed"]
            ss_recs = ss["clips"]
            present = False
            for rec in ss_recs:
                for lv in rec["levels"]:
                    if ss["read_root"] is not None and (
                            ss["read_root"] / f"{rec['model']}__{rec['tag']}__{rec['clip_id']}__{lv}.json").exists():
                        present = True
                    if ss["motion_root"] is not None and (
                            ss["motion_root"] / f"{rec['model']}__{rec['tag']}__{rec['clip_id']}__{lv}.npz").exists():
                        present = True
            if present:
                ss_mad = compute_motion_map(ss_recs, cfg, ss["clip_root"])
                ss_rows, _, ss_ref, _ = build_rows(ss_recs, cfg, "second_seed", path_arrays,
                                                   ss_mad, ss["read_root"], ss["motion_root"])
                for r in ss_rows:
                    r["part"] = "second_seed"
                    _annotate_verdicts(r, cfg)
                rows.extend(ss_rows)
                refused_all.extend(ss_ref)
    b_summary = summarise_b(b_rows, cfg)
    eval_rows = [r for r in rows if r.get("part") == "A"]
    summary = evaluate(eval_rows, cfg, clip_info_all, refused_all,
                       "rehearsal" if rehearsal else "test", b_summary, b_rows,
                       all_rows=rows)
    summary["reading"] = reading_statements(summary, cfg)
    out.mkdir(parents=True)
    _write_csv(out / "versions.csv", rows)
    (out / "summary.json").write_text(json.dumps(_clean_json(summary), indent=1))
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(render_report(summary, cfg))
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
    if args.rehearsal:
        out = args.out or REHEARSAL_OUT
        report = args.report or (out / "T14_test.md")
    else:
        out = args.out or DEFAULT_OUT
        report = args.report or DEFAULT_REPORT
    config_path = args.config or DEFAULT_CONFIG
    if not config_path.exists():
        raise SystemExit(f"missing config {config_path}")
    cfg = load_config(config_path)
    summary = run(cfg, out, report, rehearsal=args.rehearsal)
    rc = summary.get("rehearsal_check", {})
    extra = ""
    if summary["mode"] == "rehearsal":
        extra = (f"; old testA {rc.get('old_testA_zero', ['?', '?'])[0]}/"
                 f"{rc.get('old_testA_zero', ['?', '?'])[1]} at 0 and "
                 f"{rc.get('old_testA_10', ['?', '?'])[0]}/"
                 f"{rc.get('old_testA_10', ['?', '?'])[1]} at 10 deg")
    print(f"wrote {out} and {report}; correct clips {summary['counts']['correct']}{extra}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
