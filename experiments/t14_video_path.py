"""T14 video-only required tilt: path from video poses, statistics, limits and ladder.

Implements configs/t14_video_only_prereg.yaml.  The functions are reusable: path_from_poses,
nose_from_poses, direction_statistics, gain_statistics, leave-one-flight-out limits and the
scoring tables.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy.ndimage import gaussian_filter1d
from scipy.signal import savgol_filter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.q_common import ang_lean  # noqa: E402
from experiments.t3_common import score  # noqa: E402
from src.depicted.retilt import retilt_maps  # noqa: E402
from src.pathrec.pathverdict import (G0, KD_DEFAULT, complex_correlation,  # noqa: E402
                                     horizontal_basis, longest_finite_run, shooting_fit,
                                     unit)
from src.verdict.lean import depicted_lean_from_gravity, world_to_yaw_frame  # noqa: E402

FPS_DEFAULT = 15.07
K_D = KD_DEFAULT
G = G0
E3 = np.array([0.0, 0.0, 1.0])
VARIANT_VIDEO = ("V1", "V2", "V3")
SMOOTH_CANDIDATES = (0.35, 0.5, 0.7)
REL_SPEED_FLOOR = 0.1
USABLE_FRACTION = 0.5
ROLL_ENERGY_FLOOR = 0.05
ROLL_SPREAD_FLOOR_DEG = 0.5
SHOWN_CHANGE_FLOOR_DEG = 0.5
N_BOOT = 2000
SEED = 1
T14_DIR = ROOT / "data/t14"
T14_RULE = ROOT / "configs/t14_video_only_prereg.yaml"


# ------------------------------------------------------------------ windows and helpers
def _num(value) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return x if np.isfinite(x) else float("nan")


def load_windows(json_path: Path | str = T14_DIR / "real/windows.json",
                 npz_path: Path | str = T14_DIR / "real/windows.npz",
                 truth_root: Path | str = T14_DIR / "real/uzh_full") -> list[dict]:
    """Load t14 windows: json metadata, per-window npz arrays and real frame times."""
    meta = json.loads(Path(json_path).read_text())
    z = np.load(npz_path)
    times_by_seq: dict[str, np.ndarray] = {}
    out = []
    for w in meta["windows"]:
        rec = dict(w)
        wid = w["id"]
        seq = w["seq"]
        for name in ("lean_req", "tilt_req", "truth_lean", "pos", "vel", "acc", "yaw",
                     "R_bw"):
            rec[name] = np.asarray(z[f"{wid}__{name}"], dtype=np.float64)
        rec["R_cb"] = np.asarray(w["R_cb"], dtype=np.float64)
        rec["up_cam_start"] = np.asarray(w["up_cam_start"], dtype=np.float64)
        fps = _num(w.get("fps", FPS_DEFAULT))
        rec["fps"] = fps if np.isfinite(fps) and fps > 0 else FPS_DEFAULT
        n = len(rec["lean_req"])
        start = int(w["start"])
        truth_path = Path(truth_root) / seq / "truth.npz"
        try:
            if seq not in times_by_seq:
                q = np.load(truth_path)
                times_by_seq[seq] = np.asarray(q["t_unix"], dtype=np.float64)
            tt = times_by_seq[seq][start:start + n]
            if len(tt) == n and np.all(np.isfinite(tt)) and np.all(np.diff(tt) > 0):
                rec["t"] = tt - tt[0]
            else:
                rec["t"] = np.arange(n, dtype=np.float64) / rec["fps"]
        except (OSError, ValueError, KeyError, EOFError):
            rec["t"] = np.arange(n, dtype=np.float64) / rec["fps"]
        out.append(rec)
    return out


def _odd_window(n: int, fps: float, window_s: float, polyorder: int = 3) -> int:
    w = int(round(float(window_s) * float(fps)))
    if w % 2 == 0:
        w += 1
    w = max(w, polyorder + 2 if (polyorder + 2) % 2 else polyorder + 3)
    top = n if n % 2 == 1 else n - 1
    if w > top:
        w = top
    return max(w, 5 if polyorder >= 3 else 3)


def _fill_rows(x: np.ndarray, ok: np.ndarray) -> np.ndarray:
    """Linear interpolation across non-finite/unusable rows, for smoothing only."""
    x = np.asarray(x, dtype=np.float64)
    ok = np.asarray(ok, dtype=bool) & np.isfinite(x).all(axis=1)
    out = np.full_like(x, np.nan)
    if ok.sum() == 0:
        return out
    idx = np.arange(len(x))
    for k in range(x.shape[1]):
        out[:, k] = np.interp(idx, idx[ok], x[ok, k])
    return out


def _interp_series(t_src: np.ndarray, x: np.ndarray, t_dst: np.ndarray) -> np.ndarray:
    t_src = np.asarray(t_src, dtype=np.float64)
    x = np.asarray(x, dtype=np.float64)
    t_dst = np.asarray(t_dst, dtype=np.float64)
    if x.ndim == 1:
        return np.interp(t_dst, t_src, x)
    return np.column_stack([np.interp(t_dst, t_src, x[:, k]) for k in range(x.shape[1])])


def _even_grid(t: np.ndarray) -> tuple[np.ndarray, float]:
    t = np.asarray(t, dtype=np.float64)
    dt_med = float(np.median(np.diff(t)))
    if dt_med <= 1e-9:
        return t.copy(), 1.0 / FPS_DEFAULT
    n_even = max(2, int(round((t[-1] - t[0]) / dt_med)) + 1)
    te = np.linspace(t[0], t[-1], n_even)
    return te, float(te[1] - te[0])


def _uniform_time_series(t: np.ndarray, *arrays):
    """Resample arrays from real frame times onto an even grid (V0 shooting needs it)."""
    t = np.asarray(t, dtype=np.float64)
    te, _ = _even_grid(t)
    if len(te) == len(t) and np.allclose(te, t, rtol=0.0, atol=1e-9):
        return te, [np.asarray(a, dtype=np.float64) for a in arrays]
    return te, [_interp_series(t, np.asarray(a, dtype=np.float64), te) for a in arrays]


def _up_and_basis(c2w: np.ndarray, up_cam_start: np.ndarray
                  ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    R = np.asarray(c2w, dtype=np.float64)[:, :3, :3]
    u0 = np.asarray(up_cam_start, dtype=np.float64).reshape(3)
    up = R[0] @ u0
    up = up / np.linalg.norm(up)
    e1, e2 = horizontal_basis(up)
    return up, e1, e2


def _body_yaw(c2w: np.ndarray, R_cb: np.ndarray, up: np.ndarray,
              e1: np.ndarray, e2: np.ndarray) -> np.ndarray:
    R = np.asarray(c2w, dtype=np.float64)[:, :3, :3]
    R_wb = R @ np.asarray(R_cb, dtype=np.float64).T
    bx = R_wb[:, :, 0]
    bh = bx - (bx @ up)[:, None] * up[None, :]
    xy = np.column_stack([bh @ e1, bh @ e2])
    return np.unwrap(np.arctan2(xy[:, 1], xy[:, 0]))


def _pose_steps(c2w: np.ndarray, t: np.ndarray):
    P = np.asarray(c2w, dtype=np.float64)[:, :3, 3]
    dP = np.diff(P, axis=0)
    step = np.linalg.norm(dP, axis=1)
    dt = np.diff(np.asarray(t, dtype=np.float64))
    good = np.isfinite(dt) & (dt > 1e-9)
    speed = np.divide(step, dt, out=np.zeros_like(step), where=good)
    mean_speed = float(np.nanmean(speed[good])) if good.any() else 0.0
    if not np.isfinite(mean_speed) or mean_speed <= 1e-12:
        s_rel = np.zeros_like(speed)
    else:
        s_rel = speed / mean_speed
    dirn = np.divide(dP, step[:, None], out=np.full_like(dP, np.nan),
                     where=step[:, None] > 1e-12)
    t_mid = 0.5 * (np.asarray(t, dtype=np.float64)[:-1]
                   + np.asarray(t, dtype=np.float64)[1:])
    return P, dirn, s_rel, t_mid


def _smooth_series(t: np.ndarray, values: np.ndarray, window_s: float,
                   smooth_first: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Resample a scalar series at even times, smooth/differentiate, return at frame times."""
    t = np.asarray(t, dtype=np.float64)
    vals = np.asarray(values, dtype=np.float64)
    ok = np.isfinite(vals)
    if not ok.any():
        return np.full(len(t), np.nan), np.full(len(t), np.nan)
    vals = np.interp(np.arange(len(vals)), np.arange(len(vals))[ok], vals[ok])
    te, dtg = _even_grid(t)
    ve = np.interp(te, t, vals)
    win = _odd_window(len(te), 1.0 / dtg, window_s)
    vs = savgol_filter(ve, win, 3, mode="interp") if smooth_first else ve
    der = savgol_filter(vs, win, 3, deriv=1, delta=dtg, mode="interp")
    return np.interp(t, te, vs), np.interp(t, te, der)


def _smooth_direction(dirn: np.ndarray, s_rel: np.ndarray, t_mid: np.ndarray,
                      t: np.ndarray, window_s: float):
    """Resample step directions and relative speeds at even times, smooth, differentiate."""
    t = np.asarray(t, dtype=np.float64)
    t_mid = np.asarray(t_mid, dtype=np.float64)
    ok = np.isfinite(dirn).all(axis=1) & (s_rel >= REL_SPEED_FLOOR)
    filled = _fill_rows(dirn, ok)
    if not np.isfinite(filled).any():
        nan = np.full((len(t), 3), np.nan)
        return nan, nan, nan, np.zeros(len(t), dtype=bool)
    te, dtg = _even_grid(t_mid)
    dir_e = unit(_interp_series(t_mid, filled, te))
    s_safe = np.where(np.isfinite(s_rel), s_rel, 0.0)
    s_e = np.interp(te, t_mid, s_safe)
    win = _odd_window(len(te), 1.0 / dtg, window_s)
    dir_s = unit(savgol_filter(dir_e, win, 3, axis=0, mode="interp"))
    v_e = s_e[:, None] * dir_s
    a_e = savgol_filter(v_e, win, 3, deriv=1, delta=dtg, axis=0, mode="interp")
    dir_f = unit(_interp_series(te, dir_s, t))
    v_f = _interp_series(te, v_e, t)
    a_f = _interp_series(te, a_e, t)
    s_f = np.linalg.norm(v_f, axis=1)
    usable = (np.isfinite(v_f).all(axis=1) & np.isfinite(a_f).all(axis=1)
              & (s_f >= REL_SPEED_FLOOR))
    return dir_f, v_f, a_f, usable


