"""Exact re-tilting of finished clips: lean edits, camera maps and frame remapping.

A pure camera rotation about its centre maps rays without depth, so a finished clip can be
re-tilted exactly. Leans follow ``src.verdict.lean``; the camera-frame map follows the
convention of ``src.depicted.edits`` (``x_source = M @ x_output``).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

# camera -> body for a level, forward-pointing camera (camera_to_body_pitched(0.0)).
_R_CB_LEVEL = np.array([[0.0, 0.0, 1.0],
                        [-1.0, 0.0, 0.0],
                        [0.0, -1.0, 0.0]])

_BLUR_SIGMA = 0.8
_TINY_TILT = 1e-9
# Steep paths top out at 30 degrees; the crop must stay safe for them too.
_MAX_REQUIRED_TILT_DEG = 30.0


def _lean_to_roll_pitch(lean: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    roll = -np.arcsin(np.clip(lean[:, 1], -1.0, 1.0))
    cos_roll = np.cos(roll)
    pitch = np.arcsin(np.clip(lean[:, 0] / np.where(np.abs(cos_roll) > 1e-9,
                                                    cos_roll, np.nan), -1.0, 1.0))
    return roll, pitch


def _roll_pitch_to_lean(roll: np.ndarray, pitch: np.ndarray) -> np.ndarray:
    return np.column_stack([np.cos(roll) * np.sin(pitch), -np.sin(roll)])


def _tilt_rad(lean: np.ndarray) -> np.ndarray:
    return np.arcsin(np.clip(np.hypot(lean[:, 0], lean[:, 1]), 0.0, 1.0))


def _body_from_lean(lean: np.ndarray) -> np.ndarray:
    """Body-to-world rotations and their thrust axes for ``lean``, yaw 0."""
    roll, pitch = _lean_to_roll_pitch(lean)
    cr, sr = np.cos(roll), np.sin(roll)
    cp, sp = np.cos(pitch), np.sin(pitch)
    R = np.zeros((len(lean), 3, 3))
    R[:, 0, 0] = cp
    R[:, 0, 1] = sp * sr
    R[:, 0, 2] = sp * cr
    R[:, 1, 1] = cr
    R[:, 1, 2] = -sr
    R[:, 2, 0] = -sp
    R[:, 2, 1] = cp * sr
    R[:, 2, 2] = cp * cr
    return R


def scale_tilt(lean_req: np.ndarray, k: float) -> np.ndarray:
    """Scale the tilt angle of each lean by ``k``, keeping its direction."""
    lean = np.asarray(lean_req, dtype=np.float64)
    if lean.ndim != 2 or lean.shape[1] != 2:
        raise ValueError(f"lean must be (n, 2), got {lean.shape}")
    tilt = _tilt_rad(lean)
    # sin(k * tilt) / sin(tilt) with sin(tilt) = hypot(lean); near-zero tilt stays as is.
    factor = np.ones_like(tilt)
    moving = tilt > _TINY_TILT
    factor[moving] = np.sin(k * tilt[moving]) / np.hypot(lean[moving, 0], lean[moving, 1])
    return lean * factor[:, None]


def target_lean(lean_req: np.ndarray, level: str) -> np.ndarray:
    """Lean of the shown attitude for one level name."""
    lean = np.asarray(lean_req, dtype=np.float64)
    if lean.ndim != 2 or lean.shape[1] != 2:
        raise ValueError(f"lean must be (n, 2), got {lean.shape}")
    n = len(lean)

    if level in ("orig", "zero_0", "identity"):
        return lean.copy()

    if level.startswith("late_"):
        delay = int(level[5:])
        if delay < 0:
            raise ValueError(f"negative delay in {level!r}")
        return lean[np.maximum(np.arange(n) - delay, 0)]

    if level.startswith(("constp_", "constr_")):
        deg = float(level[7:])
        roll, pitch = _lean_to_roll_pitch(lean)
        if level.startswith("constp_"):
            pitch = pitch + np.radians(deg)
        else:
            roll = roll + np.radians(deg)
        return _roll_pitch_to_lean(roll, pitch)

    if level.startswith("scale_"):
        return scale_tilt(lean, float(level[6:]))

    if level.startswith(("little_", "much_")):
        err = float(level.split("_", 1)[1])
        peak = float(np.degrees(_tilt_rad(lean)).max()) if n else 0.0
        if peak <= 0.0:
            if level.startswith("little_") and err > 0.0:
                raise ValueError(f"{level}: clip has no required tilt")
            return lean.copy()
        if level.startswith("little_"):
            if err > peak:
                raise ValueError(f"{level}: E = {err} exceeds peak required tilt {peak:.4f} deg")
            k = 1.0 - err / peak
        else:
            k = 1.0 + err / peak
        return scale_tilt(lean, k)

    raise ValueError(f"unknown level {level!r}")


def error_deg(lean_a: np.ndarray, lean_b: np.ndarray) -> np.ndarray:
    """Angle in degrees between the thrust axes of two leans, per frame."""
    a = np.asarray(lean_a, dtype=np.float64)
    b = np.asarray(lean_b, dtype=np.float64)
    if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 2:
        raise ValueError(f"leans must both be (n, 2), got {a.shape} and {b.shape}")

    def axes(x: np.ndarray) -> np.ndarray:
        z = np.sqrt(np.clip(1.0 - np.sum(x * x, axis=1), 0.0, 1.0))
        return np.column_stack([x, z])

    va, vb = axes(a), axes(b)
    cross = np.linalg.norm(np.cross(va, vb), axis=1)
    dot = np.sum(va * vb, axis=1)
    return np.degrees(np.arctan2(cross, dot))


def retilt_maps(lean_req: np.ndarray, level: str, R_cb: np.ndarray | None = None) -> np.ndarray:
    """Camera-frame maps ``M`` (``x_source = M @ x_output``) for every frame of a clip.

    ``M = R_cw(required)^T @ R_cw(target)`` with yaw 0 on both sides. ``R_cb`` defaults to
    the level forward-mounted camera.
    """
    lean = np.asarray(lean_req, dtype=np.float64)
    target = target_lean(lean, level)
    Rcb = _R_CB_LEVEL if R_cb is None else np.asarray(R_cb, dtype=np.float64)
    if Rcb.shape != (3, 3):
        raise ValueError(f"R_cb must be (3, 3), got {Rcb.shape}")
    R_req = _body_from_lean(lean)
    R_tgt = _body_from_lean(target)
    return np.einsum("ij,njk,nkl,lm->nim", Rcb.T, np.swapaxes(R_req, 1, 2), R_tgt, Rcb)


@lru_cache(maxsize=None)
def safe_crop(w: int, h: int, f_px: float, max_deg: float = 10.05) -> tuple[int, int, int, int]:
    """Largest centred crop, sides multiples of 16, safe when tilt scales by ``max_deg``.

    Required tilts run from 0 to 30 degrees in 2.5 degree steps at every azimuth in 3 degree
    steps, and the target keeps the azimuth with tilt angle +/- ``max_deg`` (not below 0).
    """
    w, h = int(w), int(h)
    f_px = float(f_px)
    tilt, azim = np.meshgrid(np.radians(np.arange(0.0, _MAX_REQUIRED_TILT_DEG + 1e-9, 2.5)),
                             np.radians(np.arange(0.0, 360.0, 3.0)), indexing="ij")
    tt, aa = tilt.ravel(), azim.ravel()
    lean_req = np.column_stack([np.sin(tt) * np.cos(aa), np.sin(tt) * np.sin(aa)])
    R_req = _body_from_lean(lean_req)
    Ms = []
    for delta in (float(max_deg), -float(max_deg)):
        t_tgt = np.radians(np.maximum(0.0, np.degrees(tt) + delta))
        lean_tgt = np.column_stack([np.sin(t_tgt) * np.cos(aa), np.sin(t_tgt) * np.sin(aa)])
        R_tgt = _body_from_lean(lean_tgt)
        Ms.append(np.einsum("ij,njk,nkl,lm->nim", _R_CB_LEVEL.T,
                            np.swapaxes(R_req, 1, 2), R_tgt, _R_CB_LEVEL))
    Ms = np.concatenate(Ms, axis=0)

    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    candidates = sorted(((cw * ch, cw, ch, (w - cw) // 2, (h - ch) // 2)
                         for cw in range(16, w + 1, 16)
                         for ch in range(16, h + 1, 16)), reverse=True)
    for _, cw, ch, x0, y0 in candidates:
        x1, y1 = x0 + cw - 1, y0 + ch - 1
        rays = np.stack([(np.array([x0, x1, x0, x1], float) - cx) / f_px,
                         (np.array([y0, y0, y1, y1], float) - cy) / f_px,
                         np.ones(4)], axis=-1)
        xs = np.einsum("nij,cj->nci", Ms, rays)
        z = xs[..., 2]
        good = z > 1e-9
        zs = np.where(good, z, 1.0)
        su = cx + f_px * xs[..., 0] / zs
        sv = cy + f_px * xs[..., 1] / zs
        if np.all(good & (su >= 0.0) & (su <= w - 1) & (sv >= 0.0) & (sv <= h - 1)):
            return (x0, y0, x0 + cw, y0 + ch)
    raise ValueError(f"no 16x16 crop is safe for max_deg={max_deg}")


def retilt_frames(frames: np.ndarray, M: np.ndarray, f_px: float,
                  crop: tuple[int, int, int, int]) -> np.ndarray:
    """Re-tilt every frame to the crop with the shared blur and Lanczos remap.

    Raises ``ValueError`` when a frame's map needs source rays outside the full frame.
    """
    import cv2

    frames = np.asarray(frames)
    if frames.ndim not in (3, 4):
        raise ValueError(f"frames must be (n, h, w[, c]), got {frames.shape}")
    n, h, w = frames.shape[:3]
    M = np.asarray(M, dtype=np.float64)
    if M.shape != (n, 3, 3):
        raise ValueError(f"M must be (n, 3, 3) with n={n}, got {M.shape}")
    x0, y0, x1, y1 = (int(v) for v in crop)
    if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
        raise ValueError(f"crop {crop} outside frame {w}x{h}")
    cw, ch = x1 - x0, y1 - y0

    u = (np.arange(x0, x1, dtype=np.float64) - (w - 1) / 2.0) / f_px
    v = (np.arange(y0, y1, dtype=np.float64) - (h - 1) / 2.0) / f_px
    uu, vv = np.meshgrid(u, v)
    rays = np.stack([uu, vv, np.ones_like(uu)], axis=-1)

    is_uint8 = frames.dtype == np.uint8
    out = np.empty((n, ch, cw) + frames.shape[3:], dtype=np.uint8 if is_uint8 else np.float32)
    for i in range(n):
        xs = np.einsum("ij,hwj->hwi", M[i], rays)
        z = xs[..., 2]
        if np.any(z <= 1e-9):
            raise ValueError(f"frame {i}: source ray behind the camera inside the crop")
        us = (w - 1) / 2.0 + f_px * xs[..., 0] / z
        vs = (h - 1) / 2.0 + f_px * xs[..., 1] / z
        tol = 1e-5
        if (us.min() < -tol or us.max() > w - 1 + tol
                or vs.min() < -tol or vs.max() > h - 1 + tol):
            raise ValueError(f"frame {i}: map leaves the {w}x{h} source frame inside the crop")
        map_x = np.clip(us, 0.0, w - 1.0).astype(np.float32)
        map_y = np.clip(vs, 0.0, h - 1.0).astype(np.float32)

        src = frames[i].astype(np.float32)
        src = cv2.GaussianBlur(src, (0, 0), sigmaX=_BLUR_SIGMA, sigmaY=_BLUR_SIGMA)
        warped = cv2.remap(src, map_x, map_y, cv2.INTER_LANCZOS4,
                           borderMode=cv2.BORDER_REPLICATE)
        if is_uint8:
            out[i] = np.clip(np.rint(warped), 0, 255).astype(np.uint8)
        else:
            out[i] = warped
    return out
