"""T13: GeoCalib reader on clip levels chosen per job.

One JSON per clip and level under ``/r/t13/read/<job>/`` on ``awmv-t-results``:

    set -a; . ./.env; set +a
    pixi run modal run --detach remote/t13_read.py::main --jobs jobs.json --shards 4
"""
from __future__ import annotations

import json
from pathlib import Path

import modal

from src.remote_common import GEOCALIB_COMMIT

vol = modal.Volume.from_name("awmv-t-results", create_if_missing=True)
n_vol = modal.Volume.from_name("awmv-n-data", create_if_missing=False)

app = modal.App("awmv-t13-read")
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0")
    .pip_install("numpy<2", "scipy", "pandas", "pyyaml", "opencv-python-headless==4.10.0.84",
                 "torch==2.4.1", "torchvision==0.19.1", "matplotlib", "kornia", "gdown",
                 "huggingface_hub", "omegaconf", "poselib")
    .run_commands(f"pip install git+https://github.com/cvg/GeoCalib@{GEOCALIB_COMMIT}")
    .add_local_python_source("src")
)

# GeoCalib batching is not equivalent to one-by-one: lm_optimizer stops on a batch-wide
# early_stop and zeroes the whole batch when one Cholesky fails (tested: 0.1 deg median
# difference, up to 4 deg). The largest safe batch is one image.
A10_USD_PER_HOUR = 1.10
EST_SEC_PER_IMAGE = 0.18
EST_START_S = 15.0


def _match(name: str, keep: list[str]) -> bool:
    return name in keep or name.split("__")[0] in keep


def _split(items: list, shards: int) -> list[list]:
    if shards < 1:
        raise ValueError("shards must be at least 1")
    return [items[k::shards] for k in range(shards) if items[k::shards]]


def _vol_root(name: str) -> Path:
    name = str(name or "r").strip("/").lower()
    return Path("/n-data") if name in ("n", "n-data") else Path("/r")


def _mp4_path(job: dict) -> Path:
    src = Path(str(job.get("src") or job.get("path") or ""))
    base = _vol_root(job.get("src_volume", "r"))
    return base / src if src.suffix.lower() == ".mp4" else base / src / "clip.mp4"


def _mirror_gravity(g_whole, g_mirror):
    """Un-mirror the mirrored-image gravity (negate camera x), average and normalise."""
    import numpy as np

    a = np.asarray(g_whole, dtype=float)
    b = np.asarray(g_mirror, dtype=float).copy()
    b[..., 0] *= -1.0
    v = a + b
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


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
    import numpy as np
    import torch

    gs, us = [], []
    prior = torch.tensor(float(focal), device=device)
    for im in imgs:
        feed = torch.from_numpy(cv2.cvtColor(im, cv2.COLOR_BGR2RGB)).permute(2, 0, 1)
        feed = feed.float().to(device) / 255.0
        with torch.no_grad():
            res = gc.calibrate(feed, camera_model="pinhole", priors={"focal": prior})
        gs.append(res["gravity"].vec3d.detach().cpu().numpy().astype(float).ravel())
        u = res.get("gravity_uncertainty")
        us.append(float(u.detach().cpu().numpy().ravel()[0]) if u is not None else 0.0)
    return np.stack(gs, axis=0).tolist(), us


def _read_level(gc, frames, f_px: float, level: str, inputs: list[str], job: dict,
                crop, device: str) -> dict:
    import time

    t0 = time.time()
    n = len(frames)
    want = set(inputs)
    out: dict = {"frames": n}
    unc: dict = {}
    f_center = f_whole = None
    if "center" in want:
        imgs, f_center = _center_inputs(frames, f_px)
        g, u = _calibrate(gc, imgs, f_center, device)
        out["center"] = g
        unc["center"] = u
    need_whole = "whole" in want or "mirror" in want
    g_whole = u_whole = None
    if need_whole:
        imgs, f_whole = _whole_inputs(frames, f_px)
        g_whole, u_whole = _calibrate(gc, imgs, f_whole, device)
        if "whole" in want:
            out["whole"] = g_whole
            unc["whole"] = u_whole
    if "mirror" in want:
        import numpy as np

        mirror_imgs = [im[:, ::-1].copy() for im in imgs]
        g_m, u_m = _calibrate(gc, mirror_imgs, f_whole, device)
        out["mirror"] = _mirror_gravity(g_whole, g_m).tolist()
        unc["mirror"] = (0.5 * (np.asarray(u_whole) + np.asarray(u_m))).tolist()
    out["unc"] = unc
    h, w = frames[0].shape[:2]
    out["meta"] = {
        "model": job.get("model"), "tag": job.get("tag"),
        "clip_id": job.get("clip_id"), "level": level,
        "f_px": float(f_px), "f_center": f_center, "f_whole": f_whole,
        "crop": list(crop) if crop is not None else None,
        "size_hw": [int(h), int(w)], "inputs": list(inputs),
        "src": str(job.get("src") or job.get("path")),
        "src_volume": str(job.get("src_volume", "r")),
        "seconds": time.time() - t0, "batch": 1,
        "geocalib_commit": GEOCALIB_COMMIT, "camera_model": "pinhole",
    }
    return out


@app.function(image=image, gpu="A10", timeout=4 * 3600,
              volumes={"/r": vol, "/n-data": n_vol}, env={"HF_HOME": "/tmp/hf"})