def path_from_poses(c2w: np.ndarray, up_cam_start: np.ndarray, R_cb: np.ndarray,
                    fps: float = FPS_DEFAULT, window_s: float = 0.5,
                    V: float | None = 1.0, t: np.ndarray | None = None) -> dict:
    """V1/V2 required lean and scale-free forcing from c2w poses at frame times t."""
    c2w = np.asarray(c2w, dtype=np.float64)
    n = len(c2w)
    if t is None:
        t = np.arange(n, dtype=np.float64) / float(fps)
    t = np.asarray(t, dtype=np.float64)
    up, e1, e2 = _up_and_basis(c2w, up_cam_start)
    P, dirn, s_rel, t_mid = _pose_steps(c2w, t)
    dir_f, v_rel, a_rel, usable = _smooth_direction(dirn, s_rel, t_mid, t, window_s)
    body_yaw = _body_yaw(c2w, R_cb, up, e1, e2)
    # horizontal forcing with V = 1, then rotated into the body yaw frame
    ah = a_rel - (a_rel @ up)[:, None] * up[None, :]
    vh = v_rel - (v_rel @ up)[:, None] * up[None, :]
    xy = np.column_stack([ah @ e1, ah @ e2]) + K_D * np.column_stack([vh @ e1, vh @ e2])
    forcing = world_to_yaw_frame(xy, body_yaw)
    if V is None:
        lean = np.full((n, 2), np.nan)
    else:
        v = float(V) * v_rel
        a = float(V) * a_rel
        q = a + G * up[None, :] + K_D * v
        qu = unit(q)
        qh = qu - (qu @ up)[:, None] * up[None, :]
        xy_u = np.column_stack([qh @ e1, qh @ e2])
        lean = world_to_yaw_frame(xy_u, body_yaw)
    # turning rate of the smoothed travel direction heading
    dh = dir_f - (dir_f @ up)[:, None] * up[None, :]
    hxy = np.column_stack([dh @ e1, dh @ e2])
    heading = np.unwrap(np.arctan2(hxy[:, 1], hxy[:, 0]))
    _, turn_rate = _smooth_series(t, heading, window_s, smooth_first=True)
    return {"lean": lean, "forcing": forcing, "usable": usable, "body_yaw": body_yaw,
            "direction": dir_f, "rel_speed": np.linalg.norm(v_rel, axis=1),
            "turn_rate": turn_rate, "v": v_rel, "a": a_rel, "up": up, "e1": e1, "e2": e2,
            "positions": P, "t": t}


def nose_from_poses(c2w: np.ndarray, up_cam_start: np.ndarray, R_cb: np.ndarray,
                    fps: float = FPS_DEFAULT, window_s: float = 0.5,
                    V: float | None = 1.0, t: np.ndarray | None = None) -> dict:
    """V3 sideways required tilt from the nose yaw rate alone at frame times t."""
    c2w = np.asarray(c2w, dtype=np.float64)
    n = len(c2w)
    if t is None:
        t = np.arange(n, dtype=np.float64) / float(fps)
    t = np.asarray(t, dtype=np.float64)
    up, e1, e2 = _up_and_basis(c2w, up_cam_start)
    P, dirn, s_rel, t_mid = _pose_steps(c2w, t)
    s_f = np.interp(t, t_mid, np.where(np.isfinite(s_rel), s_rel, 0.0))
    usable = np.isfinite(s_f) & (s_f >= REL_SPEED_FLOOR)
    nose_yaw = _body_yaw(c2w, R_cb, up, e1, e2)
    yaw_s, omega = _smooth_series(t, nose_yaw, window_s, smooth_first=True)
    forcing = np.column_stack([np.zeros(n), omega])
    if V is None:
        lean = np.full((n, 2), np.nan)
    else:
        vs = float(V)
        norm = np.sqrt((K_D * vs) ** 2 + (vs * omega) ** 2 + G ** 2)
        lean = np.column_stack([np.zeros(n), vs * omega / norm])
    return {"lean": lean, "forcing": forcing, "usable": usable, "yaw_rate": omega,
            "nose_yaw": yaw_s, "up": up, "e1": e1, "e2": e2, "positions": P, "t": t}


def measured_forcing(window: dict, window_s: float = 0.5) -> tuple[np.ndarray, np.ndarray]:
    """Scale-free forcing and travel turning rate of the measured path in the yaw frame."""
    yaw = np.asarray(window["yaw"], dtype=np.float64)
    vel = np.asarray(window["vel"], dtype=np.float64)
    acc = np.asarray(window["acc"], dtype=np.float64)
    xy = acc[:, :2] + K_D * vel[:, :2]
    forcing = world_to_yaw_frame(xy, yaw)
    heading = np.unwrap(np.arctan2(vel[:, 1], vel[:, 0]))
    t = np.asarray(window.get("t", np.arange(len(heading)) / float(window["fps"])),
                   dtype=np.float64)
    _, turn = _smooth_series(t, heading, window_s, smooth_first=True)
    return forcing, turn


def measured_pose_c2w(window: dict) -> np.ndarray | None:
    """Pseudo c2w for the measured path from pos and R_bw (body world)."""
    pos = np.asarray(window["pos"], dtype=np.float64)
    R_bw = np.asarray(window["R_bw"], dtype=np.float64)
    R_cb = np.asarray(window["R_cb"], dtype=np.float64)
    R_wc = R_bw @ R_cb
    c2w = np.tile(np.eye(4), (len(pos), 1, 1))
    c2w[:, :3, :3] = R_wc
    c2w[:, :3, 3] = pos
    return c2w


# ------------------------------------------------------------------ statistics
def _centered(a: np.ndarray) -> np.ndarray:
    a = np.asarray(a, dtype=np.float64)
    return a - np.mean(a, axis=0)


def direction_statistics(shown: np.ndarray, forcing: np.ndarray,
                         turn_rate: np.ndarray | None,
                         usable: np.ndarray | None = None) -> dict:
    """C, R, H and D of the preregistered direction level; NaN when not testable."""
    shown = np.asarray(shown, dtype=np.float64)
    forcing = np.asarray(forcing, dtype=np.float64)
    n = min(len(shown), len(forcing))
    shown, forcing = shown[:n], forcing[:n]
    if usable is None:
        mask = np.isfinite(shown).all(1) & np.isfinite(forcing).all(1)
    else:
        mask = np.asarray(usable[:n], dtype=bool) & np.isfinite(shown).all(1) & np.isfinite(forcing).all(1)
    out = {k: float("nan") for k in ("C", "R", "H", "D", "abs_corr", "r_roll",
                                     "roll_energy", "roll_spread_deg", "shown_var_deg")}
    if mask.sum() < 5:
        return out
    a = _centered(shown[mask])
    b = _centered(forcing[mask])
    na, nb = float(np.sum(a ** 2)), float(np.sum(b ** 2))
    if na <= 1e-18 or nb <= 1e-18:
        out["C"] = 0.0
        out["R"] = 1.0
        out["abs_corr"] = 0.0
    else:
        ca = a[:, 0] + 1j * a[:, 1]
        cb = b[:, 0] + 1j * b[:, 1]
        rho = np.sum(np.conj(ca) * cb) / np.sqrt(na * nb)
        out["C"] = float(max(0.0, float(np.real(rho))))
        out["abs_corr"] = float(abs(rho))
    # roll sign term
    vb0, vb1 = float(np.var(b[:, 0])), float(np.var(b[:, 1]))
    energy = vb1 / (vb0 + vb1) if (vb0 + vb1) > 1e-18 else 0.0
    out["roll_energy"] = float(energy)
    # unit-direction roll spread, scale-free
    bh = forcing[mask]
    nh = np.linalg.norm(bh, axis=1)
    okh = nh > 1e-12
    spread = float("nan")
    if okh.sum() >= 3:
        roll_unit = np.clip(bh[okh, 1] / nh[okh], -1.0, 1.0)
        spread = float(np.degrees(np.std(roll_unit)))
    out["roll_spread_deg"] = spread
    if energy < ROLL_ENERGY_FLOOR or (np.isfinite(spread) and spread < ROLL_SPREAD_FLOOR_DEG):
        out["R"] = 1.0
        out["r_roll"] = float("nan")
    else:
        va, vb = float(np.var(a[:, 1])), float(np.var(b[:, 1]))
        if va <= 1e-18:
            r_roll = -1.0
        elif vb <= 1e-18:
            r_roll = 0.0
        else:
            r_roll = float(np.corrcoef(a[:, 1], b[:, 1])[0, 1])
            if not np.isfinite(r_roll):
                r_roll = 0.0
        out["r_roll"] = r_roll
        out["R"] = float(np.clip(0.5 * (1.0 + r_roll), 0.0, 1.0))
    # shown tilt change while direction turns
    if turn_rate is None:
        turn = np.zeros(mask.sum())
        turn_ok = False
    else:
        turn = np.asarray(turn_rate[:n], dtype=np.float64)[mask]
        turn = turn[np.isfinite(turn)]
        turn_ok = len(turn) > 0
    if turn_ok and len(turn) == mask.sum():
        mag = np.abs(turn)
        max_rate_deg = float(np.degrees(np.max(mag))) if np.isfinite(mag).any() else 0.0
        if max_rate_deg < 0.5:
            sel = np.ones(mask.sum(), dtype=bool)
        else:
            sel = mag >= np.median(mag)
    else:
        sel = np.ones(mask.sum(), dtype=bool)
    dev = shown[mask] - np.mean(shown[mask], axis=0)
    if sel.any():
        rms = float(np.sqrt(np.mean(np.sum(dev[sel] ** 2, axis=1))))
    else:
        rms = float(np.sqrt(np.mean(np.sum(dev ** 2, axis=1))))
    out["shown_var_deg"] = float(np.degrees(rms))
    out["H"] = float(min(1.0, out["shown_var_deg"] / SHOWN_CHANGE_FLOOR_DEG))
    if not np.isfinite(out["C"]) or not np.isfinite(out["R"]) or not np.isfinite(out["H"]):
        out["D"] = float("nan")
    else:
        out["D"] = float(min(out["C"], out["R"], out["H"]))
    return out


def gain_statistics(required: np.ndarray, shown: np.ndarray,
                    tilt: np.ndarray | None = None) -> float:
    if required is None or shown is None:
        return float("nan")
    req = np.asarray(required, dtype=np.float64)
    sh = np.asarray(shown, dtype=np.float64)
    n = min(len(req), len(sh))
    if n < 3:
        return float("nan")
    if tilt is None:
        tilt = np.zeros(n)
    return _num(score(req[:n], sh[:n], np.asarray(tilt)[:n]).get("gain", np.nan))


# ------------------------------------------------------------------ S3 series and retilt
def level_start_up(lean_req: np.ndarray, level: str, R_cb: np.ndarray,
                   up_cam_start: np.ndarray) -> np.ndarray:
    if level in ("zero_0", "orig", "identity"):
        return np.asarray(up_cam_start, dtype=np.float64)
    M0 = retilt_maps(lean_req, level, R_cb=R_cb)[0]
    return M0.T @ np.asarray(up_cam_start, dtype=np.float64)


def camera_lean_from_c2w(c2w: np.ndarray, R_cb: np.ndarray,
                         u0_cam: np.ndarray) -> np.ndarray | None:
    R = np.asarray(c2w, dtype=np.float64)[:, :3, :3]
    if len(R) == 0:
        return None
    w = R[0] @ np.asarray(u0_cam, dtype=np.float64)
    ups = np.einsum("nji,j->ni", R, w)
    return depicted_lean_from_gravity(ups, R_cb)


