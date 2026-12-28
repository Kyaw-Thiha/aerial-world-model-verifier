"""`--reader camera`: tilt from camera motion, from a known starting tilt. No GPU, no pass or fail.

Needs OpenCV (`pixi run -e vision`). Method and test: configs/t15_quick_prereg.yaml.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from experiments.t3_common import score
from src.perception.frames import camera_to_body_pitched
from src.tiltcheck.check import MIN_FRAMES_HARD, MIN_SPREAD_HARD, STILL_MAD_FLOOR, Refusal
from src.tiltcheck.path import load_path, match_to_frames
from src.tiltcheck.video import mad_median, video_info
from src.verdict.lean import depicted_lean_from_gravity

# Filled in from the test on real flights (reports/T15_quick_run.md).
LABEL = ("experimental: failed its test on real 45-degree flights (refused 14 of 16 windows, "
         "1 of the 2 read within 2 degrees)")


def start_up(roll_deg: float, pitch_deg: float, R_cb: np.ndarray) -> np.ndarray:
    """World up in the camera for a drone rolled right (+) and pitched nose-down (+)."""
    r, p = math.radians(roll_deg), math.radians(pitch_deg)
    up_body = np.array([-math.sin(p), math.sin(r) * math.cos(p), math.cos(r) * math.cos(p)])
    return R_cb.T @ up_body


def run_camera(video, path_csv, fov: float | None, start_roll: float | None,
               start_pitch: float | None, start_level: bool, camera_pitch: float | None) -> dict:
    """Tilt and bank gain of one clip by camera motion, or "can't read" with the reason."""
    if video is None or not Path(video).exists():
        raise Refusal(f"video file not found: {video}")
    if path_csv is None:
        raise Refusal("--path is required: the commanded path csv")
    if fov is None or not 0.0 < fov < 180.0:
        raise Refusal("--fov is required: horizontal field of view in degrees")
    given = (start_roll is not None, start_pitch is not None)
    if start_level and any(given):
        raise Refusal("give --start-level or --start-roll and --start-pitch, not both")
    if start_level:
        start_roll = start_pitch = 0.0
    elif not all(given):
        raise Refusal("the camera reader needs the tilt at the first frame: give --start-roll and "
                      "--start-pitch in degrees, or --start-level")
    if camera_pitch is None:
        raise Refusal("--camera-pitch is required: the camera's mounting angle in degrees, 0 for "
                      "straight ahead, negative for looking down")
    try:
        from src.depicted.camera_tilt import (GAP_LIMIT_DEG, START_LIMIT, START_MIN_PX,
                                              load_frames, rotations, self_check_deg,
                                              start_ratio, up_series)
    except ImportError as e:
        raise Refusal(f"the camera reader needs OpenCV and Pillow (pixi run -e vision): {e}") from e

    info = video_info(Path(video))
    frames = load_frames(video)
    n, fps = len(frames), float(info["fps"])
    height, width = frames.shape[1:3]
    times = np.arange(n) / fps
    path = load_path(path_csv)
    if path["t"][-1] < times[-1] - 0.5 / fps or path["t"][0] > 0.5 / fps:
        raise Refusal("the path does not cover the whole video")
    lean, tilt = match_to_frames(path, times)
    spread = float(path["spread_deg"])
    if not spread >= MIN_SPREAD_HARD:
        raise Refusal(f"the required tilt changes too little (spread {spread:.2f} degrees); "
                      "the check says nothing on such a flight")
    usable = int(np.isfinite(lean).all(axis=1).sum())
    if usable < MIN_FRAMES_HARD:
        raise Refusal(f"only {usable} usable frames, under {MIN_FRAMES_HARD}")

    f_px = width / 2.0 / math.tan(math.radians(fov) / 2.0)
    R_cb = camera_to_body_pitched(math.radians(camera_pitch))
    up0 = start_up(start_roll, start_pitch, R_cb)
    R, _ = rotations(frames, f_px, width / 2.0, height / 2.0)
    s = score(lean, depicted_lean_from_gravity(up_series(R, up0), R_cb), tilt)
    gap = self_check_deg(frames, R, up0, f_px, width / 2.0, height / 2.0)
    mad = mad_median(Path(video))
    reason = None
    if mad is not None and mad < STILL_MAD_FLOOR:
        reason = "the picture is still"
    elif gap > GAP_LIMIT_DEG:
        reason = f"reading every 2nd frame differs by {gap:.1f} degrees (limit {GAP_LIMIT_DEG:g})"

    # "started on time": a note only, from the first 2 seconds
    start_note = "start not judged"
    if n > 2 * fps + 2:
        yaw = np.interp(times, path["t"], path["yaw"])
        ratio, expected = start_ratio(frames, yaw, f_px, fps)
        if expected >= START_MIN_PX:
            start_note = "starts late" if ratio < START_LIMIT else "starts on time"
            start_note += f" (ratio {ratio:.2f})"

    tilt_gain = None if reason else float(s["gain"])
    bank_gain = None if reason or not math.isfinite(s["roll_gain"]) else float(s["roll_gain"])
    if reason:
        body = f"can't read: {reason}"
    else:
        bank = "not enough bank to judge" if bank_gain is None else f"{bank_gain:.3f}"
        body = f"tilt gain {tilt_gain:.3f}; bank gain {bank}; no pass or fail with this reader"
    return {
        "reader": "camera", "verdict": "can't read" if reason else None, "reason": reason,
        "tilt_gain": tilt_gain, "bank_gain": bank_gain, "self_check_gap_deg": gap,
        "start": start_note, "label": LABEL, "usable_frames": usable,
        "sentence": f"{body}; {start_note}; {LABEL}.",
    }
