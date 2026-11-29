"""Track R, R03: visual-quality baseline (B3) with MUSIQ and LPIPS.

Pre-registration ``configs/r01_baselines_prereg.yaml``:

* MUSIQ (pyiqa 0.1.17, KonIQ weights), per frame on 16 evenly spaced frames, clip = median;
* LPIPS-Alex between adjacent sampled frames (temporal consistency), mean;
* LPIPS-Alex between each sampled frame and the clip's first frame (subject-drift analogue
  of VBench's subject consistency; VBench itself is not installed).

Runs on CPU in a separate venv (``~/.venvs/awmv-r-quality``, torch 2.15.0+cpu, pyiqa 0.1.17):
    python experiments/r03_quality.py --which sim
    python experiments/r03_quality.py --which real
    python experiments/r03_quality.py --which gen
Prints one CSV row per clip to results/r/quality_<which>.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/r"
MANIFEST = ROOT / "results/i02/manifest.csv"
N05 = ROOT / "results/n05/clips.csv"
SIM_VIDEOS = ROOT / "data/n05/videos"
REAL_FRAMES = ROOT / "data/g03_frames"
P3A = ROOT / "data/processed/p3a/p3a_v1"
TRACKD = ROOT / "data/processed/track_d/clips"
GEN_CLIPS = ROOT / "data/r/x01_clips"
DEV_FLIGHTS = ["flight-01a-ellipse", "flight-04a-ellipse", "flight-13a-trackRATM",
               "flight-01p-ellipse", "flight-07p-lemniscate", "flight-16p-trackRATM"]
import os
N_SAMPLE = int(os.environ.get("QUALITY_FRAMES", "16"))


def load_frames_from_video(path: Path, n: int = N_SAMPLE):
    import cv2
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


def load_frames_from_files(paths, n: int = N_SAMPLE):
    from PIL import Image
    idx = np.linspace(0, len(paths) - 1, min(n, len(paths))).round().astype(int)
    return [np.asarray(Image.open(paths[i]).convert("RGB")) for i in idx]


def score(frames, metrics) -> dict:
    import torch
    musiq, lpips = metrics
    if len(frames) < 3:
        return {"n": len(frames), "error": "too_few_frames"}
    vals = []
    for f in frames:
        t = torch.from_numpy(np.ascontiguousarray(f)).permute(2, 0, 1).float().div(255)[None]
        with torch.no_grad():
            vals.append(float(musiq(t).item()))
    drifts, temps = [], []
    t0 = torch.from_numpy(np.ascontiguousarray(frames[0])).permute(2, 0, 1).float().div(255)[None]
    prev = None
    for f in frames:
        t = torch.from_numpy(np.ascontiguousarray(f)).permute(2, 0, 1).float().div(255)[None]
        with torch.no_grad():
            drifts.append(float(lpips(t0, t).item()))
            if prev is not None:
                temps.append(float(lpips(prev, t).item()))
        prev = t
    return {"n": len(frames), "musiq_med": float(np.median(vals)),
            "musiq_mean": float(np.mean(vals)),
            "lpips_t": float(np.mean(temps)) if temps else float("nan"),
            "lpips_drift": float(np.mean(drifts)), "error": ""}


def build_metrics():
    import torch
    import pyiqa
    import os
    torch.set_num_threads(int(os.environ.get("QUALITY_THREADS", "4")))
    return (pyiqa.create_metric("musiq", device="cpu"),
            pyiqa.create_metric("lpips", device="cpu", as_loss=False))


def _existing(path):
    """Rows already computed with a score (so a partial run can be resumed)."""
    import pandas as _pd
    if not Path(path).exists():
        return {}
    d = _pd.read_csv(path)
    if "musiq_med" not in d:
        return {}
    d = d[d.musiq_med.notna()]
    return {r.clip_id: r._asdict() for r in d.itertuples()}


def run_sim(metrics):
    man = {r["clip_id"]: r for r in csv.DictReader(open(MANIFEST))}
    cl = {r["clip_id"]: r for r in csv.DictReader(open(N05))}
    done = _existing(OUT / "quality_sim.csv")
    rows = list(done.values())
    for i, cid in enumerate(sorted(c for c, r in man.items() if r["split"] == "dev")):
        if cid in done:
            continue
        v = SIM_VIDEOS / f"{cid}.mp4"
        if not v.exists():
            rows.append({"population": "sim", "clip_id": cid, "error": "no_video"})
            continue
        rec = score(load_frames_from_video(v), metrics)
        rec.update({"population": "sim", "clip_id": cid, "family": man[cid]["family"],
                    "seed": man[cid]["scene_seed"], "mount": cl[cid]["mount"],
                    "condition": cl[cid]["condition"],
                    "defect_family": man[cid]["defect_family"]})
        rows.append(rec)
        if i % 20 == 0:
            print(" ", i, flush=True)
    write_csv(OUT / "quality_sim.csv", rows)
    print(f"sim: {len(rows)} (resumed {len(done)})")


def run_real(metrics):
    clips = {}
    for f in DEV_FLIGHTS:
        spec = np.load(P3A / f"{f}.npz", allow_pickle=False)
        pos = np.asarray(spec["pos"], float)
        files = sorted(REAL_FRAMES.glob(f"{f}/*.jpg"))
        for cdir in sorted((TRACKD / f).iterdir()):
            if not cdir.is_dir():
                continue
            cid, cond = cdir.name.split("__", 1)
            if cond != "real":
                continue          # edited TII renders were never stored (see decisions [R])
            clip = np.load(cdir / "verdict_clip.npz")
            c = np.asarray(clip["pos"], float)
            k0 = int(np.argmin(np.linalg.norm(pos - c[0], axis=1)))
            n = len(c)
            paths = files[k0:k0 + n]
            if len(paths) < 3:
                clips[(cid, cond)] = {"error": "no_frames"}
                continue
            clips[(cid, cond)] = (cid, cond, f, paths)
    rows = []
    for (cid, cond), item in sorted(clips.items()):
        if isinstance(item, dict):
            rows.append({"population": "real", "clip_id": cid, "condition": cond,
                         "error": item["error"]})
            continue
        cid, cond, f, paths = item
        rec = score(load_frames_from_files(paths, 8), metrics)
        rec.update({"population": "real", "clip_id": cid, "flight": f, "condition": cond})
        rows.append(rec)
    write_csv(OUT / "quality_real.csv", rows)
    print(f"real: {len(rows)}")


def run_gen(metrics):
    rows = []
    for cdir in sorted(p for p in GEN_CLIPS.glob("*/*/*") if p.is_dir()):
        model = cdir.parts[-3]
        clip = cdir.name
        path = clip.split("__")[0]
        if model == "anwm":
            path = clip.replace("x01_", "").split("_S")[0]
        mp4 = cdir / "clip.mp4"
        if mp4.exists():
            frames = load_frames_from_video(mp4)
        else:
            frames = load_frames_from_files(sorted((cdir / "frames").glob("*.png")))
        rec = score(frames, metrics)
        rec.update({"population": "gen", "model": model, "clip_id": clip, "path": path,
                    "tag": cdir.parts[-2]})
        rows.append(rec)
    write_csv(OUT / "quality_gen.csv", rows)
    print(f"gen: {len(rows)}")


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--which", default="sim")
    a = ap.parse_args()
    metrics = build_metrics()
    {"sim": run_sim, "real": run_real, "gen": run_gen}[a.which](metrics)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
