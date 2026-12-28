"""Night 4 overlay videos and page: suspect seeds, real flights and the video-path test.

    pixi run -e gpu python -m experiments.viz_t14 videos
    pixi run -e gpu python -m experiments.viz_t14 index
"""
from __future__ import annotations

import argparse
import html
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter1d

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments import viz_t13  # noqa: E402
from experiments.t13_score import SIGMA_FRAMES, camera_lean, reader_leans  # noqa: E402
from experiments.t14_video_path import (camera_lean_from_c2w, load_windows,  # noqa: E402
                                        motion_poses, path_from_poses, read_lean,
                                        s3_series)
from src.verdict.lean import lean_to_roll_pitch  # noqa: E402

VISION = ROOT / "data/viz/night4"
CLIPS = VISION / "clips"
WINDOWS_JSON = ROOT / "data/t14/real/windows.json"
PATHS_NPZ = ROOT / "results/t13/paths.npz"
PATH_FLIGHT = "outdoor_forward_3_810"
PATH_TITLE = "The path can be read from the video. The tilt reading is still the weak part."

W, H, OUT_FPS = viz_t13.W, viz_t13.H, viz_t13.OUT_FPS
BG, PANEL, GRID, TEXT, DIM = viz_t13.BG, viz_t13.PANEL, viz_t13.GRID, viz_t13.TEXT, viz_t13.DIM
REQUIRED, SHOWN = viz_t13.REQUIRED, viz_t13.SHOWN
GOOD, BAD = viz_t13.GOOD, viz_t13.BAD
WHITE = viz_t13.WHITE
MEASURED = (120, 235, 170)
AMBER = (255, 205, 100)
_dashed = viz_t13._dashed
_drone = viz_t13._drone
_fit_size = viz_t13._fit_size
_font = viz_t13._font
_tilt_deg = viz_t13.tilt_deg
up_cam_from_lean = viz_t13.up_cam_from_lean
horizon_line = viz_t13.horizon_line
repeat_indices = viz_t13.repeat_indices

SUSPECTS = {
    "s7": {
        "clip_id": "s7__p08__correct",
        "title": "SolarWM path S7: seed 42 flies; seeds 43 and 44 are nearly still",
        "subtitle": ("All three seeds share the same required tilt. Only seed 42 moves "
                     "through the landscape and tilts to match."),
        "outcome": ("Own-path report: s7 is nearly still for seeds 43 and 44. Seed 42 "
                    "flies and its tilt agrees."),
        "seeds": {"42": ("flies the path; tilt agrees", GOOD),
                  "43": ("nearly still", BAD),
                  "44": ("nearly still", BAD)},
        "result": "nearly still",
        "page": ("SolarWM path S7, seeds 42, 43 and 44 side by side: seed 42 flies and "
                 "tilts right; seeds 43 and 44 are nearly still."),
    },
    "m1": {
        "clip_id": "m1__p08__correct",
        "title": "SolarWM path M1: all 3 seeds move strongly; outcome is unsure",
        "subtitle": ("The heading follows the command in all three seeds. Speed cannot be "
                     "checked, so the outcome is unsure."),
        "outcome": ("Own-path report: m1 is unsure for all three seeds. The turn is checked "
                    "by heading, but the speed is not."),
        "seeds": {"42": ("unsure", AMBER), "43": ("unsure", AMBER), "44": ("unsure", AMBER)},
        "result": "unsure",
        "page": ("SolarWM path M1, seeds 42, 43 and 44 side by side: all 3 move strongly; "
                 "the outcome is unsure."),
    },
    "s2": {
        "clip_id": "s2__p16__correct",
        "title": "SolarWM path S2: all 3 seeds turn strongly; outcome is unsure",
        "subtitle": ("The heading follows the command in all three seeds. Speed cannot be "
                     "checked, so the outcome is unsure."),
        "outcome": ("Own-path report: s2 is unsure for all three seeds. The heading follows "
                    "the command, but the speed is not checked."),
        "seeds": {"42": ("unsure", AMBER), "43": ("unsure", AMBER), "44": ("unsure", AMBER)},
        "result": "unsure",
        "page": ("SolarWM path S2, seeds 42, 43 and 44 side by side: all 3 turn strongly; "
                 "the outcome is unsure."),
    },
}
SEED_ORDER = ("42", "43", "44")
SUSPECT_FILES = {
    "s7": "suspect_s7_seeds42_43_44.mp4",
    "m1": "suspect_m1_seeds42_43_44.mp4",
    "s2": "suspect_s2_seeds42_43_44.mp4",
}


