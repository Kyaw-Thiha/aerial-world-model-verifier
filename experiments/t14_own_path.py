"""T14 own path: did the generated clips fly their commanded path?

Rule in configs/t14_own_path_rule.yaml. Writes results/t14/own_path/.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy.signal import savgol_filter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.t13_test import _lean_spread_deg, heading_error  # noqa: E402
from experiments.t13_score import camera_lean, combined_stats, reader_leans  # noqa: E402
from experiments.t14_check import load_versions  # noqa: E402
from experiments.t14_video_path import _odd_window, motion_poses, path_from_poses  # noqa: E402
from experiments.t3_common import score  # noqa: E402
from src.perception.frames import camera_to_body_pitched  # noqa: E402

RULE = ROOT / "configs/t14_own_path_rule.yaml"
PATHS_NPZ = ROOT / "results/t13/paths.npz"
OUT_DIR = ROOT / "results/t14/own_path"
CHOICE = ROOT / "results/t14/check/choice.json"
CLIPS_ROOT = ROOT / "data/t13/clips"
READ_ROOT = ROOT / "results/t13/read"
MOTION_ROOT = ROOT / "data/t13/motion"
SEED44_CLIPS = ROOT / "data/t14/clips/solarwm/t14S44"
SEED44_READ = ROOT / "results/t14/read/seed44"
SEED44_MOTION = ROOT / "data/t14/motion/seed44"
JOBS_DIR = ROOT / "data/t14/jobs"


def _read_dir(job: str) -> Path:
    return SEED44_READ if job == SEED44_JOB else READ_ROOT / job


def _motion_dir(job: str) -> Path:
    return SEED44_MOTION if job == SEED44_JOB else MOTION_ROOT / job

R_CB = camera_to_body_pitched(0.0)
E3 = np.array([0.0, 0.0, 1.0])
UP_CAM_START = R_CB.T @ E3
FPS = 16.0
WINDOW_S = 0.5
MOVING_SPEED = 0.2
TURN_TEST_DEG = 5.0
MIN_MOVING = 10
BODY_ANGLE_MAX_DEG = 20.0
BODY_ANGLE_SPREAD_MAX_DEG = 20.0
HEADING_MAX_DEG = 15.0
MAD_FLOOR = 1.0
STILL_FRACTION = 0.25
OLD_M = 0.8104684988368249
OLD_W = 0.2600507310152309
OLD_LO = OLD_M - OLD_W
OLD_HI = OLD_M + OLD_W
SEED44_JOB = "t14_seed44"
SEED44_TAG = "t14S44"
SEED44_CLIPS_SPEC = (("s7", "p08"), ("m1", "p08"), ("s2", "p16"))
SUSPECT_PATHS = ("s7", "m1", "s2")
COMPARE_PATHS = ("m7", "g7")
PERCENT = (5.0, 95.0)


def _num(value) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return x if math.isfinite(x) else float("nan")


def _clean(obj):
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        x = float(obj)
        return x if math.isfinite(x) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return _clean(obj.tolist())
    if not isinstance(obj, (str, int, bool, type(None))):
        return str(obj)
    return obj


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


def load_rule(path: Path = RULE) -> dict:
    return yaml.safe_load(Path(path).read_text())


def _corr(x, y) -> float:
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 3:
        return float("nan")
    a, b = x[ok] - x[ok].mean(), y[ok] - y[ok].mean()
    den = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / den) if den > 1e-18 else float("nan")


def _wrap_deg(rad: np.ndarray) -> np.ndarray:
    return np.degrees((np.asarray(rad, float) + np.pi) % (2.0 * np.pi) - np.pi)


def command_headings(vel: np.ndarray, fps: float = FPS, window_s: float = WINDOW_S):
    """Commanded horizontal speed, unwrapped velocity heading and its turning rate."""
    vel = np.asarray(vel, dtype=float)
    speed = np.hypot(vel[:, 0], vel[:, 1])
    heading = np.unwrap(np.arctan2(vel[:, 1], vel[:, 0]))
    win = _odd_window(len(heading), fps, window_s)
    turn = savgol_filter(heading, win, 3, deriv=1, delta=1.0 / fps, mode="interp")
    return speed, heading, turn


def path_stats(c2w: np.ndarray, cmd: dict, fps: float = FPS,
               window_s: float = WINDOW_S) -> dict:
    """Path-adherence numbers for one recovered pose sequence against a commanded path."""
    nan = float("nan")
    vel = np.asarray(cmd["vel"], dtype=float)
    yaw = np.asarray(cmd["yaw"], dtype=float)
    speed, heading_cmd, turn_cmd = command_headings(vel, fps, window_s)
    n_frames = min(len(c2w), len(vel))
    v_avg = float(np.mean(speed[:n_frames])) if n_frames > 0 else nan
    out = {"n_frames": int(n_frames), "v_avg": v_avg, "moving_frames": 0,
           "direction_error_deg": nan, "turn_rate_corr": nan,
           "turn_testable": False, "max_cmd_turn_deg": nan,
           "speed_corr": nan, "lean": None, "poses_ok": False,
           "body_travel_angle_median_deg": nan,
           "body_travel_angle_spread_deg": nan,
           "own_path_readable": False}
    if c2w is None or n_frames < 2:
        return out
    c2w = np.asarray(c2w, float)
    pos = c2w[:, :3, 3]
    steps = np.linalg.norm(np.diff(pos, axis=0), axis=1) if len(pos) > 1 else np.zeros(0)
    # a stationary or non-finite pose track has no travel direction to smooth
    if not np.isfinite(c2w).all() or not np.isfinite(steps).any() \
            or float(np.mean(steps)) <= 1e-12:
        return out
    path = path_from_poses(c2w, UP_CAM_START, R_CB, fps, window_s, v_avg)
    n = min(n_frames, len(path["direction"]), len(speed))
    speed, heading_cmd, turn_cmd = speed[:n], heading_cmd[:n], turn_cmd[:n]
    yaw = yaw[:n]
    direction = path["direction"][:n]
    up, e1, e2 = path["up"], path["e1"], path["e2"]
    dh = direction - (direction @ up)[:, None] * up[None, :]
    hxy = np.column_stack([dh @ e1, dh @ e2])
    with np.errstate(invalid="ignore"):
        heading_rec = np.unwrap(np.arctan2(hxy[:, 1], hxy[:, 0]))
    moving = (speed >= MOVING_SPEED) & path["usable"][:n] \
        & np.isfinite(direction).all(axis=1) & np.isfinite(hxy).all(axis=1)
    if moving.any():
        rel_rec = heading_rec - path["body_yaw"][0]
        rel_cmd = heading_cmd - yaw[0]
        err = np.abs(_wrap_deg(rel_rec[moving] - rel_cmd[moving]))
        dir_err = float(np.nanmedian(err)) if np.isfinite(err).any() else nan
        # signed travel angle in the recovered body frame, to test direction validity
        body_angle = _wrap_deg(heading_rec - np.asarray(path["body_yaw"][:n], float))
        body_med = float(np.nanmedian(body_angle[moving]))
        body_spread = float(np.nanmedian(np.abs(body_angle[moving] - body_med)))
        turn_rec = np.asarray(path["turn_rate"][:n], float)
        max_turn = float(np.degrees(np.nanmax(np.abs(turn_cmd[moving]))))
        testable = bool(moving.sum() >= MIN_MOVING and max_turn >= TURN_TEST_DEG)
        turn_corr = _corr(turn_cmd[moving], turn_rec[moving]) if testable else nan
        mean_speed = float(np.mean(speed[moving]))
        if mean_speed > 0:
            speed_corr = _corr(speed[moving] / mean_speed,
                               np.asarray(path["rel_speed"][:n], float)[moving])
        else:
            speed_corr = nan
    else:
        dir_err = turn_corr = max_turn = speed_corr = nan
        body_med = body_spread = nan
        testable = False
    readable = bool(math.isfinite(body_med) and math.isfinite(body_spread)
                    and abs(body_med) < BODY_ANGLE_MAX_DEG
                    and body_spread < BODY_ANGLE_SPREAD_MAX_DEG)
    out.update({
        "moving_frames": int(moving.sum()),
        "direction_error_deg": dir_err,
        "turn_rate_corr": turn_corr,
        "turn_testable": testable,
        "max_cmd_turn_deg": max_turn,
        "speed_corr": speed_corr,
        "body_travel_angle_median_deg": body_med,
        "body_travel_angle_spread_deg": body_spread,
        "own_path_readable": readable,
        "lean": np.asarray(path["lean"], float)[:n],
        "poses_ok": True,
    })
    return out


def motion_seen_share(mads: np.ndarray, speed_cmd: np.ndarray) -> dict:
    """Share of commanded moving pairs whose frame difference is at least MAD_FLOOR."""
    mads = np.asarray(mads, dtype=float)
    speed = np.asarray(speed_cmd, dtype=float)
    n = min(len(mads), len(speed) - 1)
    out = {"motion_seen_share": float("nan"), "commanded_moving_pairs": 0,
           "mad_median_cmd_moving": float("nan")}
    if n <= 0:
        return out
    pairs = (speed[:n] >= MOVING_SPEED) & (speed[1:n + 1] >= MOVING_SPEED)
    if not pairs.any():
        return out
    seen = mads[:n] >= MAD_FLOOR
    out["motion_seen_share"] = float(np.mean(seen[pairs]))
    out["commanded_moving_pairs"] = int(pairs.sum())
    out["mad_median_cmd_moving"] = float(np.median(mads[:n][pairs]))
    return out


def image_summary(mads: np.ndarray, flows: np.ndarray) -> dict:
    """Night 3 image-motion numbers from per-pair MAD and flow series."""
    mads = np.asarray(mads, dtype=float)
    flows = np.asarray(flows, dtype=float)
    nan = float("nan")
    if len(mads) == 0:
        return {"mad_median": nan, "mad_mean": nan, "mad_max": nan,
                "moving_pair_fraction": nan, "flow_median": nan, "flow_mean": nan,
                "still": False}
    frac = float(np.mean(mads >= MAD_FLOOR))
    return {
        "mad_median": float(np.median(mads)),
        "mad_mean": float(np.mean(mads)),
        "mad_max": float(np.max(mads)),
        "moving_pair_fraction": frac,
        "flow_median": float(np.median(flows)) if len(flows) else nan,
        "flow_mean": float(np.mean(flows)) if len(flows) else nan,
        "still": bool(np.median(mads) < MAD_FLOOR and frac < STILL_FRACTION),
    }


def _read_gray(path: Path):
    import cv2

    cap = cv2.VideoCapture(str(path))
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(fr)
    cap.release()
    return frames


def image_series(video: Path, with_full_frames: bool = False) -> dict:
    """Per-pair MAD, Farneback flow and (optionally) the full color frames."""
    import cv2

    frames_full = _read_gray(video)
    small = [cv2.resize(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY), (160, 90),
                       interpolation=cv2.INTER_AREA).astype(float)
             for fr in frames_full]
    mads, flows = [], []
    for i in range(len(small) - 1):
        mads.append(float(np.mean(np.abs(small[i + 1] - small[i]))))
        f = cv2.calcOpticalFlowFarneback(small[i].astype(np.uint8),
                                         small[i + 1].astype(np.uint8),
                                         None, 0.5, 3, 15, 3, 5, 1.2, 0)
        flows.append(float(np.mean(np.linalg.norm(f, axis=2))))
    out = {"frames": len(small), "mad": np.asarray(mads, float),
           "flow": np.asarray(flows, float)}
    if with_full_frames:
        out["frames_full"] = frames_full
    return out


def expansion_from_points(p0: np.ndarray, p1: np.ndarray, center: np.ndarray) -> float:
    """Median change in distance from the center across matched points, as scale minus 1."""
    p0 = np.asarray(p0, dtype=float)
    p1 = np.asarray(p1, dtype=float)
    c = np.asarray(center, dtype=float)
    if len(p0) == 0:
        return float("nan")
    r0 = np.linalg.norm(p0 - c, axis=1)
    r1 = np.linalg.norm(p1 - c, axis=1)
    ok = r0 >= 20.0
    if ok.sum() < 3:
        return float("nan")
    return float(np.median(r1[ok] / r0[ok]) - 1.0)


def expansion_series(frames: list) -> np.ndarray:
    """Per-pair radial expansion of matched Shi-Tomasi corners."""
    import cv2

    if not frames:
        return np.zeros(0, dtype=float)
    h, w = frames[0].shape[:2]
    center = np.array([w / 2.0, h / 2.0])
    grays = [cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY) for fr in frames]
    out = []
    for i in range(len(grays) - 1):
        g0, g1 = grays[i], grays[i + 1]
        pts = cv2.goodFeaturesToTrack(g0, maxCorners=200, qualityLevel=0.01,
                                      minDistance=8)
        value = float("nan")
        if pts is not None and len(pts) >= 3:
            p0 = pts.reshape(-1, 2).astype(np.float32)
            p1, st1, _ = cv2.calcOpticalFlowPyrLK(g0, g1, p0, None,
                                                  winSize=(21, 21), maxLevel=3)
            pb, st2, _ = cv2.calcOpticalFlowPyrLK(g1, g0, p1, None,
                                                  winSize=(21, 21), maxLevel=3)
            fb = np.linalg.norm((pb - p0).reshape(-1, 2), axis=1)
            keep = (st1.reshape(-1) == 1) & (st2.reshape(-1) == 1) & (fb < 1.0)
            if keep.sum() >= 3:
                value = expansion_from_points(p0[keep], p1.reshape(-1, 2)[keep],
                                              center)
        out.append(value)
    return np.asarray(out, float)


# ------------------------------------------------------------------ decisions and limits
def percentile() -> float:
    return float(PERCENT[0])


def path_limits(ref_rows: list[dict], path: str) -> dict:
    """Leave-one-path-out limits from the correct reference clips on other paths."""
    other = [r for r in ref_rows if r.get("path") != path]

    def pct(key, q, testable_only=False):
        vals = [float(r[key]) for r in other
                if (not testable_only or r.get("turn_testable"))
                and math.isfinite(_num(r.get(key)))]
        return float(np.percentile(vals, q)) if vals else float("nan")

    return {
        "direction_error_upper_deg": pct("direction_error_deg", 95.0),
        "turn_corr_lower": pct("turn_rate_corr", 5.0, testable_only=True),
        "speed_corr_lower": pct("speed_corr", 5.0),
        "motion_seen_lower": pct("motion_seen_share", 5.0),
        "n_reference": len(other),
    }


def classify_path(stats: dict, limits: dict, night3_still: bool | None) -> tuple[str, list[str]]:
    """Path status from the rule: nearly still, unsure, path not followed or path flown."""
    reasons = []
    share = _num(stats.get("motion_seen_share"))
    motion_lo = _num(limits.get("motion_seen_lower"))
    still = bool(night3_still)
    if still or (math.isfinite(share) and math.isfinite(motion_lo) and share < motion_lo):
        if still:
            reasons.append("night 3 still rule")
        if math.isfinite(share) and math.isfinite(motion_lo) and share < motion_lo:
            reasons.append(f"motion seen share {share:.2f} below {motion_lo:.2f}")
        return "nearly still", reasons
    if not stats.get("poses_ok") or not math.isfinite(_num(stats.get("motion_seen_share"))):
        reasons.append("poses or motion unavailable")
        return "unsure", reasons
    if int(stats.get("moving_frames", 0)) < MIN_MOVING:
        reasons.append(f"fewer than {MIN_MOVING} moving frames")
        return "unsure", reasons
    if not math.isfinite(_num(stats.get("direction_error_deg"))) or \
            not math.isfinite(_num(stats.get("speed_corr"))):
        reasons.append("direction error or speed correlation not finite")
        return "unsure", reasons
    if stats.get("turn_testable") and not math.isfinite(_num(stats.get("turn_rate_corr"))):
        reasons.append("turning is testable but its correlation is not finite")
        return "unsure", reasons
    bad = []
    dir_err = _num(stats.get("direction_error_deg"))
    dir_hi = _num(limits.get("direction_error_upper_deg"))
    if math.isfinite(dir_hi) and dir_err > dir_hi:
        bad.append(f"direction error {dir_err:.1f} deg above {dir_hi:.1f} deg")
    speed_corr = _num(stats.get("speed_corr"))
    speed_lo = _num(limits.get("speed_corr_lower"))
    if math.isfinite(speed_lo) and speed_corr < speed_lo:
        bad.append(f"speed correlation {speed_corr:.2f} below {speed_lo:.2f}")
    if stats.get("turn_testable"):
        turn_corr = _num(stats.get("turn_rate_corr"))
        turn_lo = _num(limits.get("turn_corr_lower"))
        if math.isfinite(turn_lo) and turn_corr < turn_lo:
            bad.append(f"turn correlation {turn_corr:.2f} below {turn_lo:.2f}")
    if bad:
        return "path not followed", bad
    return "path flown", reasons


def two_readings_limits(ref_rows: list[dict], model: str, path: str) -> dict:
    """5th to 95th percentile of the reader and camera gain on the model's other paths."""
    other = [r for r in ref_rows
             if r.get("model") == model and r.get("path") != path]
    out = {"n_reference": len(other)}
    for name, key in (("reader", "reader_gain_command"), ("camera", "camera_gain_command")):
        vals = [_num(r.get(key)) for r in other if math.isfinite(_num(r.get(key)))]
        out[f"{name}_lo"] = float(np.percentile(vals, 5.0)) if vals else float("nan")
        out[f"{name}_hi"] = float(np.percentile(vals, 95.0)) if vals else float("nan")
    return out


