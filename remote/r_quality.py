"""Track R: MUSIQ + LPIPS on GPU for the three populations (visual-quality baseline, B3).

Same definitions as ``experiments/r03_quality.py`` (pre-registered): MUSIQ per frame on 16
evenly spaced frames (clip = median), LPIPS-Alex between adjacent sampled frames and against
the first frame.

Frame sources (read-only mounts):
* sim   -- ``awmv-n-data:/sim/videos/<clip_id>.mp4`` (Track N/L's verified upload)
* gen   -- ``awmv-x-results:/x01/<model>/<tag>/<clip>/`` (clip.mp4, or frames/*.png for ANWM)
* real  -- ``awmv-r-data:/r/real_frames/<flight>/*.jpg`` plus ``awmv-r-data:/r/real_jobs.json``
           (the clip windows' frame ranges, computed locally)

    python scripts/r_upload_real_frames.py     # once
    modal run remote/r_quality.py --which sim
"""
from __future__ import annotations

import json
from pathlib import Path

import modal

app = modal.App("awmv-r-quality")

r_vol = modal.Volume.from_name("awmv-r-data", create_if_missing=True)
n_vol = modal.Volume.from_name("awmv-n-data")
x_vol = modal.Volume.from_name("awmv-x-results")

R_DATA = "/r-data"
N_DATA = "/n-data"
X_DATA = "/x-data"
N_SAMPLE = 16

image = (
    modal.Image.from_registry("nvidia/cuda:12.4.1-runtime-ubuntu22.04", add_python="3.10")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install("torch==2.3.0", "torchvision==0.18.0",
                 index_url="https://download.pytorch.org/whl/cu121")
    .pip_install("numpy==1.26.4", "opencv-python-headless==4.10.0.84", "pillow",
                 "pyiqa==0.1.13", "scipy")
)


def _frames_video(path, n=N_SAMPLE):
    import cv2
    import numpy as np
    cap = cv2.VideoCapture(str(path))
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
    cap.release()
    if not frames:
        return []
    idx = np.linspace(0, len(frames) - 1, min(n, len(frames))).round().astype(int)
    return [frames[i] for i in idx]


def _frames_files(paths, n=N_SAMPLE):
    import numpy as np
    from PIL import Image
    idx = np.linspace(0, len(paths) - 1, min(n, len(paths))).round().astype(int)
    return [np.asarray(Image.open(str(paths[i])).convert("RGB")) for i in idx]


_METRICS = {}


def _metrics():
    import pyiqa
    import torch
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    if dev not in _METRICS:
        _METRICS[dev] = (pyiqa.create_metric("musiq", device=dev),
                         pyiqa.create_metric("lpips", device=dev, as_loss=False), dev)
    return _METRICS[dev]


def _score(frames):
    import numpy as np
    import torch
    musiq, lpips, dev = _metrics()
    if len(frames) < 3:
        return {"n": len(frames), "error": "too_few_frames"}

    def tensor(f):
        t = torch.from_numpy(np.ascontiguousarray(f)).permute(2, 0, 1).float().div(255)[None]
        return t.to(dev)

    vals = [float(musiq(tensor(f)).item()) for f in frames]
    t0 = tensor(frames[0])
    drift, temp = [], []
    prev = None
    for f in frames:
        t = tensor(f)
        drift.append(float(lpips(t0, t).item()))
        if prev is not None:
            temp.append(float(lpips(prev, t).item()))
        prev = t
    return {"n": len(frames), "musiq_med": float(np.median(vals)),
            "musiq_mean": float(np.mean(vals)),
            "lpips_t": float(np.mean(temp)) if temp else float("nan"),
            "lpips_drift": float(np.mean(drift)), "error": ""}


def _score_one(which: str, key: str, extra: str = "") -> dict:
    if which == "sim":
        frames = _frames_video(Path(N_DATA) / "sim" / "videos" / f"{key}.mp4")
        rec = _score(frames)
        rec.update({"population": "sim", "clip_id": key})
        return rec
    if which == "gen":
        base = Path(X_DATA) / "x01" / extra / key
        mp4 = base / "clip.mp4"
        if mp4.exists():
            frames = _frames_video(mp4)
        else:
            frames = _frames_files(sorted((base / "frames").glob("*.png")))
        rec = _score(frames)
        model, tag = extra.split("/")
        rec.update({"population": "gen", "model": model, "tag": tag, "clip_id": key})
        return rec
    # real: key = "<clip_id>__<condition>", extra = "<flight>:<k0>:<n>"
    flight, k0, n = extra.split(":")
    files = sorted((Path(R_DATA) / "r" / "real_frames" / flight).glob("*.jpg"))
    frames = _frames_files(files[int(k0):int(k0) + int(n)], 8)
    rec = _score(frames)
    cid, cond = key.split("__", 1)
    rec.update({"population": "real", "clip_id": cid, "condition": cond, "flight": flight})
    return rec


@app.function(image=image, volumes={R_DATA: r_vol, N_DATA: n_vol, X_DATA: x_vol},
              cpu=4, memory=8192, timeout=7200, max_containers=8)
def score_batch(which: str, jobs: list) -> list:
    return [_score_one(which, k, e) for k, e in jobs]


@app.local_entrypoint()
def main(which: str = "sim", per_batch: int = 25, limit: int = 0):
    jobs = json.loads(Path(f"data/r/quality_jobs_{which}.json").read_text())
    if limit:
        jobs = jobs[:limit]
    batches = [jobs[i:i + per_batch] for i in range(0, len(jobs), per_batch)]
    print(f"{len(jobs)} {which} jobs in {len(batches)} batches")
    results = list(score_batch.starmap([(which, b) for b in batches],
                                       return_exceptions=True))
    rows = []
    for b, r in zip(batches, results):
        if isinstance(r, Exception):
            for k, e in b:
                rows.append({"population": which, "clip_id": k, "error": repr(r)[:200]})
        else:
            rows.extend(r)
    dest = Path(f"results/r/quality_{which}.csv")
    keys = []
    for r in rows:
        for kk in r:
            if kk not in keys:
                keys.append(kk)
    import csv
    with open(dest, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({kk: r.get(kk, "") for kk in keys})
    print("wrote", dest, len(rows))
