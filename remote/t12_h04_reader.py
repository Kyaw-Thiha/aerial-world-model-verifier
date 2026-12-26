"""T12 case C, cause 1: the frozen reader on the 78 H04 correct-arm mp4 clips.

Same GeoCalib feed as remote/t12_readers.py (commit 1dedb29, square centre crop, 224x224,
pinhole focal prior f = (size/2)/tan(fov/2)), but the frames are decoded from the H04 mp4s
on awmv-n-data (``gen/videos/<clip>.mp4``). Output is one JSONL per clip on awmv-t-results:

    /r/t12/depicted_h04/fov<fov>/<clip>.jsonl

Finished clips are skipped; a clip file is written only after all decoded frames finish.

    set -a; . ./.env; set +a
    pixi run modal run --detach remote/t12_h04_reader.py::main --fov-deg 58.11 --arm A_flatness --shards 4
    pixi run modal run --detach remote/t12_h04_reader.py::main --fov-deg 90 --ids main_s_20_A_flatness_g0
"""
from __future__ import annotations

import json
from pathlib import Path

import modal

from src.remote_common import GEOCALIB_COMMIT

vol_n = modal.Volume.from_name("awmv-n-data")
vol_r = modal.Volume.from_name("awmv-t-results", create_if_missing=True)

app = modal.App("awmv-t12-h04-reader")
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0")
    .pip_install("numpy<2", "scipy", "pandas", "pyyaml", "opencv-python-headless==4.10.0.84",
                 "torch==2.4.1", "torchvision==0.19.1", "matplotlib", "kornia", "gdown",
                 "huggingface_hub", "omegaconf", "poselib")
    .run_commands(f"pip install git+https://github.com/cvg/GeoCalib@{GEOCALIB_COMMIT}")
    .add_local_python_source("src")
)

SIZE = 224
VIDEO_ROOT = Path("/n-data/gen/videos")


def _parse_ids(ids: str) -> list[str]:
    return [s.strip() for s in str(ids).split(",") if s.strip()]


def _match(name: str, keep: list[str]) -> bool:
    return not keep or name in keep


@app.function(image=image, gpu="A10", timeout=4 * 3600,
              volumes={"/n-data": vol_n, "/r": vol_r},
              env={"HF_HOME": "/tmp/hf"})
def depicted(arm: str = "A_flatness", size: int = SIZE, fov_deg: float = 58.11,
             shard: int = 0, shards: int = 1, ids: str = "") -> dict:
    import time

    import cv2
    import numpy as np
    import torch
    from geocalib import GeoCalib

    from src.remote_common import gate_row

    device = "cuda" if torch.cuda.is_available() else "cpu"
    gc = GeoCalib(weights="pinhole").to(device)
    clips = sorted(VIDEO_ROOT.glob(f"*_{arm}_*.mp4"))
    keep = _parse_ids(ids)
    if keep:
        clips = [p for p in clips if _match(p.stem, keep)]
    clips = clips[shard::shards]
    fov_name = f"{float(fov_deg):g}"
    out_dir = Path("/r/t12") / "depicted_h04" / f"fov{fov_name}"
    out_dir.mkdir(parents=True, exist_ok=True)
    f = (size / 2.0) / np.tan(np.deg2rad(fov_deg / 2.0))
    t0 = time.time()
    n = 0
    n_skipped = 0
    errors = []
    for clip in clips:
        out_file = out_dir / f"{clip.stem}.jsonl"
        if out_file.exists() and out_file.stat().st_size > 0:
            n_skipped += 1
            continue
        cap = cv2.VideoCapture(str(clip))
        if not cap.isOpened():
            errors.append({"clip": clip.stem, "error": "video open failed"})
            print("open failed", clip.stem, flush=True)
            continue
        rows = []
        k = 0
        while True:
            ok, img = cap.read()
            if not ok:
                break
            orig = [int(img.shape[1]), int(img.shape[0])]
            h, w = img.shape[:2]
            if h != w:
                side = min(h, w)
                y0, x0 = (h - side) // 2, (w - side) // 2
                img = img[y0:y0 + side, x0:x0 + side]
            if img.shape[0] != size:
                img = cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA)
            frame_std = float(img.std())
            feed = torch.from_numpy(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).permute(2, 0, 1)
            feed = feed.float().to(device) / 255.0
            with torch.no_grad():
                res = gc.calibrate(feed, camera_model="pinhole",
                                   priors={"focal": torch.tensor(float(f), device=device)})
            row = gate_row(res, {"frame": f"{k:03d}.png", "clip_id": clip.stem,
                                 "frame_std": frame_std, "orig_size": orig,
                                 "model": "solarwm", "tag": f"h04_{arm}",
                                 "arm": arm, "fov_deg": float(fov_deg)})
            rows.append(json.dumps(row))
            n += 1
            k += 1
        cap.release()
        if k == 0:
            errors.append({"clip": clip.stem, "error": "no decoded frames"})
            print("no frames", clip.stem, flush=True)
            continue
        out_file.write_text("\n".join(rows) + "\n")
        vol_r.commit()
        print(clip.stem, k, n, flush=True)
    info = {"arm": arm, "shard": shard, "shards": shards, "n_clips": len(clips),
            "n_clips_skipped": n_skipped, "n_rows": n, "size": size,
            "f_px": float(f), "fov_deg": float(fov_deg), "ids": keep,
            "seconds": time.time() - t0, "geocalib_commit": GEOCALIB_COMMIT,
            "errors": errors, "out_dir": str(out_dir), "video_root": str(VIDEO_ROOT)}
    (out_dir / f"summary_s{shard}_{int(t0)}.json").write_text(json.dumps(info, indent=1))
    vol_r.commit()
    return info


@app.local_entrypoint()
def main(arm: str = "A_flatness", fov_deg: float = 58.11, ids: str = "",
         shard: int = 0, shards: int = 1, wait: bool = False):
    calls = [depicted.spawn(arm=arm, fov_deg=fov_deg, ids=ids, shard=k, shards=shards)
             for k in range(shards)]
    if wait:
        print(json.dumps([c.get() for c in calls], indent=1))
        return
    print(json.dumps({"arm": arm, "fov_deg": fov_deg, "ids": ids,
                      "shards": shards, "call_ids": [c.object_id for c in calls]},
                     indent=1))