def s3_series(reader: np.ndarray | None, camera: np.ndarray | None,
              n: int, t: np.ndarray | None = None) -> np.ndarray | None:
    if reader is None or camera is None:
        return None
    rd = np.asarray(reader, dtype=np.float64)
    cam = np.asarray(camera, dtype=np.float64)
    m = min(len(rd), len(cam), n)
    if m < 2:
        return None
    rd = rd[:m].copy()
    cam = cam[:m].copy()
    idx = np.arange(m)
    ok = np.isfinite(rd).all(1) & np.isfinite(cam).all(1)
    if ok.sum() < 2:
        return None
    if not ok.all():
        for col in range(2):
            rd[:, col] = np.interp(idx, idx[ok], rd[ok, col])
            cam[:, col] = np.interp(idx, idx[ok], cam[ok, col])
    diff = rd - cam
    if t is not None and len(t) >= m:
        tt = np.asarray(t, dtype=np.float64)[:m]
        te, _ = _even_grid(tt)
        diff_e = _interp_series(tt, diff, te)
        cam_e = _interp_series(tt, cam, te)
        smooth_e = gaussian_filter1d(diff_e, sigma=16.0, axis=0, mode="reflect")
        out_e = cam_e + smooth_e
        out = _interp_series(te, out_e, tt)
    else:
        smooth = gaussian_filter1d(diff, sigma=16.0, axis=0, mode="reflect")
        out = cam + smooth
    if m < n:
        out = np.vstack([out, np.repeat(out[-1:], n - m, axis=0)])
    return out


def read_lean(path: Path, R_cb: np.ndarray, name: str = "whole") -> np.ndarray | None:
    try:
        rec = json.loads(Path(path).read_text())
    except (OSError, ValueError, EOFError):
        return None
    g = rec.get(name)
    if not g:
        return None
    arr = np.asarray(g, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] != 3 or len(arr) < 2:
        return None
    return depicted_lean_from_gravity(arr, R_cb)


def motion_poses(path: Path) -> np.ndarray | None:
    try:
        d = np.load(path)
        c2w = np.asarray(d["c2w"], dtype=np.float64)
        n_in = int(np.asarray(d["n_input"]).reshape(-1)[0])
        n_pose = int(np.asarray(d["n_pose"]).reshape(-1)[0])
    except (OSError, ValueError, KeyError, EOFError):
        return None
    if n_pose < 0.9 * n_in or c2w.ndim != 3 or len(c2w) == 0:
        return None
    return c2w


def measured_tilt_level(window: dict, level: str) -> np.ndarray:
    """Exact measured shown lean of a re-tilted level from truth attitude and retilt maps."""
    if level in ("zero_0", "orig", "identity"):
        return np.asarray(window["truth_lean"], dtype=np.float64)
    R_bw = np.asarray(window["R_bw"], dtype=np.float64)
    R_cb = np.asarray(window["R_cb"], dtype=np.float64)
    up_body = np.einsum("nji,j->ni", R_bw, E3)
    up_cam = up_body @ R_cb
    M = retilt_maps(np.asarray(window["lean_req"], dtype=np.float64), level, R_cb=R_cb)
    up_level = np.einsum("nji,nj->ni", M, up_cam)
    return depicted_lean_from_gravity(up_level, R_cb)


def edit_shown(shown: np.ndarray, truth_lean: np.ndarray, kind: str) -> np.ndarray:
    if kind == "zero":
        return np.asarray(shown, dtype=np.float64)
    if kind == "none":
        return np.asarray(shown, dtype=np.float64) - np.asarray(truth_lean, dtype=np.float64)
    if kind == "mirrored":
        out = np.asarray(shown, dtype=np.float64).copy()
        out[:, 1] = out[:, 1] - 2.0 * np.asarray(truth_lean, dtype=np.float64)[:, 1]
        return out
    raise ValueError(f"unknown shown edit {kind!r}")


# ------------------------------------------------------------------ limits and intervals
def lower_limit(values, budget: float = 0.05) -> float:
    vals = np.asarray(values, dtype=np.float64)
    vals = vals[np.isfinite(vals)]
    if len(vals) == 0:
        return float("nan")
    k = int(np.floor(budget * len(vals)))
    k = min(k, len(vals) - 1)
    return float(np.sort(vals)[k])


def upper_limit(values, budget: float = 0.05) -> float:
    vals = np.asarray(values, dtype=np.float64)
    vals = vals[np.isfinite(vals)]
    if len(vals) == 0:
        return float("nan")
    allowed = int(np.floor(budget * len(vals)))
    allowed = min(allowed, len(vals) - 1)
    s = np.sort(vals)
    return float(s[len(s) - 1 - allowed])


def band_limits(values, budget: float = 0.05) -> tuple[float, float]:
    vals = np.asarray(values, dtype=np.float64)
    n_total = len(vals)
    ok = np.isfinite(vals)
    if not ok.any():
        return float("nan"), float("nan")
    m = float(np.median(vals[ok]))
    allowed = max(0, int(np.floor(budget * n_total)) - int((~ok).sum()))
    d = np.sort(np.abs(vals[ok] - m))
    allowed = min(allowed, len(d) - 1)
    return m, float(d[len(d) - 1 - allowed])


def bootstrap_flight_interval(values: np.ndarray, flights: np.ndarray,
                              n_boot: int = N_BOOT, seed: int = SEED
                              ) -> tuple[float, float]:
    values = np.asarray(values, dtype=np.float64)
    flights = np.asarray(flights)
    uniq = np.unique(flights)
    if len(uniq) < 1 or not np.isfinite(values).any():
        return float("nan"), float("nan")
    groups = [values[flights == f] for f in uniq]
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(int(n_boot)):
        idx = rng.integers(0, len(uniq), size=len(uniq))
        vals = np.concatenate([groups[i] for i in idx])
        vals = vals[np.isfinite(vals)]
        if len(vals):
            draws.append(float(np.mean(vals)))
    if not draws:
        return float("nan"), float("nan")
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return float(lo), float(hi)


def _rate_stats(dec: np.ndarray, flights: np.ndarray) -> dict:
    dec = np.asarray(dec, dtype=bool)
    n = len(dec)
    k = int(dec.sum()) if n else 0
    lo, hi = bootstrap_flight_interval(dec.astype(float), flights)
    return {"k": k, "n": int(n), "rate": float(k / n) if n else float("nan"),
            "ci_lo": lo, "ci_hi": hi}


# ------------------------------------------------------------------ scoring helpers
def _tilt_deg(lean: np.ndarray) -> np.ndarray:
    lean = np.asarray(lean, dtype=np.float64)
    return np.degrees(np.arcsin(np.clip(np.hypot(lean[:, 0], lean[:, 1]), 0.0, 1.0)))


def _row_base(w: dict, variant: str, rung: int, condition: str, level: str,
              size: float, kind: str) -> dict:
    return {"window": w["id"], "seq": w["seq"], "start": int(w["start"]),
            "flight": w["seq"], "variant": variant, "rung": int(rung),
            "condition": condition, "level": level, "size": float(size), "kind": kind,
            "peak_deg": float(w["peak_deg"]), "spread_deg": float(w["spread_deg"]),
            "median_speed_mps": _num(w.get("median_speed_mps", np.nan)),
            "V_true": float(w.get("_V_true", np.nan))}


def _error_fields(shown: np.ndarray | None, lean_req: np.ndarray,
                  peak_deg: float) -> dict:
    if shown is None:
        return {"err_deg_max": float("nan"), "err_deg_median": float("nan"),
                "err_share_peak": float("nan")}
    shown = np.asarray(shown, dtype=np.float64)
    lr = np.asarray(lean_req, dtype=np.float64)
    ok = np.isfinite(shown).all(1) & np.isfinite(lr).all(1)
    if not ok.any():
        return {"err_deg_max": float("nan"), "err_deg_median": float("nan"),
                "err_share_peak": float("nan")}
    ang = ang_lean(shown[ok], lr[ok])
    mx = float(np.max(ang))
    md = float(np.median(ang))
    share = mx / peak_deg if peak_deg > 0 else float("nan")
    return {"err_deg_max": mx, "err_deg_median": md, "err_share_peak": share}


def _available(path: Path) -> bool:
    return path.exists()