def suspect_seeds(clip_id: str) -> list[dict]:
    """Clip, reading and motion paths for seeds 42, 43 and 44 of one SolarWM path."""
    return [
        {"seed": "42",
         "clip": ROOT / f"data/t13/clips/solarwm/testA/{clip_id}/clip.mp4",
         "read": ROOT / f"results/t13/read/testA/solarwm__testA__{clip_id}__zero_0.json",
         "motion": ROOT / f"data/t13/motion/testA/solarwm__testA__{clip_id}__zero_0.npz"},
        {"seed": "43",
         "clip": ROOT / f"data/t13/clips/solarwm/testA43/{clip_id}/clip.mp4",
         "read": ROOT / f"results/t13/read/testA43/solarwm__testA43__{clip_id}__zero_0.json",
         "motion": ROOT / f"data/t13/motion/testA43/solarwm__testA43__{clip_id}__zero_0.npz"},
        {"seed": "44",
         "clip": ROOT / f"data/t14/clips/solarwm/t14S44/{clip_id}/clip.mp4",
         "read": ROOT / f"results/t14/read/seed44/solarwm__t14S44__{clip_id}__zero_0.json",
         "motion": ROOT / f"data/t14/motion/seed44/solarwm__t14S44__{clip_id}__zero_0.npz"},
    ]


def pick_real_windows(windows: list[dict]) -> list[dict]:
    """One indoor and two outdoor windows with measured gain closest to 1."""
    picked = []
    for group in ("indoor", "outdoor"):
        pool = sorted((w for w in windows if str(w["id"]).startswith(group + "_")),
                      key=lambda w: (abs(float(w["measured_gain"]) - 1.0), str(w["id"])))
        if not pool:
            raise ValueError(f"no {group} window")
        picked.extend(pool[:1] if group == "indoor" else pool[:2])
    return picked


def real_file_name(window_id: str) -> str:
    return f"real_{window_id}.mp4"


def selected_real_windows() -> list[dict]:
    meta = json.loads(WINDOWS_JSON.read_text())["windows"]
    by_id = {w["id"]: w for w in load_windows()}
    return [by_id[w["id"]] for w in pick_real_windows(meta)]


def path_window(selected: list[dict]) -> dict:
    outdoor = [w for w in selected if w["id"].startswith("outdoor_")]
    if not outdoor:
        raise ValueError("no outdoor window for the path test")
    return next((w for w in outdoor if w["id"] == PATH_FLIGHT), outdoor[0])


# ------------------------------------------------------------------ series and paths
def s3_generated(read_path: Path, motion_path: Path, n: int) -> np.ndarray:
    """S3 lean series for one generated clip: camera plus slow reader drift."""
    reader = reader_leans(read_path).get("whole")
    cam = camera_lean(motion_path)
    if reader is None or cam is None:
        raise ValueError(f"missing reading or motion for {read_path.name}")
    m = min(len(reader), len(cam))
    rd = np.array(reader[:m], dtype=float, copy=True)
    cam_a = np.array(cam[:m], dtype=float, copy=True)
    idx = np.arange(m)
    ok = np.isfinite(rd).all(1) & np.isfinite(cam_a).all(1)
    if ok.sum() < 2:
        raise ValueError(f"too few finite rows for {read_path.name}")
    if not ok.all():
        for col in range(2):
            rd[:, col] = np.interp(idx, idx[ok], rd[ok, col])
            cam_a[:, col] = np.interp(idx, idx[ok], cam_a[ok, col])
    series = cam_a + gaussian_filter1d(rd - cam_a, sigma=SIGMA_FRAMES, axis=0, mode="reflect")
    if m < n:
        series = np.vstack([series, np.repeat(series[-1:], n - m, axis=0)])
    return series[:n]


def real_shown(w: dict) -> np.ndarray:
    """S3 lean series for one real window at level zero_0 with its real frame times."""
    wid = w["id"]
    motion = motion_poses(ROOT / f"data/t14/motion/real/uzh__forward__{wid}__zero_0.npz")
    if motion is None:
        raise ValueError(f"missing motion for {wid}")
    cam = camera_lean_from_c2w(motion, w["R_cb"], w["up_cam_start"])
    reader = read_lean(ROOT / f"results/t14/read/real/uzh__forward__{wid}__zero_0.json",
                       w["R_cb"], "whole")
    shown = s3_series(reader, cam, len(w["lean_req"]), np.asarray(w["t"], dtype=float))
    if shown is None:
        raise ValueError(f"missing reading for {wid}")
    return shown


def top_down(xy: np.ndarray, heading: np.ndarray) -> np.ndarray:
    """Path from above starting at the origin, turned so heading points up (+y)."""
    pts = np.asarray(xy, dtype=float)[:, :2]
    pts = pts - pts[0]
    h = np.asarray(heading, dtype=float)[:2]
    norm = float(np.hypot(h[0], h[1]))
    if not np.isfinite(norm) or norm <= 1e-12:
        return pts
    c, s = h[1] / norm, h[0] / norm
    return np.column_stack([pts[:, 0] * c - pts[:, 1] * s,
                            pts[:, 0] * s + pts[:, 1] * c])


