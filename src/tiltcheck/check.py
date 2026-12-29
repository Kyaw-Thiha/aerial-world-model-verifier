"""The one-clip tilt check: measurement, verdict and plain refusal."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

from experiments.t13_score import version_statistics
from experiments.t14_blind import delay_s
from experiments.t14_check import centre_for, verdict as frozen_verdict, width_for
from src.depicted.retilt import error_deg
from src.tiltcheck import limits as limits_mod
from src.tiltcheck import readings as readings_mod
from src.tiltcheck.diagnose import assess
from src.tiltcheck.path import load_path, match_to_frames, path_follow_stats
from src.tiltcheck.video import VideoError, mad_median, video_info

MIN_FRAMES_HARD = 24
MIN_SPREAD_HARD = 2.0
STILL_MAD_FLOOR = 1.0
SIGMA_FRAMES = 16.0


class Refusal(Exception):
    """The check cannot run on this input; the message says why."""


def _series_error_deg(reader: np.ndarray | None, camera: np.ndarray | None,
                      lean: np.ndarray, tilt: np.ndarray) -> float | None:
    """RMS angle in degrees between the combined shown lean and the required lean."""
    if reader is None or camera is None:
        return None
    n = min(len(reader), len(camera), len(lean), len(tilt))
    if n < 2:
        return None
    rd = np.array(reader[:n], dtype=float, copy=True)
    cam = np.array(camera[:n], dtype=float, copy=True)
    ok = np.isfinite(rd).all(axis=1) & np.isfinite(cam).all(axis=1)
    if ok.sum() < 2:
        return None
    if not ok.all():
        idx = np.arange(n)
        for col in range(2):
            rd[:, col] = np.interp(idx, idx[ok], rd[ok, col])
            cam[:, col] = np.interp(idx, idx[ok], cam[ok, col])
    smooth = gaussian_filter1d(rd - cam, sigma=SIGMA_FRAMES, axis=0, mode="reflect")
    s3 = cam + smooth
    use = np.isfinite(lean[:n]).all(axis=1) & np.isfinite(s3).all(axis=1)
    if not use.any():
        return None
    ang = error_deg(s3[use], np.asarray(lean[:n])[use])
    ang = np.asarray(ang, dtype=float)
    ang = ang[np.isfinite(ang)]
    if len(ang) == 0:
        return None
    return float(np.sqrt(np.mean(ang ** 2)))


def _fov_or_path(fov: float | None, path_data: dict) -> float:
    """The horizontal field of view; --fov wins over the path csv fov_deg column."""
    if fov is None:
        fov = path_data.get("fov_deg")
    if fov is None:
        raise Refusal("--fov is required: horizontal field of view in degrees "
                      "(or a fov_deg column in the path csv)")
    if not math.isfinite(float(fov)) or not (0.0 < float(fov) < 180.0):
        raise Refusal("--fov must be a horizontal field of view in degrees between 0 and 180")
    return float(fov)


def _frame_times(path_data: dict, fps: float, n_frames: int) -> np.ndarray:
    frame_times = np.arange(n_frames, dtype=float) / fps
    t_end = float(path_data["t"][-1])
    t_start = float(path_data["t"][0])
    if t_end < frame_times[-1] - 0.5 / fps - 1e-9:
        raise Refusal(
            f"the path ends at {t_end:.3f} s but the video has {n_frames} frames "
            f"to {frame_times[-1]:.3f} s; the path is shorter than the video")
    if t_start > frame_times[0] + 0.5 / fps + 1e-9:
        raise Refusal(
            f"the path starts at {t_start:.3f} s after the video starts at "
            f"{frame_times[0]:.3f} s; times cannot be matched")
    return frame_times


def _analyse(video: Path | None, path_data: dict, info: dict, readings: dict,
             limits: dict | None) -> dict:
    """Compute the gain-check statistics for one clip from loaded path, info and readings."""
    min_spread = float((limits or {}).get("min_spread_deg", MIN_SPREAD_HARD))
    min_frames = max(MIN_FRAMES_HARD, int((limits or {}).get("min_frames", MIN_FRAMES_HARD)))
    max_heading = float((limits or {}).get("max_heading_err_deg", 15.0))

    fps = float(info["fps"])
    n_frames = int(info["n_frames"])
    frame_times = _frame_times(path_data, fps, n_frames)

    lean, tilt = match_to_frames(path_data, frame_times)
    spread = float(path_data.get("spread_deg", float("nan")))
    if not math.isfinite(spread) or spread < min_spread:
        raise Refusal(
            f"the required tilt changes too little (spread {spread:.2f} degrees, under "
            f"{min_spread:g} degrees); the check says nothing on such a flight")

    reader = readings.get("reader") or {}
    rd = reader.get("whole")
    rd = None if rd is None else np.asarray(rd, dtype=float)[:n_frames]
    camera = readings.get("camera")
    cam = None if camera is None else np.asarray(camera, dtype=float)[:n_frames]
    n = min(n_frames, len(lean), len(tilt),
            len(rd) if rd is not None else 0,
            len(cam) if cam is not None else 0)
    if rd is not None:
        rd = rd[:n]
    if cam is not None:
        cam = cam[:n]
    lean_n, tilt_n = lean[:n], tilt[:n]
    usable = np.zeros(n, dtype=bool)
    if n > 0 and rd is not None and cam is not None:
        usable = (np.isfinite(rd).all(axis=1) & np.isfinite(cam).all(axis=1)
                  & np.isfinite(lean_n).all(axis=1) & np.isfinite(tilt_n))
    usable_frames = int(usable.sum())
    if usable_frames < min_frames:
        missing = []
        if rd is None:
            missing.append("the reader reading for input whole")
        if cam is None:
            missing.append("the camera motion reading")
        extra = " (" + " and ".join(missing) + " is missing)" if missing else ""
        raise Refusal(
            f"only {usable_frames} usable frames, under {min_frames}{extra}; "
            "the check needs at least 24 frames with finite reader, camera and required lean")

    stats = version_statistics({"whole": rd}, cam, lean_n, tilt_n)
    gain = float(stats.get("s3_gain_whole", float("nan")))
    error_est = _series_error_deg(rd, cam, lean_n, tilt_n)
    cam_delay = (delay_s(lean_n, cam, fps)
                 if cam is not None and n > 0 and fps > 0 else float("nan"))

    mad = None
    if video is not None and Path(video).exists():
        mad = mad_median(Path(video))
    still = None if mad is None else bool(mad < STILL_MAD_FLOOR)
    c2w = readings.get("c2w")
    heading = {"heading_error_deg": float("nan"), "commanded_turn_deg": float("nan"),
               "n_heading_frames": 0}
    if c2w is not None:
        c2w_arr = np.asarray(c2w, dtype=float)
        if c2w_arr.ndim == 3 and len(c2w_arr) > 1:
            heading = path_follow_stats(c2w_arr[:min(len(c2w_arr), n_frames)], path_data)
    if still is True:
        status, status_reason = "path not followed", (
            f"the picture is still (median frame difference {mad:.2f} below "
            f"{STILL_MAD_FLOOR:g})")
    elif math.isfinite(heading["heading_error_deg"]) and heading["n_heading_frames"] >= 2:
        if heading["heading_error_deg"] > max_heading:
            status, status_reason = "path not followed", (
                f"the heading error is {heading['heading_error_deg']:.1f} degrees, "
                f"above {max_heading:g} degrees; the video does not follow the path")
        else:
            status, status_reason = "followed", "the video follows the commanded heading"
    else:
        status, status_reason = "unsure", (
            "cannot compare the video motion direction with the path (too few moving frames)")

    return {
        "path_data": path_data, "readings": readings, "stats": stats,
        "gain": gain, "estimated_error_deg": error_est, "camera_delay_s": cam_delay,
        "usable_frames": usable_frames, "n_frames": n_frames, "n_used": n,
        "spread_deg": spread, "still": still, "mad_median": mad,
        "heading": heading, "path_status": status, "path_reason": status_reason,
        "limits_context": {"min_frames": min_frames, "min_spread_deg": min_spread,
                           "max_heading_err_deg": max_heading},
    }


def measure_clip(video: Path | None, path_csv: Path | str, fov: float | None,
                 readings_values: list[str] | None, limits: dict | None = None) -> dict:
    """Load readings, match the path by time and compute the statistics for one clip."""
    path_data = load_path(path_csv)

    if readings_values is not None:
        reader_path, motion_path = readings_mod.find_saved(
            readings_values, Path(video) if video is not None else Path("clip.mp4"))
        readings = readings_mod.load_saved(reader_path, motion_path)
        fallback = {"fps": readings.get("fps"),
                    "n_frames": readings.get("n_input") or readings.get("reader_frames")}
        if video is not None and Path(video).exists():
            info = video_info(Path(video), fallback=fallback)
        else:
            info = video_info(Path(video), fallback=fallback) if video is not None else None
            if info is None:
                if not (fallback["fps"] and fallback["n_frames"]):
                    raise Refusal("the saved readings do not carry a frame rate and frame "
                                  "count; pass a readable video file")
                info = {"fps": float(fallback["fps"]),
                        "n_frames": int(fallback["n_frames"]), "width": 0, "height": 0}
    else:
        if video is None:
            raise Refusal("no video given")
        if fov is None:
            raise Refusal("--fov is required: horizontal field of view in degrees")
        try:
            info = video_info(Path(video))
        except VideoError as e:
            raise Refusal(str(e)) from e
        if info["width"] <= 0:
            raise Refusal(f"cannot read the frame width of {video}; --fov needs the width")
        # pinhole focal length from the horizontal field of view
        f_px = (float(info["width"]) / 2.0) / math.tan(math.radians(fov) / 2.0)
        try:
            readings = readings_mod.run_local(Path(video), f_px)
        except readings_mod.ReadingsError as e:
            raise Refusal(str(e)) from e
        if readings.get("fps"):
            info = {**info, "fps": float(readings["fps"]),
                    "n_frames": int(readings.get("n_input") or info["n_frames"])}

    return _analyse(video, path_data, info, readings, limits)


def _sentence(verdict: str, reason: str, gain: float | None, error_deg: float | None,
              model: str, centre: float, width: float, source: str,
              note: str | None = None) -> str:
    g = "not available" if gain is None or not math.isfinite(gain) else f"{gain:.3f}"
    e = ("not available" if error_deg is None or not math.isfinite(error_deg)
         else f"{error_deg:.2f} degrees")
    lim = (f"limits {model} centre {centre:.3f} width {width:.3f} "
           f"(pass {centre - width:.3f} to {centre + width:.3f})")
    tail = f"; {note}" if note else ""
    return (f"{verdict}: {reason}; gain {g}; estimated error {e}; {lim}; "
            f"limits source {source}{tail}.")


def run_check(video: Path | str, path_csv: Path | str | None, fov: float | None,
              model: str | None, limits_file: str | None,
              readings_values: list[str] | None) -> dict:
    """Run the check and return the verdict json payload, or raise Refusal."""
    video = Path(video) if video is not None else None
    if video is None:
        raise Refusal("no video given")
    if not video.exists():
        raise Refusal(f"video file not found: {video}")
    if path_csv is None:
        raise Refusal("--path is required: the commanded path csv")
    try:
        path_data = load_path(path_csv)
    except ValueError as e:
        raise Refusal(str(e)) from e
    fov = _fov_or_path(fov, path_data)
    try:
        limits, model_name = limits_mod.resolve_limits(model, limits_file)
        limits_error = None
    except limits_mod.LimitsError as e:
        limits, model_name, limits_error = None, None, str(e)

    readings = None
    missing_motion = None
    if readings_values is not None:
        try:
            reader_path, motion_path = readings_mod.find_saved_parts(readings_values, video)
            readings = readings_mod.load_saved(reader_path, motion_path) if motion_path \
                else readings_mod.load_reader(reader_path)
            if motion_path is None:
                missing_motion = "no DPVO npz given (the camera motion reading is missing)"
            fallback = {"fps": readings.get("fps"),
                        "n_frames": readings.get("n_input") or readings.get("reader_frames")}
            try:
                info = video_info(video, fallback=fallback)
            except VideoError as e:
                raise Refusal(str(e)) from e
        except readings_mod.ReadingsError as e:
            raise Refusal(str(e)) from e
    else:
        missing = readings_mod.missing_reader_stack()
        if missing:
            raise Refusal(readings_mod.install_hint())
        try:
            info = video_info(video)
        except VideoError as e:
            raise Refusal(str(e)) from e
        if info["width"] <= 0:
            raise Refusal(f"cannot read the frame width of {video}; --fov needs the width")
        # pinhole focal length from the horizontal field of view
        f_px = (float(info["width"]) / 2.0) / math.tan(math.radians(fov) / 2.0)
        dpvo_why = readings_mod.dpvo_unavailable() if limits is not None else None
        try:
            if limits is not None and dpvo_why is None:
                readings = readings_mod.run_local(video, f_px)
            else:
                readings = readings_mod.run_reader_local(video, f_px)
                missing_motion = dpvo_why
        except readings_mod.ReadingsError as e:
            raise Refusal(str(e)) from e
        if readings.get("fps"):
            info = {**info, "fps": float(readings["fps"]),
                    "n_frames": int(readings.get("n_input") or info["n_frames"])}

    fps = float(info["fps"])
    n_frames = int(info["n_frames"])
    frame_times = _frame_times(path_data, fps, n_frames)
    reader = readings.get("reader") or {}
    lean_whole = reader.get("whole")
    if lean_whole is None:
        raise Refusal("the readings have no whole-image lean reading")
    lean_center = reader.get("center")
    lean_required, _ = match_to_frames(path_data, frame_times)
    n_diag = min(n_frames, len(lean_whole), len(lean_required))
    if lean_center is not None:
        n_diag = min(n_diag, len(lean_center))
    if n_diag < 1:
        raise Refusal("the readings and the video share no frames")
    diagnosis = assess(lean_whole[:n_diag],
                       None if lean_center is None else lean_center[:n_diag],
                       lean_required[:n_diag], fps)

    gain_why = None
    if limits is None:
        gain_why = limits_error
    elif readings.get("camera") is None:
        gain_why = missing_motion or "the camera motion reading is missing"
    if gain_why is not None:
        reason = f"gain check not run: {gain_why}"
        return {
            "verdict": None, "reason": reason, "gain": None,
            "estimated_error_deg": None, "sentence": reason,
            "diagnosis": diagnosis,
        }

    try:
        ctx = _analyse(video, path_data, info, readings, limits)
    except (readings_mod.ReadingsError, VideoError) as e:
        raise Refusal(str(e)) from e
    except ValueError as e:
        if isinstance(e, Refusal):
            raise
        raise Refusal(str(e)) from e

    stats = ctx["stats"]
    gain = ctx["gain"]
    reader_gain = float(stats.get("reader_gain_whole", float("nan")))
    camera_gain = float(stats.get("camera_gain", float("nan")))
    c = centre_for(limits, model_name)
    w = width_for(limits, model_name)
    row = {
        "model": model_name, "kind": "zero", "size": 0.0, "correct": True,
        "s3_gain_whole": gain, "reader_gain_whole": reader_gain,
        "camera_gain": camera_gain, "usable_frames": ctx["usable_frames"],
        "frames": ctx["n_frames"], "still": bool(ctx["still"]) if ctx["still"] else False,
    }
    if ctx["path_status"] in ("path not followed", "unsure"):
        verdict = ctx["path_status"]
        reason = ctx["path_reason"]
    else:
        verdict = frozen_verdict(row, limits, model_name)
        if verdict == "pass":
            reason = "the gain is inside the limits"
        elif verdict == "fail":
            if not math.isfinite(gain):
                reason = "the gain is not finite"
            elif gain > c + w:
                reason = f"the gain is above the upper limit {c + w:.3f}"
            else:
                reason = f"the gain is below the lower limit {c - w:.3f}"
        else:
            if not math.isfinite(gain):
                reason = "the gain is not finite under these limits"
            elif (limits.get("disagreement", "none") != "none"
                  and math.isfinite(reader_gain) and math.isfinite(camera_gain)
                  and math.isfinite(float(limits.get("disagreement_limit") or float("nan")))
                  and abs(reader_gain - camera_gain) > float(limits["disagreement_limit"])):
                reason = "the reader and camera gains disagree"
            elif limits.get("few_frames") and ctx["usable_frames"] < int(limits.get("min_frames", 24)):
                reason = "too few usable frames for these limits"
            elif limits.get("hardly_moves") and ctx["still"]:
                reason = "the picture hardly moves"
            else:
                reason = "the limits do not give a pass or fail"
    note = None
    delay = ctx.get("camera_delay_s", float("nan"))
    late = limits.get("late") or {}
    late_centres = late.get("centres") or {}
    late_width = late.get("width", float("nan"))
    if (delay is not None and math.isfinite(delay)
            and model_name in late_centres and math.isfinite(late_width)):
        off = abs(delay - late_centres[model_name]) > late_width
        where = "outside" if off else "inside"
        note = (f"Late-tilt note (camera delay): {delay:+.2f} s, "
                f"{where} {late_width:.2f} s")
    sentence = _sentence(verdict, reason, gain, ctx["estimated_error_deg"],
                         model_name, c, w, limits.get("source", ""), note=note)
    result = {
        "verdict": verdict, "reason": reason, "gain": None if not math.isfinite(gain) else gain,
        "estimated_error_deg": (None if ctx["estimated_error_deg"] is None
                                or not math.isfinite(ctx["estimated_error_deg"])
                                else ctx["estimated_error_deg"]),
        "limits": {
            "model": model_name, "centre": c, "width": w,
            "lower": c - w, "upper": c + w, "source": limits.get("source", ""),
            "provisional": bool(limits.get("provisional", False)),
            "variant": limits.get("variant"), "alpha": limits.get("alpha"),
        },
        "details": {
            "reader_gain": None if not math.isfinite(reader_gain) else reader_gain,
            "camera_gain": None if not math.isfinite(camera_gain) else camera_gain,
            "required_tilt_peak_deg": float(np.nanmax(ctx["path_data"]["tilt"])),
            "required_tilt_spread_deg": ctx["spread_deg"],
            "frames": ctx["n_frames"], "usable_frames": ctx["usable_frames"],
            "heading_error_deg": (None if not math.isfinite(ctx["heading"]["heading_error_deg"])
                                  else ctx["heading"]["heading_error_deg"]),
            "commanded_turn_deg": (None if not math.isfinite(ctx["heading"]["commanded_turn_deg"])
                                   else ctx["heading"]["commanded_turn_deg"]),
            "mad_median": ctx["mad_median"], "still": ctx["still"],
            "camera_delay_s": (None if ctx.get("camera_delay_s") is None
                               or not math.isfinite(ctx["camera_delay_s"])
                               else ctx["camera_delay_s"]),
            "reader_input": "whole",
        },
        "sentence": sentence, "note": note,
        "diagnosis": diagnosis,
    }
    return result