def build_rows(windows: list[dict], smoothing_s: float,
               read_root: Path = ROOT / "results/t14/read/real",
               motion_root: Path = ROOT / "data/t14/motion/real",
               vipe_root: Path = ROOT / "data/pathrec/poses/vipe") -> list[dict]:
    """All variant/rung/condition rows for the given global smoothing window."""
    rows: list[dict] = []
    for w in windows:
        wid, seq, n = w["id"], w["seq"], len(w["lean_req"])
        fps, R_cb = float(w["fps"]), w["R_cb"]
        lean_req = np.asarray(w["lean_req"], dtype=np.float64)
        tilt_req = np.asarray(w["tilt_req"], dtype=np.float64)
        truth_lean = np.asarray(w["truth_lean"], dtype=np.float64)
        vel = np.asarray(w["vel"], dtype=np.float64)
        V_true = float(np.mean(np.linalg.norm(vel[:, :2], axis=1)))
        w["_V_true"] = V_true
        t = np.asarray(w.get("t", np.arange(n, dtype=np.float64) / fps), dtype=np.float64)
        if len(t) != n:
            t = np.arange(n, dtype=np.float64) / fps

        # measured path direction/amount requirements
        h_meas, turn_meas = measured_forcing(w, smoothing_s)
        base_meas = lean_req

        # measured-path c2w for V0
        c2w_meas = measured_pose_c2w(w)
        up_meas = E3
        e1m, e2m = horizontal_basis(up_meas)
        P_meas = np.asarray(w["pos"], dtype=np.float64)
        Xh_meas = np.column_stack([(P_meas - P_meas[0]) @ e1m,
                                   (P_meas - P_meas[0]) @ e2m])
        yaw_meas = np.asarray(w["yaw"], dtype=np.float64)

        # S3 baseline zero_0
        cam_level0 = None
        path_motion0 = motion_poses(motion_root / f"uzh__forward__{wid}__zero_0.npz")
        u0 = np.asarray(w["up_cam_start"], dtype=np.float64)
        if path_motion0 is not None:
            cam_level0 = camera_lean_from_c2w(path_motion0, R_cb, u0)
        reader0 = read_lean(read_root / f"uzh__forward__{wid}__zero_0.json", R_cb, "whole")
        s3_base = s3_series(reader0, cam_level0, n, t)

        # video path variants zero_0
        pose_v1_0 = path_motion0
        v1_zero = (path_from_poses(pose_v1_0, u0, R_cb, fps, smoothing_s, V_true, t=t)
                   if pose_v1_0 is not None else None)
        v3_zero = (nose_from_poses(pose_v1_0, u0, R_cb, fps, smoothing_s, V_true, t=t)
                   if pose_v1_0 is not None else None)
        v2_zero = None
        vipe_path = vipe_root / f"{seq}.npz"
        if vipe_path.exists():
            try:
                c2w_v = np.asarray(np.load(vipe_path)["c2w"], dtype=np.float64)
            except (OSError, ValueError, KeyError, EOFError):
                c2w_v = None
            start = int(w["start"])
            if c2w_v is not None and start + n <= len(c2w_v):
                # stored ViPE poses are for the full flight frames, start index is the window start
                v2_zero = path_from_poses(c2w_v[start:start + n], u0, R_cb, fps,
                                          smoothing_s, V_true, t=t)
        v2_available = v2_zero is not None

        # condition containers per rung: list of (condition, level, size, kind, shown_base,
        #   measured_shown, motion_level_path, s3_level, tilt_extra)
        conds = []
        # untouched / none / mirrored at level zero_0, plus re-tilted levels
        levels_only = [
            lv for lv in w.get("levels", []) if lv != "zero_0"
            and (_available(motion_root / f"uzh__forward__{wid}__{lv}.npz")
                 or _available(read_root / f"uzh__forward__{wid}__{lv}.json"))]
        # all conditions: untouched + none + mirror on zero_0; re-tilted levels
        cond_specs = [("zero", "zero_0", 0.0, "zero")]
        cond_specs += [("none", "zero_0", 0.0, "none"), ("mirrored", "zero_0", 0.0, "mirrored")]
        for lv in levels_only:
            size, kind = _level_size_kind(lv)
            cond_specs.append((lv, lv, size, kind))
        fit_cache = {}

        for cond_name, lv, size, kind in cond_specs:
            # per-condition baseline shown series for measured and S3
            if lv == "zero_0":
                shown_meas = truth_lean
                shown_s3 = s3_base
            else:
                shown_meas = measured_tilt_level(w, lv)
                u0_lv = level_start_up(lean_req, lv, R_cb, u0)
                cam_lv = None
                pose_lv = motion_poses(motion_root / f"uzh__forward__{wid}__{lv}.npz")
                if pose_lv is not None:
                    cam_lv = camera_lean_from_c2w(pose_lv, R_cb, u0_lv)
                reader_lv = read_lean(read_root / f"uzh__forward__{wid}__{lv}.json",
                                      R_cb, "whole")
                shown_s3 = s3_series(reader_lv, cam_lv, n, t)
            # exact none/mirrored edits apply to the baseline series for both tilts
            if kind in ("none", "mirrored"):
                shown_meas_use = edit_shown(shown_meas, truth_lean, kind)
                shown_s3_use = (edit_shown(shown_s3, truth_lean, kind)
                                if shown_s3 is not None else None)
            else:
                shown_meas_use = shown_meas
                shown_s3_use = shown_s3

            # per-level video path and pose (for V0/V1/V3)
            if lv == "zero_0" or kind in ("none", "mirrored"):
                pose_lv = pose_v1_0
                u0_lv_for_path = u0
                v1_lv = v1_zero
                v3_lv = v3_zero
                v2_lv = v2_zero
            else:
                u0_lv_for_path = level_start_up(lean_req, lv, R_cb, u0)
                pose_lv = motion_poses(motion_root / f"uzh__forward__{wid}__{lv}.npz")
                v1_lv = (path_from_poses(pose_lv, u0_lv_for_path, R_cb, fps, smoothing_s,
                                         V_true, t=t)
                         if pose_lv is not None else None)
                v3_lv = (nose_from_poses(pose_lv, u0_lv_for_path, R_cb, fps, smoothing_s,
                                         V_true, t=t)
                         if pose_lv is not None else None)
                v2_lv = None  # no stored ViPE run for re-tilted levels

            # -------- measured-path rows: rungs 1 and 2 (direction and amount)
            for rung, shown in ((1, shown_meas_use), (2, shown_s3_use)):
                if shown is None:
                    continue
                ds = direction_statistics(shown, h_meas, turn_meas, None)
                row = _row_base(w, "measured", rung, cond_name, lv, size, kind)
                row.update(ds)
                row.update(_error_fields(shown, lean_req, float(w["peak_deg"])))
                row["gain_exact"] = gain_statistics(base_meas, shown, tilt_req)
                row["gain_plus"] = float("nan")
                row["gain_minus"] = float("nan")
                rows.append(row)

            # -------- V0 shooting rows: rungs 1,2 measured path; 3,4 DPVO path
            # fit scale and psi on untouched zero_0 condition of this window and rung
            for rung, shown in ((1, shown_meas_use), (2, shown_s3_use),
                                (3, shown_meas_use), (4, shown_s3_use)):
                if shown is None:
                    continue
                if rung in (1, 2):
                    Xh_r, yaw_r = Xh_meas, yaw_meas
                else:
                    if pose_lv is None:
                        continue
                    up_v, e1v, e2v = _up_and_basis(pose_lv, u0_lv_for_path)
                    P_v = pose_lv[:, :3, 3]
                    Xh_r = np.column_stack([(P_v - P_v[0]) @ e1v, (P_v - P_v[0]) @ e2v])
                    yaw_r = _body_yaw(pose_lv, R_cb, up_v, e1v, e2v)
                tu, (Xr_u, yr_u, sr_u) = _uniform_time_series(
                    t, Xh_r, np.asarray(yaw_r, dtype=np.float64), shown)
                if rung not in fit_cache:
                    zero_shown = (truth_lean if rung in (1, 3) else s3_base)
                    if zero_shown is None:
                        fit_cache[rung] = None
                    elif rung in (1, 2):
                        _, (X0u, y0u, l0u) = _uniform_time_series(
                            t, Xh_meas, yaw_meas, zero_shown)
                        fit_cache[rung] = shooting_fit(X0u, y0u, l0u, tu)
                    elif pose_v1_0 is not None:
                        up_v, e1v, e2v = _up_and_basis(pose_v1_0, u0)
                        P_v = pose_v1_0[:, :3, 3]
                        Xh0 = np.column_stack([(P_v - P_v[0]) @ e1v,
                                               (P_v - P_v[0]) @ e2v])
                        yaw0 = _body_yaw(pose_v1_0, R_cb, up_v, e1v, e2v)
                        _, (X0u, y0u, l0u) = _uniform_time_series(
                            t, Xh0, yaw0, zero_shown)
                        fit_cache[rung] = shooting_fit(X0u, y0u, l0u, tu)
                    else:
                        fit_cache[rung] = None
                fit0 = fit_cache[rung]
                if fit0 is None or not fit0.ok:
                    continue
                if cond_name == "zero" and lv == "zero_0":
                    fit_cond = fit0
                else:
                    fit_cond = shooting_fit(Xr_u, yr_u, sr_u, tu,
                                            scale=fit0.scale,
                                            psi=np.deg2rad(fit0.psi_deg))
                row = _row_base(w, "V0", rung, cond_name, lv, size, kind)
                row["rho"] = float(fit_cond.statistic)
                row["scale"] = float(fit0.scale)
                row["psi_deg"] = float(fit0.psi_deg)
                row.update(_error_fields(shown, lean_req, float(w["peak_deg"])))
                rows.append(row)

            # -------- video variants V1/V2/V3 at rungs 3 and 4
            baseline_variants = {
                "V1": pose_v1_0 is not None and v1_zero is not None
                      and np.asarray(v1_zero["usable"], dtype=bool).mean() >= USABLE_FRACTION,
                "V2": bool(v2_available)
                      and np.asarray(v2_zero["usable"], dtype=bool).mean() >= USABLE_FRACTION,
                "V3": pose_v1_0 is not None and v3_zero is not None
                      and np.asarray(v3_zero["usable"], dtype=bool).mean() >= USABLE_FRACTION,
            }
            for variant, vpath in (("V1", v1_lv), ("V2", v2_lv), ("V3", v3_lv)):
                if not baseline_variants[variant]:
                    continue
                usable_v = None if vpath is None else np.asarray(vpath["usable"], dtype=bool)
                path_bad = vpath is None or usable_v.mean() < USABLE_FRACTION
                if not path_bad:
                    forcing_v = vpath["forcing"]
                    turn_v = vpath.get("turn_rate", None) if variant != "V3" else vpath.get("yaw_rate", None)
                for rung, shown in ((3, shown_meas_use), (4, shown_s3_use)):
                    if shown is None:
                        continue
                    row = _row_base(w, variant, rung, cond_name, lv, size, kind)
                    row.update(_error_fields(shown, lean_req, float(w["peak_deg"])))
                    if path_bad:
                        row.update({k: float("nan") for k in (
                            "C", "R", "H", "D", "abs_corr", "r_roll", "roll_energy",
                            "roll_spread_deg", "shown_var_deg")})
                        for tag in ("exact", "plus", "minus"):
                            row[f"gain_{tag}"] = float("nan")
                        rows.append(row)
                        continue
                    ds = direction_statistics(shown, forcing_v, turn_v, usable_v)
                    row.update(ds)
                    tilt = _tilt_deg(vpath["lean"])
                    for tag, factor in (("exact", 1.0), ("plus", 1.10), ("minus", 0.90)):
                        if variant == "V3":
                            Vuse = V_true * factor
                            omega = vpath.get("yaw_rate", np.zeros(n))
                            norm = np.sqrt((K_D * Vuse) ** 2 + (Vuse * omega) ** 2 + G ** 2)
                            req = np.column_stack([np.zeros(n), Vuse * omega / norm])
                        else:
                            req = _rescaled_lean_v1(vpath, w, factor)
                        row[f"gain_{tag}"] = gain_statistics(req, shown, tilt)
                    rows.append(row)
    for w in windows:
        w.pop("_V_true", None)
    return rows


def _level_size_kind(level: str) -> tuple[float, str]:
    if level.startswith("little_"):
        return float(level.split("_", 1)[1]), "little"
    if level.startswith("much_"):
        return float(level.split("_", 1)[1]), "much"
    return 0.0, "zero"


def _rescaled_lean_v1(vpath: dict, w: dict, factor: float) -> np.ndarray:
    """Required unit lean at V = factor * V_true for a path_from_poses row."""
    up = vpath.get("up")
    if up is None:
        return np.full((len(w["lean_req"]), 2), np.nan)
    e1, e2 = horizontal_basis(up)
    Vuse = float(w["_V_true"]) * factor
    v = Vuse * np.asarray(vpath["v"], dtype=np.float64)
    a = Vuse * np.asarray(vpath["a"], dtype=np.float64)
    q = a + G * up[None, :] + K_D * v
    qu = unit(q)
    qh = qu - (qu @ up)[:, None] * up[None, :]
    xy = np.column_stack([qh @ e1, qh @ e2])
    return world_to_yaw_frame(xy, vpath["body_yaw"])


# ------------------------------------------------------------------ scoring and limits
def add_decisions(rows: list[dict], budget: float = 0.05) -> list[dict]:
    """Add leave-one-flight-out direction, amount and V0 decisions to rows."""
    # group keys differ by metric type
    flights = sorted({r["flight"] for r in rows})
    by_flight = {f: [r for r in rows if r["flight"] == f] for f in flights}

    def untouched(r):
        return r.get("condition") == "zero" and r.get("level") == "zero_0" and r.get("size") == 0.0

    # default decisions for rows whose statistic is missing (counted as missed)
    for r in rows:
        if "D" in r:
            r["dir_reject"] = False
        if "rho" in r:
            r["rho_reject"] = False
        for tag in ("exact", "plus", "minus"):
            if f"gain_{tag}" in r:
                r[f"gain_{tag}_reject"] = False
    # direction limits for rows with D
    dir_groups: dict[tuple, list[dict]] = {}
    for r in rows:
        if "D" in r and np.isfinite(r.get("D", np.nan)):
            dir_groups.setdefault((r["variant"], r["rung"]), []).append(r)
    for key, grp in dir_groups.items():
        for f in flights:
            train = [r["D"] for r in grp if r["flight"] != f and untouched(r)]
            lim = lower_limit(train, budget)
            for r in grp:
                if r["flight"] == f:
                    r["dir_limit"] = lim
                    r["dir_reject"] = bool(np.isfinite(r.get("D", np.nan))
                                           and np.isfinite(lim) and r["D"] < lim)

    # amount limits for gain tags
    for tag in ("exact", "plus", "minus"):
        key_name = f"gain_{tag}"
        groups: dict[tuple, list[dict]] = {}
        for r in rows:
            if key_name in r and np.isfinite(r.get(key_name, np.nan)):
                groups.setdefault((r["variant"], r["rung"]), []).append(r)
        for key, grp in groups.items():
            for f in flights:
                train = [r[key_name] for r in grp if r["flight"] != f and untouched(r)]
                m, w = band_limits(train, budget)
                for r in grp:
                    if r["flight"] == f:
                        r[f"gain_{tag}_m"] = m
                        r[f"gain_{tag}_w"] = w
                        v = r.get(key_name, np.nan)
                        r[f"gain_{tag}_reject"] = bool(np.isfinite(v) and np.isfinite(m)
                                                       and np.isfinite(w)
                                                       and abs(v - m) > w)

    # V0 rho upper limits
    v0_groups: dict[tuple, list[dict]] = {}
    for r in rows:
        if "rho" in r and np.isfinite(r.get("rho", np.nan)):
            v0_groups.setdefault((r["variant"], r["rung"]), []).append(r)
    for key, grp in v0_groups.items():
        for f in flights:
            train = [r["rho"] for r in grp if r["flight"] != f and untouched(r)]
            lim = upper_limit(train, budget)
            for r in grp:
                if r["flight"] == f:
                    r["rho_limit"] = lim
                    r["rho_reject"] = bool(np.isfinite(r.get("rho", np.nan))
                                           and np.isfinite(lim) and r["rho"] > lim)
    return rows