def _first_moving(vel: np.ndarray, floor: float = 0.2) -> int:
    for i in range(len(vel)):
        if float(np.hypot(vel[i, 0], vel[i, 1])) >= floor:
            return i
    return 0


def measured_top_down(w: dict) -> np.ndarray:
    vel = np.asarray(w["vel"], dtype=float)[:, :2]
    i = _first_moving(vel)
    return top_down(np.asarray(w["pos"], dtype=float), vel[i])


def video_path(w: dict) -> dict:
    """V1 path recovered from video poses with the measured mean speed and 0.35 s window."""
    pose = motion_poses(ROOT / f"data/t14/motion/real/uzh__forward__{w['id']}__zero_0.npz")
    if pose is None:
        raise ValueError(f"missing motion for {w['id']}")
    speed = float(np.mean(np.linalg.norm(np.asarray(w["vel"], dtype=float)[:, :2], axis=1)))
    return path_from_poses(pose, w["up_cam_start"], w["R_cb"], float(w["fps"]), 0.35,
                           speed, t=np.asarray(w["t"], dtype=float))


def video_top_down(w: dict, rec: dict) -> np.ndarray:
    P = np.asarray(rec["positions"], dtype=float)
    e1, e2 = rec["e1"], rec["e2"]
    xy = np.column_stack([(P - P[0]) @ e1, (P - P[0]) @ e2])
    v = np.asarray(rec["v"], dtype=float)
    vxy = np.column_stack([v @ e1, v @ e2])
    i = _first_moving(np.asarray(w["vel"], dtype=float)[:, :2])
    i = min(i, len(vxy) - 1)
    return top_down(xy, vxy[i])


# ------------------------------------------------------------------ drawing helpers
def _wrap_lines(draw: ImageDraw.ImageDraw, text: str, font, max_w: float) -> list[str]:
    words = str(text).split()
    lines, cur = [], ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _draw_title(draw: ImageDraw.ImageDraw, title: str, subtitle: str) -> float:
    size = _fit_size(draw, title, 42, True, W - 80, min_size=30)
    font = _font(size, True)
    y = 24.0
    for line in _wrap_lines(draw, title, font, W - 80):
        draw.text((40, y), line, font=font, fill=TEXT)
        y += size + 6
    y += 2
    sub_font = _font(25)
    for line in _wrap_lines(draw, subtitle, sub_font, W - 80):
        draw.text((40, y), line, font=sub_font, fill=DIM)
        y += 30
    return y


def _legend_row(draw: ImageDraw.ImageDraw, x: float, y: float, items, size: int = 23,
                align_right: bool = False) -> float:
    if align_right:
        total = sum(50 + draw.textlength(label, font=_font(size)) + 26
                    for label, _, _ in items) - 26
        x = x - total
    for label, colour, dashed in items:
        if dashed:
            _dashed(draw, [(x, y + 12), (x + 42, y + 12)], colour, 3, dash=12.0, gap=7.0)
        else:
            draw.line([(x, y + 12), (x + 42, y + 12)], fill=colour, width=4)
        draw.text((x + 50, y), label, font=_font(size), fill=colour)
        x += 50 + draw.textlength(label, font=_font(size)) + 26
    return x


def _paste_picture_r(canvas: Image.Image, draw: ImageDraw.ImageDraw, frame: np.ndarray,
                     rect: tuple[int, int, int, int], focal: float, r_cb: np.ndarray,
                     req_vec: np.ndarray, shown_vec: np.ndarray | None) -> None:
    """Paste one picture and draw clipped required and shown horizons with its own R_cb."""
    px, py, pw, ph = rect
    h, w = frame.shape[:2]
    canvas.paste(Image.fromarray(frame).resize((pw, ph), Image.LANCZOS), (px, py))

    def canvas_pt(u: float, v: float) -> tuple[float, float]:
        return (px + u * (pw - 1) / max(w - 1, 1), py + v * (ph - 1) / max(h - 1, 1))

    if shown_vec is not None and np.isfinite(shown_vec).all():
        seg = horizon_line(up_cam_from_lean(shown_vec, r_cb)[0], focal, w, h)
        if seg is not None:
            p0, p1 = canvas_pt(*seg[0]), canvas_pt(*seg[1])
            draw.line([p0, p1], fill=(10, 10, 10), width=7)
            draw.line([p0, p1], fill=SHOWN, width=4)
    if np.isfinite(req_vec).all():
        seg = horizon_line(up_cam_from_lean(req_vec, r_cb)[0], focal, w, h)
        if seg is not None:
            pts = [canvas_pt(*seg[0]), canvas_pt(*seg[1])]
            _dashed(draw, pts, (10, 10, 10), 6, dash=16.0, gap=11.0)
            _dashed(draw, pts, REQUIRED, 3, dash=16.0, gap=11.0)


