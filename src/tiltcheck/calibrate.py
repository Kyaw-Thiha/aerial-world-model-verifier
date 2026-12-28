"""Fit limits for a new model from a folder of correct clips."""
from __future__ import annotations

import math
from pathlib import Path

import yaml

from experiments.t14_check import fit_limits
from src.tiltcheck import limits as limits_mod
from src.tiltcheck import readings as readings_mod
from src.tiltcheck.check import Refusal, measure_clip

VIDEO_SUFFIXES = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v")
CALIBRATION_WARNING = (
    "wrong rejections stay under 10% on average from 10 clips for SolarWM and 15 for "
    "SANA-WM (reports/T14_check_dev.md); {n} clips is fewer than 15")


def _pick_clip_files(clip_dir: Path):
    files = [p for p in sorted(clip_dir.iterdir()) if p.is_file()]
    path_csv = next((p for p in files if p.name == "path.csv"), None)
    if path_csv is None:
        csvs = [p for p in files if p.suffix.lower() == ".csv"]
        if len(csvs) == 1:
            path_csv = csvs[0]
    video = next((p for p in files if p.suffix.lower() in VIDEO_SUFFIXES), None)
    has_json = any(p.suffix.lower() == ".json" for p in files)
    has_npz = any(p.suffix.lower() == ".npz" for p in files)
    return path_csv, video, has_json, has_npz


def calibrate_folder(folder: Path | str, model: str, fov: float | None,
                     out_path: Path | str | None) -> dict:
    """Fit centres and width for one new model; returns the written limits and warnings."""
    folder = Path(folder)
    if not folder.exists() or not folder.is_dir():
        raise Refusal(f"calibration folder not found: {folder}")
    if not model:
        raise Refusal("--model NAME is required with --calibrate (the name of the new model)")
    if fov is not None and (not math.isfinite(float(fov)) or not (0.0 < float(fov) < 180.0)):
        raise Refusal("--fov must be a horizontal field of view in degrees between 0 and 180")
    clip_dirs = [p for p in sorted(folder.iterdir()) if p.is_dir()]
    if not clip_dirs:
        raise Refusal(f"no clip subfolders found in {folder}; put one folder per clip")
    plan = []
    for clip_dir in clip_dirs:
        path_csv, video, has_json, has_npz = _pick_clip_files(clip_dir)
        plan.append((clip_dir, path_csv, video, has_json, has_npz))

    need_local = [(c, v) for c, p, v, hj, hn in plan
                  if p is not None and v is not None and not (hj and hn)]
    if need_local:
        missing = readings_mod.missing_stack()
        if missing:
            raise Refusal(readings_mod.install_hint())
        if fov is None:
            raise Refusal("--fov is required with --calibrate when a clip has a video "
                          "without saved readings")

    rows, skipped = [], []
    for clip_dir, path_csv, video, has_json, has_npz in plan:
        name = clip_dir.name
        if path_csv is None:
            skipped.append({"clip": name, "reason": "no path.csv"})
            continue
        if has_json and has_npz:
            readings_values = [str(clip_dir)]
            video_arg = video
        elif has_json or has_npz:
            skipped.append({"clip": name, "reason": "saved readings need both a json and an npz"})
            continue
        elif video is not None:
            readings_values = None
            video_arg = video
        else:
            skipped.append({"clip": name, "reason": "neither a video nor saved readings"})
            continue
        try:
            ctx = measure_clip(video_arg, path_csv, fov, readings_values, limits=None)
        except (Refusal, readings_mod.ReadingsError, ValueError) as e:
            skipped.append({"clip": name, "reason": str(e)})
            continue
        if ctx["path_status"] != "followed":
            skipped.append({"clip": name, "reason": ctx["path_reason"]})
            continue
        gain = ctx["gain"]
        if not math.isfinite(gain):
            skipped.append({"clip": name, "reason": "gain is not finite"})
            continue
        stats = ctx["stats"]
        rows.append({
            "model": model, "kind": "zero", "size": 0.0, "correct": True,
            "s3_gain_whole": float(gain),
            "reader_gain_whole": float(stats.get("reader_gain_whole", float("nan"))),
            "camera_gain": float(stats.get("camera_gain", float("nan"))),
            "usable_frames": int(ctx["usable_frames"]), "still": False,
        })
    if not rows:
        detail = "; ".join(f"{s['clip']}: {s['reason']}" for s in skipped[:5])
        raise Refusal(f"no usable clips in {folder} to calibrate; {detail or 'none found'}")
    base = limits_mod.load_limits_file(limits_mod.PACKAGE_LIMITS)
    fit = fit_limits(rows, variant=base["variant"], alpha=base["alpha"],
                     disagreement="none", few_frames=False, hardly_moves=False)
    yaml_obj = {
        "version": 1,
        "source": f"calibrated from {len(rows)} clips in {folder.name}",
        "provisional": False,
        "model": model,
        "variant": base["variant"],
        "alpha": base["alpha"],
        "disagreement": "none",
        "disagreement_limit": None,
        "few_frames": False,
        "hardly_moves": False,
        "min_frames": 24,
        "min_spread_deg": base["min_spread_deg"],
        "max_heading_err_deg": base["max_heading_err_deg"],
        "reader_input": "whole",
        "centres": {str(k): float(v) for k, v in (fit.get("centres") or {}).items()},
        "width": float(fit.get("width")),
        "n_clips": len(rows),
        "n_skipped": len(skipped),
        "warning": None if len(rows) >= 15 else CALIBRATION_WARNING.format(n=len(rows)),
    }
    if not yaml_obj["centres"] or not math.isfinite(yaml_obj["width"]):
        raise Refusal("could not fit a centre and width from the usable clips")
    out_path = Path(out_path) if out_path is not None else Path.cwd() / f"limits_{model}.yaml"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(yaml.safe_dump(yaml_obj, sort_keys=False))
    return {
        "path": str(out_path), "n_clips": len(rows), "n_skipped": len(skipped),
        "skipped": skipped, "warning": yaml_obj["warning"],
        "centre": next(iter(yaml_obj["centres"].values())), "width": yaml_obj["width"],
    }
