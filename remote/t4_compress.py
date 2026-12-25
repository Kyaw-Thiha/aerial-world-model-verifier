"""Task 4: VAE encode-decode of known-tilt development clips, then the T01 tilt reader.

Each of the 48 selected development clips (results/t4/clips.csv) is cut to its pre-registered
81-frame window at 16 fps, resized to the generator's input size, encoded and decoded with that
generator's own video autoencoder, saved before and after as PNG, and read by the same GeoCalib
reader as T01 (224 centre square crop, focal prior 199.111 px at 224).  No diffusion is run.

    set -a; . ./.env; set +a
    pixi run modal run remote/t4_compress.py::main --model solarwm --limit 1 --tag test
    pixi run modal run remote/t4_compress.py::main --model solarwm --tag run1
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SELECTION = ROOT / "results/t4/clips.csv"
WIN = 81
SRC_FPS = 30.0
OUT_FPS = 16.0
SIZES = {"solarwm": (864, 480), "sana": (1280, 704)}
FOCAL_224 = 320.0 * 224.0 / 360.0   # 90 deg horizontal on 640x360, centre square at 224
SOLARWM_COMMIT = "bef02908b22264c530efff11645be02dbbf6e45a"
SANA_COMMIT = "3c6650a6f47d41de2fd50a216cd138951d7cbafa"

vol_h2 = modal.Volume.from_name("awmv-h2-weights", create_if_missing=False)
vol_x = modal.Volume.from_name("awmv-x-weights", create_if_missing=False)
vol_r = modal.Volume.from_name("awmv-t4-results", create_if_missing=True)


def _load_clips() -> list[dict]:
    """Read the committed clip list; runs on the local client only, never inside a container."""
    rows = list(csv.DictReader(open(SELECTION)))
    assert len(rows) == 48
    for r in rows:
        assert (ROOT / f"data/n05/videos/{r['clip_id']}.mp4").exists(), r["clip_id"]
    return [{"clip_id": r["clip_id"], "t0_s": float(r["t0_s"]),
             "n_frames": int(r["n_frames"])} for r in rows]


_SELECTED_FILES: set[str] | None = None


def _ignore_unselected(path: Path) -> bool:
    """Modal build-time filter: copy only the selected mp4s into /inputs."""
    if path.suffix != ".mp4":
        return False
    global _SELECTED_FILES
    if _SELECTED_FILES is None:
        _SELECTED_FILES = {r["clip_id"] + ".mp4" for r in csv.DictReader(open(SELECTION))}
    return path.name not in _SELECTED_FILES


# The SolarWM layer order follows remote/t01_solarwm.py so its apt/pip layers hit the image cache.
image_solarwm = (
    modal.Image.from_registry("nvidia/cuda:12.4.1-devel-ubuntu22.04", add_python="3.10")
    .apt_install("git", "libgl1", "libglib2.0-0", "ffmpeg", "ninja-build")
    .run_commands(
        "pip install --no-cache-dir torch==2.5.1 torchvision==0.20.1 "
        "--index-url https://download.pytorch.org/whl/cu124")
    .pip_install("numpy<2", "scipy", "pandas", "pillow", "opencv-python-headless",
                 "decord", "einops", "safetensors", "ftfy", "omegaconf", "regex",
                 "pyyaml", "tqdm", "imageio", "imageio-ffmpeg", "av",
                 "diffusers==0.38.0", "transformers==5.12.1", "peft==0.20.0",
                 "huggingface_hub")
    .run_commands(
        "git clone https://github.com/Junchao-cs/SolarWM.git /solarwm && cd /solarwm && "
        f"git checkout {SOLARWM_COMMIT} && pip install --no-cache-dir --no-deps -e .")
    .add_local_dir(ROOT / "data/n05/videos", "/inputs", copy=True, ignore=_ignore_unselected)
    .add_local_python_source("src")
)

# Same image as remote/x01_sana.py up to the release's own sanity import.
image_sana = (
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
    .add_local_dir(ROOT / "data/n05/videos", "/inputs", copy=True, ignore=_ignore_unselected)
    .add_local_python_source("src")
)

# Same reader image as remote/t01_readers.py.
from src.remote_common import GEOCALIB_COMMIT  # noqa: E402

image_reader = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0")
    .pip_install("numpy<2", "scipy", "pandas", "pyyaml", "opencv-python-headless==4.10.0.84",
                 "torch==2.4.1", "torchvision==0.19.1", "matplotlib", "kornia", "gdown",
                 "huggingface_hub", "omegaconf", "poselib")
    .run_commands(f"pip install git+https://github.com/cvg/GeoCalib@{GEOCALIB_COMMIT}")
    .add_local_python_source("src")
)

app = modal.App("awmv-t4-compress")


def _extract_window(path: Path, t0: float) -> list:
    """The 81 nearest source frames (RGB uint8) at the pre-registered window."""
    import cv2
    import numpy as np

    idx = np.floor(SRC_FPS * (t0 + np.arange(WIN) / OUT_FPS) + 0.5).astype(int)
    frames, i = [], 0
    cap = cv2.VideoCapture(str(path))
    try:
        while len(frames) < WIN:
            ok, fr = cap.read()
            if not ok:
                break
            if i == idx[len(frames)]:
                frames.append(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
            i += 1
    finally:
        cap.release()
    if len(frames) != WIN:
        raise RuntimeError(f"{path.name}: got {len(frames)} of {WIN} frames (last index {idx[-1]})")
    return frames


def _pad_to_generator_input(frames: list, size: tuple[int, int]) -> list:
    """Scale to the target height (bicubic) and edge-pad width, as prepare_image does."""
    import numpy as np
    from PIL import Image

    W, H = size
    out = []
    for fr in frames:
        im = Image.fromarray(fr)
        nw = max(1, int(round(im.width * H / im.height)))
        im = im.resize((nw, H), Image.BICUBIC)
        left = (W - nw) // 2
        right = W - nw - left
        canvas = Image.new("RGB", (W, H))
        canvas.paste(im, (left, 0))
        if left:
            canvas.paste(im.crop((0, 0, 1, H)).resize((left, H)), (0, 0))
        if right:
            canvas.paste(im.crop((nw - 1, 0, nw, H)).resize((right, H)), (W - right, 0))
        out.append(np.asarray(canvas, dtype=np.uint8))
    return out


def _save_pngs(frames, d: Path) -> None:
    from PIL import Image

    d.mkdir(parents=True, exist_ok=True)
    for k, fr in enumerate(frames):
        Image.fromarray(fr).save(d / f"{k:03d}.png")
    if len(list(d.glob("*.png"))) != WIN:
        raise RuntimeError(f"{d}: expected {WIN} PNG frames")


def _count(d: Path) -> int:
    return len(list(d.glob("*.png"))) if d.is_dir() else 0


def _to_uint8_nhwc(x):
    """Convert decoded (B, T, C, H, W) in [-1, 1] to (T, H, W, 3) uint8."""
    import torch

    a = x[0].float().clamp(-1, 1).mul(0.5).add(0.5).mul(255).round()
    return a.permute(0, 2, 3, 1).to("cpu", dtype=torch.uint8).numpy()


def _run_clips(model: str, clips: list[dict], tag: str, force: bool, compress_one) -> dict:
    """Shared skip-if-done loop: compress_one(before_frames) -> after_frames."""
    import time

    root = Path("/r/t4") / tag / model
    t0 = time.time()
    out = {"model": model, "tag": tag, "n_requested": len(clips), "done": 0, "skipped": 0}
    for c in clips:
        cid = c["clip_id"]
        d = root / cid
        if (not force and (d / "meta.json").exists()
                and _count(d / "before") == WIN and _count(d / "after") == WIN):
            out["skipped"] += 1
            continue
        tc = time.time()
        before = _pad_to_generator_input(
            _extract_window(Path("/inputs") / f"{cid}.mp4", c["t0_s"]), SIZES[model])
        after = compress_one(before)
        if len(after) != WIN or after[0].shape != before[0].shape:
            raise RuntimeError(f"{cid}: decoded {len(after)} frames of shape "
                               f"{None if not len(after) else after[0].shape}, wanted {WIN} of "
                               f"{before[0].shape}")
        _save_pngs(before, d / "before")
        _save_pngs(after, d / "after")
        (d / "meta.json").write_text(json.dumps({
            "clip_id": cid, "model": model, "tag": tag, "t0_s": c["t0_s"],
            "size": SIZES[model], "seconds": time.time() - tc,
            "vae": "see configs/t4_reader_compression_prereg.yaml"}, indent=1))
        vol_r.commit()
        out["done"] += 1
        print(f"{model} {cid} {time.time() - tc:.1f}s", flush=True)
    out["seconds"] = time.time() - t0
    return out


@app.function(image=image_solarwm, gpu="A100-80GB", cpu=8, memory=65536,
              timeout=2 * 3600, max_containers=2, volumes={"/w": vol_h2, "/r": vol_r})
def compress_solarwm(clips: str, tag: str = "run1", force: bool = False) -> dict:
    import numpy as np
    import torch
    from solar.backends.wan22.runtime.components import Wan5BVAE

    vae = Wan5BVAE("/w/solarwm/SolarWM-5B-base/vae/Wan2.2_VAE.pth").to(
        "cuda", dtype=torch.bfloat16)

    def compress_one(before):
        x = torch.from_numpy(np.stack(before).transpose(0, 3, 1, 2)).float() / 127.5 - 1.0
        x = x.permute(1, 0, 2, 3).unsqueeze(0).to("cuda", dtype=torch.bfloat16).contiguous()
        with torch.no_grad():
            z = vae.encode(x)
            rec = vae.decode(z.to(torch.bfloat16), use_cache=False)
        return list(_to_uint8_nhwc(rec))

    return _run_clips("solarwm", json.loads(clips), tag, force, compress_one)


@app.function(image=image_sana, gpu="A100-80GB", cpu=8, memory=65536,
              timeout=2 * 3600, max_containers=2, volumes={"/w": vol_x, "/r": vol_r})
def compress_sana(clips: str, tag: str = "run1", force: bool = False) -> dict:
    import os

    # "/" on the path makes the checkout folder /sana shadow the package sana inside it
    sys.path[:] = ["/sana"] + [p for p in sys.path if p not in ("", "/", "/sana")]
    os.chdir("/sana")
    from types import SimpleNamespace

    import numpy as np
    import torch
    import yaml
    from diffusion.model.builder import get_vae, vae_decode, vae_encode
    from diffusion.model.utils import get_weight_dtype

    cfg = SimpleNamespace(**yaml.safe_load(open("/w/sana/config.yaml"))["vae"])
    cfg.vae_pretrained = "/w/sana"
    dtype = get_weight_dtype(cfg.weight_dtype)
    vae = get_vae(cfg.vae_type, cfg.vae_pretrained, device="cuda", dtype=dtype, config=cfg)
    if hasattr(vae, "enable_tiling"):
        vae.enable_tiling()
    if hasattr(vae, "use_framewise_encoding"):
        vae.use_framewise_encoding = True
        vae.use_framewise_decoding = True
        vae.tile_sample_stride_num_frames = getattr(cfg, "tile_sample_stride_num_frames", 64)
        vae.tile_sample_min_num_frames = getattr(cfg, "tile_sample_min_num_frames", 96)

    def compress_one(before):
        x = torch.from_numpy(np.stack(before).transpose(0, 3, 1, 2)).float() / 127.5 - 1.0
        x = x.permute(1, 0, 2, 3).unsqueeze(0).to("cuda", dtype=dtype).contiguous()
        with torch.no_grad():
            z = vae_encode(cfg.vae_type, vae, x, device="cuda")
            rec = vae_decode(cfg.vae_type, vae, z.to(dtype=dtype))
        if isinstance(rec, list):
            rec = torch.stack(rec, dim=0)
        return list(_to_uint8_nhwc(rec.permute(0, 2, 1, 3, 4)))   # decoder gives B,C,T,H,W

    return _run_clips("sana", json.loads(clips), tag, force, compress_one)


@app.function(image=image_reader, gpu="A10", cpu=4, memory=16384, timeout=3600,
              max_containers=2, volumes={"/r": vol_r}, env={"HF_HOME": "/tmp/hf"})
def depicted(model: str, clips: str, tag: str = "run1", force: bool = False) -> dict:
    """Read gravity with the T01 reader feed on the before and after PNG frames."""
    import time

    import cv2
    import numpy as np
    import torch
    from geocalib import GeoCalib

    from src.remote_common import gate_row

    device = "cuda" if torch.cuda.is_available() else "cpu"
    gc = GeoCalib(weights="pinhole").to(device)
    root = Path("/r/t4") / tag / model
    out_dir = Path("/r/t4") / tag / "depicted"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = json.loads(clips)
    size = 224
    f = FOCAL_224
    fov_deg = 2.0 * np.degrees(np.arctan((size / 2.0) / f))
    summary_path = out_dir / f"{model}_summary.json"
    done = {}
    if summary_path.exists() and not force:
        done = {r["clip_id"]: r for r in json.loads(summary_path.read_text())["clips"]}
    info = {"model": model, "tag": tag, "f_px": float(f), "fov_deg": float(fov_deg),
            "size": size, "clips": []}
    t0 = time.time()
    for c in rows:
        cid = c["clip_id"]
        if cid in done and not force:
            info["clips"].append(done[cid])
            continue
        tc = time.time()
        n_rows = 0
        for pass_name in ("before", "after"):
            frames = sorted((root / cid / pass_name).glob("*.png"))
            if len(frames) != WIN:
                raise RuntimeError(f"{root / cid / pass_name}: {len(frames)} PNG frames")
            with (out_dir / f"{model}_{pass_name}_{cid}.jsonl").open("w") as fh:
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
                    row = gate_row(res, {"frame": p.name, "clip_id": cid,
                                         "frame_std": float(img.std()), "orig_size": orig,
                                         "model": model, "tag": tag, "pass": pass_name})
                    fh.write(json.dumps(row) + "\n")
                    n_rows += 1
        vol_r.commit()
        rec = {"clip_id": cid, "rows": n_rows, "seconds": time.time() - tc}
        info["clips"].append(rec)
        print(model, cid, n_rows, f"{time.time() - tc:.1f}s", flush=True)
        summary_path.write_text(json.dumps({**info, "seconds": time.time() - t0}, indent=1))
        vol_r.commit()
    info["seconds"] = time.time() - t0
    summary_path.write_text(json.dumps(info, indent=1))
    vol_r.commit()
    return {k: v for k, v in info.items() if k != "clips"} | {"n_clips": len(info["clips"])}


ESTIMATE = {
    "gpu_usd_per_s": {"A100-80GB": 0.000747, "A10": 0.000275},
    "full_run": (
        "48 clips x 2 models: compress 3-15 s/clip on A100-80GB = 0.22-1.08 USD; "
        "reader 48 clips x 2 passes x 2 models at 20-43 s/clip-pass on A10 = 1.06-2.27 USD; "
        "total 1.3-3.4 USD, expected about 2.0 USD"),
    "source": "modal.com/pricing 2026-12-25: A100-80GB $0.000747/s, A10 $0.000275/s",
}


@app.local_entrypoint()
def main(model: str = "solarwm", limit: int = 0, tag: str = "run1", force: bool = False,
         stage: str = "all"):
    if model not in ("solarwm", "sana"):
        raise SystemExit("model must be solarwm or sana")
    all_clips = _load_clips()
    chosen = all_clips[:limit] if limit else all_clips
    payload = json.dumps(chosen)
    print("cost estimate:", json.dumps(ESTIMATE, indent=1), flush=True)
    print(f"{model}: {len(chosen)} clips, tag {tag}", flush=True)
    if stage in ("all", "compress"):
        fn = compress_solarwm if model == "solarwm" else compress_sana
        res = fn.remote(clips=payload, tag=tag, force=force)
        print("compress:", json.dumps(res, indent=1), flush=True)
    if stage in ("all", "reader"):
        res = depicted.remote(model=model, clips=payload, tag=tag, force=force)
        print("reader:", json.dumps(res, indent=1), flush=True)
