"""Commanded path loading and the required lean it implies (T14 tilt check)."""
from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np
from scipy.signal import savgol_filter

from src.generation.attitude import body_rotation, roll_pitch_from_thrust
from src.perception.frames import camera_to_body_pitched
from src.physics.flatness import G0
from src.verdict.lean import principal_spread_deg, world_to_yaw_frame

# Same drag and differentiator settings as experiments/x01_common_paths.py.
K_D = 0.295
WINDOW_S = 0.37
POLYORDER = 3
REQUIRED_COLUMNS = ("t", "x", "y", "z", "heading_deg")
R_CB = camera_to_body_pitched(0.0)


class PathError(ValueError):
    """A path csv that cannot be used for the check."""


def load_path(path: Path | str) -> dict:
    """Read a path csv (t, x, y, z, heading_deg; z up, heading 0 = +x, counter-clockwise)."""
    path = Path(path)
    if not path.exists():
        raise PathError(f"path file not found: {path}")
    try:
        with open(path, newline="") as f:
            reader = csv.DictReader(f)
            fields = [str(x).strip() for x in (reader.fieldnames or [])]
            missing = [c for c in REQUIRED_COLUMNS if c not in fields]
            if missing:
                raise PathError("path csv is missing columns: " + ", ".join(missing))
            rows = [{str(k).strip(): v for k, v in r.items()} for r in reader]
    except OSError as e:
        raise PathError(f"cannot read path file {path}: {e}") from e
    if len(rows) < 7:
        raise PathError(f"path has {len(rows)} rows; at least 7 are needed")
    try:
        arr = {c: np.array([float(r[c]) for r in rows], dtype=float) for c in REQUIRED_COLUMNS}
    except (TypeError, ValueError) as e:
        raise PathError(f"path csv has a non-numeric value: {e}") from e
    fov_deg = None
    if "fov_deg" in fields:
        try:
            fovs = np.array([float(r["fov_deg"]) for r in rows], dtype=float)
        except (TypeError, ValueError) as e:
            raise PathError(f"path csv has a non-numeric fov_deg value: {e}") from e
        if not np.isfinite(fovs).all():
            raise PathError("path column fov_deg has a non-finite value")
        if not np.allclose(fovs, fovs[0], rtol=0.0, atol=1e-9):
            raise PathError("path column fov_deg must hold one value for the clip")
        fov_deg = float(fovs[0])
        if not 0.0 < fov_deg < 180.0:
            raise PathError(
                "path column fov_deg must be a horizontal field of view between 0 and 180")
    t = arr["t"]
    if not np.isfinite(t).all():
        raise PathError("path times t must be finite")
    if not np.all(np.diff(t) > 0):
        raise PathError("path times t must be strictly increasing")
    for c in ("x", "y", "z", "heading_deg"):
        if not np.isfinite(arr[c]).all():
            raise PathError(f"path column {c} has a non-finite value")
    # heading is counter-clockwise from +x, so unwrap after converting to radians
    yaw = np.unwrap(np.radians(arr["heading_deg"]))
    pos = np.column_stack([arr["x"], arr["y"], arr["z"]])
    lean, tilt = required_lean(pos, yaw, t)
    return {
        "t": t, "pos": pos, "yaw": yaw, "heading_deg": arr["heading_deg"],
        "fov_deg": fov_deg,
        "lean": lean, "tilt": tilt, "spread_deg": principal_spread_deg(lean),
    }


