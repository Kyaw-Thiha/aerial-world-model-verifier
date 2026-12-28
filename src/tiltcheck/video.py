"""Video metadata and the still-picture measure used as a pre-verdict switch."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

MAD_FLOOR = 1.0


class VideoError(ValueError):
    """A video file that cannot be read for the check."""


def _fraction(text) -> float:
    text = str(text or "").strip()
    if "/" in text:
        a, b = text.split("/", 1)
        try:
            b = float(b)
            return float(a) / b if b else 0.0
        except ValueError:
            return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def _probe_cv2(video: Path) -> dict | None:
    try:
        import cv2
    except ImportError:
        return None
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return None
    fps = float(cap.get(cv2.CAP_PROP_FPS))
    n = float(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w = float(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = float(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    if fps <= 0 or n < 1:
        return None
    return {"fps": fps, "n_frames": int(round(n)), "width": int(round(w)),
            "height": int(round(h))}


def _probe_ffprobe(video: Path) -> dict | None:
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
           "stream=width,height,r_frame_rate,avg_frame_rate,nb_frames,duration", "-of", "json",
           str(video)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    try:
        streams = json.loads(proc.stdout).get("streams") or []
        st = streams[0] if streams else {}
    except (ValueError, KeyError):
        return None
    fps = _fraction(st.get("r_frame_rate")) or _fraction(st.get("avg_frame_rate"))
    n = 0
    try:
        n = int(st.get("nb_frames") or 0)
    except (TypeError, ValueError):
        n = 0
    if n <= 0 and fps > 0:
        try:
            n = int(round(float(st.get("duration")) * fps))
        except (TypeError, ValueError):
            n = 0
    if fps <= 0 or n < 1:
        return None
    return {"fps": fps, "n_frames": n, "width": int(st.get("width") or 0),
            "height": int(st.get("height") or 0)}


def video_info(video: Path, fallback: dict | None = None) -> dict:
    """Frame rate and frame count from the video, or from the readings when they carry them."""
    video = Path(video)
    if not video.exists():
        raise VideoError(f"video file not found: {video}")
    info = _probe_cv2(video) or _probe_ffprobe(video)
    if info is not None:
        return info
    if fallback and fallback.get("fps") and fallback.get("n_frames"):
        return {"fps": float(fallback["fps"]), "n_frames": int(fallback["n_frames"]),
                "width": 0, "height": 0}
    raise VideoError(
        f"cannot read the frame count and rate of {video}; install OpenCV or ffmpeg")


def mad_median(video: Path) -> float | None:
    """Median mean-absolute grey-frame difference, as in experiments/t3_followup.py."""
    video = Path(video)
    try:
        import cv2
        cap = cv2.VideoCapture(str(video))
        frames = []
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            frames.append(cv2.resize(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY), (160, 90),
                                     interpolation=cv2.INTER_AREA).astype(float))
        cap.release()
        if len(frames) < 2:
            return None
        return float(np.median([np.mean(np.abs(frames[i + 1] - frames[i]))
                                for i in range(len(frames) - 1)]))
    except ImportError:
        pass
    cmd = ["ffmpeg", "-v", "error", "-i", str(video), "-vf",
           "scale=160:90:flags=area", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    size = 160 * 90
    n = len(proc.stdout) // size
    if n < 2:
        return None
    arr = np.frombuffer(proc.stdout[:n * size], dtype=np.uint8).reshape(n, 90, 160)
    diffs = np.abs(arr[1:].astype(np.int16) - arr[:-1].astype(np.int16))
    return float(np.median(diffs.mean(axis=(1, 2))))