def two_readings(reader_gain: float, camera_gain: float, limits: dict) -> dict:
    """Whether reader and camera gains are both outside the limits on the same side."""
    rg, cg = _num(reader_gain), _num(camera_gain)
    r_lo, r_hi = _num(limits.get("reader_lo")), _num(limits.get("reader_hi"))
    c_lo, c_hi = _num(limits.get("camera_lo")), _num(limits.get("camera_hi"))
    r_low = math.isfinite(rg) and math.isfinite(r_lo) and rg < r_lo
    r_high = math.isfinite(rg) and math.isfinite(r_hi) and rg > r_hi
    c_low = math.isfinite(cg) and math.isfinite(c_lo) and cg < c_lo
    c_high = math.isfinite(cg) and math.isfinite(c_hi) and cg > c_hi
    agree_low = r_low and c_low
    agree_high = r_high and c_high
    side = "low" if agree_low else ("high" if agree_high else "")
    return {"two_reader_low": r_low, "two_reader_high": r_high,
            "two_camera_low": c_low, "two_camera_high": c_high,
            "two_readings_agree_wrong": bool(agree_low or agree_high),
            "two_readings_side": side}


def tilt_wrong(gain: float, lo: float = OLD_LO, hi: float = OLD_HI) -> bool:
    g = _num(gain)
    return bool(math.isfinite(g) and (g < lo or g > hi))