def select_smoothing_window(windows: list[dict],
                            candidates=SMOOTH_CANDIDATES) -> tuple[float, dict]:
    """Leave-one-flight-out smoothing window from DPVO direction error against measured."""
    flights = sorted({w["seq"] for w in windows})
    errors: dict[float, dict[str, float]] = {}
    for ws in candidates:
        per_flight: dict[str, list[float]] = {f: [] for f in flights}
        for w in windows:
            # only windows with a zero_0 DPVO motion file and enough speed
            pose_path = ROOT / "data/t14/motion/real" / f"uzh__forward__{w['id']}__zero_0.npz"
            c2w = motion_poses(pose_path)
            if c2w is None:
                continue
            R_cb = w["R_cb"]
            tt = np.asarray(w.get("t", np.arange(len(c2w)) / float(w["fps"])),
                            dtype=np.float64)
            if len(tt) != len(c2w):
                tt = np.arange(len(c2w), dtype=np.float64) / float(w["fps"])
            u0 = np.asarray(w["up_cam_start"], dtype=np.float64)
            up, e1, e2 = _up_and_basis(c2w, u0)
            P, dirn, s_rel, t_mid = _pose_steps(c2w, tt)
            dir_s, _, _, usable_f = _smooth_direction(dirn, s_rel, t_mid, tt, ws)
            R_map = (np.asarray(w["R_bw"], dtype=np.float64)[0] @ R_cb
                     @ np.asarray(c2w[0, :3, :3], dtype=np.float64).T)
            dir_world = dir_s @ R_map.T
            dir_h = dir_world[:, :2]
            dir_h = dir_h / np.maximum(np.linalg.norm(dir_h, axis=1, keepdims=True), 1e-12)
            vel = np.asarray(w["vel"], dtype=np.float64)[:, :2]
            spd = np.linalg.norm(vel, axis=1)
            vel_h = vel / np.maximum(spd[:, None], 1e-12)
            ok2 = usable_f & np.isfinite(dir_h).all(1) & np.isfinite(vel_h).all(1) & (spd >= 2.0)
            if ok2.sum() < 5:
                continue
            dots = np.clip(np.sum(dir_h[ok2] * vel_h[ok2], axis=1), -1.0, 1.0)
            err = np.degrees(np.arccos(dots))
            per_flight[w["seq"]].extend(err.tolist())
        errors[ws] = {f: float(np.median(v)) if v else float("nan")
                      for f, v in per_flight.items()}
    # held-out choice per flight: choose candidate on other flights, then aggregate
    heldout = {}
    for f in flights:
        best = None
        for ws in candidates:
            # score candidate on all other flights
            vals = [errors[ws][g] for g in flights if g != f and np.isfinite(errors[ws][g])]
            score_ws = float(np.median(vals)) if vals else float("inf")
            if best is None or score_ws < best[0] or (score_ws == best[0] and ws < best[1]):
                best = (score_ws, ws)
        if best is not None:
            heldout[f] = errors[best[1]].get(f, float("nan"))
    chosen = None
    best_val = float("inf")
    for ws in candidates:
        vals = [errors[ws][g] for g in flights if np.isfinite(errors[ws][g])]
        v = float(np.median(vals)) if vals else float("inf")
        if v < best_val:
            best_val, chosen = v, ws
    detail = {"by_window_s": {str(k): v for k, v in errors.items()},
              "heldout_by_flight": heldout, "chosen_s": chosen}
    return float(chosen), detail


def summarise(rows: list[dict]) -> dict:
    """Counts, rates and flight intervals per variant/rung/level/condition."""
    out = {}
    for variant in sorted({r["variant"] for r in rows}):
        for rung in sorted({r["rung"] for r in rows if r["variant"] == variant}):
            sub = [r for r in rows if r["variant"] == variant and r["rung"] == rung]
            key = f"{variant}|rung{rung}"
            blocks = {}
            for cond_kind in ("zero", "none", "mirrored"):
                csub = [r for r in sub if r.get("kind") == cond_kind and r.get("size") == 0.0]
                if not csub:
                    continue
                dec_key = {"V0": "rho_reject"}.get(variant, "dir_reject")
                if dec_key in csub[0] or any(dec_key in r for r in csub):
                    dec = np.array([bool(r.get(dec_key, False)) for r in csub])
                    fl = np.array([r["flight"] for r in csub], dtype=object)
                    blocks[cond_kind] = _rate_stats(dec, fl)
                for tag in ("exact", "plus", "minus"):
                    dk = f"gain_{tag}_reject"
                    if any(dk in r for r in csub):
                        dec = np.array([bool(r.get(dk, False)) for r in csub])
                        fl = np.array([r["flight"] for r in csub], dtype=object)
                        blocks[f"{cond_kind}_gain_{tag}"] = _rate_stats(dec, fl)
            for size in (5.0, 10.0):
                ssub = [r for r in sub if r.get("size") == size]
                if not ssub:
                    continue
                dk = "rho_reject" if variant == "V0" else "dir_reject"
                dec = np.array([bool(r.get(dk, False)) for r in ssub])
                fl = np.array([r["flight"] for r in ssub], dtype=object)
                blocks[f"size_{size:g}"] = _rate_stats(dec, fl)
                for tag in ("exact", "plus", "minus"):
                    gk = f"gain_{tag}_reject"
                    if any(gk in r for r in ssub):
                        dec = np.array([bool(r.get(gk, False)) for r in ssub])
                        blocks[f"size_{size:g}_gain_{tag}"] = _rate_stats(dec, fl)
            out[key] = blocks
    return out


# ------------------------------------------------------------------ diagnostics
def direction_error_diagnostics(windows: list[dict], smoothing_s: float) -> dict:
    """DPVO smoothed direction of travel error against measured horizontal velocity."""
    per_win = []
    for w in windows:
        pose_path = ROOT / "data/t14/motion/real" / f"uzh__forward__{w['id']}__zero_0.npz"
        c2w = motion_poses(pose_path)
        if c2w is None:
            per_win.append({"window": w["id"], "status": "no_motion"})
            continue
        u0 = np.asarray(w["up_cam_start"], dtype=np.float64)
        tt = np.asarray(w.get("t", np.arange(len(c2w)) / float(w["fps"])),
                        dtype=np.float64)
        if len(tt) != len(c2w):
            tt = np.arange(len(c2w), dtype=np.float64) / float(w["fps"])
        up, e1, e2 = _up_and_basis(c2w, u0)
        P, dirn, s_rel, t_mid = _pose_steps(c2w, tt)
        dir_s, _, _, usable_f = _smooth_direction(dirn, s_rel, t_mid, tt, smoothing_s)
        R_map = (np.asarray(w["R_bw"], dtype=np.float64)[0] @ w["R_cb"]
                 @ np.asarray(c2w[0, :3, :3], dtype=np.float64).T)
        dir_world = dir_s @ R_map.T
        dir_h = dir_world[:, :2]
        dir_h = dir_h / np.maximum(np.linalg.norm(dir_h, axis=1, keepdims=True), 1e-12)
        vel = np.asarray(w["vel"], dtype=np.float64)[:, :2]
        spd = np.linalg.norm(vel, axis=1)
        vel_h = vel / np.maximum(spd[:, None], 1e-12)
        ok = usable_f & np.isfinite(dir_h).all(1) & np.isfinite(vel_h).all(1)
        if ok.sum() < 3:
            per_win.append({"window": w["id"], "status": "too_few_usable"})
            continue
        dots = np.clip(np.sum(dir_h[ok] * vel_h[ok], axis=1), -1.0, 1.0)
        err = np.degrees(np.arccos(dots))
        sp = spd[ok]
        bands = {}
        for name, m in (("<2", sp < 2.0), ("2_5", (sp >= 2.0) & (sp < 5.0)),
                        (">=5", sp >= 5.0)):
            bands[name] = float(np.median(err[m])) if m.any() else float("nan")
        per_win.append({"window": w["id"], "seq": w["seq"], "status": "ok",
                        "n_frames": int(ok.sum()), "median_deg": float(np.median(err)),
                        "by_speed_deg": bands,
                        "usable_fraction": float(usable_f.mean()),
                        "median_speed_mps": float(np.median(spd))})
    ok_rows = [r for r in per_win if r["status"] == "ok"]
    out = {"windows": per_win}
    if ok_rows:
        allerr = [r["median_deg"] for r in ok_rows]
        out["overall_median_deg"] = float(np.median(allerr))
        for bname in ("<2", "2_5", ">=5"):
            vals = [r["by_speed_deg"][bname] for r in ok_rows
                    if np.isfinite(r["by_speed_deg"][bname])]
            out[f"speed_{bname}_median_deg"] = float(np.median(vals)) if vals else float("nan")
    return out


def true_pose_check(windows: list[dict], smoothing_s: float) -> dict:
    """Rung 2b: V1 with TRUE measured poses against the measured required lean."""
    rows = []
    for w in windows:
        c2w = measured_pose_c2w(w)
        if c2w is None:
            continue
        t = np.asarray(w.get("t", np.arange(len(c2w)) / float(w["fps"])), dtype=np.float64)
        V = float(np.mean(np.linalg.norm(np.asarray(w["vel"], dtype=np.float64)[:, :2],
                                         axis=1)))
        out = path_from_poses(c2w, np.asarray(w["up_cam_start"], dtype=np.float64),
                              w["R_cb"], float(w["fps"]), smoothing_s, V, t=t)
        lean = np.asarray(out["lean"], dtype=np.float64)
        lr = np.asarray(w["lean_req"], dtype=np.float64)
        ok = np.isfinite(lean).all(1) & np.isfinite(lr).all(1) & out["usable"]
        if ok.sum() < 5:
            rows.append({"window": w["id"], "status": "too_few_usable"})
            continue
        a = lean[ok] - lean[ok].mean(0)
        b = lr[ok] - lr[ok].mean(0)
        ca = a[:, 0] + 1j * a[:, 1]
        cb = b[:, 0] + 1j * b[:, 1]
        den = np.sqrt(np.sum(np.abs(ca) ** 2) * np.sum(np.abs(cb) ** 2))
        corr = float(abs(np.sum(np.conj(ca) * cb)) / den) if den > 1e-18 else 0.0
        ang = ang_lean(lean[ok], lr[ok])
        gain = gain_statistics(lean[ok], lr[ok], np.asarray(w["tilt_req"])[ok])
        rows.append({"window": w["id"], "seq": w["seq"], "status": "ok",
                     "corr": corr, "gain": gain,
                     "median_deg": float(np.median(ang)),
                     "max_deg": float(np.max(ang))})
    ok_rows = [r for r in rows if r["status"] == "ok"]
    out = {"windows": rows}
    if ok_rows:
        out["median_corr"] = float(np.median([r["corr"] for r in ok_rows]))
        out["median_gain"] = float(np.median([r["gain"] for r in ok_rows]))
        out["median_deg"] = float(np.median([r["median_deg"] for r in ok_rows]))
    return out


