"""T13: MUSIQ on re-tilted clip versions (16 evenly spaced frames per version).

    set -a; . ./.env; set +a
    pixi run modal run --detach remote/t13_vquality.py::main --jobs data/t13/jobs/vquality_dev.json --shards 4
"""
from __future__ import annotations

import json
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
app = modal.App("awmv-t13-vquality")

r_vol = modal.Volume.from_name("awmv-t-results", create_if_missing=True)
n_vol = modal.Volume.from_name("awmv-n-data", create_if_missing=False)
R_DATA = "/r"
N_DATA = "/n-data"
SAMPLE_N = 16
EST_SEC_PER_IMAGE = 0.6
EST_START_S = 15.0
# Modal 4 CPU cores + 8 GiB: about 0.000170 USD/s at standard CPU rates.
USD_PER_SEC = 0.000170

image = (
    modal.Image.from_registry("nvidia/cuda:12.4.1-runtime-ubuntu22.04", add_python="3.10")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install("torch==2.3.0", "torchvision==0.18.0",
                 index_url="https://download.pytorch.org/whl/cu121")
    .pip_install("numpy==1.26.4", "opencv-python-headless==4.10.0.84", "pillow",
                 "pyiqa==0.1.13", "scipy")
    .add_local_python_source("src")
)


def _vol_root(name: str) -> Path:
    name = str(name or "r").strip("/").lower()
    return Path(N_DATA) if name in ("n", "n-data") else Path(R_DATA)


def _mp4_path(job: dict) -> Path:
    src = Path(str(job.get("src") or job.get("path") or ""))
    base = _vol_root(job.get("src_volume", "r"))
    return base / src if src.suffix.lower() == ".mp4" else base / src / "clip.mp4"


def _decode_video(path: Path):
    import cv2

    cap = cv2.VideoCapture(str(path))
    fps = float(cap.get(cv2.CAP_PROP_FPS)) or 16.0
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(fr)
    cap.release()
    return frames, fps


def _tensor(f):
    import numpy as np
    import torch

    return torch.from_numpy(np.ascontiguousarray(f)).permute(2, 0, 1).float().div(255)[None]


def _sample_indices(n: int, k: int = SAMPLE_N) -> list[int]:
    import numpy as np

    if n <= 0:
        return []
    return np.linspace(0, n - 1, min(k, n)).round().astype(int).tolist()


def _split(items: list, shards: int) -> list[list]:
    if shards < 1:
        raise ValueError("shards must be at least 1")
    return [items[k::shards] for k in range(shards) if items[k::shards]]


@app.function(image=image, volumes={R_DATA: r_vol, N_DATA: n_vol}, cpu=4, memory=8192,
              timeout=7200, max_containers=4)
def score_versions(jobs: list[dict]) -> dict:
    import time

    import cv2
    import numpy as np
    import pyiqa
    import torch

    from src.depicted.retilt import retilt_frames, retilt_maps, safe_crop

    dev = "cuda" if torch.cuda.is_available() else "cpu"
    musiq = pyiqa.create_metric("musiq", device=dev)
    t_start = time.time()
    n_done = n_skipped = n_missing = 0
    skipped_retilt = []
    crops = {}
    for job in jobs:
        model, tag, clip_id = job["model"], job["tag"], job["clip_id"]
        out_dir = Path(R_DATA) / "t13" / "quality_v" / str(job.get("job", "dev"))
        levels = list(job.get("levels") or [])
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
        frames, fps = _decode_video(mp4)
        if not frames:
            raise RuntimeError(f"{clip_id}: no frames in {mp4}")
        frames = np.stack(frames)
        h, w = frames.shape[1:3]
        f_px = float(job["f_px"])
        key = (int(w), int(h), f_px)
        if key not in crops:
            crops[key] = safe_crop(w, h, f_px)
        crop = crops[key]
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
            t0 = time.time()
            try:
                if level == "orig":
                    lvl_frames, lvl_crop = frames, None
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
            idx = _sample_indices(len(lvl_frames))
            vals = []
            with torch.no_grad():
                for i in idx:
                    rgb = cv2.cvtColor(lvl_frames[i], cv2.COLOR_BGR2RGB)
                    vals.append(float(musiq(_tensor(rgb).to(dev)).item()))
            rec = {
                "job": job.get("job", "dev"), "model": model, "tag": tag,
                "clip_id": clip_id, "level": level,
                "frames": int(len(lvl_frames)), "fps": fps,
                "sample_n": len(idx), "sample_indices": idx,
                "musiq_values": vals,
                "musiq_med": float(np.median(vals)) if vals else None,
                "musiq_mean": float(np.mean(vals)) if vals else None,
                "f_px": f_px, "crop": list(lvl_crop) if lvl_crop is not None else None,
                "size_hw": [int(lvl_frames.shape[1]), int(lvl_frames.shape[2])],
                "src": str(job.get("src") or job.get("path")),
                "src_volume": str(job.get("src_volume", "r")),
                "seconds": time.time() - t0,
            }
            out_file = out_dir / f"{model}__{tag}__{clip_id}__{level}.json"
            tmp = out_file.with_name(out_file.name + ".tmp")
            tmp.write_text(json.dumps(rec))
            tmp.replace(out_file)
            n_done += 1
            print(clip_id, level, rec["musiq_med"], flush=True)
        r_vol.commit()
    return {"n_jobs": len(jobs), "n_versions_done": n_done,
            "n_versions_skipped": n_skipped, "n_versions_missing_source": n_missing,
            "skipped_retilt": skipped_retilt, "seconds": time.time() - t_start,
            "sample_n": SAMPLE_N}


def _estimate(jobs: list[dict]) -> dict:
    versions = sum(len(list(job.get("levels") or [])) for job in jobs)
    images = versions * SAMPLE_N
    seconds = EST_START_S + images * EST_SEC_PER_IMAGE
    return {"n_jobs": len(jobs), "versions": versions, "images": images,
            "frames_per_version": SAMPLE_N, "est_seconds": seconds,
            "est_cost_usd": seconds * USD_PER_SEC,
            "usd_per_second": USD_PER_SEC,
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
    calls = [score_versions.spawn(part) for part in _split(job_list, shards)]
    print(json.dumps({"n_jobs": len(job_list), "shards": shards,
                      "call_ids": [c.object_id for c in calls]}, indent=1))
    if wait:
        print(json.dumps([c.get() for c in calls], indent=1))
