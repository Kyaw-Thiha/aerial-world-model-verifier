"""T12: the frozen depicted-attitude reader on the clean clip set.

A copy of ``remote/t01_readers.py`` with the T12 volume prefixes and an explicit ``--fov-deg``
that is passed to the reader and written into the output folder name. Output is one JSONL per
clip, so finished clips are skipped on a partial rerun; a finished shard refuses to overwrite.

Same feed as H03/H04/G06: square centre crop, 224x224, GeoCalib pinhole at commit
``1dedb29`` with a scalar focal prior f = (size/2) / tan(fov/2). Reads
``/r/t12/<model>/<tag>/<clip>/frames/*.png`` on the ``awmv-t-results`` volume and writes
``/r/t12/depicted/<model>_<tag>_fov<fov>_s<shard>/<clip>.jsonl`` plus summary.json.

    set -a; . ./.env; set +a
    pixi run modal run --detach remote/t12_readers.py::main --model solarwm --tag t12p_cur --fov-deg 90
"""
from __future__ import annotations

import json
from pathlib import Path

import modal

from src.remote_common import GEOCALIB_COMMIT

vol = modal.Volume.from_name("awmv-t-results", create_if_missing=True)

app = modal.App("awmv-t12-readers")
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0")
    .pip_install("numpy<2", "scipy", "pandas", "pyyaml", "opencv-python-headless==4.10.0.84",
                 "torch==2.4.1", "torchvision==0.19.1", "matplotlib", "kornia", "gdown",
                 "huggingface_hub", "omegaconf", "poselib")
    .run_commands(f"pip install git+https://github.com/cvg/GeoCalib@{GEOCALIB_COMMIT}")
    .add_local_python_source("src")
)


def _parse_ids(ids: str) -> list[str]:
    return [s for s in ids.split(",") if s]


def _match(name: str, keep: list[str]) -> bool:
    return name in keep or name.split("__")[0] in keep


@app.function(image=image, gpu="A10", timeout=4 * 3600, volumes={"/r": vol},
              env={"HF_HOME": "/tmp/hf"})
def depicted(model: str = "solarwm", tag: str = "t12p_cur", size: int = 224,
             fov_deg: float = 90.0, stride: int = 1, shard: int = 0,
             shards: int = 1, ids: str = "") -> dict:
    import time

    import cv2
    import numpy as np
    import torch
    from geocalib import GeoCalib

    from src.remote_common import gate_row

    device = "cuda" if torch.cuda.is_available() else "cpu"
    gc = GeoCalib(weights="pinhole").to(device)
    root = Path("/r/t12") / model / tag
    clips = sorted(p for p in root.iterdir() if (p / "frames").is_dir())
    keep = _parse_ids(ids)
    if keep:
        clips = [p for p in clips if _match(p.name, keep)]
    clips = clips[shard::shards]
    fov_name = f"{float(fov_deg):g}"
    out_dir = Path("/r/t12") / "depicted" / f"{model}_{tag}_fov{fov_name}_s{shard}"
    if (out_dir / "summary.json").exists():
        raise RuntimeError(f"output exists, refusing to overwrite: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    f = (size / 2.0) / np.tan(np.deg2rad(fov_deg / 2.0))
    t0 = time.time()
    n = 0
    n_skipped = 0
    for clip in clips:
        out_file = out_dir / f"{clip.name}.jsonl"
        frames = sorted((clip / "frames").glob("*.png"))[::max(1, int(stride))]
        if out_file.exists():
            try:
                done = out_file.read_text().splitlines()
            except Exception:
                done = []
            if len(done) == len(frames):
                n_skipped += 1
                continue
        rows = []
        for p in frames:
            img = cv2.imread(str(p))
            if img is None:
                continue
            orig = [int(img.shape[1]), int(img.shape[0])]
            h, w = img.shape[:2]
            if h != w:
                side = min(h, w)
                y0, x0 = (h - side) // 2, (w - side) // 2
                img = img[y0:y0 + side, x0:x0 + side]
            if img.shape[0] != size:
                img = cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA)
            feed = torch.from_numpy(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).permute(2, 0, 1)
            feed = feed.float().to(device) / 255.0
            with torch.no_grad():
                res = gc.calibrate(feed, camera_model="pinhole",
                                   priors={"focal": torch.tensor(float(f), device=device)})
            row = gate_row(res, {"frame": p.name, "clip_id": clip.name,
                                 "frame_std": float(img.std()), "orig_size": orig,
                                 "model": model, "tag": tag})
            rows.append(json.dumps(row))
            n += 1
        out_file.write_text("\n".join(rows) + ("\n" if rows else ""))
        vol.commit()
        print(clip.name, len(frames), n, flush=True)
    info = {"model": model, "tag": tag, "shard": shard, "shards": shards,
            "n_clips": len(clips), "n_clips_skipped": n_skipped, "n_rows": n,
            "size": size, "f_px": float(f), "fov_deg": float(fov_deg),
            "stride": stride, "ids": keep, "seconds": time.time() - t0,
            "geocalib_commit": GEOCALIB_COMMIT}
    (out_dir / "summary.json").write_text(json.dumps(info, indent=1))
    vol.commit()
    return info


@app.local_entrypoint()
def main(model: str = "solarwm", tag: str = "t12p_cur", fov_deg: float = 90.0,
         ids: str = "", shard: int = 0, shards: int = 1, stride: int = 1,
         wait: bool = False):
    calls = [depicted.spawn(model=model, tag=tag, fov_deg=fov_deg, ids=ids,
                           shard=k, shards=shards, stride=stride)
             for k in range(shards)]
    if wait:
        print(json.dumps([c.get() for c in calls], indent=1))
        return
    print(json.dumps({"model": model, "tag": tag, "fov_deg": fov_deg,
                      "call_ids": [c.object_id for c in calls]}, indent=1))


@app.function(image=image, cpu=2, memory=4096, timeout=1800, volumes={"/r": vol})
def collect(prefixes: str = "depicted,solarwm,sana,manifest") -> dict:
    """Return every small artefact (JSON/JSONL/MD, not png/mp4) under the given subtrees."""
    root = Path("/r/t12")
    out: dict[str, str] = {}
    for sub in prefixes.split(","):
        base = root / sub
        if not base.exists():
            continue
        for p in sorted(base.rglob("*")):
            if p.is_file() and p.suffix in (".json", ".jsonl", ".md", ".log", ".txt"):
                if p.stat().st_size > 8_000_000:
                    continue
                out[str(p.relative_to(root))] = p.read_text(errors="replace")
    return out