def _draw_curve(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], series, k: int,
                fps: float, ymax: float | None = None) -> None:
    x0, y0, x1, y1 = box
    draw.rectangle(box, fill=PANEL, outline=GRID, width=1)
    left, right, top, bottom = x0 + 62, x1 - 16, y0 + 18, y1 - 34
    arrays = [np.asarray(vals, dtype=float) for _, vals, _, _, _ in series]
    n = max((len(a) for a in arrays), default=1)
    if ymax is None:
        peak = max(float(np.nanmax(a)) for a in arrays if len(a) and np.isfinite(a).any())
        ymax = max(5.0, math.ceil(peak / 5.0) * 5.0)
    for frac in (0.0, 0.5, 1.0):
        y = bottom - frac * (bottom - top)
        draw.line([(left, y), (right, y)], fill=GRID, width=1)
        label = f"{ymax * frac:g}"
        lw = draw.textlength(label, font=_font(22))
        draw.text((left - 10 - lw, y - 13), label, font=_font(22), fill=DIM)
    xs = left + (right - left) * np.arange(n) / max(n - 1, 1)
    j = min(k, n - 1)
    for label, vals, colour, dashed, width in series:
        ys = bottom - np.clip(np.asarray(vals, dtype=float) / ymax, 0.0, 1.0) * (bottom - top)
        pts = list(zip(xs[:len(ys)].tolist(), ys.tolist()))
        if dashed:
            _dashed(draw, pts, colour, width, dash=14.0, gap=8.0)
        elif len(pts) > 1:
            draw.line(pts, fill=colour, width=width)
    draw.line([(float(xs[j]), top - 6), (float(xs[j]), bottom + 4)], fill=WHITE, width=2)
    for label, vals, colour, dashed, width in series:
        ys = bottom - np.clip(np.asarray(vals, dtype=float) / ymax, 0.0, 1.0) * (bottom - top)
        if j < len(ys):
            draw.ellipse([xs[j] - 6, ys[j] - 6, xs[j] + 6, ys[j] + 6], fill=colour)
    draw.text((left, bottom + 10), "0 s", font=_font(20), fill=DIM)
    end = f"{max(n - 1, 1) / fps:.1f} s"
    ew = draw.textlength(end, font=_font(20))
    draw.text((right - ew, bottom + 10), end, font=_font(20), fill=DIM)


def _draw_path_map(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int],
                   xy: np.ndarray, k: int, colour) -> None:
    x0, y0, x1, y1 = box
    draw.rectangle(box, fill=PANEL, outline=GRID, width=1)
    xy = np.asarray(xy, dtype=float)[:, :2]
    fin = np.isfinite(xy).all(axis=1)
    if not fin.any():
        return
    pts = xy[fin]
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    span = np.maximum(hi - lo, 1e-6)
    margin = 30.0
    scale = min((x1 - x0 - 2 * margin) / span[0], (y1 - y0 - 2 * margin) / span[1])
    mid = (lo + hi) / 2.0
    px = (x0 + x1) / 2.0 + (xy[:, 0] - mid[0]) * scale
    py = (y0 + y1) / 2.0 - (xy[:, 1] - mid[1]) * scale
    line = [(float(a), float(b)) for a, b, ok in zip(px, py, fin) if ok]
    if len(line) > 1:
        draw.line(line, fill=colour, width=4)
    if fin[0]:
        draw.ellipse([px[0] - 5, py[0] - 5, px[0] + 5, py[0] + 5], outline=DIM, width=2)
    if fin[-1]:
        draw.rectangle([px[-1] - 4, py[-1] - 4, px[-1] + 4, py[-1] + 4], outline=DIM, width=2)
    j = min(k, len(xy) - 1)
    if fin[j]:
        draw.ellipse([px[j] - 8, py[j] - 8, px[j] + 8, py[j] + 8], fill=TEXT)
        draw.ellipse([px[j] - 4, py[j] - 4, px[j] + 4, py[j] + 4], fill=BG)