def new_tilt_wrong(gain: float, model: str, choice: dict) -> bool:
    g = _num(gain)
    lim = (choice or {}).get("per_model", {}).get(model)
    if not lim or not math.isfinite(g):
        return False
    centre, width = float(lim["centre"]), float(lim["width"])
    return bool(abs(g - centre) > width)


def verdict_for(path_status: str, tilt_wrong_command: bool, tilt_wrong_own_path: bool,
                two_agree: bool) -> str:
    """Exploratory verdict from path status and both tilt judgements."""
    if path_status != "path flown":
        return path_status if path_status != "path not followed" else "path not followed"
    if tilt_wrong_command and tilt_wrong_own_path:
        return "mistake by the model" if two_agree else "unsure"
    if bool(tilt_wrong_command) != bool(tilt_wrong_own_path):
        return "unsure"
    return "tilt agrees"


def still_by_candidate(row: dict, candidate: str, motion_limit: float = float("nan")) -> bool:
    """One pre-registered still rule candidate; a missing video is unmeasured here."""
    mad = _num(row.get("mad_median"))
    frac = _num(row.get("moving_pair_fraction"))
    share = _num(row.get("motion_seen_share"))
    if candidate == "C1":
        return bool(math.isfinite(mad) and math.isfinite(frac)
                    and mad < MAD_FLOOR and frac < STILL_FRACTION)
    if candidate == "C2":
        return bool(math.isfinite(mad) and mad < MAD_FLOOR)
    if candidate == "C3":
        return bool(math.isfinite(frac) and frac < STILL_FRACTION)
    if candidate == "C4":
        return bool(math.isfinite(share) and math.isfinite(motion_limit)
                    and share < motion_limit)
    raise ValueError(f"unknown still candidate {candidate!r}")


