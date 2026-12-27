"""Tests for exact re-tilting: horizon geometry, shared blur, true error and signs."""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pytest

from src.depicted.retilt import (error_deg, retilt_frames, retilt_maps, safe_crop,
                                 target_lean)

_R_CB = np.array([[0.0, 0.0, 1.0],
                  [-1.0, 0.0, 0.0],
                  [0.0, -1.0, 0.0]])
_ROOT = Path(__file__).resolve().parents[1]


def _body_from_lean(lean: np.ndarray) -> np.ndarray:
    lean = np.asarray(lean, dtype=np.float64)
    roll = -np.arcsin(np.clip(lean[..., 1], -1.0, 1.0))
    pitch = np.arcsin(np.clip(lean[..., 0] / np.cos(roll), -1.0, 1.0))
    cr, sr = np.cos(roll), np.sin(roll)
    cp, sp = np.cos(pitch), np.sin(pitch)
    return np.array([[cp, sp * sr, sp * cr],
                     [0.0, cr, -sr],
                     [-sp, cp * sr, cp * cr]])


def _up_cam(lean: np.ndarray) -> np.ndarray:
    return _R_CB.T @ _body_from_lean(lean).T @ np.array([0.0, 0.0, 1.0])


def _render_horizon(w: int, h: int, f_px: float, lean: np.ndarray,
                    ss: int = 4) -> np.ndarray:
    """Ray-cast a grey sky/ground image with the given camera attitude, antialiased."""
    up = _up_cam(lean)
    off = (np.arange(ss) + 0.5) / ss - 0.5
    img = np.empty((h, w), dtype=np.uint8)
    for y0 in range(0, h, 32):
        y1 = min(h, y0 + 32)
        ys = (np.arange(y0, y1)[:, None] + off[None, :]).ravel()
        xs = (np.arange(w)[:, None] + off[None, :]).ravel()
        u = (xs[None, :] - (w - 1) / 2.0) / f_px
        v = (ys[:, None] - (h - 1) / 2.0) / f_px
        sky = (up[0] * u + up[1] * v + up[2]) > 0.0
        cov = sky.astype(np.float32).reshape(y1 - y0, ss, w, ss).mean(axis=(1, 3))
        img[y0:y1] = np.clip(np.rint(30.0 + 190.0 * cov), 0, 255).astype(np.uint8)
    return img


def _measure_horizon(img: np.ndarray, crop: tuple[int, int, int, int],
                     w: int, h: int, f_px: float, axis: str) -> float:
    """Measure pitch or roll in degrees from the sky/ground edge in cropped pixels."""
    x0, y0, x1, y1 = crop
    assert img.shape == (y1 - y0, x1 - x0)
    out = img.astype(np.float64)
    mid = 125.0
    j0, j1 = out.shape[1] // 8, out.shape[1] - out.shape[1] // 8
    rows, us = [], []
    for j in range(j0, j1, 2):
        col = out[:, j]
        hits = np.where((col[:-1] >= mid) & (col[1:] < mid))[0]
        if len(hits) == 0:
            continue
        i = int(hits[0])
        frac = (col[i] - mid) / (col[i] - col[i + 1]) if col[i] != col[i + 1] else 0.0
        rows.append(y0 + i + frac)
        us.append(x0 + j - (w - 1) / 2.0)
    assert len(rows) > 10, "horizon edge not found in the crop"
    rows = np.asarray(rows)
    us = np.asarray(us)
    if axis == "pitch":
        row_v = float(np.mean(rows)) - (h - 1) / 2.0
        return float(np.degrees(np.arctan(-row_v / f_px)))
    slope = float(np.polyfit(us, rows, 1)[0])
    return float(np.degrees(np.arctan(-slope)))


@pytest.mark.parametrize("w,h,f_px", [(864, 480, 432), (1280, 704, 640)])
@pytest.mark.parametrize("axis", ["pitch", "roll"])
def test_horizon_moves_by_exact_error(w, h, f_px, axis):
    pytest.importorskip("cv2")
    peak = 5.5
    if axis == "pitch":
        lean_req = np.array([[np.sin(np.radians(peak)), 0.0]])
    else:
        lean_req = np.array([[0.0, -np.sin(np.radians(peak))]])
    crop = safe_crop(w, h, f_px)
    img = _render_horizon(w, h, f_px, lean_req[0])
    frames = img[None]
    base = retilt_frames(frames, retilt_maps(lean_req, "zero_0"), f_px, crop)
    base_angle = _measure_horizon(base[0], crop, w, h, f_px, axis)
    max_err = 0.0
    for err in (1.0, 2.0, 3.0, 5.0):
        for kind, sign in (("little", -1.0), ("much", 1.0)):
            level = f"{kind}_{err:g}"
            out = retilt_frames(frames, retilt_maps(lean_req, level), f_px, crop)
            measured = _measure_horizon(out[0], crop, w, h, f_px, axis)
            shift = measured - base_angle
            d = abs(shift - sign * err)
            max_err = max(max_err, d)
            assert d < 0.05, f"{level} {axis} {w}x{h}: shift {shift:.4f}, asked {sign * err:+.1f}"
    print(f"test 1 {w}x{h} f={f_px} {axis} crop={crop} max horizon error={max_err:.4f} deg")


