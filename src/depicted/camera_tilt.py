"""Tilt from camera motion on an ordinary processor. Needs numpy, pillow, opencv and ffmpeg.

rotations(frames, f, cx, cy) -> (R, inliers). R[i] turns frame-0 camera axes into frame-i camera axes
(OpenCV camera: x right, y down, z forward).
up_series(R, up0)            -> world-up in each camera frame, from the KNOWN up direction in frame 0.
self_check_deg(...)          -> median gap between reading every frame and reading every 2nd frame.
start_ratio(...)             -> "started on time" score: picture shift seen / shift the path's turning needs.

Up to lean: src.verdict.lean.depicted_lean_from_gravity(up_series, R_cb).
A level, forward-looking first frame has up0 = (0, -1, 0).
Settings are the ones used on 28 December 2026. Do not tune them on test clips.
"""
import subprocess

import cv2
import numpy as np
from PIL import Image

GAP_LIMIT_DEG = 5.0     # self-check: above this, "can't read"
START_LIMIT = 0.5       # start_ratio below this: "starts late"
START_MIN_PX = 50.0     # judge the start only if at least this much shift is expected


def load_frames(path):
    """All frames as RGB uint8, shape (n, h, w, 3)."""
    q = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height", "-of", "csv=p=0", str(path)]
    w, h = (int(v) for v in subprocess.run(q, capture_output=True, text=True,
                                           check=True).stdout.strip().split(",")[:2])
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def _pair_rotation(p, q, f, cx, cy):
    """Rotation between two frames: pure rotation if the points allow it, else essential matrix."""
    a = np.c_[(p[:, 0] - cx) / f, (p[:, 1] - cy) / f]
    b = np.c_[(q[:, 0] - cx) / f, (q[:, 1] - cy) / f]
    A = np.c_[a, np.ones(len(a))]
    B = np.c_[b, np.ones(len(b))]
    A /= np.linalg.norm(A, axis=1)[:, None]
    B /= np.linalg.norm(B, axis=1)[:, None]
    w = np.ones(len(A))
    for _ in range(15):
        U, _s, Vt = np.linalg.svd((B * w[:, None]).T @ A)
        R = U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt
        r = np.linalg.norm(B - A @ R.T, axis=1) * f
        w = 1 / (1 + r ** 2)
    if np.median(r) < 0.7 or len(A) < 30:
        return R, 1.0
    E, mask = cv2.findEssentialMat(a, b, np.eye(3), method=cv2.USAC_MAGSAC, prob=0.9999,
                                   threshold=1.0 / f, maxIters=5000)
    if E is None or E.shape != (3, 3):
        return R, 0.0
    _n, Re, _t, _m = cv2.recoverPose(E, a, b, np.eye(3), mask=mask.copy())
    return Re, float(mask.mean())


def rotations(frames, f, cx, cy):
    clahe = cv2.createCLAHE(3, (8, 8))
    g = [clahe.apply(cv2.cvtColor(x, cv2.COLOR_RGB2GRAY)) for x in frames]
    lk = dict(winSize=(25, 25), maxLevel=5, criteria=(3, 30, 0.01))

    def detect(im):
        pts = cv2.goodFeaturesToTrack(im, 1200, 0.005, 9, blockSize=5)
        return np.zeros((0, 1, 2), np.float32) if pts is None else pts

    R, inliers, Rk = [np.eye(3)], [1.0], np.eye(3)
    key = detect(g[0])
    cur, n0 = key.copy(), len(key)
    for i in range(1, len(g)):
        ok = np.zeros(0, bool)
        for attempt in range(2):
            if len(cur) == 0:
                ok = np.zeros(0, bool)
            else:
                nxt, s, _ = cv2.calcOpticalFlowPyrLK(g[i - 1], g[i], cur, None, **lk)
                back, s2, _ = cv2.calcOpticalFlowPyrLK(g[i], g[i - 1], nxt, None, **lk)
                ok = ((s[:, 0] == 1) & (s2[:, 0] == 1)
                      & (np.linalg.norm((back - cur)[:, 0], axis=1) < 1.0))
            if attempt == 0 and (ok.sum() < 0.4 * n0 or ok.sum() < 150) \
                    and not np.array_equal(key, cur):      # start again from frame i-1
                Rk = R[i - 1]
                key = detect(g[i - 1])
                cur, n0 = key.copy(), len(key)
                continue
            break
        if ok.sum() < 12:                                  # nothing to follow: hold, flag with 0
            R.append(R[-1].copy())
            inliers.append(0.0)
            Rk = R[-1]
            key = detect(g[i])
            cur, n0 = key.copy(), len(key)
            continue
        key, cur = key[ok], nxt[ok]
        Rr, share = _pair_rotation(key[:, 0].astype(float), cur[:, 0].astype(float), f, cx, cy)
        R.append(Rr @ Rk)
        inliers.append(share)
    return np.array(R), np.array(inliers)


def up_series(R, up0):
    up0 = np.asarray(up0, float)
    return R @ (up0 / np.linalg.norm(up0))


def angle_deg(a, b):
    return np.degrees(np.arccos(np.clip((a * b).sum(-1), -1, 1)))


def self_check_deg(frames, R, up0, f, cx, cy):
    R2, _ = rotations(frames[::2], f, cx, cy)
    return float(np.median(angle_deg(up_series(R[::2], up0), up_series(R2, up0))))


def start_ratio(frames, yaw_rad, f, fps):
    """(ratio, expected shift in px at 864 px width). Judge only if expected >= START_MIN_PX."""
    win = np.hanning(120)[:, None] * np.hanning(216)
    # Keep Pillow's resize: with cv2's, one correct real window falls below START_LIMIT.
    g = [np.asarray(Image.fromarray(x).convert("L").resize((216, 120))).astype(float)
         for x in frames]
    step = max(1, round(fps / 4))
    n = int(round(2 * fps / step))
    seen = 0.0
    for k in range(n):
        a, b = g[k * step], g[(k + 1) * step]
        A, B = np.fft.fft2((a - a.mean()) * win), np.fft.fft2((b - b.mean()) * win)
        C = A * np.conj(B)
        r = np.fft.ifft2(C / (abs(C) + 1e-9)).real
        y, x = np.unravel_index(r.argmax(), r.shape)
        seen += 4 * np.hypot((x + 108) % 216 - 108, (y + 60) % 120 - 60)
    yaw = np.unwrap(yaw_rad)[[k * step for k in range(n + 1)]]
    expected = float(abs(np.diff(yaw)).sum() * f * 864 / frames[0].shape[1])
    return seen / max(expected, 1e-9), expected
