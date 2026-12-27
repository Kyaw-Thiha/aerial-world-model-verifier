"""T13: SANA-WM (bidirectional, Stage 1, no refiner) on fresh inputs sent with each call.

    set -a; . ./.env; set +a
    pixi run modal run --detach remote/t13_sana.py::main --set dev --tag t13_dev --shards 4 --steps 20 --seed 42
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
INPUTS_ROOT = ROOT / "data/t13/inputs"
IN_CONTAINER = Path("/tmp/inputs")
SANA_COMMIT = "3c6650a6f47d41de2fd50a216cd138951d7cbafa"

vol_w = modal.Volume.from_name("awmv-x-weights", create_if_missing=True)
vol_r = modal.Volume.from_name("awmv-t-results", create_if_missing=True)
DEST = "/w/sana"
GEMMA = "/w/gemma"

_img = (
    modal.Image.from_registry("nvidia/cuda:12.8.0-devel-ubuntu22.04", add_python="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0", "ffmpeg", "ninja-build", "build-essential",
                 "cmake", "pkg-config")
    .run_commands(
        "pip install -U pip wheel 'setuptools<80'",
        "pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cu128 "
        "torch==2.9.1 torchvision==0.24.1",
        f"git clone https://github.com/NVlabs/Sana.git /sana && cd /sana && "
        f"git checkout {SANA_COMMIT}",
        "pip install --no-build-isolation mmcv==1.7.2",
        "cd /sana && pip install --no-cache-dir --no-deps -e .",
        "pip install --no-cache-dir 'numpy<2' pillow scipy opencv-python-headless einops ftfy "
        "regex omegaconf pyyaml tqdm 'imageio[ffmpeg]' pyrallis 'accelerate>=1.3' "
        "transformers==4.57.3 'diffusers>=0.37.0' timm==0.6.13 safetensors "
        "huggingface_hub==0.36.0 sentencepiece protobuf termcolor matplotlib "
        "'flash-linear-attention>=0.4.2' liger_kernel pytz psutil absl-py ml_collections lmdb "
        "webdataset termcolor fire imagesize open_clip_torch easydict qwen-vl-utils",
        "cd /sana && python -c \"import torch, mmcv, diffusers, transformers; "
        "print('torch', torch.__version__, 'mmcv', mmcv.__version__)\"",
    )
)
image = _img

app = modal.App("awmv-t13-sana", image=image)


@app.function(cpu=16, memory=32768, timeout=3 * 3600, volumes={"/w": vol_w},
              env={"HF_TOKEN": os.environ.get("HF_TOKEN", ""), "HF_HOME": "/w/hf"})
def download() -> dict:
    import time

    from huggingface_hub import snapshot_download

    token = os.environ["HF_TOKEN"]
    t0 = time.time()
    snapshot_download("Efficient-Large-Model/SANA-WM_bidirectional", local_dir=DEST,
                      token=token,
                      allow_patterns=["config.yaml", "dit/*", "vae/*"])
    snapshot_download("Efficient-Large-Model/gemma-2-2b-it", local_dir=GEMMA, token=token)
    vol_w.commit()
    files = sorted(p for p in Path("/w").rglob("*") if p.is_file())
    return {"files": len(files), "bytes": sum(p.stat().st_size for p in files),
            "seconds": time.time() - t0,
            "biggest": sorted(((p.stat().st_size, str(p.relative_to("/w")))
                               for p in files), reverse=True)[:6]}


def _match(name: str, keep: list[str]) -> bool:
    return name in keep or name.split("__")[0] in keep


def _finished(dst: Path) -> bool:
    return (dst / "manifest.json").exists() and (dst / "clip.mp4").exists() \
        and (dst / "frames").is_dir() and any((dst / "frames").glob("*.png"))


@app.function(gpu="A100-80GB", cpu=8, memory=65536, timeout=8 * 3600,
              volumes={"/w": vol_w, "/r": vol_r},
              env={"HF_TOKEN": os.environ.get("HF_TOKEN", ""), "HF_HOME": "/w/hf"})
def generate(batch: list, tag: str = "t13_sana", shard: int = 0, shards: int = 1,
             step: int = 20, num_frames: int = 81, seed: int = 42) -> dict:
    import shutil
    import subprocess
    import time

    import imageio.v2 as imageio
    import numpy as np
    from PIL import Image

    os.environ["HF_HOME"] = "/w/hf"
    for job in batch:
        d = IN_CONTAINER / job["clip_id"]
        d.mkdir(parents=True, exist_ok=True)
        for name, data in job["files"].items():
            (d / name).write_bytes(data)
    out_root = Path("/r/t13/sana") / tag
    out_root.mkdir(parents=True, exist_ok=True)
    clips = {}
    job_t0 = time.time()
    for job in batch:
        sid = job["clip_id"]
        d = IN_CONTAINER / sid
        dst = out_root / sid
        if _finished(dst):
            clips[sid] = json.loads((dst / "manifest.json").read_text())
            continue
        dst.mkdir(parents=True, exist_ok=True)
        work = Path("/tmp") / f"sana_{tag}_{sid}"
        t0 = time.time()
        cmd = [
            "python", "/sana/inference_video_scripts/wm/inference_sana_wm.py",
            "--image", str(d / "image.png"),
            "--prompt", str(d / "prompt.txt"),
            "--camera", str(d / "camera.npy"),
            "--intrinsics", str(d / "intrinsics.npy"),
            "--num_frames", str(num_frames),
            "--fps", "16",
            "--step", str(step),
            "--seed", str(seed),
            "--no_refiner",
            "--offload_vae",
            "--no_action_overlay",
            "--config", f"{DEST}/config.yaml",
            "--model_path", f"{DEST}/dit/sana_wm_1600m_720p.safetensors",
            "--output_dir", str(work),
            "--name", sid,
        ]
        env = dict(os.environ, PYTHONPATH="/sana", TOKENIZERS_PARALLELISM="false")
        proc = subprocess.run(cmd, cwd="/sana", env=env, capture_output=True, text=True)
        (dst / "infer.log").write_text((proc.stdout or "")[-200000:]
                                       + "\n---STDERR---\n" + (proc.stderr or "")[-100000:])
        mp4 = work / f"{sid}_generated.mp4"
        if not mp4.exists():
            cands = sorted(work.glob("*.mp4"))
            mp4 = cands[0] if cands else mp4
        if proc.returncode != 0 or not mp4.exists():
            clips[sid] = {"ok": False, "returncode": proc.returncode,
                          "seconds": time.time() - t0,
                          "tail": ((proc.stderr or proc.stdout or "")[-2000:])}
            (dst / "manifest.json").write_text(json.dumps(clips[sid], indent=1))
            vol_r.commit()
            continue
        shutil.copyfile(mp4, dst / "clip.mp4")
        frames = dst / "frames"
        frames.mkdir(exist_ok=True)
        n = 0
        reader = imageio.get_reader(mp4)
        try:
            for i, fr in enumerate(reader):
                Image.fromarray(np.asarray(fr)).save(frames / f"{i:03d}.png")
                n += 1
        finally:
            reader.close()
        secs = time.time() - t0
        meta = {}
        if (d / "meta.json").exists():
            meta = json.loads((d / "meta.json").read_text())
        clips[sid] = {"ok": True, "model": "sana", "tag": tag, "clip_id": sid,
                      "frames": n, "seconds": secs, "steps": step,
                      "num_frames": num_frames, "seed": seed,
                      "path": meta.get("path"), "picture": meta.get("picture"),
                      "arm": meta.get("arm"), "level": meta.get("level"),
                      "mp4_bytes": mp4.stat().st_size}
        (dst / "manifest.json").write_text(json.dumps(clips[sid], indent=1))
        vol_r.commit()
        print(sid, n, f"{secs:.1f}s", flush=True)
    return {"tag": tag, "shard": shard, "shards": shards, "step": step,
            "num_frames": num_frames, "seed": seed, "n_clips": len(clips),
            "n_ok": sum(1 for c in clips.values() if c.get("ok")),
            "seconds_total": time.time() - job_t0, "clips": clips}


def _samples(set_name: str, ids: str = "") -> list[str]:
    root = INPUTS_ROOT / set_name / "sana"
    if not root.is_dir():
        raise SystemExit(f"no inputs folder {root}")
    names = sorted(p.name for p in root.iterdir()
                   if p.is_dir() and (p / "image.png").exists()
                   and (p / "camera.npy").exists())
    keep = [s for s in ids.split(",") if s]
    if keep:
        names = [n for n in names if _match(n, keep)]
    return names


@app.local_entrypoint()
def main(set: str = "", tag: str = "t13_sana", ids: str = "", steps: int = 20,
         seed: int = 42, shards: int = 4, num_frames: int = 81, wait: bool = False):
    if not set:
        raise SystemExit("--set is required")
    chosen = _samples(set, ids)
    if not chosen:
        raise SystemExit(f"no samples under {INPUTS_ROOT / set / 'sana'}")
    parts = [chosen[k::shards] for k in range(shards)]
    calls = []
    for k, part in enumerate(parts):
        if not part:
            continue
        batch = []
        for sid in part:
            d = INPUTS_ROOT / set / "sana" / sid
            files = {p.name: p.read_bytes() for p in sorted(d.iterdir()) if p.is_file()}
            batch.append({"clip_id": sid, "files": files})
        calls.append(generate.spawn(batch, tag=tag, shard=k, shards=shards,
                                    step=steps, num_frames=num_frames, seed=seed))
    print(json.dumps({"model": "sana", "set": set, "tag": tag, "seed": seed,
                      "steps": steps, "n_samples": len(chosen),
                      "clips": chosen, "shards": [len(p) for p in parts if p],
                      "call_ids": [c.object_id for c in calls]}, indent=1), flush=True)
    if wait:
        res = [c.get() for c in calls]
        print(json.dumps(res, indent=1)[:4000])