def path_outcome_amended(row: dict, candidate: str = "C2",
                         motion_limit: float = float("nan")) -> tuple[str, list[str]]:
    """Path outcome from readable facts: chosen still rule, then heading error."""
    mad = _num(row.get("mad_median"))
    if not math.isfinite(mad):
        return "nearly still", ["video missing or frame difference unmeasured"]
    if still_by_candidate(row, candidate, motion_limit):
        return "nearly still", [f"still rule {candidate} holds"]
    heading = _num(row.get("heading_err_deg"))
    if not math.isfinite(heading):
        return "unsure", ["heading error unavailable"]
    if heading > HEADING_MAX_DEG:
        return "path not followed", [
            f"heading error {heading:.1f} deg above {HEADING_MAX_DEG:g} deg"]
    return "path flown", []


def verdict_amended(path_status: str, reader_gain: float, camera_gain: float,
                    limits: dict, speed_unsure: bool = False) -> str:
    """Amended verdict: path outcome, then reader and camera wrong on the same side."""
    if path_status != "path flown":
        return path_status
    tr = two_readings(reader_gain, camera_gain, limits)
    r_wrong = tr["two_reader_low"] or tr["two_reader_high"]
    c_wrong = tr["two_camera_low"] or tr["two_camera_high"]
    if speed_unsure:
        return "unsure"
    if tr["two_readings_agree_wrong"]:
        return "mistake by the model"
    if not r_wrong and not c_wrong:
        return "tilt agrees"
    return "unsure"