def required_lean(pos: np.ndarray, yaw: np.ndarray, t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Required lean and tilt from positions and heading, with the 0.37 s Savitzky-Golay window."""
    n = len(t)
    if n < 7:
        raise PathError(f"path has {n} samples; at least 7 are needed")
    dt = float(np.median(np.diff(t)))
    if not math.isfinite(dt) or dt <= 0:
        raise PathError("path time step must be positive")
    w = int(round(WINDOW_S / dt))
    w += (w + 1) % 2
    w = max(5, min(w, n - 1 if (n - 1) % 2 else n - 2))
    vel = savgol_filter(pos, w, POLYORDER, deriv=1, delta=dt, axis=0, mode="interp")
    acc = savgol_filter(pos, w, POLYORDER, deriv=2, delta=dt, axis=0, mode="interp")
    q = acc + G0 * np.array([0.0, 0.0, 1.0]) + K_D * vel
    norm = np.linalg.norm(q, axis=1)
    u = np.full_like(q, np.nan)
    good = np.isfinite(norm) & (norm > 1e-9)
    u[good] = q[good] / norm[good, None]
    lean = world_to_yaw_frame(u[:, :2], yaw)
    tilt = np.degrees(np.arccos(np.clip(u[:, 2], -1.0, 1.0)))
    half = max(w // 2, 1)
    # a one-sided stencil would bias the second derivative
    lean[:half] = np.nan
    lean[n - half:] = np.nan
    return lean, tilt


def match_to_frames(path_data: dict, frame_times: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Required lean and tilt sampled at the video frame times; outside the path range is NaN."""
    lean = np.asarray(path_data["lean"], dtype=float)
    tilt = np.asarray(path_data["tilt"], dtype=float)
    t = np.asarray(path_data["t"], dtype=float)
    frame_times = np.asarray(frame_times, dtype=float)
    ok = np.isfinite(lean).all(axis=1)
    out_lean = np.full((len(frame_times), 2), np.nan)
    out_tilt = np.full(len(frame_times), np.nan)
    if ok.sum() < 2:
        return out_lean, out_tilt
    tv = t[ok]
    inside = (frame_times >= tv[0]) & (frame_times <= tv[-1])
    if inside.any():
        for k in range(2):
            out_lean[inside, k] = np.interp(frame_times[inside], tv, lean[ok, k])
        out_tilt[inside] = np.interp(frame_times[inside], t, tilt)
    return out_lean, out_tilt


def path_follow_stats(c2w: np.ndarray, path_data: dict) -> dict:
    """Heading error between the camera motion and the commanded attitude (night 3 rule)."""
    from experiments.t10_own_mistakes import heading_follow

    pos = np.asarray(path_data["pos"], dtype=float)
    t = np.asarray(path_data["t"], dtype=float)
    yaw = np.asarray(path_data["yaw"], dtype=float)
    # rebuild the commanded thrust axis from the stored position track
    dt = float(np.median(np.diff(t)))
    w = int(round(WINDOW_S / dt))
    w += (w + 1) % 2
    w = max(5, min(w, len(t) - 1 if (len(t) - 1) % 2 else len(t) - 2))
    vel = savgol_filter(pos, w, POLYORDER, deriv=1, delta=dt, axis=0, mode="interp")
    acc = savgol_filter(pos, w, POLYORDER, deriv=2, delta=dt, axis=0, mode="interp")
    q = acc + G0 * np.array([0.0, 0.0, 1.0]) + K_D * vel
    u = q / np.linalg.norm(q, axis=1)[:, None]
    pitch, roll = roll_pitch_from_thrust(u, yaw)
    R_cmd = body_rotation(yaw, pitch, roll) @ R_CB
    speed = np.hypot(vel[:, 0], vel[:, 1])
    c2w = np.asarray(c2w, dtype=float)
    if c2w.ndim != 3 or len(c2w) < 2:
        return {"heading_error_deg": float("nan"), "commanded_turn_deg": float("nan"),
                "n_heading_frames": 0}
    hf = heading_follow(c2w[:, :3, :3], R_cmd, speed)
    return {
        "heading_error_deg": float(hf.get("heading_err_deg", float("nan"))),
        "commanded_turn_deg": float(hf.get("commanded_turn_deg", float("nan"))),
        "n_heading_frames": int(hf.get("n_heading_frames", 0)),
    }