# ------------------------------------------------------------------ canvases
def _frame_suspects(spec: dict, frames: list[np.ndarray], shown: list[np.ndarray],
                    req: np.ndarray, req_tilt: np.ndarray, shown_tilts: list[np.ndarray],
                    k: int, fps: float, ymax: float) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)
    y = _draw_title(draw, spec["title"], spec["subtitle"])
    pic_y = max(168.0, y + 18.0)
    pic_w, gap = 600, 20
    pic_h = int(round(pic_w * 480 / 864))
    for j, seed in enumerate(SEED_ORDER):
        x = 40 + j * (pic_w + gap)
        draw.text((x, pic_y - 40), f"Seed {seed}", font=_font(30, True), fill=TEXT)
        _paste_picture_r(canvas, draw, frames[j][k], (int(x), int(pic_y), pic_w, pic_h),
                         432.0, viz_t13.R_CB, req[k], shown[j][k])
        status, colour = spec["seeds"][seed]
        draw.text((x, pic_y + pic_h + 10), status, font=_font(26, True), fill=colour)
    curve_title_y = pic_y + pic_h + 58
    draw.text((40, curve_title_y), "tilt over time (degrees)", font=_font(26, True), fill=TEXT)
    _legend_row(draw, 1880, curve_title_y,
                [("shown (measured)", SHOWN, False), ("required", REQUIRED, True)],
                size=24, align_right=True)
    curve_top = curve_title_y + 38
    curve_bottom = min(890.0, curve_top + 290)
    for j in range(3):
        x = 40 + j * (pic_w + gap)
        _draw_curve(draw, (x, int(curve_top), x + pic_w, int(curve_bottom)),
                    [("shown", shown_tilts[j], SHOWN, False, 4),
                     ("required", req_tilt, REQUIRED, True, 3)], k, fps, ymax=ymax)
    note_y = curve_bottom + 18
    for line in _wrap_lines(draw, spec["outcome"], _font(24), W - 80):
        draw.text((40, note_y), line, font=_font(24), fill=DIM)
        note_y += 30
    return canvas


def _frame_real(w: dict, frames: np.ndarray, shown: np.ndarray, req: np.ndarray,
                truth: np.ndarray, shown_tilt: np.ndarray, req_tilt: np.ndarray,
                truth_tilt: np.ndarray, k: int, fps: float) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)
    kind = "indoor" if w["id"].startswith("indoor_") else "outdoor"
    title = (f"Real {kind} flight: measured, required and shown tilt lie close together "
             f"(measured gain {float(w['measured_gain']):.2f})")
    subtitle = (f"Flight {w['seq']}, window starts at frame {w['start']}. Measured is the "
                "drone flight record; shown is the tilt read from the video.")
    y = _draw_title(draw, title, subtitle)
    pic_x, pic_y, pic_w = 40, int(max(140.0, y + 12.0)), 960
    pic_h = int(round(pic_w * 480 / 640))
    _paste_picture_r(canvas, draw, frames[k], (pic_x, pic_y, pic_w, pic_h),
                     float(w["f_px"]), w["R_cb"], req[k], shown[k])
    cx0 = 1040
    _legend_row(draw, cx0, pic_y,
                [("measured (flight record)", MEASURED, False),
                 ("required", REQUIRED, True), ("shown (from video)", SHOWN, False)], size=21)
    cells = [(cx0 + 140, "required", req[k], REQUIRED),
             (cx0 + 420, "measured", truth[k], MEASURED),
             (cx0 + 700, "shown", shown[k], SHOWN)]
    for cx, label, lean, colour in cells:
        roll, pitch = lean_to_roll_pitch(np.asarray(lean, dtype=float).reshape(1, 2))
        _drone(draw, cx, pic_y + 190, float(roll[0]), float(pitch[0]), colour, 78.0)
        lw = draw.textlength(label, font=_font(24))
        draw.text((cx - lw / 2, pic_y + 300), label, font=_font(24), fill=colour)
        value = f"{float(_tilt_deg(lean)[0]):.1f} deg"
        vw = draw.textlength(value, font=_font(26))
        draw.text((cx - vw / 2, pic_y + 330), value, font=_font(26), fill=TEXT)
    info = [f"Flight: {w['seq']}, frames {w['start']} to {w['start'] + len(req) - 1}",
            "Level: zero_0 (untouched real clip)",
            f"Measured gain: {float(w['measured_gain']):.3f} (measured tilt on required tilt)",
            f"RMS angle: {float(w['rms_angle_deg']):.2f} deg between thrust axes",
            "Shown = camera motion plus slow drift from the photo reader."]
    iy = pic_y + 388
    for line in info:
        draw.text((cx0, iy), line, font=_font(24),
                  fill=TEXT if line.startswith("Measured gain") else DIM)
        iy += 36
    strip_title_y = 864
    draw.text((40, strip_title_y), "tilt over time (degrees)", font=_font(26, True), fill=TEXT)
    _legend_row(draw, 1880, strip_title_y,
                [("measured (flight record)", MEASURED, False), ("required", REQUIRED, True),
                 ("shown (from video)", SHOWN, False)], size=22, align_right=True)
    _draw_curve(draw, (40, 898, 1880, 1056),
                [("measured", truth_tilt, MEASURED, False, 3),
                 ("required", req_tilt, REQUIRED, True, 3),
                 ("shown", shown_tilt, SHOWN, False, 4)], k, fps)
    return canvas