def still_candidates(row: dict, motion_limit: float) -> dict:
    """The four pre-registered still rule candidates for one clip."""
    mad = _num(row.get("mad_median"))
    frac = _num(row.get("moving_pair_fraction"))
    share = _num(row.get("motion_seen_share"))
    c1 = bool(mad < MAD_FLOOR and frac < STILL_FRACTION)
    c2 = bool(mad < MAD_FLOOR)
    c3 = bool(frac < STILL_FRACTION)
    c4 = bool(math.isfinite(share) and math.isfinite(motion_limit)
              and share < motion_limit)
    return {"C1": c1, "C2": c2, "C3": c3, "C4": c4}


def select_still_rule(rows: list[dict], s7_row: dict | None,
                      limits_by_path: dict) -> tuple[str | None, list[dict]]:
    """Choose the simplest candidate that flags s7 with the fewest correct flags."""
    order = ("C1", "C3", "C2", "C4")
    flagged = {k: [] for k in order}
    s7_flags = {}
    if s7_row is not None:
        s7_flags = still_candidates(s7_row, _num(limits_by_path.get(s7_row["path"], {})
                                                 .get("motion_seen_lower")))
    for r in rows:
        lim = _num(limits_by_path.get(r["path"], {}).get("motion_seen_lower"))
        flags = still_candidates(r, lim)
        for k in order:
            if flags[k]:
                flagged[k].append(f"{r['job']}/{r['model']}/{r['path']}/{r['clip_id']}")
    out = []
    for k in order:
        out.append({"candidate": k,
                    "flagged_correct": len(flagged[k]),
                    "n_correct": len(rows),
                    "s7_seed43_flagged": bool(s7_flags.get(k, False)),
                    "flagged_clips": flagged[k]})
    eligible = [o for o in out if o["s7_seed43_flagged"]]
    chosen = None
    if eligible:
        best = min(o["flagged_correct"] for o in eligible)
        chosen = next(o["candidate"] for o in out
                      if o["candidate"] in {e["candidate"] for e in eligible}
                      and o["flagged_correct"] == best)
        # ties follow the pre-registered order C1, C3, C2, C4
        for k in order:
            hit = [e for e in eligible if e["candidate"] == k and e["flagged_correct"] == best]
            if hit:
                chosen = k
                break
    for o in out:
        o["chosen"] = bool(o["candidate"] == chosen)
    return chosen, out


# ------------------------------------------------------------------ loading
def _paths(paths_npz: Path = PATHS_NPZ) -> dict[str, dict[str, np.ndarray]]:
    npz = np.load(paths_npz)
    keys = ("pos", "vel", "acc", "yaw", "roll", "pitch", "lean_req", "tilt_req")
    out: dict[str, dict[str, np.ndarray]] = {}
    for name in sorted({k.split("__")[0] for k in npz.files}):
        if any(f"{name}__{s}" in npz.files for s in keys):
            out[name] = {s: np.asarray(npz[f"{name}__{s}"], float)
                         for s in keys if f"{name}__{s}" in npz.files}
    return out


def _video_for(job: str, model: str, tag: str, clip_id: str) -> Path:
    if job == SEED44_JOB:
        return SEED44_CLIPS / clip_id / "clip.mp4"
    return CLIPS_ROOT / model / tag / clip_id / "clip.mp4"


def _stem(model: str, tag: str, clip_id: str, level: str) -> str:
    return f"{model}__{tag}__{clip_id}__{level}"


def seed44_jobs(paths_npz: Path = PATHS_NPZ) -> dict[str, list[dict]]:
    """Job lists for reading the three seed 44 SolarWM clips (orig and zero_0)."""
    paths = _paths(Path(paths_npz))
    read, motion, orig = [], [], []
    for path, picture in SEED44_CLIPS_SPEC:
        clip_id = f"{path}__{picture}__correct"
        lean = np.where(np.isfinite(paths[path]["lean_req"]), paths[path]["lean_req"], 0.0)
        base = {"job": SEED44_JOB, "model": "solarwm", "tag": SEED44_TAG,
                "clip_id": clip_id, "f_px": 432.0,
                "src": f"t14/solarwm/{SEED44_TAG}/{clip_id}", "src_volume": "r",
                "lean_req": lean.tolist()}
        read.append({**base, "levels": ["orig", "zero_0"], "inputs": ["whole"]})
        motion.append({**base, "levels": ["zero_0"]})
        orig.append({**base, "levels": ["orig"]})
    return {"own_seed44_read.json": read,
            "own_seed44_motion.json": motion,
            "own_seed44_orig_motion.json": orig}


def write_seed44_jobs(paths_npz: Path = PATHS_NPZ, out_dir: Path = JOBS_DIR) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in seed44_jobs(paths_npz).items():
        (out_dir / name).write_text(json.dumps(rows, indent=1))
        print(name, len(rows), "jobs")