def test_zero_has_same_crop_and_blur():
    cv2 = pytest.importorskip("cv2")
    w, h, f_px = 864, 480, 432
    crop = safe_crop(w, h, f_px)
    rng = np.random.default_rng(7)
    coarse = cv2.GaussianBlur(rng.normal(0.0, 55.0, (h, w)).astype(np.float32), (0, 0), 3.0)
    texture = 128.0 + coarse + rng.normal(0.0, 15.0, (h, w))
    texture = np.clip(np.rint(texture), 0, 255).astype(np.uint8)
    r = texture.astype(np.int16)
    colour = np.stack([texture, np.clip(r + 12, 0, 255).astype(np.uint8),
                       np.clip(r - 10, 0, 255).astype(np.uint8)], axis=-1)
    frames = np.stack([colour] * 3)
    peak = 12.0
    lean_req = np.tile(np.array([np.sin(np.radians(peak)), 0.0]), (3, 1))
    levels = ["zero_0", "little_2", "little_5", "little_10", "much_5", "much_10"]
    shapes = {}
    sharp = {}
    for level in levels:
        M = retilt_maps(lean_req, level)
        if level == "zero_0":
            assert np.max(np.abs(M - np.eye(3))) < 1e-12
        out = retilt_frames(frames, M, f_px, crop)
        shapes[level] = out.shape
        sharp[level] = float(cv2.Laplacian(out[0], cv2.CV_64F).var())
    cw, ch = crop[2] - crop[0], crop[3] - crop[1]
    assert set(shapes.values()) == {(3, ch, cw, 3)}
    mean_others = float(np.mean([sharp[l] for l in levels if l != "zero_0"]))
    ratio = sharp["zero_0"] / mean_others
    assert abs(ratio - 1.0) <= 0.03, f"sharpness ratio {ratio:.4f}"
    print(f"test 2 crop={crop} sharpness ratio={ratio:.4f}")


def _dev_clips(n: int, min_peak: float = 10.0) -> list[str]:
    with open(_ROOT / "results/i02/manifest.csv", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r["split"] == "dev" and r["status"] == "ok"]
    rows = [r for r in rows
            if float(r["peak_tilt_req_deg"]) > min_peak
            and (_ROOT / "data/n05/gt" / f"{r['clip_id']}.npz").exists()]
    rows = sorted(rows, key=lambda r: r["clip_id"])
    assert len(rows) >= n
    return [r["clip_id"] for r in rows[:n]]


def test_true_error_on_simulated_dev_clips():
    max_err = 0.0
    clips = _dev_clips(5)
    for cid in clips:
        with np.load(_ROOT / "data/n05/gt" / f"{cid}.npz") as g:
            R_bw = g["R_bw"]
            R_cb = g["R_cb"]
            lean_req = g["lean_req"]
            tilt_req = g["tilt_req"]
        peak = float(np.degrees(np.arcsin(np.hypot(lean_req[:, 0], lean_req[:, 1]).max())))
        assert peak > 10.0
        k = int(np.argmax(tilt_req))
        R_cw = R_bw[k] @ R_cb
        thrust_before = R_bw[k][:, 2]
        for err in (1.0, 2.0, 3.0, 5.0, 7.5, 10.0):
            for kind in ("little", "much"):
                level = f"{kind}_{err:g}"
                M = retilt_maps(lean_req, level, R_cb=R_cb)
                R_cw_new = R_cw @ M[k]
                R_bw_new = R_cw_new @ R_cb.T
                thrust_after = R_bw_new[:, 2]
                cross = np.linalg.norm(np.cross(thrust_before, thrust_after))
                dot = float(thrust_before @ thrust_after)
                true_err = float(np.degrees(np.arctan2(cross, dot)))
                d = abs(true_err - err)
                max_err = max(max_err, d)
                assert d < 0.1, f"{cid} {level}: true error {true_err:.4f}, asked {err}"
    print(f"test 3 clips={clips} max |true error - asked|={max_err:.5f} deg")