def nose_follow_diagnostics(windows: list[dict], smoothing_s: float) -> dict:
    """Measured nose heading vs measured velocity heading, and DPVO nose vs travel."""
    rows = []
    for w in windows:
        vel = np.asarray(w["vel"], dtype=np.float64)
        spd = np.linalg.norm(vel[:, :2], axis=1)
        heading_v = np.unwrap(np.arctan2(vel[:, 1], vel[:, 0]))
        R_bw = np.asarray(w["R_bw"], dtype=np.float64)
        nose = R_bw[:, :, 0]
        heading_n = np.unwrap(np.arctan2(nose[:, 1], nose[:, 0]))
        d = np.angle(np.exp(1j * (heading_n - heading_v)))
        err = np.degrees(np.abs(d))
        rec = {"window": w["id"], "seq": w["seq"],
               "median_deg": float(np.median(err)),
               "by_speed_deg": {name: (float(np.median(err[m])) if m.any() else float("nan"))
                                for name, m in (("<2", spd < 2.0),
                                                ("2_5", (spd >= 2.0) & (spd < 5.0)),
                                                (">=5", spd >= 5.0))}}
        # DPVO nose vs DPVO travel
        pose_path = ROOT / "data/t14/motion/real" / f"uzh__forward__{w['id']}__zero_0.npz"
        c2w = motion_poses(pose_path)
        if c2w is not None:
            u0 = np.asarray(w["up_cam_start"], dtype=np.float64)
            tt = np.asarray(w.get("t", np.arange(len(c2w)) / float(w["fps"])),
                            dtype=np.float64)
            if len(tt) != len(c2w):
                tt = np.arange(len(c2w), dtype=np.float64) / float(w["fps"])
            up, e1, e2 = _up_and_basis(c2w, u0)
            nose_yaw = _body_yaw(c2w, w["R_cb"], up, e1, e2)
            P, dirn, s_rel, t_mid = _pose_steps(c2w, tt)
            dir_s, _, _, usable_f = _smooth_direction(dirn, s_rel, t_mid, tt, smoothing_s)
            trav = np.unwrap(np.arctan2(dir_s @ e2, dir_s @ e1))
            dd = np.angle(np.exp(1j * (nose_yaw - trav)))
            ok = usable_f & np.isfinite(dd)
            rec["dpvo_nose_vs_travel_deg"] = (float(np.median(np.degrees(np.abs(dd[ok]))))
                                              if ok.any() else float("nan"))
        rows.append(rec)
    out = {"windows": rows}
    vals = [r["median_deg"] for r in rows if np.isfinite(r["median_deg"])]
    out["overall_median_deg"] = float(np.median(vals)) if vals else float("nan")
    for bname in ("<2", "2_5", ">=5"):
        vs = [r["by_speed_deg"][bname] for r in rows if np.isfinite(r["by_speed_deg"][bname])]
        out[f"speed_{bname}_median_deg"] = float(np.median(vs)) if vs else float("nan")
    return out


def _auc_zero_vs(rows: list[dict], variant: str, rung: int, key: str) -> dict:
    sub = [r for r in rows if r["variant"] == variant and r["rung"] == rung]
    zero = np.array([r.get(key, np.nan) for r in sub
                     if r.get("condition") == "zero" and r.get("size") == 0.0], dtype=float)
    zero = zero[np.isfinite(zero)]
    out = {"n_zero": int(len(zero))}
    for kind in ("none", "mirrored"):
        other = np.array([r.get(key, np.nan) for r in sub
                          if r.get("kind") == kind and r.get("size") == 0.0], dtype=float)
        other = other[np.isfinite(other)]
        if len(zero) == 0 or len(other) == 0:
            out[kind] = float("nan")
        else:
            a = zero[:, None]
            b = other[None, :]
            out[kind] = float(np.mean((a > b) + 0.5 * (a == b)))
        out[f"n_{kind}"] = int(len(other))
    return out


def direction_auc(rows: list[dict]) -> dict:
    """Limit-free separation: AUC of untouched D against none and mirrored."""
    out = {}
    for variant, rung, key in (("measured", 1, "D"), ("measured", 2, "D"),
                               ("V1", 3, "D"), ("V1", 4, "D"),
                               ("V2", 3, "D"), ("V2", 4, "D"),
                               ("V3", 3, "D"), ("V3", 4, "D"),
                               ("V0", 1, "neg_rho"), ("V0", 2, "neg_rho"),
                               ("V0", 3, "neg_rho"), ("V0", 4, "neg_rho")):
        if key == "neg_rho":
            for r in rows:
                r["_neg_rho"] = -_num(r.get("rho", np.nan)) if r["variant"] == "V0" else np.nan
            key_use = "_neg_rho"
        else:
            key_use = key
        grp = [r for r in rows if r["variant"] == variant and r["rung"] == rung]
        if not grp:
            continue
        out[f"{variant}|rung{rung}"] = _auc_zero_vs(rows, variant, rung, key_use)
    return out


def render_executive(data: dict) -> str:
    """Short lead section before the two full population tables."""
    allp = data["all_25"]
    prim = data["primary_rms_le_4"]
    dp = prim["diagnostics"]
    np_ = prim["nose_follow"]
    lines = [
        "# T14 video-only required tilt from the video alone", "",
        "Rule: `configs/t14_video_only_prereg.yaml` and its amendment_1, committed before this rerun. "
        "The first run with the dropped-frame time bug is kept in `results/t14/video/run1_time_bug/`.", "",
        "## Summary", "",
        f"Primary population (23 windows, 8 flights, measured rms angle at most 4 deg): "
        f"**{prim['decision']['result']}**. Rung passes: {prim['decision']['passes']}.", "",
        f"All 25 windows: {allp['decision']['result']}. Rung passes: {allp['decision']['passes']}. "
        "On all 25 windows rung 4 catches 21/25 none and 21/25 mirrored with 2/25 untouched rejected, "
        "so the rung 4 answer depends on two windows and on where the limit falls.", "",
        "Step 4 made new limits for the check, not better tilt readings.", "",
        "The amount level reaches 80% at no error size. A video-only mode is not offered.", "",
        f"V0 rung 4 passes on the primary population: {prim['decision']['V0_passes']['4']}. V1 rung 4 "
        f"passes: {prim['decision']['passes']['4']}. V0 needs one untouched reference of the same window "
        "to fix its scale, which a real user does not have, so every V0 number is an oracle reference, "
        "not a deployable check.", "",
        f"Amount extra result at exact V: rung 3 {_fmt_err(prim['decision']['amount_extra']['3']['smallest_error_deg'])}; "
        f"rung 4 {_fmt_err(prim['decision']['amount_extra']['4']['smallest_error_deg'])}.", "",
        f"DPVO direction error against measured direction (primary): median {dp.get('overall_median_deg', float('nan')):.2f} deg overall; "
        f"<2 m/s {dp.get('speed_<2_median_deg', float('nan')):.2f}, 2-5 m/s {dp.get('speed_2_5_median_deg', float('nan')):.2f}, "
        f">=5 m/s {dp.get('speed_>=5_median_deg', float('nan')):.2f} deg.", "",
        f"Measured nose versus travel direction: median {np_.get('overall_median_deg', float('nan')):.2f} deg. "
        "So V3, which uses only the nose yaw rate, is a weak variant on this footage.", "",
        f"Rung 2b, V1 with true poses against lean_req: median correlation "
        f"{prim['true_pose_check'].get('median_corr', float('nan')):.3f}, median gain "
        f"{prim['true_pose_check'].get('median_gain', float('nan')):.3f}, median angle error "
        f"{prim['true_pose_check'].get('median_deg', float('nan')):.2f} deg.", "",
        "The two full sections below show all 25 windows first and the primary 23 second. Every rate has k/n. "
        "Every result table shows the realized error in degrees and as a share of the required tilt.", "",
    ]
    return "\n".join(lines)


# ------------------------------------------------------------------ writing and CLI
def _write_csv(path: Path, rows: list[dict]) -> None:
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=keys)
        wr.writeheader()
        for r in rows:
            out = {}
            for k in keys:
                v = r.get(k)
                if v is None or (isinstance(v, (float, np.floating)) and np.isnan(v)):
                    v = ""
                out[k] = v
            wr.writerow(out)