def load_population(jobs: tuple[str, ...] = ("testA", "testA43")) -> list[dict]:
    """All part A orig rows of the requested jobs, plus seed44 when its files exist."""
    rows: list[dict] = []
    specs = []
    for job in jobs:
        path = (ROOT / "results/t13/test/versions.csv" if job == "testA"
                else ROOT / "results/t13/test_seed43/versions.csv")
        specs.append((job, path))
    for job, path in specs:
        for raw in load_versions(path, job, "A"):
            if raw.get("level") != "orig":
                continue
            row = dict(raw)
            row["job"] = job
            row["correct"] = _truth(raw.get("correct"))
            row["eligible"] = _truth(raw.get("eligible"))
            row["still"] = _truth(raw.get("still"))
            rows.append(row)
    # seed 44 clips are judged when the read and motion files have arrived
    if SEED44_READ.exists() and SEED44_MOTION.exists():
        paths = _paths()
        for path, picture in SEED44_CLIPS_SPEC:
            clip_id = f"{path}__{picture}__correct"
            stem = _stem("solarwm", SEED44_TAG, clip_id, "orig")
            motion_file = SEED44_MOTION / f"{stem}.npz"
            read_file = SEED44_READ / f"{stem}.json"
            if not motion_file.exists() or not read_file.exists():
                continue
            cmd = paths[path]
            lean = np.asarray(cmd["lean_req"], float)
            tilt = np.asarray(cmd["tilt_req"], float)
            frames, spread = _lean_spread_deg(lean)
            still = None
            video = _video_for(SEED44_JOB, "solarwm", SEED44_TAG, clip_id)
            if video.exists():
                series = image_series(video)
                still = image_summary(series["mad"], series["flow"])["still"]
            heading, turn = heading_error(motion_file, cmd)
            eligible = bool(frames >= 24 and math.isfinite(spread) and spread >= 2.0
                            and still is False)
            correct = bool(eligible and math.isfinite(heading) and heading <= 15.0)
            rows.append({
                "job": SEED44_JOB, "part": "A", "model": "solarwm",
                "tag": SEED44_TAG, "path": path, "picture": picture,
                "clip_id": clip_id, "clip": clip_id, "level": "orig", "kind": "orig",
                "size": float("nan"), "arm": "correct",
                "required_tilt_deg": float(np.nanmax(tilt)),
                "tilt_group": "", "frames": frames, "spread_deg": spread,
                "still": still, "heading_err_deg": heading,
                "commanded_turn_deg": turn, "base_eligible": eligible,
                "eligible": eligible, "correct": correct,
            })
    return rows


def _read_choice() -> dict:
    try:
        return json.loads(CHOICE.read_text())
    except (OSError, ValueError):
        return {}


# ------------------------------------------------------------------ diagnostics
def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def s7_provenance(row: dict, paths: dict, rule_path: Path = RULE) -> dict:
    """Check the s7 seed 43 clip file, input picture, meta and path records."""
    import cv2

    out = {"clip": str(_video_for(row["job"], row["model"], row["tag"], row["clip_id"])),
           "checks": {}}
    clip = _video_for(row["job"], row["model"], row["tag"], row["clip_id"])
    inp = ROOT / "data/t13/inputs/testA/solarwm/s7__p08__correct"
    if clip.exists():
        out["clip_sha256"] = _sha256(clip)
    for name in ("image.png", "poses.npy", "meta.json", "prompt.txt"):
        p = inp / name
        if p.exists():
            out[f"input_{name}_sha256"] = _sha256(p)
    meta_path = inp / "meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        cmd = paths["s7"]
        peak = float(np.nanmax(cmd["tilt_req"]))
        out["checks"]["meta_path"] = meta.get("path") == "s7"
        out["checks"]["meta_picture"] = meta.get("picture") == "p08"
        out["checks"]["meta_peak_matches_path"] = bool(
            abs(float(meta.get("commanded_peak_deg", float("nan"))) - peak) < 1e-6)
        out["checks"]["meta_model"] = meta.get("model") == "solarwm"
        out["meta"] = meta
    job_file = ROOT / "data/t13/jobs/testA43_read.json"
    if job_file.exists():
        jobs = json.loads(job_file.read_text())
        hit = [j for j in jobs if j.get("clip_id") == "s7__p08__correct"]
        if hit:
            jl = np.asarray(hit[0]["lean_req"], float)
            pl = np.where(np.isfinite(paths["s7"]["lean_req"]),
                          paths["s7"]["lean_req"], 0.0)
            out["checks"]["job_lean_req_matches_path"] = bool(
                jl.shape == pl.shape and np.allclose(jl, pl, atol=1e-9))
    # first frame against the input picture
    if clip.exists():
        cap = cv2.VideoCapture(str(clip))
        ok, fr = cap.read()
        cap.release()
        ref = cv2.imread(str(inp / "image.png"))
        if ok and ref is not None:
            ref_r = cv2.resize(ref, (fr.shape[1], fr.shape[0]))
            a = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY).astype(float)
            b = cv2.cvtColor(ref_r, cv2.COLOR_BGR2GRAY).astype(float)
            corr = float(np.corrcoef(a.ravel(), b.ravel())[0, 1])
            out["first_frame_mad"] = float(np.mean(np.abs(a - b)))
            out["first_frame_corr"] = corr
            out["checks"]["first_frame_matches_picture"] = bool(corr > 0.8)
    return out


def suspect_diagnostics(rows: list[dict], paths: dict) -> dict:
    """Image motion, flow and expansion over time for the suspect and comparison clips."""
    out = {}
    for r in rows:
        if r["path"] not in (*SUSPECT_PATHS, *COMPARE_PATHS):
            continue
        video = _video_for(r["job"], r["model"], r["tag"], r["clip_id"])
        if not video.exists():
            continue
        series = image_series(video, with_full_frames=True)
        mads, flows = series["mad"], series["flow"]
        summary = image_summary(mads, flows)
        speed, heading, turn = command_headings(paths[r["path"]]["vel"])
        share = motion_seen_share(mads, speed)
        expansion = expansion_series(series.pop("frames_full"))
        key = f"{r['job']}/{r['model']}/{r['tag']}/{r['clip_id']}"
        out[key] = {
            "job": r["job"], "model": r["model"], "tag": r["tag"],
            "path": r["path"], "clip_id": r["clip_id"],
            "speed_cmd": speed, "mad": mads, "flow": flows,
            "expansion": expansion, **summary, **share,
        }
    s7 = next((r for r in rows if r["job"] == "testA43"
               and r["path"] == "s7" and r["model"] == "solarwm"), None)
    if s7 is not None:
        out["provenance_s7_seed43"] = s7_provenance(s7, paths)
    return out


