"""T14: SolarWM-Wan2.2-5B on fresh inputs, writing under /r/t14/solarwm."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import remote.t13_solarwm as base  # noqa: E402
INPUTS_ROOT = ROOT / "data/t14/inputs"
USD_PER_CLIP = 0.051

vol_w = base.vol_w
vol_r = base.vol_r
image = base.image.add_local_python_source("remote")
app = modal.App("awmv-t14-solarwm", image=image)


@app.function(gpu="A100-80GB", cpu=8, memory=65536, timeout=6 * 3600,
              volumes={"/w": vol_w, "/r": vol_r}, env={"HF_HOME": "/tmp/hf"})
def infer(batch: list, tag: str = "t14A", steps: int = 4,
          frame_num: int = 81, sub: int = 40, seed: int = 42) -> dict:
    import shutil
    import subprocess
    import time
    import uuid

    import imageio.v2 as imageio
    import numpy as np
    from PIL import Image

    base_dir = Path("/tmp/inputs")
    for job in batch:
        d = base_dir / job["clip_id"]
        d.mkdir(parents=True, exist_ok=True)
        for name, data in job["files"].items():
            (d / name).write_bytes(data)
    ids = [job["clip_id"] for job in batch]
    out_root = Path("/r/t14/solarwm") / tag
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
        release = base._build_data(part, work, base_dir)
        out = Path("/tmp/solar_out") / f"{tag}-{uuid.uuid4().hex[:8]}" / "run"
        out.parent.mkdir(parents=True, exist_ok=True)
        cfg = base._write_config(release, out, len(part), steps, frame_num, seed)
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
        names = [n for n in names if base._match(n, keep)]
    return names


@app.local_entrypoint()
def main(set: str = "", tag: str = "t14A", ids: str = "", steps: int = 4,
         seed: int = 42, chunks: int = 4, sub: int = 14, wait: bool = False,
         dry: bool = False):
    if not set:
        raise SystemExit("--set is required")
    chosen = _samples(set, ids)
    if not chosen:
        raise SystemExit(f"no samples under {INPUTS_ROOT / set / 'solarwm'}")
    if dry:
        est = len(chosen) * USD_PER_CLIP
        print(json.dumps({"dry": True, "model": "solarwm", "set": set, "tag": tag,
                          "n_samples": len(chosen), "clips": chosen,
                          "usd_per_clip": USD_PER_CLIP,
                          "est_cost_usd": round(est, 2)}, indent=1), flush=True)
        return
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
