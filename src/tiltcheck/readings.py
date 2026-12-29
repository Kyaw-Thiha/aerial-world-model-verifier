"""Tilt readings for the check: saved GeoCalib json and DPVO npz, or a local GPU run."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

from src.depicted.retilt import safe_crop
from src.perception.frames import camera_to_body_pitched
from src.remote_common import GEOCALIB_COMMIT
from src.verdict.lean import depicted_lean_from_gravity

R_CB = camera_to_body_pitched(0.0)
DPVO_COMMIT = "0ac95b656d1fda91c271d2a106460d19ad966fc7"
INPUTS = ("center", "whole", "mirror")
E3 = np.array([0.0, 0.0, 1.0])


class ReadingsError(ValueError):
    """Readings that are missing or cannot be used."""


def install_hint() -> str:
    """Plain refusal text when the GPU stack is absent and no saved readings were given."""
    return (
        "the readings are not available. Install GeoCalib and DPVO in a GPU Python "
        "environment: pip install "
        f"git+https://github.com/cvg/GeoCalib@{GEOCALIB_COMMIT} and "
        "git clone https://github.com/princeton-vl/DPVO && cd DPVO && "
        f"git checkout {DPVO_COMMIT} && pip install --no-build-isolation . "
        "(the build needs Eigen, CUDA and clang), then download the DPVO weights "
        "dpvo.pth and set DPVO_ROOT and TILTCHECK_DPVO_WEIGHTS. Or pass saved "
        "readings with --readings FOLDER|FILE (the reader json and the DPVO npz). "
        "See docs/USE_THE_CHECK.md. In our runs both tools used an A10 (24 GB) GPU: "
        "the remote code estimates 0.18 s per 224 px image for GeoCalib and 2 s per "
        "clip for DPVO, about 30 s per clip plus model load; the cost ledger gives "
        "0.009 to 0.03 USD per 81-frame clip for the GeoCalib reader. GPU memory was "
        "not measured in our code or cost ledger."
    )


def missing_reader_stack() -> list[str]:
    """Names of the GeoCalib reader packages that are not importable here."""
    import importlib.util

    out = []
    for module, label in (("cv2", "opencv"), ("torch", "torch"),
                          ("geocalib", "GeoCalib")):
        if importlib.util.find_spec(module) is None:
            out.append(label)
    return out


def missing_stack() -> list[str]:
    """Names of the GPU packages needed for a live gain check that are not importable."""
    import importlib.util

    out = missing_reader_stack()
    if importlib.util.find_spec("dpvo") is None:
        out.append("DPVO")
    return out


def dpvo_unavailable() -> str | None:
    """Why DPVO cannot run here, or None when its checkout and weights look present."""
    import importlib.util
    root = _dpvo_root()
    if importlib.util.find_spec("dpvo") is None and not (root / "dpvo").is_dir():
        return "DPVO is not installed"
    weights = Path(os.environ.get("TILTCHECK_DPVO_WEIGHTS",
                                  str(root / "weights" / "dpvo.pth")))
    if not weights.exists():
        return f"DPVO weights not found at {weights}"
    return None


def _pick_file(files: list[Path], kind: str, video: Path) -> Path | None:
    suffix = ".json" if kind == "reader" else ".npz"
    cand = [p for p in files if p.suffix.lower() == suffix]
    if not cand:
        return None
    stem = video.stem
    clip_id = video.parent.name
    for name in (f"{stem}{suffix}", f"reader{suffix}" if kind == "reader" else f"motion{suffix}",
                 f"{clip_id}{suffix}"):
        hit = [p for p in cand if p.name == name]
        if hit:
            return hit[0]
    by_clip = [p for p in cand if clip_id in p.stem]
    if by_clip:
        # the untouched clip is the usual input when a folder holds every level
        for key in ("orig", "zero_0"):
            hit = [p for p in by_clip if p.stem.endswith(f"__{key}")]
            if hit:
                return hit[0]
        return sorted(by_clip)[0]
    if len(cand) == 1:
        return cand[0]
    raise ReadingsError(
        f"cannot tell which {kind} file in {video.parent} goes with {video.name}; "
        "pass the file(s) directly with --readings")


def find_saved_parts(values: list[str], video: Path) -> tuple[Path, Path | None]:
    """Find the reader json and, when present, the DPVO npz from --readings."""
    reader = motion = None
    for value in values:
        p = Path(value)
        if not p.exists():
            raise ReadingsError(f"readings path not found: {value}")
        if p.is_file():
            if p.suffix.lower() == ".json":
                reader = p
            elif p.suffix.lower() == ".npz":
                motion = p
            else:
                raise ReadingsError(f"readings file must be .json or .npz: {p}")
            continue
        files = [q for q in sorted(p.iterdir()) if q.is_file()]
        if reader is None:
            reader = _pick_file(files, "reader", video)
        if motion is None:
            motion = _pick_file(files, "motion", video)
    if reader is None:
        raise ReadingsError("saved readings need the reader json; missing: reader json")
    return reader, motion


def find_saved(values: list[str], video: Path) -> tuple[Path, Path]:
    """Find the reader json and DPVO npz from --readings files or folders."""
    reader, motion = find_saved_parts(values, video)
    if motion is None:
        raise ReadingsError("saved readings need both the reader json and the DPVO npz; "
                            "missing: DPVO npz")
    return reader, motion


def leans_from_record(record: dict) -> dict[str, np.ndarray]:
    """Reader lean per input from a reading record; same as experiments/t13_score.py::reader_leans."""
    out = {}
    for name in INPUTS:
        g = record.get(name)
        if not g:
            continue
        arr = np.asarray(g, dtype=float)
        if arr.ndim != 2 or arr.shape[1] != 3:
            continue
        out[name] = depicted_lean_from_gravity(arr, R_CB)
    return out


def camera_lean_from_arrays(c2w: np.ndarray, n_input: int, n_pose: int) -> np.ndarray | None:
    """Camera-motion lean from DPVO poses; same as experiments/t13_score.py::camera_lean."""
    c2w = np.asarray(c2w, dtype=float)
    if n_pose < 0.9 * n_input or c2w.ndim != 3 or len(c2w) == 0:
        return None
    R = c2w[:, :3, :3]
    # world up carried from a level start by the camera-to-world rotations
    u0_cam = R_CB.T @ E3
    w = R[0] @ u0_cam
    ups = np.einsum("nji,j->ni", R, w)
    return depicted_lean_from_gravity(ups, R_CB)


def load_reader(reader_path: Path) -> dict:
    """Load a saved reader json into lean arrays, without any camera motion."""
    try:
        record = json.loads(reader_path.read_text())
    except (OSError, ValueError, EOFError) as e:
        raise ReadingsError(f"cannot read reader json {reader_path}: {e}") from e
    n_frames = int(record.get("frames") or len(record.get("whole") or []))
    return {
        "reader_record": record,
        "reader": leans_from_record(record),
        "camera": None,
        "c2w": None,
        "n_input": n_frames, "n_pose": 0, "fps": None, "t": None,
        "reader_frames": n_frames,
    }


def _load_motion(motion_path: Path) -> dict:
    """Load DPVO poses and metadata from a saved npz."""
    try:
        with np.load(motion_path) as d:
            c2w = np.asarray(d["c2w"], dtype=float)
            n_input = int(np.asarray(d["n_input"]).reshape(-1)[0])
            n_pose = int(np.asarray(d["n_pose"]).reshape(-1)[0])
            fps = float(np.asarray(d["fps"]).reshape(-1)[0]) if "fps" in d.files else None
            t = np.asarray(d["t"], dtype=float) if "t" in d.files else None
    except (OSError, ValueError, KeyError, EOFError) as e:
        raise ReadingsError(f"cannot read DPVO npz {motion_path}: {e}") from e
    return {"c2w": c2w, "n_input": n_input, "n_pose": n_pose, "fps": fps, "t": t}


def load_saved(reader_path: Path, motion_path: Path) -> dict:
    """Load saved reader json and DPVO npz into lean arrays and the raw poses."""
    out = load_reader(reader_path)
    motion = _load_motion(motion_path)
    out.update(motion)
    out["camera"] = camera_lean_from_arrays(out["c2w"], out["n_input"], out["n_pose"])
    return out


def _center_inputs(frames, f_px: float, size: int = 224):
    import cv2

    h, w = frames[0].shape[:2]
    side = min(h, w)
    y0, x0 = (h - side) // 2, (w - side) // 2
    out = []
    for fr in frames:
        im = fr[y0:y0 + side, x0:x0 + side]
        if side != size:
            im = cv2.resize(im, (size, size), interpolation=cv2.INTER_AREA)
        out.append(im)
    return out, f_px * size / side


def _whole_inputs(frames, f_px: float, short: int = 224):
    import cv2

    h, w = frames[0].shape[:2]
    if h <= w:
        nh, nw = short, max(1, int(round(w * short / h)))
    else:
        nh, nw = max(1, int(round(h * short / w))), short
    out = [cv2.resize(fr, (nw, nh), interpolation=cv2.INTER_AREA) for fr in frames]
    return out, f_px * short / min(h, w)


def _calibrate(gc, imgs, focal: float, device: str):
    import cv2
    import torch

    gs, us = [], []
    prior = torch.tensor(float(focal), device=device)
    for im in imgs:
        # batch size one: larger batches change GeoCalib's optimizer result
        feed = torch.from_numpy(cv2.cvtColor(im, cv2.COLOR_BGR2RGB)).permute(2, 0, 1)
        feed = feed.float().to(device) / 255.0
        with torch.no_grad():
            res = gc.calibrate(feed, camera_model="pinhole", priors={"focal": prior})
        gs.append(res["gravity"].vec3d.detach().cpu().numpy().astype(float).ravel())
        u = res.get("gravity_uncertainty")
        us.append(float(u.detach().cpu().numpy().ravel()[0]) if u is not None else 0.0)
    return np.stack(gs, axis=0).tolist(), us


def _dpvo_root() -> Path:
    env = os.environ.get("DPVO_ROOT")
    if env:
        return Path(env)
    try:
        import dpvo
        root = Path(dpvo.__file__).resolve().parent.parent
        if (root / "config" / "default.yaml").exists():
            return root
    except ImportError:
        pass
    return Path.cwd() / "DPVO"


def _run_dpvo(frames, intr: tuple[float, float, float, float], fps: float) -> dict:
    """Run DPVO on grey frames; same settings as remote/t13_motion.py."""
    import random
    import time

    import torch
    from scipy.spatial.transform import Rotation

    random.seed(0)
    np.random.seed(0)
    torch.manual_seed(0)
    torch.cuda.manual_seed_all(0)
    root = _dpvo_root()
    sys.path.insert(0, str(root))
    from dpvo.config import cfg
    from dpvo.dpvo import DPVO

    weights = Path(os.environ.get("TILTCHECK_DPVO_WEIGHTS",
                                  str(root / "weights" / "dpvo.pth")))
    if not weights.exists():
        raise ReadingsError(
            f"DPVO weights not found at {weights}; download dpvo.pth from the DPVO "
            "model link and set TILTCHECK_DPVO_WEIGHTS")
    h, w = frames[0].shape[:2]
    h, w = h - h % 16, w - w % 16
    fx, fy, cx, cy = [float(v) for v in intr]
    K = np.array([fx, fy, cx, cy], dtype=np.float32)
    cfg.merge_from_file(f"{root}/config/default.yaml")
    cfg.PATCHES_PER_FRAME = 48
    cfg.REMOVAL_WINDOW = 12
    cfg.OPTIMIZATION_WINDOW = 8
    cfg.PATCH_LIFETIME = 5
    slam = DPVO(cfg, str(weights), ht=h, wd=w, viz=False)
    t0 = time.time()
    with torch.no_grad():
        for t, f in enumerate(frames):
            arr = np.ascontiguousarray(f[:h, :w])
            if arr.ndim == 2:
                im = torch.from_numpy(arr)[None].repeat(3, 1, 1)
            else:
                im = torch.from_numpy(arr).permute(2, 0, 1)
                if im.shape[0] == 1:
                    im = im.repeat(3, 1, 1)
            slam(t, im.cuda(), torch.from_numpy(K).cuda())
    wall = time.time() - t0
    poses, _ = slam.terminate()
    poses = np.asarray(poses, dtype=np.float64)
    c2w = np.tile(np.eye(4), (len(poses), 1, 1))
    if len(poses):
        q = poses[:, 3:7]
        q = q / np.linalg.norm(q, axis=1, keepdims=True)
        c2w[:, :3, :3] = Rotation.from_quat(q).as_matrix()
        c2w[:, :3, 3] = poses[:, :3]
    return {"c2w": c2w, "t": np.arange(len(poses), dtype=np.float64) / fps,
            "n_input": int(len(frames)), "n_pose": int(len(poses)),
            "fps": float(fps), "wall_s": float(wall)}


def _level_frames(video: Path, f_px: float) -> tuple[np.ndarray, dict, float]:
    """Decode the clip and apply the judged zero-size level and crop."""
    try:
        import cv2
    except ImportError as e:
        raise ReadingsError(install_hint()) from e
    from src.depicted.retilt import retilt_frames, retilt_maps

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ReadingsError(f"cannot open video {video}")
    fps = float(cap.get(cv2.CAP_PROP_FPS)) or 16.0
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(fr)
    cap.release()
    if not frames:
        raise ReadingsError(f"video has no frames: {video}")
    frames = np.stack(frames)
    n, h, w = frames.shape[:3]
    crop = safe_crop(w, h, f_px)
    # judged zero-size treatment: identity retilt into the safe middle crop
    M = retilt_maps(np.zeros((n, 2)), "zero_0")
    lvl = retilt_frames(frames, M, f_px, crop)
    info = {"n": n, "h": h, "w": w, "crop": crop}
    return lvl, info, fps


def _geo_record(lvl: np.ndarray, info: dict, f_px: float) -> dict:
    """Run GeoCalib on the leveled clip and build its reading record."""
    try:
        import torch
        from geocalib import GeoCalib
    except ImportError as e:
        raise ReadingsError(install_hint()) from e
    import time

    device = "cuda" if torch.cuda.is_available() else "cpu"
    gc = GeoCalib(weights="pinhole").to(device)
    t0 = time.time()
    center_imgs, f_center = _center_inputs(lvl, f_px)
    g_center, u_center = _calibrate(gc, center_imgs, f_center, device)
    whole_imgs, f_whole = _whole_inputs(lvl, f_px)
    g_whole, u_whole = _calibrate(gc, whole_imgs, f_whole, device)
    return {
        "frames": info["n"], "center": g_center, "whole": g_whole,
        "unc": {"center": u_center, "whole": u_whole},
        "meta": {"level": "zero_0", "f_px": float(f_px), "f_center": f_center,
                 "f_whole": f_whole, "crop": list(info["crop"]),
                 "size_hw": [int(info["h"]), int(info["w"])], "inputs": ["center", "whole"],
                 "seconds": time.time() - t0, "batch": 1,
                 "geocalib_commit": GEOCALIB_COMMIT, "camera_model": "pinhole"},
    }


def run_reader_local(video: Path, f_px: float) -> dict:
    """Run GeoCalib alone on a video file; no DPVO camera motion."""
    lvl, info, fps = _level_frames(video, f_px)
    record = _geo_record(lvl, info, f_px)
    return {
        "reader_record": record,
        "reader": leans_from_record(record),
        "camera": None, "c2w": None,
        "n_input": info["n"], "n_pose": 0,
        "fps": fps, "t": None, "reader_frames": info["n"],
    }


def run_local(video: Path, f_px: float) -> dict:
    """Run GeoCalib and DPVO on a video file; the clip takes the judged zero-size treatment."""
    import cv2

    lvl, info, fps = _level_frames(video, f_px)
    record = _geo_record(lvl, info, f_px)
    h_l, w_l = lvl.shape[1:3]
    intr = (f_px, f_px, w_l / 2.0, h_l / 2.0)
    grey = [cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY) for fr in lvl]
    motion = _run_dpvo(grey, intr, fps)
    return {
        "reader_record": record,
        "reader": leans_from_record(record),
        "camera": camera_lean_from_arrays(motion["c2w"], motion["n_input"], motion["n_pose"]),
        "c2w": motion["c2w"],
        "n_input": motion["n_input"], "n_pose": motion["n_pose"],
        "fps": fps, "t": motion["t"], "reader_frames": info["n"],
    }