def recount_night3(rows: list[dict], still_flags: dict[str, list[str]]) -> dict:
    """Night 3 correct-flight counts and zero-size rejections under each still candidate."""
    out = {}
    for cand, flagged in still_flags.items():
        flag = set(flagged)
        kept = [r for r in rows if f"{r['job']}/{r['model']}/{r['path']}/{r['clip_id']}" not in flag]
        out[cand] = {
            "flagged": len(flagged),
            "kept_correct": len(kept),
            "n_correct": len(rows),
            "flagged_clips": sorted(flag),
        }
    return out


# ------------------------------------------------------------------ run
def _write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("")
        return
    keys = fieldnames or list(rows[0].keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})


def run(out_dir: Path = OUT_DIR) -> dict:
    import cv2  # noqa: F401  (fails here unless run in the gpu environment)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rule = load_rule()
    paths = _paths()
    choice = _read_choice()
    rows = load_population()
    ref_rows_all = [r for r in rows if r["job"] in ("testA", "testA43")]
    ref_correct = [r for r in ref_rows_all if r["correct"] is True]

    # per-clip path statistics and motion
    for r in rows:
        cmd = paths[r["path"]]
        stem = _stem(r["model"], r["tag"], r["clip_id"], "orig")
        motion_file = _motion_dir(r["job"]) / f"{stem}.npz"
        read_file = _read_dir(r["job"]) / f"{stem}.json"
        if not read_file.exists():
            # testA43 has no orig reading; zero_0 is the untouched clip and the same frames
            alt = _read_dir(r["job"]) / f"{_stem(r['model'], r['tag'], r['clip_id'], 'zero_0')}.json"
            if alt.exists():
                read_file = alt
        c2w = motion_poses(motion_file) if motion_file.exists() else None
        stats = path_stats(c2w, cmd)
        video = _video_for(r["job"], r["model"], r["tag"], r["clip_id"])
        img = {"mad_median": float("nan"), "mad_mean": float("nan"),
               "mad_max": float("nan"), "moving_pair_fraction": float("nan"),
               "flow_median": float("nan"), "flow_mean": float("nan"),
               "still": r.get("still"), "motion_seen_share": float("nan"),
               "commanded_moving_pairs": 0, "mad_median_cmd_moving": float("nan")}
        if video.exists():
            series = image_series(video)
            img.update(image_summary(series["mad"], series["flow"]))
            img.update(motion_seen_share(series["mad"], command_headings(cmd["vel"])[0]))
        reader = reader_leans(read_file).get("whole") if read_file.exists() else None
        camera = camera_lean(motion_file) if motion_file.exists() else None
        lean_cmd = np.asarray(cmd["lean_req"], float)
        tilt = np.asarray(cmd["tilt_req"], float)
        s3_cmd = _num(combined_stats(reader, camera, lean_cmd, tilt)["s3_gain"])
        own_lean = stats.get("lean")
        readable = bool(stats.get("own_path_readable"))
        s3_own = _num(combined_stats(reader, camera, own_lean, tilt)["s3_gain"]) \
            if readable and own_lean is not None else float("nan")
        reader_cmd = _num(score(lean_cmd, reader, tilt).get("gain")) if reader is not None else float("nan")
        camera_cmd = _num(score(lean_cmd, camera, tilt).get("gain")) if camera is not None else float("nan")
        reader_own = (_num(score(own_lean, reader, tilt).get("gain"))
                      if readable and reader is not None and own_lean is not None else float("nan"))
        camera_own = (_num(score(own_lean, camera, tilt).get("gain"))
                      if readable and camera is not None and own_lean is not None else float("nan"))
        stored_s3 = _num(r.get("s3_gain_whole"))
        if not math.isfinite(s3_cmd) and math.isfinite(stored_s3):
            s3_cmd = stored_s3
        r.update({
            "correct": bool(r["correct"]) if r.get("correct") is not None else False,
            "eligible": bool(r["eligible"]) if r.get("eligible") is not None else False,
            "night3_still": r.get("still"),
            **{k: stats.get(k) for k in ("n_frames", "moving_frames", "v_avg",
                                         "direction_error_deg", "turn_rate_corr",
                                         "turn_testable", "max_cmd_turn_deg",
                                         "speed_corr", "poses_ok",
                                         "body_travel_angle_median_deg",
                                         "body_travel_angle_spread_deg",
                                         "own_path_readable")},
            **img,
            "s3_gain_command": s3_cmd, "s3_gain_own_path": s3_own,
            "s3_gain_command_stored": stored_s3,
            "reader_gain_command": reader_cmd, "camera_gain_command": camera_cmd,
            "reader_gain_own_path": reader_own, "camera_gain_own_path": camera_own,
        })

    # leave-one-path-out path limits and decisions
    limits_by_path = {}
    for r in rows:
        p = r["path"]
        if p not in limits_by_path:
            limits_by_path[p] = path_limits(ref_correct, p)
        lim = limits_by_path[p]
        r.update({f"limit_{k}": lim.get(k) for k in
                  ("direction_error_upper_deg", "turn_corr_lower",
                   "speed_corr_lower", "motion_seen_lower", "n_reference")})
        status, reasons = classify_path(r, lim, r.get("night3_still"))
        r["dpvo_path_status"] = status
        r["dpvo_path_reasons"] = "; ".join(reasons)

    # still rule candidates on the night 3 correct reference clips
    s7_row = next((r for r in rows if r["job"] == "testA43" and r["path"] == "s7"
                   and r["model"] == "solarwm"), None)
    chosen_still, still_table = select_still_rule(ref_correct, s7_row, limits_by_path)
    still_flags = {o["candidate"]: o["flagged_clips"] for o in still_table}
    night3_recount = recount_night3(ref_correct, still_flags)

    # two-reading limits per clip (model and path) and tilt decisions
    two_lim_cache = {}
    for r in rows:
        key = (r["model"], r["path"])
        if key not in two_lim_cache:
            two_lim_cache[key] = two_readings_limits(ref_correct, *key)
        tl = two_lim_cache[key]
        r.update({f"two_{k}": v for k, v in tl.items()})
        tr = two_readings(r["reader_gain_command"], r["camera_gain_command"], tl)
        r.update(tr)
        r["tilt_wrong_command"] = tilt_wrong(r["s3_gain_command"])
        r["tilt_wrong_own_path"] = tilt_wrong(r["s3_gain_own_path"]) \
            if r["own_path_readable"] else False
        r["own_path_note"] = "" if r["own_path_readable"] else "own path not readable"
        r["new_wrong_command"] = new_tilt_wrong(r["s3_gain_command"], r["model"], choice)
        r["new_wrong_own_path"] = (new_tilt_wrong(r["s3_gain_own_path"], r["model"], choice)
                                   if r["own_path_readable"] else False)
        lim = limits_by_path[r["path"]]
        r["path_status"], reasons = path_outcome_amended(
            r, chosen_still or "C2", _num(lim.get("motion_seen_lower")))
        r["path_reasons"] = "; ".join(reasons)
        r["speed_unsure"] = bool(r["path_status"] == "path flown"
                                 and r["path"] in ("m1", "s2"))
        r["speed_note"] = ("expansion cannot exclude a speed 25 to 35 percent above "
                           "the command" if r["speed_unsure"] else "")
        r["verdict"] = verdict_amended(r["path_status"], r["reader_gain_command"],
                                       r["camera_gain_command"], tl,
                                       bool(r["speed_unsure"]))
        r["verdict_old_rule"] = verdict_for(r["dpvo_path_status"], r["tilt_wrong_command"],
                                            r["tilt_wrong_own_path"],
                                            bool(r["two_readings_agree_wrong"]))

    # suspects diagnostics and provenance
    suspects = suspect_diagnostics(rows, paths)

    # outputs
    fields = list(rows[0].keys())
    _write_csv(out_dir / "clips.csv", rows, fields)
    path_rows = []
    for path in sorted({r["path"] for r in rows}):
        sub = [r for r in rows if r["path"] == path]
        sub_c = [r for r in sub if r["correct"]]
        entry = {"path": path, "clips": len(sub), "correct": len(sub_c),
                 "suspect": path in SUSPECT_PATHS}
        for status in ("path flown", "path not followed", "nearly still", "unsure"):
            entry[f"n_{status.replace(' ', '_')}"] = sum(
                1 for r in sub_c if r["path_status"] == status)
        for ver in ("mistake by the model", "path not followed", "nearly still",
                    "unsure", "tilt agrees"):
            entry[f"v_{ver.replace(' ', '_')}"] = sum(
                1 for r in sub_c if r["verdict"] == ver)
        path_rows.append(entry)
    _write_csv(out_dir / "paths.csv", path_rows)
    _write_csv(out_dir / "still_rules.csv",
               [{k: o[k] for k in ("candidate", "flagged_correct", "n_correct",
                                   "s7_seed43_flagged", "chosen")}
                for o in still_table])
    (out_dir / "limits.json").write_text(json.dumps(
        _clean({"by_path": limits_by_path,
                "two_readings": {f"{m}|{p}": v for (m, p), v in two_lim_cache.items()},
                "rule": rule}), indent=1))
    (out_dir / "suspects.json").write_text(json.dumps(_clean(suspects), indent=1))
    summary = {
        "n_clips": len(rows),
        "n_correct": len(ref_correct),
        "clips_by_job": {j: sum(1 for r in rows if r["job"] == j)
                         for j in sorted({r["job"] for r in rows})},
        "path_status_correct": {s: sum(1 for r in ref_correct if r["path_status"] == s)
                                for s in ("path flown", "path not followed",
                                          "nearly still", "unsure")},
        "own_path_readable_correct": sum(1 for r in ref_correct if r["own_path_readable"]),
        "dpvo_path_status_correct": {s: sum(1 for r in ref_correct
                                            if r["dpvo_path_status"] == s)
                                     for s in ("path flown", "path not followed",
                                               "nearly still", "unsure")},
        "verdict_correct": {v: sum(1 for r in ref_correct if r["verdict"] == v)
                            for v in ("mistake by the model", "path not followed",
                                      "nearly still", "unsure", "tilt agrees")},
        "still_rule_chosen": chosen_still,
        "still_rules": still_table,
        "night3_recount": night3_recount,
        "s3_command_max_abs_diff_vs_stored": float(np.nanmax([
            abs(r["s3_gain_command"] - r["s3_gain_command_stored"])
            for r in rows if math.isfinite(_num(r.get("s3_gain_command_stored")))
            and math.isfinite(_num(r.get("s3_gain_command")))])),
        "suspects": {k: {kk: v[kk] for kk in
                         ("job", "model", "tag", "path", "clip_id", "mad_median",
                          "moving_pair_fraction", "motion_seen_share", "flow_median",
                          "still")
                         if kk in v}
                     for k, v in suspects.items() if "path" in v},
        "seed44_present": any(r["job"] == SEED44_JOB for r in rows),
    }
    (out_dir / "summary.json").write_text(json.dumps(_clean(summary), indent=1))
    return summary


def parse_args(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    ap.add_argument("--write-seed44-jobs", action="store_true")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.write_seed44_jobs:
        write_seed44_jobs()
        return 0
    summary = run(args.out)
    print(json.dumps(_clean({k: summary[k] for k in
                             ("n_clips", "n_correct", "path_status_correct",
                              "verdict_correct", "still_rule_chosen",
                              "seed44_present")}), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
