"""Overlay videos for the tilt check: horizon lines, tilt gauge, path map and strip.

One clip is drawn from a small spec (video path, required lean, shown up vectors, focal,
commanded path, optional camera-motion lean, gains and labels).  The command line reads
entries from ``configs/viz_clips.yaml`` and renders ``data/viz/<group>/<name>.mp4``.
Requires cv2: run with ``pixi run -e gpu python``.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from src.perception.frames import camera_to_body_pitched  # noqa: E402
from src.verdict.lean import (depicted_lean_from_gravity, lean_to_roll_pitch,  # noqa: E402
                              roll_pitch_to_lean)

R_CB = camera_to_body_pitched(0.0)
E3 = np.array([0.0, 0.0, 1.0])
BAND = (0.5, 1.5)
CYAN = (255, 255, 0)
ORANGE = (0, 165, 255)
WHITE = (245, 245, 245)
GREY = (175, 175, 175)
GREEN = (120, 240, 120)
SALMON = (120, 120, 255)


# ------------------------------------------------------------------ geometry
def required_up_body(lean: np.ndarray) -> np.ndarray:
    """World up in body coordinates for lean ``(cos r sin p, -sin r)``; level is (0,0,1)."""
    lean = np.atleast_2d(np.asarray(lean, dtype=np.float64))
    lx, ly = lean[:, 0], lean[:, 1]
    roll = -np.arcsin(np.clip(ly, -1.0, 1.0))
    cos_r = np.cos(roll)
    pitch = np.arcsin(np.clip(lx / np.where(cos_r > 1e-9, cos_r, np.nan), -1.0, 1.0))
    up = np.column_stack([-np.sin(pitch), np.sin(roll) * np.cos(pitch),
                          np.cos(roll) * np.cos(pitch)])
    return up


def up_body_to_cam(up_body: np.ndarray, R_cb: np.ndarray = R_CB) -> np.ndarray:
    """Map world up from body to camera coordinates (``R_cb`` maps camera -> body)."""
    return np.atleast_2d(np.asarray(up_body, dtype=np.float64)) @ np.asarray(R_cb)


def horizon_coeffs(up_cam: np.ndarray, f: float, cx: float, cy: float) -> tuple[float, float, float]:
    """Line ``ux*(u-cx)/f + uy*(v-cy)/f + uz = 0`` as ``a*u + b*v + c = 0``."""
    ux, uy, uz = np.asarray(up_cam, dtype=np.float64).ravel()[:3]
    return ux / f, uy / f, uz - ux * cx / f - uy * cy / f


def horizon_v_at(up_cam: np.ndarray, f: float, cx: float, cy: float, u: float) -> float:
    """Image row ``v`` of the horizon at column ``u`` (nan if the line is vertical)."""
    a, b, c = horizon_coeffs(up_cam, f, cx, cy)
    if abs(b) < 1e-12:
        return float("nan")
    return float(-(a * u + c) / b)


def horizon_endpoints(up_cam: np.ndarray, f: float, w: int, h: int):
    """Endpoints of the horizon line clipped to an image of size (w, h), or None."""
    up = np.asarray(up_cam, dtype=np.float64).ravel()[:3]
    norm = np.linalg.norm(up)
    if not np.isfinite(norm) or norm <= 0:
        return None
    up = up / norm
    a, b, c = horizon_coeffs(up, f, (w - 1) / 2.0, (h - 1) / 2.0)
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


# ------------------------------------------------------------------ gain text
def format_gain(value: float) -> str:
    """Gain rounded to three decimals for printing; an em dash when not finite."""
    return f"{value:.3f}" if np.isfinite(value) else "n/a"


def gain_line(name: str, value: float) -> str:
    """Gain label with its whole-clip qualifier."""
    return f"{name} {format_gain(value)} (whole clip)"


def fits_text(eligible: bool, gain: float) -> str:
    """Clip rule result: fits when eligible and the gain is inside 0.5 to 1.5."""
    if not eligible or not np.isfinite(gain):
        return "not eligible"
    return "fits" if BAND[0] <= gain <= BAND[1] else "doesn't fit"


# ------------------------------------------------------------------ data access
_CACHE: dict = {}


def h04_token(path: str) -> str:
    q = path[5:] if path.startswith(("main_", "swap_")) else path
    return re.sub(r"_F\d+$", "", q)


def _paths_npz() -> dict:
    if "h04_paths" not in _CACHE:
        _CACHE["h04_paths"] = dict(np.load(ROOT / "results/h04/paths/paths.npz", allow_pickle=True))
    return _CACHE["h04_paths"]


def _h04_scores() -> dict:
    if "h04_scores" not in _CACHE:
        _CACHE["h04_scores"] = {r["clip"]: r for r in
                                csv.DictReader(open(ROOT / "results/t5/h04_scores_fov122.csv"))}
    return _CACHE["h04_scores"]


def _h04_clips() -> dict:
    if "h04_clips" not in _CACHE:
        _CACHE["h04_clips"] = {r["clip"]: r for r in
                               csv.DictReader(open(ROOT / "results/n04/clips.csv"))}
    return _CACHE["h04_clips"]


def _h04_reader() -> dict:
    """clip -> {frame_index: row}."""
    if "h04_reader" not in _CACHE:
        by: dict[str, dict[int, dict]] = {}
        with open(ROOT / "results/h04/depicted_main/depicted.jsonl") as f:
            for line in f:
                r = json.loads(line)
                by.setdefault(r["clip_id"], {})[int(Path(r["frame"]).stem)] = r
        _CACHE["h04_reader"] = by
    return _CACHE["h04_reader"]


def _t01_reader() -> dict:
    """(model, tag, clip_id) -> {frame_index: row}."""
    if "t01_reader" not in _CACHE:
        by: dict[tuple, dict[int, dict]] = {}
        for p in sorted((ROOT / "results/t01/depicted").rglob("*.jsonl")):
            with open(p) as f:
                for line in f:
                    r = json.loads(line)
                    by.setdefault((r["model"], r["tag"], r["clip_id"]),
                                  {})[int(Path(r["frame"]).stem)] = r
        _CACHE["t01_reader"] = by
    return _CACHE["t01_reader"]


def _t01_table(name: str) -> dict:
    key = f"t01_{name}"
    if key not in _CACHE:
        rows = csv.DictReader(open(ROOT / f"results/t01/{name}.csv"))
        _CACHE[key] = {(r["model"], r["tag"], r["clip_id"]): r for r in rows}
    return _CACHE[key]


def _t01_paths() -> dict:
    if "t01_paths" not in _CACHE:
        from experiments.t3_second_method import t01_path_table
        _CACHE["t01_paths"] = t01_path_table()
    return _CACHE["t01_paths"]


def _t12_table() -> dict:
    """(model, tag, clip_id) -> full_clips.csv row."""
    if "t12_table" not in _CACHE:
        rows = csv.DictReader(open(ROOT / "results/t12/full_clips.csv"))
        _CACHE["t12_table"] = {(r["model"], r["tag"], r["clip_id"]): r for r in rows}
    return _CACHE["t12_table"]


def _t12_reader() -> dict:
    """(model, tag, clip_id, fov) -> {frame_index: reader row}."""
    if "t12_reader" not in _CACHE:
        by: dict[tuple, dict[int, dict]] = {}
        for p in sorted((ROOT / "results/t12/depicted").rglob("*.jsonl")):
            with open(p) as f:
                for line in f:
                    if not line.strip():
                        continue
                    r = json.loads(line)
                    fov = round(float(r.get("fov_deg", 90.0)), 2)
                    key = (r["model"], r["tag"], r["clip_id"], fov)
                    by.setdefault(key, {})[int(Path(r["frame"]).stem)] = r
        _CACHE["t12_reader"] = by
    return _CACHE["t12_reader"]


def _t12_paths() -> dict:
    if "t12_paths" not in _CACHE:
        _CACHE["t12_paths"] = dict(np.load(ROOT / "results/t12/paths.npz", allow_pickle=True))
    return _CACHE["t12_paths"]


def _t12_pose_path(model: str, tag: str, clip_id: str, picture_fov: float) -> Path:
    fs = f"{float(picture_fov):g}"
    for name in (f"poses_fov{fs}", f"fov{fs}"):
        p = ROOT / "data/t12/poses" / name / model / tag / f"{clip_id}.npz"
        if p.exists():
            return p
    return ROOT / "data/t12/poses" / f"poses_fov{fs}" / model / tag / f"{clip_id}.npz"


def _heldout_table() -> dict:
    if "heldout_table" not in _CACHE:
        _CACHE["heldout_table"] = {r["clip_id"]: r for r in
                                   csv.DictReader(open(ROOT / "results/t6/heldout_clip_scores.csv"))}
    return _CACHE["heldout_table"]


def _split_rows() -> dict:
    if "split_rows" not in _CACHE:
        clips = json.loads((ROOT / "configs/sim_splits_frozen.json").read_text())["clips"]
        _CACHE["split_rows"] = {c["clip_id"]: c for c in clips}
    return _CACHE["split_rows"]


def _heldout_score_rows(cid: str) -> dict[int, dict]:
    p = ROOT / f"results/g07/scores/{cid}_score.json"
    return {int(r["frame"]): r for r in json.loads(p.read_text())["rows"]}


def _uncertain_limits() -> tuple[float, float]:
    if "unc" not in _CACHE:
        arm_a = {r["clip"] for r in _h04_clips().values() if r["arm"] == "A_flatness"}
        roll, pitch = [], []
        for clip, fr in _h04_reader().items():
            if clip in arm_a:
                for r in fr.values():
                    roll.append(r["roll_uncertainty_raw"])
                    pitch.append(r["pitch_uncertainty_raw"])
        _CACHE["unc"] = (float(np.nanpercentile(roll, 90)), float(np.nanpercentile(pitch, 90)))
    return _CACHE["unc"]


def _reader_series(rows: dict[int, dict], n: int) -> tuple[np.ndarray, np.ndarray]:
    """Shown up vectors and uncertain mask for frames 0..n-1 from reader rows."""
    lim_r, lim_p = _uncertain_limits()
    up = np.full((n, 3), np.nan)
    bad = np.ones(n, dtype=bool)
    for i in range(n):
        r = rows.get(i)
        if r is None:
            continue
        g = np.asarray(r.get("gravity_up_cam", []), dtype=np.float64)
        if g.shape != (3,) or not np.isfinite(g).all():
            continue
        up[i] = g
        bad[i] = bool((not np.isfinite(r.get("frame_std", np.nan)))
                      or r.get("frame_std", 0) <= 0
                      or r.get("roll_uncertainty_raw", np.inf) > lim_r
                      or r.get("pitch_uncertainty_raw", np.inf) > lim_p)
    return up, bad


def _propagated_lean(R: np.ndarray) -> np.ndarray:
    from experiments.q_common import propagate
    ups = propagate(R_CB.T @ E3, R)
    return depicted_lean_from_gravity(ups, R_CB)


def _video_size(path: Path, focal: float | None = None) -> tuple[int, int, float]:
    import cv2
    cap = cv2.VideoCapture(str(path))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    if focal is None:
        focal = h / 2.0      # reader's 112 px on a 224 square crop of the image height
    return w, h, float(focal)


def _is_still(path: Path) -> bool:
    """Same rule as experiments/t3_followup.py: grey 160x90 consecutive-frame MAD."""
    import cv2
    cap = cv2.VideoCapture(str(path))
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(cv2.resize(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY), (160, 90),
                                 interpolation=cv2.INTER_AREA).astype(float))
    cap.release()
    if len(frames) < 2:
        return False
    mads = np.array([float(np.mean(np.abs(frames[i + 1] - frames[i])))
                     for i in range(len(frames) - 1)])
    return bool(np.median(mads) < 1.0 and np.mean(mads >= 1.0) < 0.25)


def _h04_video(clip: str) -> Path:
    for cand in (ROOT / "data/n04/clips" / f"{clip}.mp4",
                 ROOT / "data/m02_inputs/h04" / f"{clip}.mp4"):
        if cand.exists():
            return cand
    raise FileNotFoundError(f"H04 clip video not found: {clip}")


# ------------------------------------------------------------------ specs
def build_spec(entry: dict) -> dict:
    """Build the overlay spec for one config entry."""
    source = entry["source"]
    if source == "h04":
        return _spec_h04(entry)
    if source == "t01":
        return _spec_t01(entry)
    if source == "n05":
        return _spec_n05(entry)
    if source == "heldout":
        return _spec_heldout(entry)
    if source == "t12":
        return _spec_t12(entry)
    raise ValueError(f"unknown source {source!r}")


def _spec_h04(entry: dict) -> dict:
    clip = entry["clip"]
    meta = _h04_clips()[clip]
    sc = _h04_scores()[clip]
    token = h04_token(meta["path"])
    hp = _paths_npz()
    req = np.asarray(hp[f"{token}__lean_req_w037"], dtype=np.float64)
    pos = np.asarray(hp[f"{token}__pos"], dtype=np.float64)
    video = _h04_video(clip)
    w, h, focal = _video_size(video)
    n = len(req)
    rows = _h04_reader().get(clip, {})
    shown, bad = _reader_series(rows, n)
    pose_path = ROOT / "data/n04/poses/gen/fov122" / f"{clip}.npz"
    cam = None
    if pose_path.exists():
        R = np.load(pose_path)["c2w"][:, :3, :3]
        cam = _propagated_lean(R)
    arm = {"A_flatness": "correct", "B_level": "level",
           "C_mirrored_roll": "mirrored roll"}.get(meta["arm"], meta["arm"])
    scene = ""
    if meta["path"].startswith("swap_"):
        scene = " | swap " + meta["path"].split("_F")[-1]
    title = f"SolarWM | {token} | {arm}{scene} | draw {meta['draw']}"
    eligible = sc["eligible"] == "True"
    reader_gain = float(sc["reader_gain"])
    cam_gain = float(sc["cam_gain"])
    note = entry.get("note", "")
    extra = [entry["title"]] if entry.get("title") else []
    if token == "s_20":
        extra.append("reader pitch unreliable here")
    result = fits_text(eligible, reader_gain)
    if entry.get("row") == 4:
        result += " (wrong answer)"
    labels = {"title": title, "note": note, "still": _is_still(video), "extra": extra}
    gains = [{"name": "reader gain", "value": reader_gain},
             {"name": "camera motion gain", "value": cam_gain}]
    return {"video": video, "width": w, "height": h, "focal": focal, "R_cb": R_CB,
            "required_lean": req, "shown_up": shown, "uncertain": bad, "cam_lean": cam,
            "commanded_path": pos, "gains": gains, "result": result, "labels": labels}


def _spec_t01(entry: dict) -> dict:
    model, tag, clip = entry["model"], entry["tag"], entry["clip"]
    tg = _t01_table("tilt_gain")[(model, tag, clip)]
    sm = _t01_table("second_method")[(model, tag, clip)]
    reqs = _t01_paths()
    key = clip if clip in reqs else (clip[:-4] if clip.endswith("__S1") else clip)
    p = reqs[key]
    req = np.asarray(p["lean_req"], dtype=np.float64)
    pos = np.asarray(p["pos"], dtype=np.float64)
    video = ROOT / "data/t01/clips" / model / tag / f"{clip}.mp4"
    w, h, focal = _video_size(video)
    n = len(req)
    rows = _t01_reader().get((model, tag, clip), {})
    shown, bad = _reader_series(rows, n)
    pose_path = ROOT / "data/t01/poses_fov122" / model / tag / f"{clip}.npz"
    cam = None
    if pose_path.exists():
        R = np.load(pose_path)["c2w"][:, :3, :3]
        cam = _propagated_lean(R)
    model_name = {"solarwm": "SolarWM", "sana": "SANA-WM"}.get(model, model)
    path_name = p.get("path", key.replace("__S2", ""))
    scene = "S2" if clip.endswith("__S2") or key.endswith("__S2") else "S1"
    title = f"{model_name} | {path_name} | scene {scene} | seed {tag[1:]}"
    reader_gain = float(tg["gain"])
    cam_gain = float(sm["gain"])
    eligible = tg["eligible"] == "True"
    labels = {"title": title, "note": entry.get("note", "faulty command, development"),
              "still": _is_still(video),
              "extra": [entry["title"]] if entry.get("title") else []}
    gains = [{"name": "reader gain", "value": reader_gain},
             {"name": "camera motion gain", "value": cam_gain}]
    return {"video": video, "width": w, "height": h, "focal": focal, "R_cb": R_CB,
            "required_lean": req, "shown_up": shown, "uncertain": bad, "cam_lean": cam,
            "commanded_path": pos, "gains": gains,
            "result": fits_text(eligible, reader_gain), "labels": labels}


def _spec_n05(entry: dict) -> dict:
    """Simulated dev clip: shown is the true attitude from gt, for the horizon check."""
    cid = entry["clip"]
    gt = np.load(ROOT / f"data/n05/gt/{cid}.npz")
    video = ROOT / f"data/n05/videos/{cid}.mp4"
    w, h, focal = _video_size(video, focal=320.0)
    import cv2
    cap = cv2.VideoCapture(str(video))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    tgt = np.asarray(gt["t"], float)
    ft = np.arange(n) / 30.0
    req = np.column_stack([np.interp(ft, tgt, gt["lean_req"][:, k]) for k in range(2)])
    R_bw = np.asarray(gt["R_bw"], float)
    idx = np.clip(np.round(ft * float(np.asarray(gt["gt_hz"]).ravel()[0])).astype(int),
                  0, len(R_bw) - 1)
    R_cb = np.asarray(gt["R_cb"], float)
    up = np.einsum("nji,j->ni", R_bw[idx], E3) @ R_cb
    pos = np.asarray(gt["pos"], float)[idx]
    labels = {"title": entry.get("title", f"Simulated clip {cid} | true attitude"),
              "note": entry.get("note", ""), "still": _is_still(video)}
    return {"video": video, "width": w, "height": h, "focal": focal, "R_cb": R_cb,
            "required_lean": req, "shown_up": up, "uncertain": np.zeros(n, dtype=bool),
            "cam_lean": None, "commanded_path": pos, "gains": entry.get("gains", []),
            "result": entry.get("result", ""), "labels": labels}


def _spec_heldout(entry: dict) -> dict:
    """Held-out simulated clip: reader lean from the frozen g07 scores, path rebuilt for the map."""
    import cv2
    from src.sim.dataset import build_clip
    cid = entry["clip"]
    sc = _heldout_table()[cid]
    row = _split_rows()[cid]
    video = ROOT / "data/viz_src/heldout" / f"{cid}.mp4"
    w, h, focal = _video_size(video, focal=320.0)
    cap = cv2.VideoCapture(str(video))
    n_video = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    src_fps = 30.0
    n = int(round((n_video - 1) * 16.0 / src_fps)) + 1
    rows = _heldout_score_rows(cid)
    req = np.full((n, 2), np.nan)
    lean_shown = np.full((n, 2), np.nan)
    for j in range(n):
        k = int(round(j * src_fps / 16.0))
        r = rows.get(k)
        if r is None:
            continue
        req[j] = [r["lean_req_x"], r["lean_req_y"]]
        lean_shown[j] = [r["lean_est_x"], r["lean_est_y"]]
    from src.perception.frames import camera_to_body_pitched as _cb
    R_cb = _cb(np.radians(float(row["uptilt_deg"])))
    if abs(float(row.get("mount_yaw_deg", 0.0))) > 1e-12:
        a = np.radians(float(row["mount_yaw_deg"]))
        Rz = np.array([[np.cos(a), -np.sin(a), 0.0], [np.sin(a), np.cos(a), 0.0],
                       [0.0, 0.0, 1.0]])
        R_cb = Rz @ R_cb
    up_body = required_up_body(lean_shown)
    shown_up = up_body @ R_cb
    if "heldout_path_" + cid not in _CACHE:
        clip = build_clip(row)
        _CACHE["heldout_path_" + cid] = clip.flight.pos[clip.frame_idx]
    pos30 = _CACHE["heldout_path_" + cid]
    pos = np.full((n, 3), np.nan)
    for j in range(n):
        k = int(round(j * src_fps / 16.0))
        pos[j] = pos30[min(k, len(pos30) - 1)]
    bad = ~(np.isfinite(shown_up).all(1) & np.isfinite(req).all(1))
    eligible = sc["eligible"] == "True"
    gain = float(sc["gain"])
    plain = {"feasible": "right tilt", "tilt_removed": "tilt removed",
             "mirrored_roll": "roll mirrored", "tilt_scaled": "tilt wrong size",
             "partial": "tilt wrong for part of the clip",
             "thrust_limit": "thrust over the limit"}.get(sc["condition"], sc["condition"])
    title = f"{cid} | {row['maneuver']} | {plain}"
    extra = [entry["title"]] if entry.get("title") else []
    if entry.get("name", "").startswith("heldout_miss_") and \
            sc["condition"] in ("tilt_scaled", "partial"):
        extra.append("the rule was not built to catch this")
    return {"video": video, "width": w, "height": h, "focal": focal, "R_cb": R_cb,
            "required_lean": req, "shown_up": shown_up, "uncertain": bad, "cam_lean": None,
            "commanded_path": pos, "gains": [{"name": "reader gain", "value": gain}],
            "result": fits_text(eligible, gain),
            "labels": {"title": title, "note": entry.get("note", ""), "extra": extra,
                       "still": _is_still(video)},
            "source_fps": src_fps}


# ------------------------------------------------------------------ drawing helpers
def _spec_t12(entry: dict) -> dict:
    """T12 clean-path clip: reader depicted rows and camera-motion poses."""
    model, tag, clip = entry["model"], entry["tag"], entry["clip"]
    row = _t12_table()[(model, tag, clip)]
    path = entry.get("path") or re.sub(r"__S\d+$", "", clip)
    pa = _t12_paths()
    req = np.asarray(pa[f"solarwm__{path}__lean_req"], dtype=np.float64)
    pos = np.asarray(pa[f"solarwm__{path}__pos"], dtype=np.float64)
    video = ROOT / "data/t12/clips" / model / tag / clip / "clip.mp4"
    if not video.exists():
        video = Path(row["mp4"])
    focal = float(row["focal_px"])
    w, h, focal = _video_size(video, focal=focal)
    n = len(req)
    reader_fov = round(float(row["reader_fov_deg"]), 2)
    rows = _t12_reader().get((model, tag, clip, reader_fov), {})
    shown, bad = _reader_series(rows, n)
    picture_fov = float(row["picture_fov"])
    pose_path = _t12_pose_path(model, tag, clip, picture_fov)
    cam = None
    if pose_path.exists():
        R = np.load(pose_path)["c2w"][:, :3, :3]
        cam = _propagated_lean(R)
    model_name = {"solarwm": "SolarWM", "sana": "SANA-WM"}.get(model, model)
    seed = tag.rsplit("s", 1)[-1]
    title = f"{model_name} | {path} | seed {seed} | clean path"
    reader_gain = float(row["reader_gain"])
    cam_gain = float(row["cam_gain"])
    eligible = row["eligible"] == "True"
    labels = {"title": title, "note": entry.get("note", "clean path, T12"),
              "still": row.get("still") == "True",
              "extra": [entry["title"]] if entry.get("title") else []}
    gains = [{"name": "reader gain", "value": reader_gain},
             {"name": "camera motion gain", "value": cam_gain}]
    return {"video": video, "width": w, "height": h, "focal": focal, "R_cb": R_CB,
            "required_lean": req, "shown_up": shown, "uncertain": bad, "cam_lean": cam,
            "commanded_path": pos, "gains": gains,
            "result": fits_text(eligible, reader_gain), "labels": labels}


def _pad(a, n: int) -> np.ndarray:
    a = np.asarray(a, dtype=np.float64)
    if len(a) == n:
        return a
    out = np.full((n,) + a.shape[1:], np.nan)
    m = min(n, len(a))
    out[:m] = a[:m]
    return out


def _darken(img: np.ndarray, x0: int, y0: int, x1: int, y1: int, alpha: float = 0.58) -> None:
    h, w = img.shape[:2]
    x0, y0 = max(0, int(x0)), max(0, int(y0))
    x1, y1 = min(w, int(x1)), min(h, int(y1))
    if x1 <= x0 or y1 <= y0:
        return
    img[y0:y1, x0:x1] = (img[y0:y1, x0:x1].astype(np.float32) * (1.0 - alpha)).astype(np.uint8)


def _text(img, txt, org, fs, color, th, shadow=False):
    import cv2
    if shadow:
        cv2.putText(img, txt, (org[0] + 1, org[1] + 1), cv2.FONT_HERSHEY_SIMPLEX, fs,
                    (15, 15, 15), th + 1, cv2.LINE_AA)
    cv2.putText(img, txt, org, cv2.FONT_HERSHEY_SIMPLEX, fs, color, th, cv2.LINE_AA)


def _tsize(txt, fs, th):
    import cv2
    return cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, fs, th)[0]


def _dashed_polyline(img, pts, color, thick, dash, gap):
    import cv2
    if len(pts) < 2:
        return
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
                p0 = (int(round(x0 + (x1 - x0) * t0)), int(round(y0 + (y1 - y0) * t0)))
                p1 = (int(round(x0 + (x1 - x0) * t1)), int(round(y0 + (y1 - y0) * t1)))
                cv2.line(img, p0, p1, color, thick, cv2.LINE_AA)
            pos += step
            remain -= step
            if remain <= 1e-9:
                on = not on
                remain = dash if on else gap


def _value_ranges(vals: list[np.ndarray]) -> float:
    m = 0.0
    for v in vals:
        v = np.asarray(v, dtype=np.float64)
        if np.isfinite(v).any():
            m = max(m, float(np.nanmax(np.abs(v))))
    return max(5.0, math.ceil(m / 5.0) * 5.0)


def _series_y(vals: np.ndarray, y_center: float, half: float, rng: float) -> np.ndarray:
    return y_center - np.clip(vals / rng, -1.0, 1.0) * half


def _draw_series(img, vals, x0, x1, y_center, half, rng, color, thick, dashed=False,
                 dash=9.0, gap=6.0):
    import cv2
    n = len(vals)
    if n < 2:
        return
    xs = np.linspace(x0, x1, n)
    ys = _series_y(vals, y_center, half, rng)
    run = []
    runs = []
    for x, y in zip(xs, ys):
        if np.isfinite(y):
            run.append((float(x), float(y)))
        else:
            if len(run) > 1:
                runs.append(run)
            run = []
    if len(run) > 1:
        runs.append(run)
    for pts in runs:
        if dashed:
            _dashed_polyline(img, pts, color, thick, dash, gap)
        else:
            cv2.polylines(img, [np.round(np.asarray(pts)).astype(np.int32)], False,
                          color, thick, cv2.LINE_AA)


# ------------------------------------------------------------------ render
def _prepare(spec: dict, n: int) -> dict:
    req = _pad(spec["required_lean"], n)
    shown_up = _pad(spec["shown_up"], n)
    r_cb = np.asarray(spec.get("R_cb", R_CB), dtype=np.float64)
    req_up_cam = up_body_to_cam(required_up_body(req), r_cb)
    shown_le = depicted_lean_from_gravity(shown_up, r_cb)
    req_roll, req_pitch = (np.degrees(v) for v in lean_to_roll_pitch(req))
    shown_roll, shown_pitch = (np.degrees(v) for v in lean_to_roll_pitch(shown_le))
    bad = np.asarray(spec.get("uncertain", np.zeros(n, dtype=bool)), dtype=bool)
    if len(bad) != n:
        bad = _pad(bad.astype(float), n) > 0.5
    cam_roll = cam_pitch = None
    if spec.get("cam_lean") is not None:
        cam = _pad(spec["cam_lean"], n)
        cr, cp = lean_to_roll_pitch(cam)
        cam_roll, cam_pitch = np.degrees(cr), np.degrees(cp)
    ok = (np.isfinite(shown_roll) & np.isfinite(shown_pitch)
          & np.isfinite(req_roll) & np.isfinite(req_pitch))
    if ok.any():
        mean_off = (float(np.mean((shown_roll - req_roll)[ok])),
                    float(np.mean((shown_pitch - req_pitch)[ok])))
    else:
        mean_off = (float("nan"), float("nan"))
    return {"n": n, "req": req, "req_up_cam": req_up_cam, "req_roll": req_roll,
            "req_pitch": req_pitch, "shown_up": shown_up, "shown_roll": shown_roll,
            "shown_pitch": shown_pitch, "bad": bad, "cam_roll": cam_roll,
            "cam_pitch": cam_pitch, "mean_offset": mean_off,
            "range_r": _value_ranges([req_roll, shown_roll] + ([cam_roll] if cam_roll is not None else [])),
            "range_p": _value_ranges([req_pitch, shown_pitch] + ([cam_pitch] if cam_pitch is not None else [])),
            "pos": np.asarray(spec["commanded_path"], dtype=np.float64)}


def _strip_base(ctx: dict, W: int, strip_h: int, H: int, s: float, fs: float, fs_small: float, th: int) -> np.ndarray:
    import cv2
    strip = np.full((strip_h, W, 3), 22, dtype=np.uint8)
    pad = int(round(10 * s))
    base_y = int(round(26 * s))
    x = pad
    sample = int(round(28 * s))
    for name, color, dashed in (("required", CYAN, False), ("shown", ORANGE, True),
                                ("camera motion", GREY, False)):
        if name == "camera motion" and ctx["cam_roll"] is None:
            continue
        y = base_y - int(round(5 * s))
        if dashed:
            _dashed_polyline(strip, [(x, y), (x + sample, y)], color, max(1, th - 1),
                             max(3, 5 * s), max(2, 4 * s))
        else:
            cv2.line(strip, (x, y), (x + sample, y), color, max(1, th), cv2.LINE_AA)
        x += sample + int(round(6 * s))
        _text(strip, name, (x, base_y), fs, color, th)
        x += _tsize(name, fs, th)[0] + int(round(18 * s))
    lm = int(round(100 * s))
    rm = int(round(18 * s))
    top = int(round(40 * s))
    bottom = strip_h - int(round(10 * s))
    gap = int(round(10 * s))
    row_h = (bottom - top - gap) / 2.0
    x0, x1 = lm, W - rm
    rows = [("roll", ctx["req_roll"], ctx["shown_roll"], ctx["cam_roll"], ctx["range_r"],
             top + row_h / 2.0),
            ("pitch", ctx["req_pitch"], ctx["shown_pitch"], ctx["cam_pitch"], ctx["range_p"],
             top + row_h + gap + row_h / 2.0)]
    ctx["strip_rows"] = []
    for name, rq, sh, cm, rng, yc in rows:
        half = row_h / 2.0 - int(round(4 * s))
        _text(strip, name, (pad, int(yc - 2 * s)), fs, WHITE, th)
        _text(strip, f"+/-{rng:.0f} deg", (pad, int(yc + 16 * s)), fs_small, (200, 200, 200), max(1, th - 1))
        cv2.line(strip, (x0, int(yc)), (x1, int(yc)), (65, 65, 65), 1, cv2.LINE_AA)
        if cm is not None:
            _draw_series(strip, cm, x0, x1, yc, half, rng, GREY, max(1, th - 1))
        _draw_series(strip, rq, x0, x1, yc, half, rng, CYAN, max(2, th + 1))
        _draw_series(strip, sh, x0, x1, yc, half, rng, ORANGE, max(2, th + 1),
                     dashed=True, dash=7 * s, gap=5 * s)
        ctx["strip_rows"].append({"yc": yc, "half": half, "rng": rng, "req": rq,
                                  "shown": sh, "cam": cm})
    ctx["strip_x"] = (x0, x1)
    return strip


def _canvas_frame(frame: np.ndarray, i: int, spec: dict, ctx: dict, strip: np.ndarray,
                  layout: dict) -> np.ndarray:
    import cv2
    W, H = layout["W"], layout["H"]
    s, fs, th = layout["s"], layout["fs"], layout["th"]
    line_th = layout["line_th"]
    canvas = np.empty((layout["Hc"], W, 3), dtype=np.uint8)
    canvas[:H] = frame
    canvas[H:] = strip

    # horizon lines first; panel backings darken them like glass
    n = ctx["n"]
    k = min(i, n - 1)
    up_req = ctx["req_up_cam"][k]
    if np.isfinite(up_req).all():
        seg = horizon_endpoints(up_req, spec["focal"], W, H)
        if seg is not None:
            p0, p1 = [(int(round(x)), int(round(y))) for x, y in seg]
            cv2.line(canvas, p0, p1, (10, 10, 10), line_th + 2, cv2.LINE_AA)
            cv2.line(canvas, p0, p1, CYAN, line_th, cv2.LINE_AA)
    up_sh = ctx["shown_up"][k]
    if np.isfinite(up_sh).all():
        seg = horizon_endpoints(up_sh, spec["focal"], W, H)
        if seg is not None:
            pts = [(float(x), float(y)) for x, y in seg]
            dash, gap = 14 * s, 9 * s
            if ctx["bad"][k]:
                col = tuple(int(c * 0.35) for c in ORANGE)
                _dashed_polyline(canvas, pts, col, max(1, line_th - 1), dash, gap)
            else:
                _dashed_polyline(canvas, pts, (10, 10, 10), line_th + 2, dash, gap)
                _dashed_polyline(canvas, pts, ORANGE, line_th, dash, gap)
    for rect in layout["panel_rects"]:
        _darken(canvas, *rect)

    # info panel text (top-left)
    ip = layout["info"]
    yy = ip["y"] + ip["pad"]
    for txt, fsz, color, tth in ip["lines"]:
        h = _tsize(txt, fsz, tth)[1]
        _text(canvas, txt, (ip["x"] + ip["pad"], yy + h), fsz, color, tth)
        yy += int(round(h * 1.35))

    # gauge (top-right)
    gp = layout["gauge"]
    gx, gy = gp["x"], gp["y"]
    hh = gp["h_text"]
    _text(canvas, "tilt gauge (deg)", (gx + gp["pad"], gy + gp["pad"] + gp["h_head"]),
          fs, WHITE, th)
    y = gy + gp["pad"] + gp["h_head"] + gp["gap1"]
    _text(canvas, "req", (gx + gp["col_req"], y + hh), fs, CYAN, th)
    _text(canvas, "shown", (gx + gp["col_shown"], y + hh), fs, ORANGE, th)
    rows_top = y + hh + gp["gap2"]
    for axis, key, rng, j in (("roll", "r", ctx["range_r"], 0),
                              ("pitch", "p", ctx["range_p"], 1)):
        yc = rows_top + gp["row_h"] * (j + 0.5)
        rq = ctx["req_roll"][k] if key == "r" else ctx["req_pitch"][k]
        sh = ctx["shown_roll"][k] if key == "r" else ctx["shown_pitch"][k]
        base = int(round(yc + hh / 2))
        _text(canvas, axis, (gx + gp["pad"], base), fs, WHITE, th)
        bx0, bx1 = gx + gp["bar_x0"], gx + gp["bar_x1"]
        cv2.line(canvas, (bx0, int(yc)), (bx1, int(yc)), (120, 120, 120), 1, cv2.LINE_AA)
        xc = (bx0 + bx1) // 2
        cv2.line(canvas, (xc, int(yc - 6 * s)), (xc, int(yc + 6 * s)), (120, 120, 120), 1,
                 cv2.LINE_AA)
        if np.isfinite(rq):
            xr = xc + int(round(np.clip(rq / rng, -1, 1) * (bx1 - bx0) / 2))
            cv2.line(canvas, (xr, int(yc - 9 * s)), (xr, int(yc + 9 * s)), CYAN,
                     max(2, line_th - 1), cv2.LINE_AA)
        if np.isfinite(sh):
            xs = xc + int(round(np.clip(sh / rng, -1, 1) * (bx1 - bx0) / 2))
            cv2.circle(canvas, (xs, int(yc)), max(3, int(round(4 * s))), ORANGE, -1,
                       cv2.LINE_AA)
        _text(canvas, f"{rq:+.1f}" if np.isfinite(rq) else "n/a",
              (gx + gp["col_req"], base), fs, CYAN, th)
        _text(canvas, f"{sh:+.1f}" if np.isfinite(sh) else "n/a",
              (gx + gp["col_shown"], base), fs, ORANGE, th)
    mr, mp = ctx["mean_offset"]
    off = (f"mean offset: roll {mr:+.1f} deg, pitch {mp:+.1f} deg"
           if np.isfinite(mr) and np.isfinite(mp) else "mean offset: n/a")
    _text(canvas, off, (gx + gp["pad"], int(rows_top + 2 * gp["row_h"] + gp["gap3"] + hh)),
          fs, WHITE, th)

    # commanded path map (bottom-left)
    mp_ = layout["map"]
    _text(canvas, "commanded path",
          (mp_["x"] + mp_["pad"], mp_["y"] + mp_["pad"] + mp_["h_head"]),
          mp_["title_fs"], WHITE, mp_["title_th"])
    pos = ctx["pos"]
    bx0, by0 = mp_["x"] + mp_["pad"], mp_["y"] + mp_["pad"] + mp_["h_head"] + mp_["h_gap"]
    bw, bh = mp_["w"] - 2 * mp_["pad"], mp_["h"] - mp_["pad"] * 2 - mp_["h_head"] - mp_["h_gap"]
    if len(pos) and np.isfinite(pos[:, :2]).any():
        xy = pos[:, :2]
        fin = np.isfinite(xy).all(axis=1)
        lo, hi = xy[fin].min(axis=0), xy[fin].max(axis=0)
        span = np.maximum(hi - lo, 1e-6)
        sc = min((bw - 2 * mp_["m"]) / span[0], (bh - 2 * mp_["m"]) / span[1])
        mid = (lo + hi) / 2.0
        px = bx0 + bw / 2.0 + (xy[:, 0] - mid[0]) * sc
        py = by0 + bh / 2.0 - (xy[:, 1] - mid[1]) * sc
        pts = np.column_stack([px, py])[fin]
        if len(pts) > 1:
            cv2.polylines(canvas, [np.round(pts).astype(np.int32)], False, (210, 210, 210),
                          max(1, int(round(1.5 * s))), cv2.LINE_AA)
        j = min(k, len(pos) - 1)
        if np.isfinite(px[j]) and np.isfinite(py[j]):
            cv2.circle(canvas, (int(round(px[j])), int(round(py[j]))),
                       max(3, int(round(4.5 * s))), (20, 20, 20), -1, cv2.LINE_AA)
            cv2.circle(canvas, (int(round(px[j])), int(round(py[j]))),
                       max(2, int(round(3.5 * s))), WHITE, -1, cv2.LINE_AA)

    # bottom-right focal text and uncertain badge
    fp = layout["focal"]
    _text(canvas, fp["text"], (fp["x"], fp["y"]), layout["fs_small"], (215, 215, 215),
          max(1, th - 1))
    if ctx["bad"][k]:
        _darken(canvas, *layout["unc_rect"])
        bp = layout["unc"]
        _text(canvas, "reading uncertain", (bp["x"], bp["y"]), fs, WHITE, th)

    # strip cursor and current markers
    x0, x1 = ctx["strip_x"]
    xc = int(round(x0 + (x1 - x0) * (k / max(n - 1, 1))))
    cv2.line(canvas, (xc, H + int(round(36 * s))), (xc, layout["Hc"] - int(round(8 * s))),
             WHITE, max(1, th), cv2.LINE_AA)
    for row in ctx["strip_rows"]:
        for vals, color, rad in ((row["req"], CYAN, 3), (row["shown"], ORANGE, 3),
                                 (row["cam"], GREY, 2)):
            if vals is None:
                continue
            v = vals[k]
            if np.isfinite(v):
                yv = H + row["yc"] - np.clip(v / row["rng"], -1, 1) * row["half"]
                cv2.circle(canvas, (xc, int(round(yv))), max(2, int(round(rad * s))),
                           color, -1, cv2.LINE_AA)
    return canvas


def _wrap_text(txt: str, fs: float, th: int, maxw: float) -> list[str]:
    """Wrap a label at ' | ' (or spaces) so each line fits within maxw pixels."""
    if _tsize(txt, fs, th)[0] <= maxw:
        return [txt]
    sep = " | " if " | " in txt else " "
    parts = txt.split(sep)
    lines: list[str] = []
    cur = ""
    for part in parts:
        cand = part if not cur else cur + sep + part
        if not cur or _tsize(cand, fs, th)[0] <= maxw:
            cur = cand
        else:
            lines.append(cur)
            cur = part
    if cur:
        lines.append(cur)
    out: list[str] = []
    for ln in lines:
        if _tsize(ln, fs, th)[0] <= maxw:
            out.append(ln)
        else:
            sub = ln.split(" ")
            c = ""
            for part in sub:
                cand = part if not c else c + " " + part
                if not c or _tsize(cand, fs, th)[0] <= maxw:
                    c = cand
                else:
                    out.append(c)
                    c = part
            if c:
                out.append(c)
    return out or [txt]


def _layout(spec: dict, W: int, H: int, ctx: dict) -> dict:
    import cv2
    s = W / 864.0
    fs = 0.66 * s
    fs_title = 0.72 * s
    fs_small = 0.58 * s
    th = max(1, int(round(1.2 * s)))
    line_th = max(2, int(round(2.6 * s)))
    pad = int(round(10 * s))
    strip_h = int(round(220 * s))
    strip_h += strip_h % 2
    Hc = H + strip_h

    # gauge panel top-right first, so the info panel can stay clear of it
    gpad = pad
    bar_w = int(round(110 * s))
    gap1 = int(round(10 * s))
    gap2 = int(round(10 * s))
    gap3 = int(round(10 * s))
    h_gap = int(round(8 * s))
    row_h = int(round(30 * s))
    head_h = _tsize("tilt gauge (deg)", fs, th)[1]
    hh = _tsize("req", fs, th)[1]
    col_req = gpad + int(round(52 * s)) + bar_w + int(round(16 * s))
    col_shown = col_req + int(round(70 * s))
    shown_w = _tsize("+00.0", fs, th)[0]
    off_text = "mean offset: roll +00.0 deg, pitch +00.0 deg"
    gw = max(col_shown + shown_w + gpad,
             _tsize(off_text, fs, th)[0] + 2 * gpad)
    gh = gpad * 2 + head_h + gap1 + hh + gap2 + 2 * row_h + gap3 + hh
    gauge = {"x": W - pad - gw, "y": pad, "w": gw, "h": gh, "pad": gpad,
             "h_head": head_h, "h_text": hh, "gap1": gap1, "gap2": gap2, "gap3": gap3,
             "row_h": row_h,
             "bar_x0": gpad + int(round(52 * s)), "bar_x1": gpad + int(round(52 * s)) + bar_w,
             "col_req": col_req, "col_shown": col_shown}

    labels = spec.get("labels", {})
    raw_lines = [(labels.get("title", ""), fs_title, WHITE, th)]
    for g in spec.get("gains", []):
        raw_lines.append((gain_line(g["name"], float(g["value"])), fs, WHITE, th))
    if spec.get("result"):
        res = spec["result"]
        color = GREEN if res.startswith("fits") else (
            SALMON if res.startswith("doesn't fit") else WHITE)
        raw_lines.append((res, fs_title, color, th))
    if labels.get("note"):
        raw_lines.append((labels["note"], fs, WHITE, th))
    for extra in labels.get("extra", []):
        if extra:
            raw_lines.append((extra, fs, WHITE, th))
    if labels.get("still"):
        raw_lines.append(("still picture", fs, WHITE, th))
    raw_lines = [ln for ln in raw_lines if ln[0]]
    max_text_w = max(120.0, gauge["x"] - pad - int(round(10 * s)) - pad)
    lines = []
    for txt, f, color, tth in raw_lines:
        for part in _wrap_text(txt, f, tth, max_text_w):
            lines.append((part, f, color, tth))
    max_w = max(_tsize(t, f, tt)[0] for t, f, _, tt in lines)
    line_hs = [int(round(_tsize(t, f, tt)[1] * 1.35)) for t, f, _, tt in lines]
    info_h = pad * 2 + sum(line_hs)
    info = {"x": pad, "y": pad, "w": max_w + 2 * pad + int(round(8 * s)), "h": info_h,
            "pad": pad, "lines": lines}

    # map panel bottom-left, about 60 % of its earlier size and below the usual horizon
    mpad = int(round(8 * s))
    map_ft = fs_small
    map_tt = max(1, th - 1)
    mtw, mth = _tsize("commanded path", map_ft, map_tt)
    map_w = max(int(round(112 * s)), mtw + 2 * mpad)
    map_h = int(round(118 * s))
    map_panel = {"x": pad, "y": H - pad - map_h, "w": map_w, "h": map_h, "pad": mpad,
                 "h_head": mth, "h_gap": int(round(4 * s)), "m": int(round(7 * s)),
                 "title_fs": map_ft, "title_th": map_tt}

    # focal text bottom-right (dark backing)
    focal_txt = f"f = {spec['focal']:g} px"
    fw, fh = _tsize(focal_txt, fs_small, max(1, th - 1))
    fx1 = W - pad
    fy1 = H - pad
    fx0 = fx1 - fw - int(round(10 * s))
    fy0 = fy1 - fh - int(round(10 * s))
    focal = {"x": fx0 + int(round(5 * s)), "y": fy1 - int(round(5 * s)), "text": focal_txt}

    # uncertain badge above focal
    uw, uh = _tsize("reading uncertain", fs, th)
    ux1 = W - pad
    uy1 = fy0 - int(round(6 * s))
    ux0 = ux1 - uw - int(round(14 * s))
    uy0 = uy1 - uh - int(round(12 * s))
    unc = {"x": ux0 + int(round(7 * s)), "y": uy1 - int(round(6 * s))}

    panel_rects = [
        (info["x"], info["y"], info["x"] + info["w"], info["y"] + info["h"]),
        (gauge["x"], gauge["y"], gauge["x"] + gauge["w"], gauge["y"] + gauge["h"]),
        (map_panel["x"], map_panel["y"], map_panel["x"] + map_panel["w"],
         map_panel["y"] + map_panel["h"]),
        (fx0, fy0, fx1, fy1),
    ]
    return {"W": W, "H": H, "Hc": Hc, "strip_h": strip_h, "s": s, "fs": fs, "fs_small": fs_small,
            "th": th, "line_th": line_th, "info": info, "gauge": gauge, "map": map_panel,
            "focal": focal, "unc": unc, "unc_rect": (ux0, uy0, ux1, uy1),
            "panel_rects": panel_rects}


def render_clip(spec: dict, out_path: Path | None, half_path: Path | None = None,
                stills: tuple[int, ...] = (), stills_dir: Path | None = None) -> int:
    """Render one spec to MP4 (picture + strip) and optionally half-speed copy and stills."""
    import cv2
    video = Path(spec["video"])
    W, H = int(spec["width"]), int(spec["height"])
    assert W % 2 == 0 and H % 2 == 0, (W, H)
    cap = cv2.VideoCapture(str(video))
    n_video = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    src_fps = float(spec.get("source_fps", 16.0))
    if abs(src_fps - 16.0) < 1e-9:
        n = n_video if n_video > 0 else len(spec["required_lean"])
    else:
        n = int(round((n_video - 1) * 16.0 / src_fps)) + 1
    ctx = _prepare(spec, n)
    layout = _layout(spec, W, H, ctx)
    strip = _strip_base(ctx, W, layout["strip_h"], H, layout["s"], layout["fs"], layout["fs_small"], layout["th"])

    proc = None
    if out_path is not None:
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
               "-s", f"{W}x{layout['Hc']}", "-r", "16", "-i", "-",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
               "-pix_fmt", "yuv420p", "-threads", "4", "-movflags", "+faststart",
               str(out_path)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    if stills_dir is not None:
        Path(stills_dir).mkdir(parents=True, exist_ok=True)
    wrote = 0
    next_src = 0
    frame = None
    ok = False
    for i in range(n):
        if abs(src_fps - 16.0) < 1e-9:
            ok, frame = cap.read()
        else:
            want = int(round(i * src_fps / 16.0))
            while next_src <= want:
                ok, frame = cap.read()
                next_src += 1
                if not ok:
                    break
        if not ok:
            break
        if frame.shape[1] != W or frame.shape[0] != H:
            frame = cv2.resize(frame, (W, H), interpolation=cv2.INTER_AREA)
        canvas = _canvas_frame(frame, i, spec, ctx, strip, layout)
        if proc is not None:
            proc.stdin.write(canvas.tobytes())
        if stills_dir is not None and i in stills:
            name = Path(out_path).stem if out_path is not None else video.stem
            cv2.imwrite(str(Path(stills_dir) / f"{name}_f{i:03d}.png"), canvas)
        wrote += 1
    cap.release()
    if proc is not None:
        proc.stdin.close()
        err = proc.stderr.read().decode(errors="replace")
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed ({rc}) for {out_path}: {err}")
        if half_path is not None:
            half_path = Path(half_path)
            half_path.parent.mkdir(parents=True, exist_ok=True)
            cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(out_path),
                   "-vf", "setpts=2.0*PTS", "-r", "16", "-c:v", "libx264",
                   "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                   "-threads", "4", "-movflags", "+faststart", str(half_path)]
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"ffmpeg half-speed failed for {out_path}: {res.stderr}")
    return wrote


def render_pair(entry: dict, out_path: Path, half_path: Path | None = None) -> int:
    """Side-by-side video of SolarWM and SANA-WM on the same T12 path."""
    import tempfile
    path = entry["path"]
    tag_sw = entry.get("tag_solarwm", "t12f_own_s42")
    tag_sana = entry.get("tag_sana", "t12f_sana_s42")
    subdir = out_path.parent
    subdir.mkdir(parents=True, exist_ok=True)
    specs = []
    for model, tag in (("solarwm", tag_sw), ("sana", tag_sana)):
        specs.append({"source": "t12", "model": model, "tag": tag,
                      "clip": f"{path}__S1", "path": path, "row": entry.get("row"),
                      "note": entry.get("note", "clean path, T12")})
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        parts = []
        frames = []
        for k, e in enumerate(specs):
            sp = build_spec(e)
            dst = td / f"part{k}.mp4"
            frames.append(render_clip(sp, dst, None))
            parts.append(dst)
        fc = ("[0:v]scale=-2:700[a];[1:v]scale=-2:700[b];[a][b]hstack=inputs=2[out]")
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(parts[0]), "-i", str(parts[1]),
               "-filter_complex", fc, "-map", "[out]", "-c:v", "libx264",
               "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
               "-threads", "4", "-movflags", "+faststart", str(out_path)]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"side-by-side failed: {res.stderr}")
    if half_path is not None:
        half_path = Path(half_path)
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(out_path),
               "-vf", "setpts=2.0*PTS", "-r", "16", "-c:v", "libx264",
               "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-threads", "4", "-movflags", "+faststart", str(half_path)]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"pair half-speed failed: {res.stderr}")
    return min(frames) if frames else 0


# ------------------------------------------------------------------ paper stills
def write_paper_stills(out_dir: Path) -> list[Path]:
    """Four print stills: s_10 correct/level/mirrored and s_20 draw 0, at max |required roll|."""
    import cv2
    jobs = [("main_s_10_A_flatness_g0", "viz_correct.png"),
            ("main_s_10_B_level_g0", "viz_level.png"),
            ("main_s_10_C_mirrored_roll_g0", "viz_mirrored.png"),
            ("main_s_20_A_flatness_g0", "viz_s20.png")]
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for clip, fname in jobs:
        spec = build_spec({"source": "h04", "clip": clip})
        ctx = _prepare(spec, len(spec["required_lean"]))
        roll_abs = np.where(np.isfinite(ctx["req_roll"]), np.abs(ctx["req_roll"]), -1.0)
        k = int(np.argmax(roll_abs))            # first index on a tie
        cap = cv2.VideoCapture(str(spec["video"]))
        frame = None
        for _ in range(k + 1):
            ok, frame = cap.read()
            if not ok:
                break
        cap.release()
        if frame is None:
            raise RuntimeError(f"cannot read frame {k} of {spec['video']}")
        W, H = frame.shape[1], frame.shape[0]
        s = W / 864.0
        line_th = max(4, int(round(4 * s)))
        img = frame.copy()
        for up, color, dashed in ((ctx["req_up_cam"][k], CYAN, False),
                                  (ctx["shown_up"][k], ORANGE, True)):
            if not np.isfinite(up).all():
                continue
            seg = horizon_endpoints(up, spec["focal"], W, H)
            if seg is None:
                continue
            pts = [(float(x), float(y)) for x, y in seg]
            if dashed:
                _dashed_polyline(img, pts, (10, 10, 10), line_th + 2, 16 * s, 10 * s)
                _dashed_polyline(img, pts, color, line_th, 16 * s, 10 * s)
            else:
                p0, p1 = [(int(round(x)), int(round(y))) for x, y in pts]
                cv2.line(img, p0, p1, (10, 10, 10), line_th + 2, cv2.LINE_AA)
                cv2.line(img, p0, p1, color, line_th, cv2.LINE_AA)
        fs = 1.55 * s
        th = max(2, int(round(2.4 * s)))
        t1 = f"required roll {ctx['req_roll'][k]:+.1f} deg"
        t2 = f"shown roll {ctx['shown_roll'][k]:+.1f} deg"
        w1, h1 = _tsize(t1, fs, th)
        w2, h2 = _tsize(t2, fs, th)
        pad = int(round(10 * s))
        gap = int(round(8 * s))
        mx = int(round(14 * s))
        bw = max(w1, w2) + 2 * pad
        bh = h1 + h2 + gap + 2 * pad
        _darken(img, mx, mx, mx + bw, mx + bh, alpha=0.62)
        _text(img, t1, (mx + pad, mx + pad + h1), fs, CYAN, th)
        _text(img, t2, (mx + pad, mx + pad + h1 + gap + h2), fs, ORANGE, th)
        path = out_dir / fname
        cv2.imwrite(str(path), img)
        written.append(path)
        print(f"{path}  frame {k}  required roll {ctx['req_roll'][k]:+.1f}  "
              f"shown roll {ctx['shown_roll'][k]:+.1f}")
    return written


# ------------------------------------------------------------------ config selection
def _is_t01(entry: dict) -> bool:
    return entry["source"] == "t01"


def select_rows() -> list[dict]:
    """Rows 1-5 of configs/viz_clips.yaml by the Step 8c rules."""
    entries = []
    # row 2: the fixed mistake list written by step 1 before anyone watched
    viz_path = ROOT / "results/t10/viz_list.json"
    if viz_path.exists():
        viz = json.loads(viz_path.read_text())
        for c in viz.get("clips", []):
            note = "development, own mistake" if c.get("reason") == "own_mistake" \
                else "development, s_20 always added"
            title = "suspected own mistake" if c.get("reason") == "own_mistake" \
                else "same path, third draw (not counted)"
            entries.append({"row": 2, "group": "2_suspected_own_mistakes",
                            "name": f"own_mistake_{c['clip_id']}", "source": c["set"],
                            "clip": c["clip_id"], "path": c["path"],
                            "arm": "A_flatness", "draw": int(c["tag"][1:]),
                            "note": note, "title": title})
    # row 1: H04 s_10 draw 0, three arms
    for arm, name, label in (("A_flatness", "correct", "correct flight"),
                             ("B_level", "level", "level flight"),
                             ("C_mirrored_roll", "mirrored", "mirrored roll")):
        entries.append({"row": 1, "group": "1_correct_level_mirrored",
                        "name": f"h04_s_10_{name}", "source": "h04",
                        "clip": f"main_s_10_{arm}_g0", "path": "s_10", "arm": arm,
                        "draw": 0, "title": f"s_10 {label}"})

    # row 3: one typical clip per model = gain closest to the model median
    sc = list(_h04_scores().values())
    h04_a = [r for r in sc if r["arm"] == "A_flatness" and r["eligible"] == "True"]
    med = float(np.median([float(r["reader_gain"]) for r in h04_a]))
    best = sorted(h04_a, key=lambda r: (abs(float(r["reader_gain"]) - med),
                                        h04_token(r["path"]), int(r["draw"]), r["clip"]))[0]
    entries.append({"row": 3, "group": "3_typical", "name": f"typical_h04_{h04_token(best['path'])}",
                    "source": "h04", "clip": best["clip"], "path": h04_token(best["path"]),
                    "arm": best["arm"], "draw": int(best["draw"]),
                    "title": "typical SolarWM (H04 correct)"})
    tg_map = _t01_table("tilt_gain")
    sm = _t01_table("second_method")
    for model, slug in (("sana", "sana"), ("solarwm", "solarwm")):
        rows = [r for r in tg_map.values() if r["model"] == model and r["eligible"] == "True"]
        med = float(np.median([float(r["gain"]) for r in rows]))
        best = sorted(rows, key=lambda r: (abs(float(r["gain"]) - med), r["path"],
                                           int(r["tag"][1:]), r["clip_id"]))[0]
        entries.append({"row": 3, "group": "3_typical",
                        "name": f"typical_t01_{slug}_{best['path']}",
                        "source": "t01", "model": model, "tag": best["tag"],
                        "clip": best["clip_id"], "path": best["path"],
                        "title": f"typical {model} (T01)", "note": "faulty command"})

    # row 3, T12 addition: one typical clean clip per model, closest to the model median
    t12_rows = list(_t12_table().values())
    for model, slug in (("solarwm", "solarwm"), ("sana", "sana")):
        rows = [r for r in t12_rows if r["model"] == model
                and r["eligible"] == "True" and r["still"] == "False"]
        med = float(np.median([float(r["reader_gain"]) for r in rows]))
        best = sorted(rows, key=lambda r: (abs(float(r["reader_gain"]) - med),
                                           r["path"], r["tag"], r["clip_id"]))[0]
        entries.append({"row": 3, "group": "3_typical",
                        "name": f"typical_t12_{slug}_{best['path']}",
                        "source": "t12", "model": model, "tag": best["tag"],
                        "clip": best["clip_id"], "path": best["path"],
                        "title": f"typical {model} (T12 clean path)",
                        "note": "clean path, T12"})

    # row 6: first path by name delivered by both models and not still, seed 42
    both = []
    t12_by = {(r["model"], r["tag"], r["path"]): r for r in _t12_table().values()}
    for path in sorted({r["path"] for r in _t12_table().values()}):
        sw = t12_by.get(("solarwm", "t12f_own_s42", path))
        sa = t12_by.get(("sana", "t12f_sana_s42", path))
        if sw is not None and sa is not None and sw["delivered"] == "True" \
                and sa["delivered"] == "True" and sw["still"] == "False" \
                and sa["still"] == "False":
            both.append(path)
    if both:
        path = both[0]
        entries.append({"row": 6, "group": "6_same_path",
                        "name": f"same_path_{path}_side_by_side",
                        "source": "t12_pair", "path": path,
                        "tag_solarwm": "t12f_own_s42", "tag_sana": "t12f_sana_s42",
                        "title": "side by side"})
        for model, tag, slug in (("solarwm", "t12f_own_s42", "solarwm"),
                                 ("sana", "t12f_sana_s42", "sana")):
            entries.append({"row": 6, "group": "6_same_path",
                            "name": f"same_path_{path}_{slug}",
                            "source": "t12", "model": model, "tag": tag,
                            "clip": f"{path}__S1", "path": path,
                            "title": "same path"})

    # row 4: H04 correct eligible outside 0.5-1.5 and wrong eligible inside, up to 3 each
    outside = [r for r in sc if r["arm"] == "A_flatness" and r["eligible"] == "True"
               and not (BAND[0] <= float(r["reader_gain"]) <= BAND[1])]
    wrong_in = [r for r in sc if r["arm"] in ("B_level", "C_mirrored_roll")
                and r["eligible"] == "True"
                and BAND[0] <= float(r["reader_gain"]) <= BAND[1]]
    for tag_, rows in (("rejected_correct", outside), ("accepted_wrong", wrong_in)):
        rows = sorted(rows, key=lambda r: (h04_token(r["path"]), int(r["draw"]), r["clip"]))
        for r in rows[:3]:
            tok = h04_token(r["path"])
            entries.append({"row": 4, "group": "4_where_check_fails",
                            "name": f"{tag_}_{r['clip']}",
                            "source": "h04", "clip": r["clip"], "path": tok,
                            "arm": r["arm"], "draw": int(r["draw"]),
                            "title": "where the check fails"})

    # row 5: T01, 2 clips with the largest reader vs camera-motion gain difference per model
    common = []
    for key, r in tg_map.items():
        s = sm.get(key)
        if s is not None and r["eligible"] == "True" and s["eligible"] == "True" \
                and r["in_envelope"] == "True" and s["in_envelope"] == "True":
            common.append((key, r, s))
    for model in ("sana", "solarwm"):
        rows = [(k, r, s) for k, r, s in common if r["model"] == model]
        rows.sort(key=lambda x: (-abs(float(x[1]["gain"]) - float(x[2]["gain"])),
                                 x[1]["path"], int(x[1]["tag"][1:]), x[1]["clip_id"]))
        for k, r, s in rows[:2]:
            entries.append({"row": 5, "group": "5_methods_disagree",
                            "name": f"disagree_{model}_{r['path']}_{r['tag']}_{r['clip_id'][-2:]}",
                            "source": "t01", "model": r["model"], "tag": r["tag"],
                            "clip": r["clip_id"], "path": r["path"],
                            "title": "the two methods disagree"})
    # row 8: one caught, one accepted, every miss up to 3 (primary rule, left-out excluded)
    held_path = ROOT / "results/t6/heldout_clip_scores.csv"
    if held_path.exists():
        table = _heldout_table()
        elig = [r for r in table.values() if r["eligible"] == "True"]
        accepted = sorted([r for r in elig if r["condition"] == "feasible"
                           and r["rule_A_accept"] == "True"], key=lambda r: r["clip_id"])
        caught = sorted([r for r in elig if r["condition"] != "feasible"
                         and r["rule_A_accept"] == "False"], key=lambda r: r["clip_id"])
        misses = sorted([r for r in elig if r["condition"] != "feasible"
                         and r["rule_A_accept"] == "True"
                         and r["mirrored_left_out"] != "True"], key=lambda r: r["clip_id"])
        picks = []
        if caught:
            picks.append(("caught", caught[0]))
        if accepted:
            picks.append(("accepted", accepted[0]))
        for r in misses[:3]:
            picks.append(("miss", r))
        plain = {"feasible": "right tilt", "tilt_removed": "tilt removed",
                 "mirrored_roll": "roll mirrored", "tilt_scaled": "tilt wrong size",
                 "partial": "tilt wrong for part of the clip",
                 "thrust_limit": "thrust over the limit"}
        for kind, r in picks:
            title = {"caught": "caught by the clip rule", "accepted": "accepted by the clip rule",
                     "miss": "missed by the clip rule"}[kind]
            entries.append({"row": 8, "group": "8_held_out",
                            "name": f"heldout_{kind}_{r['clip_id']}",
                            "source": "heldout", "clip": r["clip_id"],
                            "path": r["clip_id"], "title": title,
                            "note": f"{plain.get(r['condition'], r['condition'])}, whole clip"})
    entries.sort(key=lambda e: e["row"])
    return entries


def write_config(entries: list[dict], path: Path) -> None:
    groups = {
        "1_correct_level_mirrored": "One correct flight, then the same path flown level and with mirrored roll.",
        "2_suspected_own_mistakes": "Flights the models got wrong by themselves (development clips).",
        "3_typical": "A typical clip for each model: the gain closest to that model's median.",
        "4_where_check_fails": "Clips where the check gives the wrong answer: correct clips it rejects and wrong clips it accepts.",
        "5_methods_disagree": "Clips where the reader and camera motion give the most different gains.",
        "6_same_path": "SANA-WM and SolarWM on the same clean T12 path.",
        "7_t12_own_mistakes": "No own mistakes were found in the clean test.",
        "8_held_out": "Held-out simulated flights.",
    }
    out = {"groups": groups, "entries": entries}
    path.write_text(yaml.safe_dump(out, sort_keys=False, width=100))


# ------------------------------------------------------------------ command line
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=str(ROOT / "configs/viz_clips.yaml"))
    ap.add_argument("--out-root", default=str(ROOT / "data/viz"))
    ap.add_argument("--only", default="", help="comma-separated names to render")
    ap.add_argument("--rows", default="", help="comma-separated row numbers to render")
    ap.add_argument("--no-half", action="store_true")
    ap.add_argument("--stills", default="", help="comma-separated frame indices to save as PNG")
    ap.add_argument("--stills-dir", default="")
    ap.add_argument("--write-config", action="store_true",
                    help="build the clip list from the rule and exit")
    ap.add_argument("--paper-stills", action="store_true",
                    help="write the four paper/figures/viz_*.png stills and exit")
    ap.add_argument("--paper-dir", default=str(ROOT / "paper/figures"))
    args = ap.parse_args()

    if args.paper_stills:
        write_paper_stills(Path(args.paper_dir))
        return 0
    if args.write_config:
        write_config(select_rows(), Path(args.config))
        print(f"wrote {args.config}")
        return 0

    cfg = yaml.safe_load(Path(args.config).read_text())
    entries = cfg.get("entries", [])
    only = set(x for x in args.only.split(",") if x)
    rows = set(int(x) for x in args.rows.split(",") if x)
    stills = tuple(int(x) for x in args.stills.split(",") if x)
    stills_dir = Path(args.stills_dir) if args.stills_dir else None
    for entry in entries:
        if only and entry["name"] not in only:
            continue
        if rows and entry["row"] not in rows:
            continue
        out = Path(args.out_root) / entry["group"] / f"{entry['name']}.mp4"
        half = None if args.no_half else out.with_name(out.stem + "_half.mp4")
        if entry["source"] == "t12_pair":
            n = render_pair(entry, out, half)
        else:
            spec = build_spec(entry)
            n = render_clip(spec, out, half, stills=stills, stills_dir=stills_dir)
        print(f"{entry['group']}/{entry['name']}.mp4  ({n} frames)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
