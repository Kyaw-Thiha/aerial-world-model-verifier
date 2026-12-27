"""T13: SolarWM-Wan2.2-5B on fresh inputs sent with each call.

    set -a; . ./.env; set +a
    pixi run modal run --detach remote/t13_solarwm.py::main --set dev --tag t13_dev --ids s1__p03__correct --chunks 4 --seed 42
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "third_party/SolarWM"  # github.com/Junchao-cs/SolarWM at bef02908
INPUTS_ROOT = ROOT / "data/t13/inputs"

vol_w = modal.Volume.from_name("awmv-h2-weights", create_if_missing=False)
vol_r = modal.Volume.from_name("awmv-t-results", create_if_missing=True)
DEST = "/w/solarwm"

_img = (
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
        "pip install --no-cache-dir "
        "'https://github.com/Dao-AILab/flash-attention/releases/download/v2.8.3/"
        "flash_attn-2.8.3+cu12torch2.5cxx11abiFALSE-cp310-cp310-linux_x86_64.whl' "
        "|| echo 'flash-attn wheel unavailable'")
)
if CODE.exists():
    _img = _img.add_local_dir(str(CODE), "/solarwm", copy=True,
                              ignore=[".git", "**/.git", "**/__pycache__", "**/*.pyc"])
_img = _img.run_commands("cd /solarwm && pip install --no-cache-dir --no-deps -e .")
image = _img

app = modal.App("awmv-t13-solarwm", image=image)


@app.function(cpu=16, memory=32768, timeout=4 * 3600, volumes={"/w": vol_w},
              env={"HF_TOKEN": os.environ.get("HF_TOKEN", "")})
def download() -> dict:
    from huggingface_hub import snapshot_download

    token = os.environ["HF_TOKEN"]
    snapshot_download("junchaoh-cs/SolarWM-Wan2.2-5B", local_dir=DEST, token=token,
                      allow_patterns=["config.json", "SolarWM-5B-base/**",
                                      "SolarWM-5B-sgf-stage2-81f/**"])
    vol_w.commit()
    files = sorted(p for p in Path(DEST).rglob("*") if p.is_file())
    return {"files": len(files), "bytes": sum(p.stat().st_size for p in files),
            "biggest": sorted(((p.stat().st_size, str(p.relative_to(DEST)))
                               for p in files), reverse=True)[:6]}


def _match(name: str, keep: list[str]) -> bool:
    return name in keep or name.split("__")[0] in keep


def _build_data(sample_ids: list[str], out_root: Path, base: Path) -> Path:
    import gzip
    import json as _json
    import shutil
    import tarfile

    import imageio.v2 as imageio
    import numpy as np
    from PIL import Image

    release = out_root / "releases-v1"
    raw_dir = release / "raw" / "t13"
    recipe_dir = release / "recipes" / "t13"
    raw_dir.mkdir(parents=True, exist_ok=True)
    recipe_dir.mkdir(parents=True, exist_ok=True)
    shard = raw_dir / "shard.tar"
    rows = []
    with tarfile.open(shard, "w") as tar:
        for sid in sample_ids:
            src = base / sid
            # the dataset wants a video: repeat the conditioning image for all 81 frames
            frames = [Image.open(src / "image.png").convert("RGB")] * 81
            mp4 = raw_dir / f"{sid}.mp4"
            imageio.mimsave(mp4, [np.asarray(f) for f in frames], fps=16,
                            macro_block_size=1)
            poses = np.load(src / "poses.npy").astype("float32")
            npz = raw_dir / f"{sid}.camera.npz"
            np.savez(npz, c2w=poses)
            prompt = (src / "prompt.txt").read_text().strip()
            manifest = {
                "video": {"num_frames": 81, "fps": 16.0, "height": 480, "width": 864},
                "camera": {
                    "array_key": "c2w",
                    "convention": "authoritative_source_c2w_no_axis_flip",
                    "dtype": "float32", "finite": True,
                    "magnitude_audit_seconds": 10.0,
                    "max_camera_abs": 20.0, "max_rel_translation": 20.0,
                    "shape": [81, 4, 4],
                },
                "prompt": {"text": prompt},
                "metadata": {"scene": "t13", "dataset": "t13"},
            }
            for path, arc in ((mp4, f"{sid}.mp4"), (npz, f"{sid}.camera.npz")):
                tar.add(path, arcname=arc)
            rows.append({
                "sample_id": sid, "key": sid, "shard": "raw/t13/shard.tar",
                "fps": 16.0, "num_frames": 81, "start_frame": 0,
                "video_member": f"{sid}.mp4", "camera_member": f"{sid}.camera.npz",
                "manifest": manifest,
            })
            shutil.rmtree(raw_dir / "tmp", ignore_errors=True)
    with gzip.open(recipe_dir / "test-index.jsonl.gz", "wt") as fh:
        for row in rows:
            fh.write(_json.dumps(row) + "\n")
    return release


def _write_config(release: Path, out: Path, count: int, steps: int,
                  frame_num: int, seed: int = 42) -> Path:
    import yaml

    template = Path("/solarwm/configs/solar_wm/wan22_ti2v_5b/infer_stage2_sgf_camera_length.yaml")
    cfg = yaml.safe_load(template.read_text())
    cfg["model"]["base_path"] = f"{DEST}/SolarWM-5B-base"
    cfg["checkpoint"]["path"] = f"{DEST}/SolarWM-5B-sgf-stage2-81f"
    cfg["checkpoint"]["weights"] = ""
    cfg["data"]["index_root"] = str(release)
    cfg["data"]["transport"] = {"kind": "local", "root": str(release)}
    cfg["data"]["test_index"] = "recipes/t13/test-index.jsonl.gz"
    cfg["data"]["pixel_frames"] = frame_num
    cfg["data"]["latent_frames"] = 1 + (frame_num - 1) // 4
    cfg["data"]["max_rel_translation"] = 20.0
    cfg["data"]["max_camera_abs"] = 20.0
    cfg["validation"]["sample_count"] = count
    cfg["validation"]["noise_seed"] = int(seed)
    cfg["validation"]["selection_seed"] = int(seed)
    cfg["validation"]["passes"] = [{
        "name": "model_self_forcing_nfe4", "weights": "model",
        "mode": "autoregressive", "solver": "self_forcing",
        "num_inference_steps": steps,
        "rollout_latent_frames": cfg["data"]["latent_frames"],
    }]
    cfg["inference"] = {"source": "validation", "length": "camera",
                        "output_layout": "transaction_v1",
                        "run_id": f"t13-{out.name}"}
    cfg["runtime"]["output_dir"] = str(out)
    path = Path("/tmp") / f"{out.name}.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


@app.function(gpu="A100-80GB", cpu=8, memory=65536, timeout=6 * 3600,
              volumes={"/w": vol_w, "/r": vol_r}, env={"HF_HOME": "/tmp/hf"})
def infer(batch: list, tag: str = "t13_solarwm", steps: int = 4,
          frame_num: int = 81, sub: int = 40, seed: int = 42) -> dict:
    import shutil
    import subprocess
    import time
    import uuid

    import imageio.v2 as imageio
    import numpy as np
    from PIL import Image

    base = Path("/tmp/inputs")
    for job in batch:
        d = base / job["clip_id"]
        d.mkdir(parents=True, exist_ok=True)
        for name, data in job["files"].items():
            (d / name).write_bytes(data)
    ids = [job["clip_id"] for job in batch]
    out_root = Path("/r/t13/solarwm") / tag
    out_root.mkdir(parents=True, exist_ok=True)

    def _finished(sid: str) -> bool:
        d = out_root / sid
        return (d / "manifest.json").exists() and (d / "clip.mp4").exists() \
            and (d / "frames").is_dir() and any((d / "frames").glob("*.png"))

    todo = [sid for sid in ids if not _finished(sid)]
    done_already = len(ids) - len(todo)
    results = {}
    t_start = time.time()
    for k0 in range(0, len(todo), sub):
        part = todo[k0:k0 + sub]
        work = Path("/tmp") / f"data_{tag}_{k0}"
        work.mkdir(parents=True, exist_ok=True)
        release = _build_data(part, work, base)
        out = Path("/tmp/solar_out") / f"{tag}-{uuid.uuid4().hex[:8]}" / "run"
        out.parent.mkdir(parents=True, exist_ok=True)
        cfg = _write_config(release, out, len(part), steps, frame_num, seed)
        env = dict(os.environ, PYTHONPATH="/solarwm")
        proc = subprocess.run(["python", "-m", "solar", "infer", "--config", str(cfg)],
                              cwd="/solarwm", env=env, capture_output=True, text=True)
        (out_root / f"infer_{k0:04d}.log").write_text(
            proc.stdout[-200000:] + "\n---STDERR---\n" + proc.stderr[-100000:])
        vol_r.commit()
        if proc.returncode != 0:
            raise RuntimeError(f"solar infer failed on sub-batch {k0}: {proc.returncode}")
        for mf in sorted(out.glob("generation/**/slot-*/manifest.json")):
            doc = json.loads(mf.read_text())
            case = doc.get("case", {}) if isinstance(doc, dict) else {}
            sid = str(doc.get("sample_id") or case.get("sample_id") or case.get("key")
                      or mf.parent.name)
            mp4 = mf.parent / "video.mp4"
            if not mp4.exists():
                continue
            t_clip = time.time()
            d = out_root / sid / "frames"
            d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(mp4, out_root / sid / "clip.mp4")
            reader = imageio.get_reader(mp4)
            n = 0
            try:
                for i, fr in enumerate(reader):
                    Image.fromarray(np.asarray(fr)).save(d / f"{i:03d}.png")
                    n += 1
            finally:
                reader.close()
            manifest = {"ok": True, "model": "solarwm", "tag": tag, "clip_id": sid,
                        "frames": n, "steps": steps, "frame_num": frame_num,
                        "seed": seed, "mp4_bytes": mp4.stat().st_size,
                        "seconds": time.time() - t_clip}
            (out_root / sid / "manifest.json").write_text(json.dumps(manifest, indent=1))
            results[sid] = manifest
        vol_r.commit()
        print("sub-batch", k0, len(part), "generated", len(results), flush=True)
    return {"tag": tag, "n_samples": len(ids), "already_done": done_already,
            "generated": len(results), "seconds": time.time() - t_start,
            "output_root": str(out_root), "steps": steps, "seed": seed,
            "clips": results}


def _samples(set_name: str, ids: str = "") -> list[str]:
    root = INPUTS_ROOT / set_name / "solarwm"
    if not root.is_dir():
        raise SystemExit(f"no inputs folder {root}")
    names = sorted(p.name for p in root.iterdir()
                   if p.is_dir() and (p / "image.png").exists()
                   and (p / "poses.npy").exists())
    keep = [s for s in ids.split(",") if s]
    if keep:
        names = [n for n in names if _match(n, keep)]
    return names


@app.local_entrypoint()
def main(set: str = "", tag: str = "t13_solarwm", ids: str = "", steps: int = 4,
         seed: int = 42, chunks: int = 4, sub: int = 14, wait: bool = False):
    if not set:
        raise SystemExit("--set is required")
    chosen = _samples(set, ids)
    if not chosen:
        raise SystemExit(f"no samples under {INPUTS_ROOT / set / 'solarwm'}")
    parts = [chosen[k::chunks] for k in range(chunks)]
    calls = []
    for part in parts:
        if not part:
            continue
        batch = []
        for sid in part:
            d = INPUTS_ROOT / set / "solarwm" / sid
            files = {p.name: p.read_bytes() for p in sorted(d.iterdir()) if p.is_file()}
            batch.append({"clip_id": sid, "files": files})
        calls.append(infer.spawn(batch, tag=tag, steps=steps, sub=sub, seed=seed))
    print(json.dumps({"model": "solarwm", "set": set, "tag": tag, "seed": seed,
                      "steps": steps, "n_samples": len(chosen),
                      "clips": chosen, "chunks": [len(p) for p in parts if p],
                      "call_ids": [c.object_id for c in calls]}, indent=1), flush=True)
    if wait:
        res = [c.get() for c in calls]
        print(json.dumps(res, indent=1)[:4000])