def _frame_path(w: dict, frames: np.ndarray, shown: np.ndarray, req: np.ndarray,
                truth: np.ndarray, shown_tilt: np.ndarray, req_tilt: np.ndarray,
                truth_tilt: np.ndarray, measured_xy: np.ndarray, video_xy: np.ndarray,
                k: int, fps: float) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)
    kind = "indoor" if w["id"].startswith("indoor_") else "outdoor"
    subtitle = (f"Method test on one real {kind} flight ({w['id']}). "
                "No claim of a video-only check.")
    y = _draw_title(draw, PATH_TITLE, subtitle)
    pic_x, pic_y, pic_w = 40, int(max(145.0, y + 12.0)), 780
    pic_h = int(round(pic_w * 480 / 640))
    _paste_picture_r(canvas, draw, frames[k], (pic_x, pic_y, pic_w, pic_h),
                     float(w["f_px"]), w["R_cb"], req[k], shown[k])
    box_y = pic_y + 55
    box_size = 440
    boxes = [(860, "Measured path (flight record)", measured_xy, MEASURED),
             (1360, "Path from video (from above)", video_xy, SHOWN)]
    for bx, label, xy, colour in boxes:
        draw.text((bx, box_y - 38), label, font=_font(26, True), fill=TEXT)
        _draw_path_map(draw, (bx, box_y, bx + box_size, box_y + box_size), xy, k, colour)
    note_y = box_y + box_size + 16
    note = ("Both paths are seen from above and turned so the starting travel direction "
            "points up. The path from the video has no metre scale, so its shape is "
            "compared, not its size.")
    for line in _wrap_lines(draw, note, _font(22), 980):
        draw.text((860, note_y), line, font=_font(22), fill=DIM)
        note_y += 28
    strip_title_y = max(768, note_y + 18)
    draw.text((40, strip_title_y), "tilt over time (degrees)", font=_font(26, True), fill=TEXT)
    _legend_row(draw, 1880, strip_title_y,
                [("measured (flight record)", MEASURED, False), ("required", REQUIRED, True),
                 ("shown (from video)", SHOWN, False)], size=22, align_right=True)
    curve_top = strip_title_y + 34
    _draw_curve(draw, (40, int(curve_top), 1880, 1056),
                [("measured", truth_tilt, MEASURED, False, 3),
                 ("required", req_tilt, REQUIRED, True, 3),
                 ("shown", shown_tilt, SHOWN, False, 4)], k, fps)
    return canvas


# ------------------------------------------------------------------ encode and render
def _encode(out: Path, n: int, fps: float, make_canvas) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(OUT_FPS), "-i", "-", "-an",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-threads", "4", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    last_k, last_bytes = -1, None
    for k in repeat_indices(n, fps, OUT_FPS):
        k = int(k)
        if k != last_k:
            last_bytes = make_canvas(k).tobytes()
            last_k = k
        proc.stdin.write(last_bytes)
    proc.stdin.close()
    err = proc.stderr.read().decode(errors="replace")
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed ({rc}) for {out}: {err}")
    return out


def render_videos(overwrite: bool = False) -> list[Path]:
    """Render all night 4 clips into data/viz/night4/clips."""
    if CLIPS.exists() and any(CLIPS.iterdir()) and not overwrite:
        raise SystemExit(f"refusing to overwrite existing clips in {CLIPS}")
    CLIPS.mkdir(parents=True, exist_ok=True)
    paths_npz = np.load(PATHS_NPZ)
    cache: dict[Path, np.ndarray] = {}

    def read(path: Path) -> np.ndarray:
        if path not in cache:
            cache[path] = viz_t13._read_video(path)
        return cache[path]

    written = []
    for key, spec in SUSPECTS.items():
        seeds = suspect_seeds(spec["clip_id"])
        frames = [read(s["clip"]) for s in seeds]
        n = len(frames[0])
        if any(len(f) != n for f in frames):
            raise SystemExit(f"{key}: seed clip frame counts differ")
        req = np.asarray(paths_npz[f"{key}__lean_req"], dtype=float)
        if len(req) != n:
            raise SystemExit(f"{key}: path arrays do not match {n} frames")
        req = np.where(np.isfinite(req), req, 0.0)
        shown = [s3_generated(s["read"], s["motion"], n) for s in seeds]
        req_tilt = _tilt_deg(req)
        shown_tilts = [_tilt_deg(x) for x in shown]
        peak = max([float(req_tilt.max())] + [float(x.max()) for x in shown_tilts])
        ymax = max(5.0, math.ceil(peak / 5.0) * 5.0)
        out = CLIPS / SUSPECT_FILES[key]

        def make(k, spec=spec, frames=frames, shown=shown, req=req,
                 req_tilt=req_tilt, shown_tilts=shown_tilts, ymax=ymax):
            return _frame_suspects(spec, frames, shown, req, req_tilt, shown_tilts,
                                   k, 16.0, ymax)

        written.append(_encode(out, n, 16.0, make))
        print(f"rendered {out.name}")

    selected = selected_real_windows()
    for w in selected:
        clip = ROOT / f"data/t14/real/clips/{w['id']}.mp4"
        frames = read(clip)
        shown = real_shown(w)
        n = len(frames)
        if len(w["lean_req"]) != n:
            raise SystemExit(f"{w['id']}: arrays do not match {n} frames")
        req = np.asarray(w["lean_req"], dtype=float)
        truth = np.asarray(w["truth_lean"], dtype=float)
        req_tilt, truth_tilt, shown_tilt = _tilt_deg(req), _tilt_deg(truth), _tilt_deg(shown)
        fps = float(w["fps"])
        out = CLIPS / real_file_name(w["id"])

        def make(k, w=w, frames=frames, shown=shown, req=req, truth=truth,
                 shown_tilt=shown_tilt, req_tilt=req_tilt, truth_tilt=truth_tilt, fps=fps):
            return _frame_real(w, frames, shown, req, truth, shown_tilt, req_tilt,
                               truth_tilt, k, fps)

        written.append(_encode(out, n, fps, make))
        print(f"rendered {out.name}")

    w = path_window(selected)
    clip = ROOT / f"data/t14/real/clips/{w['id']}.mp4"
    frames = read(clip)
    shown = real_shown(w)
    n = len(frames)
    req = np.asarray(w["lean_req"], dtype=float)
    truth = np.asarray(w["truth_lean"], dtype=float)
    req_tilt, truth_tilt, shown_tilt = _tilt_deg(req), _tilt_deg(truth), _tilt_deg(shown)
    m_xy = measured_top_down(w)
    v_xy = video_top_down(w, video_path(w))
    fps = float(w["fps"])
    out = CLIPS / f"path_from_video_{w['id']}.mp4"

    def make_path(k, w=w, frames=frames, shown=shown, req=req, truth=truth,
                  shown_tilt=shown_tilt, req_tilt=req_tilt, truth_tilt=truth_tilt,
                  m_xy=m_xy, v_xy=v_xy, fps=fps):
        return _frame_path(w, frames, shown, req, truth, shown_tilt, req_tilt,
                           truth_tilt, m_xy, v_xy, k, fps)

    written.append(_encode(out, n, fps, make_path))
    print(f"rendered {out.name}")
    return written