def read_jobs(jobs: list[dict]) -> dict:
    import time

    import cv2
    import numpy as np
    import torch
    from geocalib import GeoCalib

    from src.depicted.retilt import retilt_frames, retilt_maps, safe_crop

    t_start = time.time()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    gc = GeoCalib(weights="pinhole").to(device)
    n_done = n_skipped = n_missing = 0
    skipped_retilt: list = []
    crops: dict = {}
    for job in jobs:
        model, tag, clip_id = job["model"], job["tag"], job["clip_id"]
        out_dir = Path("/r/t13/read") / job["job"]
        levels = list(job.get("levels") or ["orig"])
        todo = [lv for lv in levels
                if not (out_dir / f"{model}__{tag}__{clip_id}__{lv}.json").exists()]
        n_skipped += len(levels) - len(todo)
        if not todo:
            continue
        mp4 = _mp4_path(job)
        if not mp4.exists():
            n_missing += len(todo)
            print("missing", str(mp4), flush=True)
            continue
        cap = cv2.VideoCapture(str(mp4))
        frames = []
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            frames.append(fr)
        cap.release()
        if not frames:
            raise RuntimeError(f"{clip_id}: no frames in {mp4}")
        frames = np.stack(frames)
        h, w = frames.shape[1:3]
        f_px = float(job["f_px"])
        key = (int(w), int(h), f_px)
        if key not in crops:
            crops[key] = safe_crop(w, h, f_px)
        crop = crops[key]
        inputs = list(job.get("inputs") or ["center", "whole", "mirror"])
        lean_req = job.get("lean_req")
        if lean_req is not None:
            lean_req = np.asarray(lean_req, dtype=float)
            # hover and last-frame rows have no heading; treat them as level
            lean_req = np.where(np.isfinite(lean_req), lean_req, 0.0)
        R_cb = job.get("R_cb")
        if R_cb is not None:
            R_cb = np.asarray(R_cb, dtype=float)
        out_dir.mkdir(parents=True, exist_ok=True)
        for level in todo:
            try:
                if level == "orig":
                    lvl_frames, lvl_crop = frames, None
                elif level == "crop_only":
                    x0, y0, x1, y1 = (int(v) for v in crop)
                    lvl_frames = np.ascontiguousarray(frames[:, y0:y1, x0:x1])
                    lvl_crop = crop
                else:
                    if lean_req is None:
                        raise ValueError(f"{clip_id}: level {level} needs lean_req")
                    M = retilt_maps(lean_req, level, R_cb=R_cb)
                    lvl_frames = retilt_frames(frames, M, f_px, crop)
                    lvl_crop = crop
            except ValueError as e:
                print("skip retilt", clip_id, level, e, flush=True)
                skipped_retilt.append({"clip_id": clip_id, "level": level,
                                       "reason": str(e)})
                continue
            rec = _read_level(gc, lvl_frames, f_px, level, inputs, job, lvl_crop,
                              device)
            out_file = out_dir / f"{model}__{tag}__{clip_id}__{level}.json"
            tmp = out_file.with_name(out_file.name + ".tmp")
            tmp.write_text(json.dumps(rec))
            tmp.replace(out_file)
            n_done += 1
            print(clip_id, level, n_done, flush=True)
        vol.commit()
    return {"n_jobs": len(jobs), "n_levels_done": n_done, "n_levels_skipped": n_skipped,
            "n_levels_missing_source": n_missing, "skipped_retilt": skipped_retilt,
            "seconds": time.time() - t_start,
            "batch": 1, "geocalib_commit": GEOCALIB_COMMIT}


def _estimate(jobs: list[dict]) -> dict:
    level_clips = 0
    images = 0
    for job in jobs:
        levels = list(job.get("levels") or ["orig"])
        inputs = set(job.get("inputs") or ["center", "whole", "mirror"])
        per_frame = (1 if "center" in inputs else 0) \
            + (1 if ("whole" in inputs or "mirror" in inputs) else 0) \
            + (1 if "mirror" in inputs else 0)
        level_clips += len(levels)
        images += len(levels) * 81 * per_frame
    seconds = EST_START_S + images * EST_SEC_PER_IMAGE
    return {"n_jobs": len(jobs), "level_clips": level_clips,
            "frames_per_clip_assumed": 81, "images": images,
            "est_seconds": seconds,
            "est_cost_usd": seconds * A10_USD_PER_HOUR / 3600.0,
            "rate_usd_per_hour": A10_USD_PER_HOUR,
            "est_sec_per_image": EST_SEC_PER_IMAGE}


@app.local_entrypoint()
def main(jobs: str = "", shards: int = 1, dry: bool = False, wait: bool = False):
    if not jobs:
        raise SystemExit("--jobs is required")
    job_list = json.loads(Path(jobs).read_text())
    if dry:
        info = _estimate(job_list)
        info["parts"] = [len(p) for p in _split(job_list, shards)]
        print(json.dumps(info, indent=1))
        return
    calls = [read_jobs.spawn(part) for part in _split(job_list, shards)]
    print(json.dumps({"n_jobs": len(job_list), "shards": shards,
                      "call_ids": [c.object_id for c in calls]}, indent=1))
    if wait:
        print(json.dumps([c.get() for c in calls], indent=1))