def test_roll_and_pitch_signs():
    pytest.importorskip("cv2")
    f_px = 432.0
    max_err = 0.0
    # more right roll: positive roll tilts the horizon up on the right (negative slope).
    req_roll = 10.0
    lean_roll = np.array([[0.0, -np.sin(np.radians(req_roll))]])
    for level, sign in (("much_5", 1.0), ("little_5", -1.0)):
        M = retilt_maps(lean_roll, level)[0]
        n_out = M.T @ _up_cam(lean_roll[0])
        slope = -n_out[0] / n_out[1]
        roll_out = float(np.degrees(np.arctan(-slope)))
        err = abs((roll_out - req_roll) - sign * 5.0)
        max_err = max(max_err, err)
        assert err < 1e-6, f"{level} roll {roll_out}"
    slope_req = -np.tan(np.radians(req_roll))
    M = retilt_maps(lean_roll, "much_5")[0]
    n_out = M.T @ _up_cam(lean_roll[0])
    assert -n_out[0] / n_out[1] < slope_req  # right side rises

    # more nose-down pitch: positive pitch moves the horizon up (v becomes more negative).
    req_pitch = 10.0
    lean_pitch = np.array([[np.sin(np.radians(req_pitch)), 0.0]])
    for level, sign in (("much_5", 1.0), ("little_5", -1.0)):
        M = retilt_maps(lean_pitch, level)[0]
        n_out = M.T @ _up_cam(lean_pitch[0])
        row_v = -f_px * n_out[2] / n_out[1]
        pitch_out = float(np.degrees(np.arctan(-row_v / f_px)))
        err = abs((pitch_out - req_pitch) - sign * 5.0)
        max_err = max(max_err, err)
        assert err < 1e-6, f"{level} pitch {pitch_out}"
    v_req = -f_px * np.tan(np.radians(req_pitch))
    M = retilt_maps(lean_pitch, "much_5")[0]
    n_out = M.T @ _up_cam(lean_pitch[0])
    assert -f_px * n_out[2] / n_out[1] < v_req  # horizon moves up
    print(f"test 4 max sign angle residual={max_err:.2e} deg")


def test_safe_crop_covers_t12_levels_and_constants():
    geometries = [(864, 480, 432), (1280, 704, 352), (1280, 704, 640)]
    expected = {
        (864, 480, 432): (80, 120, 784, 360),
        (1280, 704, 352): (120, 168, 1160, 536),
        (1280, 704, 640): (96, 184, 1184, 520),
    }
    with np.load(_ROOT / "results/t12/paths.npz") as z:
        keys = sorted(k for k in z.files
                      if k.startswith("solarwm__") and k.endswith("__lean_req"))
        leans = {k: z[k] for k in keys}

    def corners_outside(lean: np.ndarray, level: str, crop, w, h, f_px) -> int:
        x0, y0, x1, y1 = crop
        cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
        rays = np.stack([(np.array([x0, x1 - 1, x0, x1 - 1], float) - cx) / f_px,
                         (np.array([y0, y0, y1 - 1, y1 - 1], float) - cy) / f_px,
                         np.ones(4)], axis=-1)
        M = retilt_maps(lean, level)
        xs = np.einsum("nij,cj->nci", M, rays)
        z = xs[..., 2]
        good = z > 1e-9
        zs = np.where(good, z, 1.0)
        su = cx + f_px * xs[..., 0] / zs
        sv = cy + f_px * xs[..., 1] / zs
        inside = np.all(good & (su >= 0.0) & (su <= w - 1)
                        & (sv >= 0.0) & (sv <= h - 1), axis=1)
        return int(np.sum(~inside))

    bad = []
    for w, h, f_px in geometries:
        crop = safe_crop(w, h, f_px)
        assert crop == expected[(w, h, f_px)]
        for key, raw in leans.items():
            lean = raw.copy()
            lean[~np.isfinite(lean).all(axis=1)] = 0.0
            peak = float(np.degrees(np.arcsin(
                np.clip(np.hypot(lean[:, 0], lean[:, 1]), 0.0, 1.0))).max())
            for err in (1.0, 2.0, 3.0, 5.0, 7.5, 10.0):
                for kind in ("little", "much"):
                    if kind == "little" and err > peak:
                        continue
                    level = f"{kind}_{err:g}"
                    n = corners_outside(lean, level, crop, w, h, f_px)
                    if n:
                        bad.append((key, level, (w, h, f_px), n))
    assert not bad, f"levels leaving crop: {bad[:5]}"

    bad_const = []
    for name in ("s_16", "slalom_12", "arc_12"):
        key = f"solarwm__{name}__lean_req"
        assert key in leans
        lean = leans[key].copy()
        lean[~np.isfinite(lean).all(axis=1)] = 0.0
        for w, h, f_px in geometries:
            crop = safe_crop(w, h, f_px)
            for level in ("constp_5", "constr_5"):
                n = corners_outside(lean, level, crop, w, h, f_px)
                if n:
                    bad_const.append((key, level, (w, h, f_px), n))
    assert not bad_const, f"constant offsets leaving crop: {bad_const}"
    print(f"test 5 checked {len(leans)} T12 paths x 3 geometries; bad={len(bad)+len(bad_const)}")


def test_target_lean_edges_and_error():
    lean = np.array([[np.sin(np.radians(10.0)), 0.0],
                     [0.0, 0.0]])
    with pytest.raises(ValueError):
        target_lean(lean, "little_10.5")
    late = target_lean(np.array([[0.1, 0.0], [0.2, 0.0], [0.3, 0.0], [0.4, 0.0]]), "late_4")
    assert np.allclose(late[0], [0.1, 0.0]) and np.allclose(late[3], [0.1, 0.0])
    assert error_deg(lean, target_lean(lean, "zero_0"))[0] == pytest.approx(0.0, abs=1e-12)