# ------------------------------------------------------------------ page
def video_entries() -> list[dict]:
    """One entry per video, in page order."""
    entries = []
    for key, spec in SUSPECTS.items():
        entries.append({"file": SUSPECT_FILES[key], "kind": "suspect", "kind_label": "Suspects",
                        "result": spec["result"], "line": spec["page"],
                        "badge_class": "bad" if spec["result"] == "nearly still" else "warn"})
    meta = json.loads(WINDOWS_JSON.read_text())["windows"]
    for w in pick_real_windows(meta):
        kind = "indoor" if w["id"].startswith("indoor_") else "outdoor"
        line = (f"Real {kind} flight {w['id']}: measured gain "
                f"{float(w['measured_gain']):.3f}, RMS angle {float(w['rms_angle_deg']):.2f} "
                "deg between thrust axes. Measured, required and shown tilt lie close together.")
        entries.append({"file": real_file_name(w["id"]), "kind": "real",
                        "kind_label": "Real flights", "result": "measured gain near 1",
                        "line": line, "badge_class": "good"})
    w = next((x for x in meta if x["id"] == PATH_FLIGHT), None)
    if w is None:
        w = sorted((x for x in meta if x["id"].startswith("outdoor_")),
                   key=lambda x: (abs(float(x["measured_gain"]) - 1.0), x["id"]))[0]
    entries.append({"file": f"path_from_video_{w['id']}.mp4", "kind": "path",
                    "kind_label": "Path from video", "result": "partly passed",
                    "line": (f"{PATH_TITLE} Method test on one real outdoor flight "
                             f"({w['id']}); no claim of a video-only check."),
                    "badge_class": "warn"})
    return entries


def build_index_html(entries: list[dict] | None = None) -> str:
    entries = video_entries() if entries is None else entries
    cards = []
    for e in entries:
        cards.append(f'''      <article class="card" data-kind="{e['kind']}" data-result="{html.escape(e['result'])}">
        <video controls playsinline preload="metadata" src="clips/{html.escape(e['file'])}"></video>
        <div class="meta"><div class="line">{html.escape(e['line'])} <span class="badge {e['badge_class']}">{html.escape(e['result'])}</span></div></div>
      </article>''')
    kinds = [("all", "All"), ("suspect", "Suspects (seeds side by side)"),
             ("real", "Real flights"), ("path", "Path from video")]
    results = [("all", "All"), ("nearly still", "nearly still"), ("unsure", "unsure"),
               ("measured gain near 1", "measured gain near 1"),
               ("partly passed", "partly passed")]

    def options(items):
        return "\n".join(f'        <option value="{html.escape(v)}">{html.escape(t)}</option>'
                         for v, t in items)

    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Night 4: videos for the tilt check</title>
