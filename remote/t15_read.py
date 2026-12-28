# UNTESTED: not run on Modal yet
"""T15: GeoCalib on every 3rd frame, whole picture only; the gaps are filled. A10 0.99 USD/h.

    pixi run modal run --detach remote/t15_read.py::main --jobs jobs.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import modal
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import remote.t13_read as base  # noqa: E402

A10_USD_PER_HOUR = 0.99
FRAME_STEP = 3
app = modal.App("awmv-t15-read")
image = base.image.add_local_python_source("remote")


def pick_frames(n: int, step: int = FRAME_STEP) -> list[int]:
    """Every step-th frame, and always the last one so no frame is extrapolated."""
    return sorted({*range(0, n, step), n - 1})


def fill_gaps(gravity, picked: list[int], n: int) -> np.ndarray:
    """Gravity of all n frames: linear between the read frames, then unit length again."""
    g = np.asarray(gravity, float)
    full = np.column_stack([np.interp(np.arange(n), picked, g[:, k]) for k in range(3)])
    return full / np.linalg.norm(full, axis=1, keepdims=True)


@app.function(image=image, gpu="A10", timeout=4 * 3600, scaledown_window=2,
              volumes={"/r": base.vol}, env={"HF_HOME": "/tmp/hf"})
def read_jobs(jobs: list[dict], step: int = FRAME_STEP) -> dict:
    import cv2
    import torch
    from geocalib import GeoCalib

    from src.depicted.retilt import retilt_frames, retilt_maps, safe_crop

    gc = GeoCalib(weights="pinhole").to("cuda")
    done = 0
    for job in jobs:
        out_dir = Path("/r/t15/read") / job["job"]
        out_dir.mkdir(parents=True, exist_ok=True)
        cap = cv2.VideoCapture(str(base._mp4_path(job)))
        frames = []
        while (got := cap.read())[0]:
            frames.append(got[1])
        cap.release()
        frames = np.stack(frames)
        n, h, w = frames.shape[:3]
        f_px = float(job["f_px"])
        for level in job.get("levels") or ["orig"]:
            out_file = out_dir / f"{job['model']}__{job['tag']}__{job['clip_id']}__{level}.json"
            if out_file.exists():
                continue
            picked = pick_frames(n, step)
            if level == "orig":
                shown = frames[picked]
            else:
                lean = np.nan_to_num(np.asarray(job["lean_req"], float))
                maps = retilt_maps(lean, level, R_cb=job.get("R_cb"))
                # warp every frame first: the blur and maps are per frame, as in the old reader
                shown = retilt_frames(frames, maps, f_px, safe_crop(w, h, f_px))[picked]
            imgs, f_whole = base._whole_inputs(shown, f_px)
            torch.manual_seed(0)
            g, _ = base._calibrate(gc, imgs, f_whole, "cuda")
            out_file.write_text(json.dumps({"frames": n, "read_frames": picked,
                                            "whole": fill_gaps(g, picked, n).tolist()}))
            done += 1
        base.vol.commit()
    return {"levels_done": done}


@app.local_entrypoint()
def main(jobs: str, step: int = FRAME_STEP, dry: bool = False):
    todo = json.loads(Path(jobs).read_text())
    images = sum(len(job.get("levels") or ["orig"]) * len(pick_frames(81, step)) for job in todo)
    usd = (base.EST_START_S + images * base.EST_SEC_PER_IMAGE) * A10_USD_PER_HOUR / 3600
    print(json.dumps({"images": images, "est_cost_usd": round(usd, 2)}), flush=True)
    if not dry:
        print(read_jobs.remote(todo, step))
