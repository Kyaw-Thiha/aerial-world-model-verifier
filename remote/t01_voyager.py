"""Track T, Part 2: one attempt at a replacement for LingBot-World (HunyuanWorld-Voyager).

Why this model (recorded in ``docs/decisions.md`` before any GPU is started):

* **It takes a metric camera trajectory natively.**  Voyager's conditioning is a per-frame
  OpenCV world-to-camera trajectory plus a reference image; its own ``data_engine/create_input.py``
  renders the conditioning cache from a camera list.  This app replaces the release's six preset
  gestures ("forward", "turn_left", ...) with the three T01 paths, through the same functions and
  the same code path — no action-DSL approximation, which is what excluded Matrix-Game and Yume.
* **Released weights, ungated.**  ``tencent/HunyuanWorld-Voyager`` (HF API reports
  ``gated: false``), Tencent HunyuanWorld-Voyager community licence, released 2025-09-02, and the
  code is on GitHub at the commit pinned below.  HY-WorldPlay was rejected as in X01 (34 GB
  action checkpoints on top of a 189 GB backbone, four-GPU documented route, its own licence
  review); WorldPlay-5B needs a Wan-2.2 backbone and its conditioning is a camera + keyboard
  action pair, so the metric-path interface would be a second approximation.
* **It fits one GPU with the release's own single-GPU route** (``--use-cpu-offload``), 49 frames at
  512x768 by default.

The three smoke clips are ``arc_20``, ``arc_10`` and ``hover_00`` at 49 frames / 24 fps (the
release's native clip), built by ``experiments/t01_voyager_inputs.py`` from the same hover-start
profile as the T01 camera paths.

    pixi run modal run remote/t01_voyager.py::download
    pixi run modal run --detach remote/t01_voyager.py::run --tag smoke1
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "data/t01/voyager"
REPO = "/voyager"
REPO_COMMIT = "main"
CKPT = "/w/voyager"

vol_w = modal.Volume.from_name("awmv-t-weights", create_if_missing=True)
vol_r = modal.Volume.from_name("awmv-t-results", create_if_missing=True)

image = (
    modal.Image.from_registry("nvidia/cuda:12.4.1-devel-ubuntu22.04", add_python="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0", "ffmpeg", "ninja-build", "build-essential",
                 "pkg-config", "wget")
    .run_commands(
        "pip install --no-cache-dir torch==2.4.0 torchvision==0.19.0 torchaudio==2.4.0 "
        "--index-url https://download.pytorch.org/whl/cu124")
    .pip_install("numpy==1.24.4", "opencv-python==4.9.0.80", "diffusers==0.31.0",
                 "accelerate==1.1.1", "pandas==2.0.3", "einops==0.7.0", "tqdm==4.66.2",
                 "loguru==0.7.2", "imageio==2.34.0", "imageio-ffmpeg==0.5.1",
                 "safetensors==0.4.3", "peft==0.13.2", "pyexr==0.5.0",
                 "transformers==4.39.3", "xfuser==0.4.2", "huggingface_hub",
                 "scipy==1.11.4", "matplotlib", "pyyaml", "omegaconf")
    .run_commands(
        "pip install --no-cache-dir "
        "'https://github.com/Dao-AILab/flash-attention/releases/download/v2.6.3/"
        "flash_attn-2.6.3+cu12torch2.4cxx11abiFALSE-cp311-cp311-linux_x86_64.whl' "
        "|| echo 'flash-attn wheel unavailable'")
    .run_commands(
        f"git clone https://github.com/Tencent-Hunyuan/HunyuanWorld-Voyager {REPO}",)
    .run_commands("pip install --no-cache-dir --no-deps "
                  "'git+https://github.com/openai/CLIP.git'",
                  "pip install --no-cache-dir --no-deps "
                  "'git+https://github.com/microsoft/MoGe.git'",
                  "pip install --no-cache-dir --no-deps "
                  "'git+https://github.com/EasternJournalist/utils3d.git@c5daf6f6c244d251f252102d09e9b7bcef791a38'")
    .add_local_dir(str(INPUTS), "/inputs", copy=True)
)

app = modal.App("awmv-t-voyager", image=image)


@app.function(cpu=16, memory=32768, timeout=4 * 3600, volumes={"/w": vol_w})
def download() -> dict:
    import time

    from huggingface_hub import snapshot_download

    t0 = time.time()
    snapshot_download("tencent/HunyuanWorld-Voyager", local_dir=CKPT,
                      allow_patterns=["Voyager/**", "text_encoder_i2v/*.safetensors",
                                      "text_encoder_i2v/*.json", "text_encoder_2/*.safetensors",
                                      "hunyuan-video-i2v-720p/**", "*.json", "LICENSE", "NOTICE"])
    vol_w.commit()
    files = [p for p in Path(CKPT).rglob("*") if p.is_file()]
    return {"files": len(files), "gb": round(sum(p.stat().st_size for p in files) / 1e9, 2),
            "seconds": round(time.time() - t0, 1)}


def _build_input(name: str, dst: Path) -> dict:
    """Render Voyager's conditioning cache from the T01 camera list (the release's routines)."""
    import sys

    import numpy as np
    import torch
    from PIL import Image

    sys.path.insert(0, f"{REPO}/data_engine")
    sys.path.insert(0, REPO)
    from create_input import (create_video_input, depth_to_world_coords_points,
                              render_from_cameras_videos)
    from moge.model.v1 import MoGeModel

    src = Path("/inputs") / name
    image_np = np.array(Image.open(src / "image.png").convert("RGB"))
    H, W = image_np.shape[:2]
    device = torch.device("cuda")
    model = MoGeModel.from_pretrained("Ruicheng/moge-vitl").to(device)
    t = torch.tensor(image_np / 255, dtype=torch.float32, device=device).permute(2, 0, 1)
    out = model.infer(t)
    depth = np.array(out["depth"].detach().cpu(), dtype=np.float64)
    depth[np.isinf(depth)] = depth[~np.isinf(depth)].max() + 1e4
    del model
    torch.cuda.empty_cache()

    c2w = np.load(src / "c2w.npy").astype(np.float64)
    w2c = np.linalg.inv(c2w)
    # The release's own numbers: backproject the depth at full 1280x720 with fx = fy = 256,
    # then render at half resolution with fx = fy = 128 (the same 136 deg field it trained with).
    n = len(w2c)
    K_back = np.array([[256.0, 0.0, W / 2.0], [0.0, 256.0, H / 2.0], [0.0, 0.0, 1.0]])
    K_render = np.array([[128.0, 0.0, (W / 2.0) / 2.0], [0.0, 128.0, (H / 2.0) / 2.0],
                         [0.0, 0.0, 1.0]])
    intrinsics = np.stack([K_render] * n)
    pts = depth_to_world_coords_points(depth, w2c[0], K_back)
    points = pts.reshape(-1, 3)
    colors = image_np.reshape(-1, 3)
    render, mask, dpt = render_from_cameras_videos(points, colors, w2c, intrinsics,
                                                   height=H // 2, width=W // 2)
    dst.mkdir(parents=True, exist_ok=True)
    create_video_input(render, mask, dpt, str(dst), separate=True, ref_image=image_np,
                       ref_depth=depth, Width=W, Height=H)
    (dst / "prompt.txt").write_text((src / "prompt.txt").read_text())
    return {"name": name, "frames": n, "size": [W, H]}


@app.function(gpu="A100-80GB", cpu=8, memory=65536, timeout=5 * 3600,
              volumes={"/w": vol_w, "/r": vol_r}, env={"HF_HOME": "/tmp/hf"})
def run(tag: str = "smoke1", clips: str = "arc_20,arc_10,hover_00", steps: int = 50,
        seed: int = 0, per_clip_timeout_s: int = 1500) -> dict:
    import subprocess
    import time

    import imageio.v2 as imageio
    import numpy as np
    from PIL import Image

    out_root = Path("/r/t01/voyager") / tag
    out_root.mkdir(parents=True, exist_ok=True)
    report = {}
    for name in [c for c in clips.split(",") if c]:
        dst = out_root / name
        done = dst / "manifest.json"
        if done.exists():
            report[name] = json.loads(done.read_text())
            continue
        work = Path("/tmp/in") / name
        t0 = time.time()
        info = _build_input(name, work)
        prompt = (work / "prompt.txt").read_text().strip()
        res = subprocess.run(
            ["python3", "sample_image2video.py", "--model", "HYVideo-T/2",
             "--input-path", str(work), "--prompt", prompt, "--i2v-stability",
             "--infer-steps", str(steps), "--flow-reverse", "--flow-shift", "7.0",
             "--seed", str(seed), "--embedded-cfg-scale", "6.0", "--use-cpu-offload",
             "--save-path", str(Path("/tmp/out") / name)],
            cwd=REPO, capture_output=True, text=True, timeout=per_clip_timeout_s)
        log = (res.stdout or "")[-100000:] + "\n---STDERR---\n" + (res.stderr or "")[-50000:]
        (dst / "infer.log").parent.mkdir(parents=True, exist_ok=True)
        (dst / "infer.log").write_text(log)
        mp4s = sorted((Path("/tmp/out") / name).glob("*.mp4"))
        rec = {"name": name, "returncode": res.returncode, "seconds": time.time() - t0,
               "input": info, "steps": steps, "seed": seed, "n_mp4": len(mp4s)}
        if mp4s:
            import shutil
            shutil.copyfile(mp4s[0], dst / "clip.mp4")
            frames = dst / "frames"
            frames.mkdir(exist_ok=True)
            rd = imageio.get_reader(mp4s[0])
            n = 0
            try:
                for i, fr in enumerate(rd):
                    Image.fromarray(np.asarray(fr)).save(frames / f"{i:03d}.png")
                    n += 1
            finally:
                rd.close()
            rec["frames"] = n
        (dst / "manifest.json").write_text(json.dumps(rec, indent=1))
        vol_r.commit()
        report[name] = rec
        print(name, rec, flush=True)
    (out_root / "summary.json").write_text(json.dumps(report, indent=1))
    vol_r.commit()
    return report


@app.local_entrypoint()
def main(mode: str = "run", tag: str = "smoke1", clips: str = "arc_20,arc_10,hover_00",
         steps: int = 50, spawn: bool = False):
    if mode == "download":
        print(json.dumps(download.remote(), indent=1))
        return
    if spawn:
        call = run.spawn(tag=tag, clips=clips, steps=steps)
        print(json.dumps({"spawned": call.object_id}))
        return
    print(json.dumps(run.remote(tag=tag, clips=clips, steps=steps), indent=1)[:4000])