<style>
  body {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif; margin: 0;
         background: #14161a; color: #e9e9e9; line-height: 1.45; }}
  main {{ max-width: 1240px; margin: 0 auto; padding: 24px 18px 60px; }}
  h1 {{ font-size: 30px; margin: 0 0 8px; }}
  .intro {{ max-width: 900px; color: #d6dbe1; }}
  .legend {{ margin: 10px 0 14px; }}
  .legend span {{ display: inline-block; margin-right: 18px; }}
  .sw {{ display: inline-block; width: 34px; height: 0; border-top: 4px solid; vertical-align: middle; margin-right: 6px; }}
  .cyan {{ border-color: #00d2ff; border-top-style: dashed; }}
  .orange {{ border-color: #ff8c28; }}
  .green {{ border-color: #78ebaa; }}
  .filters {{ display: flex; gap: 18px; flex-wrap: wrap; padding: 12px 14px;
              background: #1e2228; border-radius: 8px; position: sticky; top: 0; z-index: 2; }}
  .filters label {{ font-size: 16px; }}
  .filters select {{ font-size: 16px; padding: 4px 8px; margin-left: 6px; background: #2a2f37;
                     color: #e9e9e9; border: 1px solid #4a515c; border-radius: 4px; }}
  #count {{ margin-left: auto; color: #b9c0c8; align-self: center; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 16px; margin-top: 16px; }}
  .card {{ background: #1e2228; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }}
  .card video {{ width: 100%; display: block; background: #000; }}
  .meta {{ padding: 10px 12px 12px; font-size: 15px; }}
  .line {{ color: #d6dbe1; }}
  .badge {{ display: inline-block; margin-left: 6px; padding: 1px 7px; border-radius: 4px;
            font-size: 13px; font-weight: 700; background: #2a2f37; }}
  .badge.good {{ color: #7ee787; }}
  .badge.bad {{ color: #ff8a80; }}
  .badge.warn {{ color: #ffd27a; }}
  .links {{ margin-top: 12px; font-size: 14px; }}
  .links a {{ color: #8ab4f8; }}
</style>
</head>
<body>
<main>
  <h1>Night 4: videos for the tilt check</h1>
  <p class="intro">Every video shows either three SolarWM seeds side by side, one real flight,
  or a real flight with its path seen from above. On each picture the dashed cyan line is the
  tilt the flight needs, and the solid orange line is the tilt the check reads from the video.
  The green line in the curve is the measured tilt from the flight record. Seeds are stacked
  side by side with the same required tilt. The real flights are picked from the real windows
  with measured gain close to 1. The video-path clip is a method test: the path can be read
  from the video, but the tilt reading is still the weak part. There is no video-only check.</p>
  <div class="legend">
    <span><i class="sw cyan"></i>cyan dashed: tilt the flight needs (required)</span>
    <span><i class="sw orange"></i>orange solid: tilt the video shows (measured by check)</span>
    <span><i class="sw green"></i>green solid: measured tilt from the flight record (real flights)</span>
  </div>
  <div class="filters">
    <label>Kind
      <select id="kind_filter">
{options(kinds)}
      </select>
    </label>
    <label>Result
      <select id="result_filter">
{options(results)}
      </select>
    </label>
    <span id="count"></span>
  </div>
  <div class="grid">
{chr(10).join(cards)}
  </div>
  <p class="links"><a href="../night3/index.html">Night 3: the tilt check on new flights</a> &middot;
  <a href="../index.html">Back to the first night's page</a></p>
</main>
<script>
(function () {{
  var kf = document.getElementById('kind_filter');
  var rf = document.getElementById('result_filter');
  var count = document.getElementById('count');
  function apply() {{
    var shown = 0;
    document.querySelectorAll('.card').forEach(function (c) {{
      var ok = (kf.value === 'all' || c.dataset.kind === kf.value) &&
               (rf.value === 'all' || c.dataset.result === rf.value);
      c.style.display = ok ? '' : 'none';
      if (ok) shown++;
    }});
    count.textContent = shown + ' videos shown';
  }}
  kf.addEventListener('change', apply);
  rf.addEventListener('change', apply);
  apply();
}})();
</script>
</body>
</html>
'''


def build_index(entries: list[dict] | None = None) -> Path:
    out = VISION / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_index_html(entries))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    vids = sub.add_parser("videos", help="render all night 4 overlay clips")
    vids.add_argument("--overwrite", action="store_true")
    sub.add_parser("index", help="write data/viz/night4/index.html")
    sub.add_parser("all", help="render clips and write the page")
    args = parser.parse_args(argv)
    if args.cmd == "videos":
        written = render_videos(overwrite=args.overwrite)
        print(json.dumps({"videos": [str(p) for p in written], "count": len(written)}, indent=2))
    elif args.cmd == "index":
        out = build_index()
        print(json.dumps({"index": str(out)}, indent=2))
    else:
        written = render_videos(overwrite=True)
        out = build_index()
        print(json.dumps({"videos": len(written), "index": str(out)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
