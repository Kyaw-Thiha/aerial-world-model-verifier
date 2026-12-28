# UNTESTED: not run on Modal yet
"""T15: SANA-WM loaded once per machine, then looped over the clips. MP4 only, no PNGs.

    pixi run modal run --detach remote/t15_sana.py::main --set testA --tag t15A --shards 2

First paid use: make one old clip again with the same seed, compare with the saved video, and stop
if they differ (see docs/STATUS.md).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import remote.t14_sana as t14  # noqa: E402

base = t14.base
app = modal.App("awmv-t15-sana", image=t14.image)


@app.function(gpu="A100-80GB", cpu=8, memory=65536, timeout=8 * 3600, scaledown_window=2,
              volumes={"/w": base.vol_w, "/r": base.vol_r},
              env={"HF_TOKEN": os.environ.get("HF_TOKEN", ""), "HF_HOME": "/w/hf"})
def generate(batch: list, tag: str = "t15A", step: int = 20, num_frames: int = 81,
             seed: int = 42) -> dict:
    import shutil
    import time

    os.environ.update(HF_HOME="/w/hf", TOKENIZERS_PARALLELISM="false")
    os.chdir("/sana")
    sys.path.insert(0, "/sana")
    import pyrallis
    import torch
    from PIL import Image

    import inference_video_scripts.wm.inference_sana_wm as wm  # NVIDIA's script, as a module

    out_root = Path("/r/t15/sana") / tag
    pipeline, config, clips = None, None, {}
    for job in batch:
        sid = job["clip_id"]
        dst = out_root / sid
        if (dst / "manifest.json").exists() and (dst / "clip.mp4").exists():
            clips[sid] = json.loads((dst / "manifest.json").read_text())
            continue
        d = Path("/tmp/inputs") / sid
        d.mkdir(parents=True, exist_ok=True)
        for name, data in job["files"].items():
            (d / name).write_bytes(data)
        work = Path("/tmp") / f"sana_{tag}_{sid}"
        # the same command line as remote/t14_sana.py, parsed by NVIDIA's own parser
        sys.argv = ["inference_sana_wm.py",
                    "--image", str(d / "image.png"), "--prompt", str(d / "prompt.txt"),
                    "--camera", str(d / "camera.npy"), "--intrinsics", str(d / "intrinsics.npy"),
                    "--num_frames", str(num_frames), "--fps", "16", "--step", str(step),
                    "--seed", str(seed), "--no_refiner", "--offload_vae", "--no_action_overlay",
                    "--config", f"{base.DEST}/config.yaml",
                    "--model_path", f"{base.DEST}/dit/sana_wm_1600m_720p.safetensors",
                    "--output_dir", str(work), "--name", sid]
        t0 = time.time()
        args = wm._build_parser().parse_args()
        logger = wm.get_root_logger()
        c2w_full = wm._resolve_trajectory(args)
        n = wm._snap_num_frames(min(args.num_frames, c2w_full.shape[0]), stride=8,
                                upper_bound=c2w_full.shape[0])
        cropped, src, resized, offset = wm.resize_and_center_crop(Image.open(args.image).convert("RGB"))
        intr = wm.transform_intrinsics_for_crop(wm.load_intrinsics(args.intrinsics, n),
                                                src, resized, offset)
        if pipeline is None:
            config = pyrallis.parse(config_class=wm.InferenceConfig,
                                    config_path=wm.resolve_hf_path(args.config), args=[])
            pipeline = wm.SanaWMPipeline(
                config=config, model_path=wm.resolve_hf_path(args.model_path),
                device=torch.device("cuda"), refiner=None, offload_vae=args.offload_vae,
                offload_refiner=args.offload_refiner, logger=logger)
            print(f"loaded in {time.time() - t0:.1f}s", flush=True)
        algo = args.sampling_algo
        if algo == "auto":
            vis = config.scheduler.vis_sampler
            algo = vis if vis in {"chunk_flow_euler", "self_forcing"} else "flow_euler_ltx"
        params = wm.GenerationParams(
            num_frames=n, fps=args.fps, step=args.step, cfg_scale=args.cfg_scale,
            flow_shift=args.flow_shift, seed=args.seed, negative_prompt=args.negative_prompt,
            sampling_algo=algo, chunk_interval_k=args.chunk_interval_k,
            num_cached_blocks=args.num_cached_blocks, sink_token=args.sink_token,
            num_frame_per_block=args.num_frame_per_block, denoising_step_list=None,
            save_stage1=args.save_stage1)
        prompt = args.prompt.read_text(encoding="utf-8", errors="replace").strip()
        out = pipeline.generate(cropped, prompt, c2w_full[:n], intr, params)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        mp4 = wm.write_video(args.output_dir, sid, out["video"], args.fps, logger)
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(mp4, dst / "clip.mp4")
        meta = json.loads((d / "meta.json").read_text()) if (d / "meta.json").exists() else {}
        clips[sid] = {"ok": True, "model": "sana", "tag": tag, "clip_id": sid, "frames": n,
                      "seconds": time.time() - t0, "steps": step, "num_frames": num_frames,
                      "seed": seed, "path": meta.get("path"), "picture": meta.get("picture"),
                      "arm": meta.get("arm"), "level": meta.get("level"),
                      "mp4_bytes": mp4.stat().st_size}
        (dst / "manifest.json").write_text(json.dumps(clips[sid], indent=1))
        base.vol_r.commit()
        print(sid, n, f"{clips[sid]['seconds']:.1f}s", flush=True)
    return {"tag": tag, "n_clips": len(clips), "clips": clips}


@app.local_entrypoint()
def main(set: str = "", tag: str = "t15A", ids: str = "", steps: int = 20, seed: int = 42,
         shards: int = 1, num_frames: int = 81, wait: bool = False, dry: bool = False):
    chosen = t14._samples(set, ids) if set else []
    if not chosen:
        raise SystemExit("--set with at least one sample is required")
    if dry:
        print(json.dumps({"dry": True, "n_samples": len(chosen), "clips": chosen}), flush=True)
        return
    calls = []
    for part in [chosen[k::shards] for k in range(shards) if chosen[k::shards]]:
        batch = [{"clip_id": sid, "files": {p.name: p.read_bytes() for p in sorted(
            (t14.INPUTS_ROOT / set / "sana" / sid).iterdir()) if p.is_file()}} for sid in part]
        calls.append(generate.spawn(batch, tag=tag, step=steps, num_frames=num_frames, seed=seed))
    print(json.dumps({"call_ids": [c.object_id for c in calls]}), flush=True)
    if wait:
        print(json.dumps([c.get() for c in calls], indent=1)[:4000])
