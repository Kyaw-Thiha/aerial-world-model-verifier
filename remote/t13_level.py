"""GeoCalib level check for T13 starting pictures.

Takes 864x480 candidate PNGs as bytes and returns roll and pitch in degrees, using the
same image and calibrate call as ``remote/t12_readers.py`` with focal prior f=432.

    pixi run modal run remote/t13_level.py --glob 'data/t13/pictures/candidates/*_solarwm.png'
"""
from __future__ import annotations

import argparse
import glob as globlib
import json
from pathlib import Path

import modal

from src.remote_common import GEOCALIB_COMMIT

app = modal.App("awmv-t13-level")
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0")
    .pip_install("numpy<2", "scipy", "pandas", "pyyaml", "opencv-python-headless==4.10.0.84",
                 "torch==2.4.1", "torchvision==0.19.1", "matplotlib", "kornia", "gdown",
                 "huggingface_hub", "omegaconf", "poselib")
    .run_commands(f"pip install git+https://github.com/cvg/GeoCalib@{GEOCALIB_COMMIT}")
    .add_local_python_source("src")
)


@app.function(image=image, cpu=2, memory=4096, timeout=1800, env={"HF_HOME": "/tmp/hf"})
def level(images: list[bytes]) -> list[dict]:
    import cv2
    import numpy as np
    import torch
    from geocalib import GeoCalib

    from src.perception.frames import camera_to_body_pitched
    from src.verdict.lean import depicted_lean_from_gravity, lean_to_roll_pitch

    device = "cuda" if torch.cuda.is_available() else "cpu"
    gc = GeoCalib(weights="pinhole").to(device)
    R_cb = camera_to_body_pitched(0.0)
    rows = []
    for buf in images:
        img = cv2.imdecode(np.frombuffer(buf, dtype=np.uint8), cv2.IMREAD_COLOR)
        h, w = img.shape[:2]
        feed = torch.from_numpy(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).permute(2, 0, 1)
        feed = feed.float().to(device) / 255.0
        with torch.no_grad():
            res = gc.calibrate(feed, camera_model="pinhole",
                               priors={"focal": torch.tensor(w / 2.0, device=device)})
        g = res["gravity"].vec3d.detach().cpu().numpy().astype(np.float64).reshape(1, 3)
        lean = depicted_lean_from_gravity(g, R_cb)
        roll, pitch = lean_to_roll_pitch(lean)
        rows.append({"roll_deg": float(np.degrees(roll[0])),
                     "pitch_deg": float(np.degrees(pitch[0])),
                     "gravity_up_cam": [float(v) for v in g[0]]})
    return rows


@app.local_entrypoint()
def main(glob: str = "data/t13/pictures/candidates/*_solarwm.png", chunk: int = 20,
         out: str = ""):
    paths = sorted({Path(p) for g in glob.split(",") for p in globlib.glob(g)})
    if not paths:
        raise SystemExit(f"no files match {glob}")
    results = []
    for i in range(0, len(paths), chunk):
        part = paths[i:i + chunk]
        blobs = [p.read_bytes() for p in part]
        rows = level.remote(blobs)
        for p, row in zip(part, rows):
            results.append({"file": p.name, **row})
        print(f"{min(i + chunk, len(paths))}/{len(paths)}", flush=True)
    if out:
        Path(out).write_text(json.dumps(results, indent=1))
    print(json.dumps(results, indent=1))