def score_command(out_dir: Path = ROOT / "results/t14/video",
                  read_root: Path = ROOT / "results/t14/read/real",
                  motion_root: Path = ROOT / "data/t14/motion/real") -> dict:
    windows_all = load_windows()
    windows_primary = [w for w in windows_all if _num(w.get("rms_angle_deg")) <= 4.0]
    smoothing_s, sel = select_smoothing_window(windows_primary)
    for w in windows_all:
        w["_V_true"] = float(np.mean(np.linalg.norm(w["vel"][:, :2], axis=1)))
    rows_all = build_rows(windows_all, smoothing_s, read_root, motion_root)
    rows_all = add_decisions(rows_all)
    summary_all = summarise(rows_all)
    primary_ids = {w["id"] for w in windows_primary}
    rows_primary = [dict(r) for r in rows_all if r["window"] in primary_ids]
    rows_primary = add_decisions(rows_primary)
    summary_primary = summarise(rows_primary)

    diag_all = direction_error_diagnostics(windows_all, smoothing_s)
    nose_all = nose_follow_diagnostics(windows_all, smoothing_s)
    true_all = true_pose_check(windows_all, smoothing_s)
    diag_primary = direction_error_diagnostics(windows_primary, smoothing_s)
    nose_primary = nose_follow_diagnostics(windows_primary, smoothing_s)
    true_primary = true_pose_check(windows_primary, smoothing_s)

    # The only allowed follow-up, if the rung table reaches rung 2 but not rung 3, is >5 m/s.
    decision_primary = _decision_outcome(rows_primary, summary_primary)
    speed_summary = None
    speed_decision = None
    if decision_primary["passes"]["2"] and not decision_primary["passes"]["3"]:
        speed_ids = {w["id"] for w in windows_primary
                     if _num(w.get("median_speed_mps")) > 5.0}
        speed_rows = [dict(r) for r in rows_primary if r["window"] in speed_ids]
        speed_rows = add_decisions(speed_rows)
        speed_summary = summarise(speed_rows)
        speed_decision = _decision_outcome(speed_rows, speed_summary)

    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "rows.csv", rows_all)
    _write_csv(out_dir / "rows_primary.csv", rows_primary)
    auc_all = direction_auc(rows_all)
    auc_primary = direction_auc(rows_primary)
    res_all = {"smoothing": smoothing_s, "selection": sel, "rows": rows_all,
               "summary": summary_all, "diagnostics": diag_all,
               "nose_follow": nose_all, "true_pose_check": true_all, "auc": auc_all}
    res_primary = {"smoothing": smoothing_s, "selection": sel, "rows": rows_primary,
                   "summary": summary_primary, "diagnostics": diag_primary,
                   "nose_follow": nose_primary, "true_pose_check": true_primary,
                   "speed_decision": speed_decision, "auc": auc_primary}
    data = {"smoothing": smoothing_s, "selection": sel,
            "all_25": {"summary": summary_all, "decision": _decision_outcome(rows_all, summary_all),
                       "diagnostics": diag_all, "nose_follow": nose_all,
                       "true_pose_check": true_all, "auc": auc_all,
                       "n_windows": len(windows_all),
                       "n_flights": len({w["seq"] for w in windows_all})},
            "primary_rms_le_4": {"summary": summary_primary, "decision": decision_primary,
                                  "diagnostics": diag_primary, "nose_follow": nose_primary,
                                  "true_pose_check": true_primary, "auc": auc_primary,
                                  "n_windows": len(windows_primary),
                                  "n_flights": len({w["seq"] for w in windows_primary})},
            "missing_little_10": [w["id"] for w in windows_all
                                  if "little_10" in w.get("levels", [])
                                  and not (read_root / f"uzh__forward__{w['id']}__little_10.json").exists()
                                  and not (motion_root / f"uzh__forward__{w['id']}__little_10.npz").exists()],
            "over_4deg_excluded": [w["id"] for w in windows_all
                                   if _num(w.get("rms_angle_deg")) > 4.0],
            "speed_over_5m_s": {"summary": speed_summary, "decision": speed_decision}}
    (out_dir / "summary.json").write_text(json.dumps(data, indent=1, default=float))
    report_path = ROOT / "reports/T14_video_only.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_executive(data)
                            + "\n\n---\n\n"
                            + render_report(res_all, rows_all, windows_all, "All 25 windows")
                            + "\n\n---\n\n"
                            + render_report(res_primary, rows_primary, windows_primary,
                                            "Primary 23 windows, measured rms angle at most 4 degrees"))
    return {"smoothing": smoothing_s, "selection": sel,
            "rows": rows_all, "rows_primary": rows_primary,
            "summary": summary_all, "summary_primary": summary_primary,
            "diagnostics": diag_all, "diagnostics_primary": diag_primary,
            "decision": decision_primary, "speed_summary": speed_summary,
            "speed_decision": speed_decision}



def _pct(x: float) -> str:
    if not np.isfinite(x):
        return "n/a"
    return f"{100.0 * x:.0f}%"


def _rate_text(block: dict | None) -> str:
    if not block or not block.get("n"):
        return "0/0"
    lo, hi = block.get("ci_lo"), block.get("ci_hi")
    if np.isfinite(lo) and np.isfinite(hi):
        return (f"{block['k']}/{block['n']} ({100 * block['rate']:.0f}%, "
                f"{100 * lo:.0f}-{100 * hi:.0f}%)")
    return f"{block['k']}/{block['n']} ({100 * block['rate']:.0f}%)"


def _group_error(rows: list[dict], variant: str, rung: int, kind: str,
                 size: float | None = None) -> dict:
    sub = [r for r in rows if r["variant"] == variant and r["rung"] == rung
           and r["kind"] == kind and (size is None or r["size"] == size)]
    vals_deg = [r["err_deg_median"] for r in sub if np.isfinite(r.get("err_deg_median", np.nan))]
    vals_max = [r["err_deg_max"] for r in sub if np.isfinite(r.get("err_deg_max", np.nan))]
    vals_sh = [r["err_share_peak"] for r in sub if np.isfinite(r.get("err_share_peak", np.nan))]
    return {
        "err_deg_median": float(np.median(vals_deg)) if vals_deg else float("nan"),
        "err_deg_max_median": float(np.median(vals_max)) if vals_max else float("nan"),
        "err_share_peak_median": float(np.median(vals_sh)) if vals_sh else float("nan"),
    }


def _smallest_error(blocks: dict) -> float | None:
    pts = []
    for size, key in ((0.0, "zero_gain_exact"), (5.0, "size_5_gain_exact"),
                      (10.0, "size_10_gain_exact")):
        b = blocks.get(key)
        if b and b.get("n"):
            pts.append((size, float(b["rate"])))
    if not pts:
        return None
    if pts[0][1] >= 0.8:
        return pts[0][0]
    for (s0, y0), (s1, y1) in zip(pts, pts[1:]):
        if y0 < 0.8 <= y1:
            return float(s0 + (0.8 - y0) / (y1 - y0) * (s1 - s0))
    return None


def _decision_outcome(rows: list[dict], summary: dict) -> dict:
    def block(variant, rung, key):
        return summary.get(f"{variant}|rung{rung}", {}).get(key)

    def pass_rung(rung):
        variant = "measured" if rung in (1, 2) else "V1"
        z = block(variant, rung, "zero")
        no = block(variant, rung, "none")
        mi = block(variant, rung, "mirrored")
        if not (z and no and mi):
            return False, {"reason": "missing rows"}
        ok = (no["rate"] >= 0.8 and mi["rate"] >= 0.8 and z["rate"] <= 0.10)
        return ok, {"zero": z, "none": no, "mirrored": mi}

    passes = {}
    for rung in (1, 2, 3, 4):
        passes[str(rung)] = pass_rung(rung)[0]
    out = {"passes": passes, "primary": "V1", "direction_level": True}
    if passes["4"]:
        out["result"] = "works for gross errors at rung 4"
    elif passes["3"]:
        out["result"] = "only at rung 3: the path from the video is good enough, the tilt reading is the weak part"
    elif passes["2"]:
        out["result"] = "only at rung 2: path is the obstacle; one change allowed (windows over 5 m/s)"
    elif not passes["1"]:
        out["result"] = "fails at rung 1: statistic or pipeline bug; fix first"
    else:
        out["result"] = "no rung passes the gross-error bar"
    v0_passes = {}
    for rung in (1, 2, 3, 4):
        z, no, mi = (summary.get(f"V0|rung{rung}", {}).get(k)
                     for k in ("zero", "none", "mirrored"))
        v0_passes[str(rung)] = bool(z and no and mi and z["rate"] <= 0.10
                                    and no["rate"] >= 0.8 and mi["rate"] >= 0.8)
    out["V0_passes"] = v0_passes
    out["V0_rung4_passes_V1_does_not"] = bool(v0_passes["4"] and not passes["4"])
    # amount extra result at rungs 3 and 4 with exact V
    amounts = {}
    for rung in (3, 4):
        blocks = summary.get(f"V1|rung{rung}", {})
        sm = _smallest_error(blocks)
        amounts[str(rung)] = {"smallest_error_deg": sm,
                              "reaches_80_at_10_or_less": bool(sm is not None and sm <= 10.0)}
    out["amount_extra"] = amounts
    return out


def _fmt_err(value) -> str:
    return "not reached at 10 deg" if value is None or not np.isfinite(value) else f"{float(value):.1f} deg"


