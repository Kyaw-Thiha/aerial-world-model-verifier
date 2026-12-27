"""Overlay video for one clip version: horizon lines, gauge, path, verdict and tilt strip.

The page is 1920x1080: the picture on the left with only the two horizon lines, and the gauge,
path, verdict and starting photo in the right column. The tilt curve runs along the bottom.
Output is 30 frames a second, made by repeating source frames, never by blending them.

    pixi run -e gpu python experiments/viz_t13.py demo --out-dir data/viz/night3/demo
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.perception.frames import camera_to_body_pitched  # noqa: E402
from src.verdict.lean import lean_to_roll_pitch  # noqa: E402

W, H, OUT_FPS = 1920, 1080, 30
FONT = "/usr/share/fonts/TTF/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"
BG = (18, 20, 26)
PANEL = (26, 29, 36)
GRID = (58, 63, 74)
TEXT = (238, 240, 244)
DIM = (186, 193, 204)
FAINT = (120, 126, 138)
REQUIRED = (0, 210, 255)
SHOWN = (255, 140, 40)
GOOD = (110, 230, 120)
BAD = (255, 110, 110)
WHITE = (245, 245, 245)
R_CB = camera_to_body_pitched(0.0)

PIC_X, PIC_Y, PIC_W = 40, 40, 1240
COL_X, COL_W = 1320, 560
STRIP_X0, STRIP_Y0, STRIP_X1, STRIP_Y1 = 40, 805, 1880, 1050
PLOT_X0, PLOT_X1, PLOT_TOP, PLOT_BOTTOM = 120, 1860, 868, 1000

_FONTS: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = (int(size), bool(bold))
    if key not in _FONTS:
        _FONTS[key] = ImageFont.truetype(FONT_BOLD if bold else FONT, int(size))
    return _FONTS[key]


# ------------------------------------------------------------------ geometry
def up_cam_from_lean(lean: np.ndarray, r_cb: np.ndarray = R_CB) -> np.ndarray:
    """World up in camera coordinates for lean ``(cos roll sin pitch, -sin roll)``."""
    lean = np.atleast_2d(np.asarray(lean, dtype=np.float64))
    roll = -np.arcsin(np.clip(lean[:, 1], -1.0, 1.0))
    cos_roll = np.cos(roll)
    pitch = np.arcsin(np.clip(lean[:, 0] / np.where(cos_roll > 1e-9, cos_roll, np.nan),
                                 -1.0, 1.0))
    up_body = np.column_stack([-np.sin(pitch), np.sin(roll) * np.cos(pitch),
                               np.cos(roll) * np.cos(pitch)])
    return up_body @ np.asarray(r_cb, dtype=np.float64)


def horizon_coeffs(up_cam: np.ndarray, focal: float, w: int, h: int) -> tuple[float, float, float]:
    """Pinhole horizon ``a*u + b*v + c = 0`` with the principal point at the picture centre."""
    ux, uy, uz = np.asarray(up_cam, dtype=np.float64).ravel()[:3]
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    return ux / focal, uy / focal, uz - ux * cx / focal - uy * cy / focal


def horizon_line(up_cam: np.ndarray, focal: float, w: int, h: int):
    """Endpoints ``((u0, v0), (u1, v1))`` of the horizon clipped to a w x h picture, or None."""
    up = np.asarray(up_cam, dtype=np.float64).ravel()[:3]
    norm = np.linalg.norm(up)
    if not np.isfinite(norm) or norm <= 0.0:
        return None
    a, b, c = horizon_coeffs(up / norm, float(focal), w, h)
    pts = []
    if abs(b) > 1e-12:
        for u in (0.0, float(w - 1)):
            v = -(a * u + c) / b
            if -1e-6 <= v <= h - 1 + 1e-6:
                pts.append((u, min(max(v, 0.0), float(h - 1))))
    if abs(a) > 1e-12:
        for v in (0.0, float(h - 1)):
            u = -(b * v + c) / a
            if -1e-6 <= u <= w - 1 + 1e-6:
                pts.append((min(max(u, 0.0), float(w - 1)), v))
    if len(pts) < 2:
        return None
    best = max(((pts[i], pts[j]) for i in range(len(pts)) for j in range(i + 1, len(pts))),
               key=lambda p: (p[0][0] - p[1][0]) ** 2 + (p[0][1] - p[1][1]) ** 2)
    if (best[0][0] - best[1][0]) ** 2 + (best[0][1] - best[1][1]) ** 2 < 1e-6:
        return None
    return best


def tilt_deg(lean: np.ndarray) -> np.ndarray:
    """Tilt angle in degrees for lean rows (non-finite rows count as level)."""
    lean = np.atleast_2d(np.asarray(lean, dtype=np.float64))
    vec = np.where(np.isfinite(lean), lean, 0.0)
    return np.degrees(np.arcsin(np.clip(np.hypot(vec[:, 0], vec[:, 1]), 0.0, 1.0)))


def repeat_indices(n: int, fps: float = 16.0, out_fps: float = OUT_FPS) -> np.ndarray:
    """Source frame index at each output frame; repeats frames only, never blends."""
    count = int(math.ceil(n * out_fps / fps))
    idx = np.floor(np.arange(count, dtype=np.float64) * fps / out_fps).astype(int)
    return np.minimum(idx, n - 1)


# ------------------------------------------------------------------ drawing helpers
def _fit_size(draw: ImageDraw.ImageDraw, text: str, size: int, bold: bool, max_w: float,
              min_size: int = 24) -> int:
    size = int(size)
    while size > min_size:
        if draw.textlength(text, font=_font(size, bold)) <= max_w:
            break
        size -= 2
    return size


def _dashed(draw: ImageDraw.ImageDraw, pts: list[tuple[float, float]], colour, width: int,
            dash: float = 16.0, gap: float = 10.0) -> None:
    """Dashed polyline: dash and gap measured along the line."""
    on, remain = True, float(dash)
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg <= 1e-9:
            continue
        pos = 0.0
        while pos < seg - 1e-9:
            step = min(remain, seg - pos)
            if on:
                t0, t1 = pos / seg, (pos + step) / seg
                draw.line([(x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0),
                           (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1)], fill=colour, width=width)
            pos += step
            remain -= step
            if remain <= 1e-9:
                on = not on
                remain = dash if on else gap


def _convex_hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _rotation(roll: float, pitch: float) -> np.ndarray:
    """Body-to-world rotation Ry(pitch) @ Rx(roll), yaw zero."""
    cp, sp = math.cos(pitch), math.sin(pitch)
    cr, sr = math.cos(roll), math.sin(roll)
    return np.array([[cp, sp * sr, sp * cr], [0.0, cr, -sr], [-sp, cp * sr, cp * cr]])


def _drone(draw: ImageDraw.ImageDraw, cx: float, cy: float, roll: float, pitch: float,
           colour, half_w: float) -> None:
    """Quadcopter silhouette from behind, tilted by roll and pitch, with a world-level line."""
    draw.line([(cx - half_w + 8, cy), (cx + half_w - 8, cy)], fill=GRID, width=2)
    draw.line([(cx, cy - 66), (cx, cy - 56)], fill=GRID, width=2)
    rot = _rotation(roll, pitch)
    distance = 3.6
    cam_tilt = math.radians(22.0)
    cos_a, sin_a = math.cos(cam_tilt), math.sin(cam_tilt)
    scale = 2.25 * (2.0 * half_w)

    def project(point_body: np.ndarray) -> tuple[float, float]:
        # viewer behind and slightly above the drone, so the propeller discs show as ellipses
        p = rot @ np.asarray(point_body, dtype=np.float64)
        depth = p[0] * cos_a - p[2] * sin_a + distance
        up = p[0] * sin_a + p[2] * cos_a
        return cx - scale * p[1] / depth, cy - scale * up / depth

    motors = [(sx * 0.38, sy * 0.42, 0.04) for sx in (1, -1) for sy in (1, -1)]
    # arms first, then the propeller discs and hubs, then the body on top
    for mx, my, mz in motors:
        draw.line([project((0, 0, 0.02)), project((mx, my, mz))], fill=colour, width=5)
        disc = [project((mx + 0.26 * math.cos(t), my + 0.26 * math.sin(t), mz + 0.03))
                for t in np.linspace(0.0, 2.0 * math.pi, 25)[:-1]]
        draw.polygon(disc, fill=colour)
        hub = [project((mx + 0.06 * math.cos(t), my + 0.06 * math.sin(t), mz))
               for t in np.linspace(0.0, 2.0 * math.pi, 13)[:-1]]
        draw.polygon(hub, fill=BG)
    corners = [project((sx * 0.30, sy * 0.15, sz * 0.085))
               for sx in (1, -1) for sy in (1, -1) for sz in (1, -1)]
    draw.polygon(_convex_hull(corners), fill=colour)
    # thrust axis from the body centre
    draw.line([project((0, 0, 0.0)), project((0, 0, 0.55))], fill=colour, width=3)


def _draw_path(draw: ImageDraw.ImageDraw, xy: np.ndarray, k: int,
               box: tuple[int, int, int, int]) -> None:
    """Path from above, fitted to box, with the drone dot at frame k."""
    x0, y0, x1, y1 = box
    draw.rectangle(box, outline=GRID, width=1)
    fin = np.isfinite(xy[:, :2]).all(axis=1)
    if not fin.any():
        return
    pts_xy = xy[:, :2]
    lo, hi = pts_xy[fin].min(axis=0), pts_xy[fin].max(axis=0)
    span = np.maximum(hi - lo, 1e-6)
    margin = 12.0
    scale = min((x1 - x0 - 2 * margin) / span[0], (y1 - y0 - 2 * margin) / span[1])
    mid = (lo + hi) / 2.0
    px = (x0 + x1) / 2.0 + (pts_xy[:, 0] - mid[0]) * scale
    py = (y0 + y1) / 2.0 - (pts_xy[:, 1] - mid[1]) * scale
    line = [(float(a), float(b)) for a, b, ok in zip(px, py, fin) if ok]
    if len(line) > 1:
        draw.line(line, fill=FAINT, width=2)
    j = min(k, len(xy) - 1)
    if np.isfinite(px[j]) and np.isfinite(py[j]):
        draw.ellipse([px[j] - 9, py[j] - 9, px[j] + 9, py[j] + 9], fill=TEXT)
        draw.ellipse([px[j] - 4, py[j] - 4, px[j] + 4, py[j] + 4], fill=BG)


def _draw_strip(draw: ImageDraw.ImageDraw, req_tilt: np.ndarray, shown_tilt: np.ndarray | None,
                k: int, fps: float) -> None:
    draw.rectangle([STRIP_X0, STRIP_Y0, STRIP_X1, STRIP_Y1], fill=PANEL)
    n = len(req_tilt)
    draw.text((STRIP_X0 + 20, STRIP_Y0 + 8), "tilt over time (degrees)",
              font=_font(28, True), fill=TEXT)
    legend = [("shown (measured)", SHOWN, False)] if shown_tilt is not None else []
    legend.append(("required", REQUIRED, True))
    x = STRIP_X1 - 20
    for name, colour, dashed in legend:
        tw = draw.textlength(name, font=_font(26))
        draw.text((x - tw, STRIP_Y0 + 9), name, font=_font(26), fill=colour)
        sx1 = x - tw - 10
        sx0 = sx1 - 48
        if dashed:
            _dashed(draw, [(sx0, STRIP_Y0 + 24), (sx1, STRIP_Y0 + 24)], colour, 4)
        else:
            draw.line([(sx0, STRIP_Y0 + 24), (sx1, STRIP_Y0 + 24)], fill=colour, width=4)
        x = sx0 - 26
    peak = max(float(req_tilt.max()), float(shown_tilt.max()) if shown_tilt is not None else 0.0)
    ymax = max(5.0, math.ceil(peak / 5.0) * 5.0)
    for value in (0.0, ymax / 2.0, ymax):
        y = PLOT_BOTTOM - value / ymax * (PLOT_BOTTOM - PLOT_TOP)
        draw.line([(PLOT_X0, y), (PLOT_X1, y)], fill=GRID, width=1)
        label = f"{value:g}"
        lw = draw.textlength(label, font=_font(24))
        draw.text((PLOT_X0 - 12 - lw, y - 15), label, font=_font(24), fill=DIM)
    xs = PLOT_X0 + (PLOT_X1 - PLOT_X0) * np.arange(n) / max(n - 1, 1)
    ys_req = PLOT_BOTTOM - np.clip(req_tilt / ymax, 0.0, 1.0) * (PLOT_BOTTOM - PLOT_TOP)
    if shown_tilt is not None:
        ys_sh = PLOT_BOTTOM - np.clip(shown_tilt / ymax, 0.0, 1.0) * (PLOT_BOTTOM - PLOT_TOP)
        draw.line(list(zip(xs.tolist(), ys_sh.tolist())), fill=SHOWN, width=4)
    _dashed(draw, list(zip(xs.tolist(), ys_req.tolist())), REQUIRED, 3, dash=14.0, gap=8.0)
    j = min(k, n - 1)
    xc = float(xs[j])
    draw.line([(xc, PLOT_TOP - 10), (xc, PLOT_BOTTOM + 6)], fill=WHITE, width=2)
    draw.ellipse([xc - 7, ys_req[j] - 7, xc + 7, ys_req[j] + 7], fill=REQUIRED)
    if shown_tilt is not None:
        draw.ellipse([xc - 7, ys_sh[j] - 7, xc + 7, ys_sh[j] + 7], fill=SHOWN)
    draw.text((PLOT_X0, PLOT_BOTTOM + 12), "0 s", font=_font(24), fill=DIM)
    end = f"{max(n - 1, 1) / fps:.1f} s"
    ew = draw.textlength(end, font=_font(24))
    draw.text((PLOT_X1 - ew, PLOT_BOTTOM + 12), end, font=_font(24), fill=DIM)


def _photo_image(photo) -> Image.Image:
    if isinstance(photo, Image.Image):
        return photo.convert("RGB")
    if isinstance(photo, np.ndarray):
        return Image.fromarray(np.asarray(photo, dtype=np.uint8)).convert("RGB")
    return Image.open(photo).convert("RGB")


LEFT_TOP, LEFT_BOTTOM = 40, 795


def _paste_picture(canvas: Image.Image, draw: ImageDraw.ImageDraw, frame: np.ndarray,
                   rect: tuple[int, int, int, int], focal: float,
                   req_vec: np.ndarray, shown_vec: np.ndarray | None) -> None:
    """Paste one picture and draw its clipped horizon lines; nothing else touches the picture."""
    px, py, pw, ph = rect
    h, w = frame.shape[:2]
    canvas.paste(Image.fromarray(frame).resize((pw, ph), Image.LANCZOS), (px, py))

    def canvas_pt(u: float, v: float) -> tuple[float, float]:
        return (px + u * (pw - 1) / max(w - 1, 1), py + v * (ph - 1) / max(h - 1, 1))

    if shown_vec is not None and np.isfinite(shown_vec).all():
        seg = horizon_line(up_cam_from_lean(shown_vec)[0], focal, w, h)
        if seg is not None:
            p0, p1 = canvas_pt(*seg[0]), canvas_pt(*seg[1])
            draw.line([p0, p1], fill=(10, 10, 10), width=7)
            draw.line([p0, p1], fill=SHOWN, width=4)
    if np.isfinite(req_vec).all():
        seg = horizon_line(up_cam_from_lean(req_vec)[0], focal, w, h)
        if seg is not None:
            pts = [canvas_pt(*seg[0]), canvas_pt(*seg[1])]
            _dashed(draw, pts, (10, 10, 10), 6, dash=16.0, gap=11.0)
            _dashed(draw, pts, REQUIRED, 3, dash=16.0, gap=11.0)


def _frame_canvas(frame: np.ndarray, k: int, focal: float, req_lean: np.ndarray,
                  shown_lean: np.ndarray | None, req_tilt: np.ndarray,
                  shown_tilt: np.ndarray | None, text: dict, photo: Image.Image,
                  path_xy: np.ndarray, fps: float, base_frame: np.ndarray | None = None,
                  base_shown_lean: np.ndarray | None = None,
                  labels: tuple[str, str] | None = None) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)
    h, w = frame.shape[:2]

    # left picture, or two stacked pictures of the same width for a re-tilted error clip
    if base_frame is None:
        pic_h = int(round(PIC_W * h / w))
        pic_y = LEFT_TOP + (LEFT_BOTTOM - LEFT_TOP - pic_h) // 2
        _paste_picture(canvas, draw, frame, (PIC_X, pic_y, PIC_W, pic_h), focal,
                       req_lean[k], None if shown_lean is None else shown_lean[k])
    else:
        bh, bw = base_frame.shape[:2]
        label_h, gap = 34, 14
        avail = LEFT_BOTTOM - LEFT_TOP
        pic_w = min(PIC_W, int((avail - 2 * label_h - gap) / (bh / bw + h / w)))
        top_h, bot_h = int(round(pic_w * bh / bw)), int(round(pic_w * h / w))
        total = 2 * label_h + top_h + gap + bot_h
        y = LEFT_TOP + (avail - total) // 2
        top_label, bot_label = labels or ("as generated", "")
        if top_label:
            draw.text((PIC_X, y), top_label, font=_font(26), fill=TEXT)
        _paste_picture(canvas, draw, base_frame, (PIC_X, y + label_h, pic_w, top_h), focal,
                       req_lean[k], base_shown_lean[k] if base_shown_lean is not None else None)
        y2 = y + label_h + top_h + gap
        if bot_label:
            draw.text((PIC_X, y2), bot_label, font=_font(26), fill=TEXT)
        _paste_picture(canvas, draw, frame, (PIC_X, y2 + label_h, pic_w, bot_h), focal,
                       req_lean[k], None if shown_lean is None else shown_lean[k])

    # right column: title, error line, gauge, path, verdict, starting photo
    title = text["title"]
    size = _fit_size(draw, title, 42, True, COL_W)
    draw.text((COL_X, 40), title, font=_font(size, True), fill=TEXT)
    err = text["error"]
    size = _fit_size(draw, err, 30, False, COL_W)
    draw.text((COL_X, 96), err, font=_font(size), fill=TEXT)
    draw.text((COL_X, 144), "tilt gauge, drone from behind", font=_font(28, True), fill=TEXT)

    half_w = 130.0
    cells = [(COL_X + 135.0, "required", req_lean[k], REQUIRED),
             (COL_X + 425.0, "shown (measured)", None if shown_lean is None else shown_lean[k], SHOWN)]
    for cx, label, lean, colour in cells:
        if lean is not None:
            roll_a, pitch_a = lean_to_roll_pitch(np.asarray(lean, dtype=np.float64).reshape(1, 2))
            roll, pitch = float(roll_a[0]), float(pitch_a[0])
            _drone(draw, cx, 296.0, roll, pitch, colour, half_w)
            value = f"{float(tilt_deg(lean)[0]):.1f} deg"
        else:
            value = "n/a"
        lsize = _fit_size(draw, label, 26, False, 250)
        tw = draw.textlength(label, font=_font(lsize))
        draw.text((cx - tw / 2.0, 378), label, font=_font(lsize), fill=colour)
        vw = draw.textlength(value, font=_font(26))
        draw.text((cx - vw / 2.0, 412), value, font=_font(26), fill=TEXT)

    draw.text((COL_X, 452), "path from above", font=_font(28, True), fill=TEXT)
    _draw_path(draw, path_xy, k, (COL_X, 492, COL_X + COL_W, 598))

    verdict = text["verdict"]
    colour = GOOD if verdict in ("caught", "accepted") else BAD if verdict in ("missed", "wrongly rejected") else TEXT
    size = _fit_size(draw, verdict, 60, True, COL_W, min_size=40)
    draw.text((COL_X, 604), verdict, font=_font(size, True), fill=colour)

    box_w, box_h = 165, 92
    scale = min(box_w / photo.width, box_h / photo.height)
    pw, ph = max(1, int(round(photo.width * scale))), max(1, int(round(photo.height * scale)))
    canvas.paste(photo.resize((pw, ph), Image.LANCZOS), (COL_X, 700 + (box_h - ph) // 2))
    draw.rectangle([COL_X, 700, COL_X + box_w - 1, 700 + box_h - 1], outline=GRID, width=1)
    draw.text((COL_X + box_w + 16, 730), "starting photo", font=_font(28), fill=TEXT)

    _draw_strip(draw, req_tilt, shown_tilt, k, fps)
    return canvas


def render_overlay(frames: np.ndarray, focal: float, required_lean: np.ndarray,
                   shown_lean: np.ndarray | None, error_text: str, verdict: str,
                   model_name: str, starting_photo, path_xy: np.ndarray,
                   fps: float = 16.0, out: Path | str | None = None,
                   base_frames: np.ndarray | None = None,
                   base_shown_lean: np.ndarray | None = None,
                   labels: tuple[str, str] | None = None) -> Path:
    """Draw one overlay video for one clip version; returns the output path.

    ``frames`` is (n, h, w, 3) uint8 RGB. ``required_lean`` and ``shown_lean`` are (n, 2) leans;
    a non-finite lean row is drawn level. ``starting_photo`` is a path or an RGB image.
    With ``base_frames`` and ``base_shown_lean`` given, the left area stacks the base clip
    on top and ``frames`` below, each labelled above the picture.
    """
    frames = np.asarray(frames)
    if frames.ndim != 4 or frames.shape[-1] != 3:
        raise ValueError(f"frames must be (n, h, w, 3), got {frames.shape}")
    if frames.dtype != np.uint8:
        frames = np.clip(frames, 0, 255).astype(np.uint8)
    n = len(frames)
    # non-finite hover rows are drawn level, the same rule as the re-tilt job
    req = np.asarray(required_lean, dtype=np.float64).reshape(n, 2)
    req = np.where(np.isfinite(req), req, 0.0)
    shown = None if shown_lean is None else np.asarray(shown_lean, dtype=np.float64).reshape(n, 2)
    if shown is not None:
        shown = np.where(np.isfinite(shown), shown, 0.0)
    if base_frames is not None:
        base_frames = np.asarray(base_frames)
        if base_frames.ndim != 4 or base_frames.shape[-1] != 3 or len(base_frames) != n:
            raise ValueError(f"base_frames must be (n, h, w, 3) with n={n}, got {base_frames.shape}")
        if base_frames.dtype != np.uint8:
            base_frames = np.clip(base_frames, 0, 255).astype(np.uint8)
        base_shown = None if base_shown_lean is None else np.asarray(base_shown_lean, dtype=np.float64).reshape(n, 2)
        if base_shown is not None:
            base_shown = np.where(np.isfinite(base_shown), base_shown, 0.0)
    else:
        base_shown = None
    path_xy = np.asarray(path_xy, dtype=np.float64).reshape(n, -1)[:, :2]
    if out is None:
        raise ValueError("out path is required")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    photo = _photo_image(starting_photo)
    req_tilt = tilt_deg(req)
    shown_tilt = None if shown is None else tilt_deg(shown)
    verdict_key = str(verdict).strip().lower()
    text = {"title": f"Generated by {model_name}",
            "error": str(error_text),
            "verdict": verdict_key}

    indices = repeat_indices(n, fps, OUT_FPS)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(OUT_FPS), "-i", "-", "-an",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
           "-threads", "4", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    last_k, last_bytes = -1, None
    for k in indices:
        if k != last_k:
            canvas = _frame_canvas(
                frames[k], int(k), float(focal), req, shown, req_tilt, shown_tilt, text,
                photo, path_xy, float(fps),
                base_frame=None if base_frames is None else base_frames[k],
                base_shown_lean=base_shown, labels=labels)
            last_bytes = canvas.tobytes()
            last_k = int(k)
        proc.stdin.write(last_bytes)
    proc.stdin.close()
    err = proc.stderr.read().decode(errors="replace")
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed ({rc}) for {out}: {err}")
    return out


# ------------------------------------------------------------------ demo CLI
def _read_video(path: Path) -> np.ndarray:
    import cv2

    cap = cv2.VideoCapture(str(path))
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    cap.release()
    if not frames:
        raise SystemExit(f"no frames read from {path}")
    return np.stack(frames)


def _shown_from_depicted(path: Path, n: int) -> np.ndarray:
    """Shown lean from night 2 GeoCalib rows (gravity_up_cam converted to lean)."""
    from src.verdict.lean import depicted_lean_from_gravity

    up = np.full((n, 3), np.nan)
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        i = int(Path(str(r["frame"])).stem)
        if 0 <= i < n:
            up[i] = np.asarray(r["gravity_up_cam"], dtype=np.float64)
    ok = np.isfinite(up).all(axis=1)
    if ok.sum() < 2:
        raise SystemExit(f"too few depicted rows in {path}")
    if not ok.all():
        idx = np.arange(n)
        for col in range(3):
            up[:, col] = np.interp(idx, idx[ok], up[ok, col])
    return depicted_lean_from_gravity(up, R_CB)


def build_demo(out_dir: Path) -> list[Path]:
    """Render the three demo overlays from T12 dev clip s_16."""
    pa = np.load(ROOT / "results/t12/paths.npz")
    req = np.asarray(pa["solarwm__s_16__lean_req"], dtype=np.float64)
    pos = np.asarray(pa["solarwm__s_16__pos"], dtype=np.float64)[:, :2]
    out_dir = Path(out_dir)
    outs = []

    solar_clip = ROOT / "data/t12/clips/solarwm/t12f_own_s42/s_16__S1/clip.mp4"
    frames = _read_video(solar_clip)
    shown = _shown_from_depicted(
        ROOT / "results/t12/depicted/solarwm_t12f_own_s42_fov58.11_s0/s_16__S1.jsonl",
        len(frames))
    outs.append(render_overlay(
        frames, 432.0, req, shown, "Tilt error put in: none", "accepted", "SolarWM",
        ROOT / "data/t12/solarwm/s_16__S1/image.png", pos, fps=16.0,
        out=out_dir / "solarwm_s_16_none.mp4"))

    sana_clip = ROOT / "data/t12/clips/sana/t12f_sana_s42/s_16__S1/clip.mp4"
    frames_sana = _read_video(sana_clip)
    shown_sana = _shown_from_depicted(
        ROOT / "results/t12/depicted/sana_t12f_sana_s42_fov90_s0/s_16__S1.jsonl",
        len(frames_sana))
    outs.append(render_overlay(
        frames_sana, 352.0, req, shown_sana, "Tilt error put in: none", "accepted", "SANA-WM",
        ROOT / "data/t12/sana/s_16__S1/image.png", pos, fps=16.0,
        out=out_dir / "sana_s_16_none.mp4"))

    from src.depicted.retilt import retilt_frames, retilt_maps, safe_crop, target_lean

    lr = np.where(np.isfinite(req), req, 0.0)
    h, w = frames.shape[1:3]
    crop = safe_crop(w, h, 432.0)
    zero_frames = retilt_frames(frames, retilt_maps(lr, "zero_0"), 432.0, crop)
    retilted = retilt_frames(frames, retilt_maps(lr, "little_5"), 432.0, crop)
    outs.append(render_overlay(
        retilted, 432.0, lr, target_lean(lr, "little_5"), "Tilt error put in: 5 degrees too little", "caught",
        "SolarWM", ROOT / "data/t12/solarwm/s_16__S1/image.png", pos, fps=16.0,
        out=out_dir / "solarwm_s_16_little_5.mp4",
        base_frames=zero_frames, base_shown_lean=target_lean(lr, "zero_0"),
        labels=("as generated", "with 5 degrees too little tilt")))
    return outs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    demo = sub.add_parser("demo", help="render the T12 dev demo overlays")
    demo.add_argument("--out-dir", default=str(ROOT / "data/viz/night3/demo"))
    args = parser.parse_args(argv)
    outs = build_demo(Path(args.out_dir))
    for path in outs:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