def render_report(res: dict, rows: list[dict], windows: list[dict],
                  population_label: str = "population") -> str:
    summary = res["summary"]
    diag = res["diagnostics"]
    nose = res["nose_follow"]
    decision = _decision_outcome(rows, summary)
    n_win = len(windows)
    n_fl = len({w["seq"] for w in windows})
    lines = [
        f"# T14 video-only required tilt from the video alone: {population_label}", "",
        "Rule: `configs/t14_video_only_prereg.yaml` (initial rule and amendment committed before this rerun). "
        f"Windows: {n_win} from {n_fl} flights. Variants: V0 baseline, V1 primary, V2 ViPE, V3 nose yaw. "
        f"Smoothing window: {res['smoothing']:g} s (chosen by leave one flight out on DPVO direction error).",
        "",
        "The primary analysis excludes windows with measured `rms_angle_deg > 4`: "
        "outdoor_forward_1_000 (5.04 deg) and outdoor_forward_3_000 (4.45 deg). This filter "
        "uses measured data only. The full 25-window population is shown separately.", "",
        "## Decision table (primary variant V1, direction level)", "",
        f"Rung passes: {decision['passes']}. Result: {decision['result']}.",
        f"V0 rung 4 passes: {decision['V0_passes']['4']}; V1 rung 4 passes: {decision['passes']['4']}. "
        + ("V0 passes but V1 does not; this is only an oracle-reference result, not deployable."
           if decision["V0_rung4_passes_V1_does_not"] else ""), "",
        "Amount extra result, exact V: rung 3 smallest error at 80% = "
        f"{_fmt_err(decision['amount_extra']['3']['smallest_error_deg'])}, rung 4 = "
        f"{_fmt_err(decision['amount_extra']['4']['smallest_error_deg'])}.", "",
        "## One allowed speed-only change", "",
        (f"Subset over 5 m/s: {res['speed_decision']['result']} with passes "
         f"{res['speed_decision']['passes']}."
         if res.get("speed_decision") is not None else
         "Not triggered because rung 2 did not pass while rung 3 failed."), "",
        "## Diagnostics before scoring", "",
        "### DPVO direction of travel against measured direction", "",
        "Median angular error in degrees; speed bands use the measured horizontal speed.", "",
        "| Flight / set | Median error deg | <2 m/s | 2-5 m/s | >=5 m/s |", "|---|---|---|---|---|",
    ]
    for w in diag.get("windows", []):
        if w.get("status") == "ok":
            b = w["by_speed_deg"]
            lines.append(f"| {w['window']} | {w['median_deg']:.2f} | {b['<2']:.2f} | {b['2_5']:.2f} | {b['>=5']:.2f} |")
        else:
            lines.append(f"| {w['window']} | {w['status']} | | | |")
    lines.append(f"| all | {diag.get('overall_median_deg', float('nan')):.2f} | "
                 f"{diag.get('speed_<2_median_deg', float('nan')):.2f} | "
                 f"{diag.get('speed_2_5_median_deg', float('nan')):.2f} | "
                 f"{diag.get('speed_>=5_median_deg', float('nan')):.2f} |")
    lines += ["", "### Nose follows direction of travel, measured data", "",
              f"Overall median angle between measured body nose heading and measured velocity heading: "
              f"{nose.get('overall_median_deg', float('nan')):.2f} deg. "
              f"By speed: <2 m/s {nose.get('speed_<2_median_deg', float('nan')):.2f}, "
              f"2-5 m/s {nose.get('speed_2_5_median_deg', float('nan')):.2f}, "
              f">=5 m/s {nose.get('speed_>=5_median_deg', float('nan')):.2f} deg.", "",
              "| Window | Measured nose vs velocity deg | DPVO nose vs travel deg |", "|---|---|---|"]
    for r in nose.get("windows", []):
        lines.append(f"| {r['window']} | {r['median_deg']:.2f} | "
                     f"{r.get('dpvo_nose_vs_travel_deg', float('nan')):.2f} |")
    lines += ["", "## Direction level (no scale): D = min(C, R, H)", "",
              "Cells are caught / total with rough 95% intervals from resampling flights. "
              "Errors are shown in degrees (median realized error) and as a share of the required tilt (%).", "",
              "| Rung | Variant | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg | Error none deg (%) | Error mirrored deg (%) | Error 5 deg (%) | Error 10 deg (%) |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for rung in (1, 2, 3, 4):
        variants = ("measured",) if rung in (1, 2) else ("V1", "V2", "V3")
        for variant in variants:
            key = f"{variant}|rung{rung}"
            b = summary.get(key, {})
            if not b:
                continue
            e_none = _group_error(rows, variant, rung, "none")
            e_mir = _group_error(rows, variant, rung, "mirrored")
            e5 = _group_error(rows, variant, rung, "little", 5.0)
            e5m = _group_error(rows, variant, rung, "much", 5.0)
            e10 = _group_error(rows, variant, rung, "little", 10.0)
            e10m = _group_error(rows, variant, rung, "much", 10.0)
            def _err(e1, e2):
                degs = [x for x in (e1["err_deg_median"], e2["err_deg_median"]) if np.isfinite(x)]
                shs = [x for x in (e1["err_share_peak_median"], e2["err_share_peak_median"]) if np.isfinite(x)]
                if not degs:
                    return "n/a"
                d = float(np.mean(degs))
                sh = 100 * float(np.mean(shs)) if shs else float("nan")
                return f"{d:.1f} ({sh:.0f}%)"
            lines.append(
                f"| {rung} | {variant} | {_rate_text(b.get('zero'))} | {_rate_text(b.get('none'))} | "
                f"{_rate_text(b.get('mirrored'))} | {_rate_text(b.get('size_5'))} | "
                f"{_rate_text(b.get('size_10'))} | {_err(e_none, e_none)} | {_err(e_mir, e_mir)} | "
                f"{_err(e5, e5m)} | {_err(e10, e10m)} |")
    lines += ["", "## Amount level: gain with V exact, +10% and -10%", "",
              "Limits are fitted held out on untouched windows at 5 % rejection. Cells are caught / total; "
              "the first cell is untouched wrongly rejected.", "",
              "| Rung | Variant | Speed setting | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg | Error none deg (%) | Error mirrored deg (%) | Error 5 deg (%) | Error 10 deg (%) |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for rung in (1, 2, 3, 4):
        variants = ("measured",) if rung in (1, 2) else ("V1", "V2", "V3")
        tags = ("exact",) if rung in (1, 2) else ("exact", "plus", "minus")
        for variant in variants:
            for tag in tags:
                key = f"{variant}|rung{rung}"
                b = summary.get(key, {})
                if not b:
                    continue
                e_none = _group_error(rows, variant, rung, "none")
                e_mir = _group_error(rows, variant, rung, "mirrored")
                e5 = _group_error(rows, variant, rung, "little", 5.0)
                e5m = _group_error(rows, variant, rung, "much", 5.0)
                e10 = _group_error(rows, variant, rung, "little", 10.0)
                e10m = _group_error(rows, variant, rung, "much", 10.0)
                def _err(e1, e2):
                    degs = [x for x in (e1["err_deg_median"], e2["err_deg_median"]) if np.isfinite(x)]
                    shs = [x for x in (e1["err_share_peak_median"], e2["err_share_peak_median"]) if np.isfinite(x)]
                    if not degs:
                        return "n/a"
                    d = float(np.mean(degs))
                    sh = 100 * float(np.mean(shs)) if shs else float("nan")
                    return f"{d:.1f} ({sh:.0f}%)"
                lines.append(
                    f"| {rung} | {variant} | {tag} | {_rate_text(b.get(f'zero_gain_{tag}'))} | "
                    f"{_rate_text(b.get(f'none_gain_{tag}'))} | {_rate_text(b.get(f'mirrored_gain_{tag}'))} | "
                    f"{_rate_text(b.get(f'size_5_gain_{tag}'))} | {_rate_text(b.get(f'size_10_gain_{tag}'))} | "
                    f"{_err(e_none, e_none)} | {_err(e_mir, e_mir)} | {_err(e5, e5m)} | {_err(e10, e10m)} |")
    lines += ["", "## V0 baseline: F01 shooting statistic rho (upper held-out limit)", "",
              "V0 fits scale on this window's untouched version and holds it for edits. A real user "
              "does not have that untouched reference, so V0 is not deployable. This limitation "
              "applies to every V0 number below.", "",
              "| Rung | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg | Error none deg (%) | Error mirrored deg (%) | Error 5 deg (%) | Error 10 deg (%) |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for rung in (1, 2, 3, 4):
        b = summary.get(f"V0|rung{rung}", {})
        e_none = _group_error(rows, "V0", rung, "none")
        e_mir = _group_error(rows, "V0", rung, "mirrored")
        e5 = _group_error(rows, "V0", rung, "little", 5.0)
        e5m = _group_error(rows, "V0", rung, "much", 5.0)
        e10 = _group_error(rows, "V0", rung, "little", 10.0)
        e10m = _group_error(rows, "V0", rung, "much", 10.0)
        def _err0(e1, e2):
            degs = [x for x in (e1["err_deg_median"], e2["err_deg_median"]) if np.isfinite(x)]
            shs = [x for x in (e1["err_share_peak_median"], e2["err_share_peak_median"]) if np.isfinite(x)]
            if not degs:
                return "n/a"
            return f"{float(np.mean(degs)):.1f} ({100 * float(np.mean(shs)):.0f}%)" if shs else f"{float(np.mean(degs)):.1f}"
        lines.append(f"| {rung} | {_rate_text(b.get('zero'))} | {_rate_text(b.get('none'))} | "
                     f"{_rate_text(b.get('mirrored'))} | {_rate_text(b.get('size_5'))} | "
                     f"{_rate_text(b.get('size_10'))} | {_err0(e_none, e_none)} | {_err0(e_mir, e_mir)} | "
                     f"{_err0(e5, e5m)} | {_err0(e10, e10m)} |")
    auc = res.get("auc", {})
    if auc:
        lines += ["", "## Exploratory limit-free view: AUC of D against none and mirrored", "",
                  "AUC 1 means untouched always has a higher D than the wrong flight; 0.5 is chance. "
                  "V0 uses minus rho so higher means more correct.", "",
                  "| Rung | Variant | Untouched vs none | n | Untouched vs mirrored | n |",
                  "|---|---|---|---|---|---|"]
        for key, val in auc.items():
            variant, rung = key.split("|rung")
            lines.append(f"| {rung} | {variant} | {val.get('none', float('nan')):.3f} | "
                         f"{val.get('n_zero', 0)}/{val.get('n_none', 0)} | "
                         f"{val.get('mirrored', float('nan')):.3f} | "
                         f"{val.get('n_zero', 0)}/{val.get('n_mirrored', 0)} |")
    tp = res.get("true_pose_check", {})
    lines += ["", "## Rung 2b: V1 with true poses", "",
              f"Median centered complex correlation: {tp.get('median_corr', float('nan')):.3f}. "
              f"Median gain: {tp.get('median_gain', float('nan')):.3f}. "
              f"Median angular error: {tp.get('median_deg', float('nan')):.2f} deg.", "",
              "| Window | Correlation | Gain | Median angle error deg | Max angle error deg |", "|---|---|---|---|---|"]
    for r in tp.get("windows", []):
        if r.get("status") == "ok":
            lines.append(f"| {r['window']} | {r['corr']:.3f} | {r['gain']:.3f} | "
                         f"{r['median_deg']:.2f} | {r['max_deg']:.2f} |")
        else:
            lines.append(f"| {r['window']} | {r.get('status')} | | | |")
    lines += ["", "## Time audit of F01 to F06", "",
              "- `experiments/f01_stage0.py` line 131 reads the real `truth[\"t\"]`, but line 221 "
              "stores only its median diff as `dt`; `src/pathrec/pathverdict.py::shooting_fit` "
              "line 257 and `preintegration_fit` line 314 reduce `t` to median dt, and "
              "`drag_response` lines 134-158 integrate on a uniform grid, so dropped-frame gaps "
              "are not represented. `smooth_derivative` receives the median `dt` too.",
              "- `experiments/f04_spline_fit.py` line 107 reads the real `truth[\"t\"]` and line 191 "
              "passes it to `src/pathrec/spline_fit.py::fit_spline_path`; that function uses the real "
              "timestamps in `u = (t - t0) / span` at line 102 and the derivatives at lines 114-115. "
              "But its knot count uses median dt at lines 97-99 and `drag_velocity` uses median dt "
              "at line 134, so the spline geometry uses real times while knots and drag dynamics do not.",
              "- `src/pathrec/evaluate.py::score_clip` line 71 takes a scalar `dt` and lines 108-109 "
              "pass it to `src/pathrec/lean.py::differentiate`; line 46 documents `t = arange(N) * dt` "
              "and lines 61-63 implement it, so callers treat frames as evenly spaced. "
              "`remote/c_dpvo.py` line 73 loads frames in index order, line 97 feeds frame index `t` "
              "to DPVO with no video timestamps, and line 110 calls `score_clip` with `dt = 1.0 / "
              "float(meta[\"fps\"])`. `data/pathrec/poses/dpvo/*.npz` stores only `c2w`, with no "
              "timestamps.",
              "- `experiments/f02_stage1.py` line 41, `experiments/f05_lean_error.py::bakeoff_direction` "
              "line 137 and `experiments/f06_score_extractors.py` line 86 pass `dt = 1/fps` to `score_clip`. "
              "`experiments/f05_lean_error.py::path_leans` line 93 uses real `truth[\"t\"]` for the "
              "spline but line 115 uses median dt for its window size. `experiments/f03_anwm.py` "
              "line 59 uses `dt = 1.0`, matching the generated 1 s frame step.",
              "- One sentence on November's result: as far as the code shows, every UZH acceleration "
              "or verdict path in F01 to F06 either assumed uniform frame spacing or reduced real "
              "timestamps to median dt, so the dropped-frame gaps were not represented and may have "
              "contributed to the November failure; the code alone does not quantify how much.", ""]
    missing_10 = [w["id"] for w in windows if "little_10" in w.get("levels", [])
                  and not (ROOT / "results/t14/read/real" / f"uzh__forward__{w['id']}__little_10.json").exists()
                  and not (ROOT / "data/t14/motion/real" / f"uzh__forward__{w['id']}__little_10.npz").exists()]
    lines += ["", "## Notes", "",
              "- Missing readings at an error level count as missed. Windows with no untouched reading "
              "for a variant are excluded from that variant and listed. V2 uses stored ViPE poses "
              "for windows inside the first 150 frames; it has no new ViPE run on re-tilted frames.",
              "- Missing little_10 re-tilt frames are excluded, not counted as misses: "
              + (", ".join(missing_10) if missing_10 else "none"),
              "- The frozen S3 amount limits 0.550 to 1.071 were not used as the video amount limits; "
              "the amount limits here are fitted held out as the rule specifies.",
              "- No modal job was launched from this worker.", ""]
    return "\n".join(lines)


def parse_args(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", nargs="?", default="score")
    ap.add_argument("--out", type=Path, default=ROOT / "results/t14/video")
    ap.add_argument("--read-root", type=Path, default=ROOT / "results/t14/read/real")
    ap.add_argument("--motion-root", type=Path, default=ROOT / "data/t14/motion/real")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.command != "score":
        raise SystemExit(f"unknown command {args.command!r}")
    res = score_command(args.out, args.read_root, args.motion_root)
    print(f"smoothing window {res['smoothing']} s; {len(res['rows'])} rows written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
