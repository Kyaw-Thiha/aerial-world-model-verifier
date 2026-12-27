"""T13: MUSIQ on the first second, last second and start picture of a tag.

    set -a; . ./.env; set +a
    pixi run modal run --detach remote/t13_quality.py::main --set test --model solarwm --tag t13_test
"""
from __future__ import annotations

import json
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
INPUTS_ROOT = ROOT / "data/t13/inputs"

app = modal.App("awmv-t13-quality")

r_vol = modal.Volume.from_name("awmv-t-results", create_if_missing=True)
R_DATA = "/r"

image = (
    modal.Image.from_registry("nvidia/cuda:12.4.1-runtime-ubuntu22.04", add_python="3.10")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install("torch==2.3.0", "torchvision==0.18.0",
                 index_url="https://download.pytorch.org/whl/cu121")
    .pip_install("numpy==1.26.4", "opencv-python-headless==4.10.0.84", "pillow",
                 "pyiqa==0.1.13", "scipy")
)


def _tensor(f):
    import numpy as np
    import torch

    return torch.from_numpy(np.ascontiguousarray(f)).permute(2, 0, 1).float().div(255)[None]


def _decode_video(path):
    import cv2

    cap = cv2.VideoCapture(str(path))
    fps = float(cap.get(cv2.CAP_PROP_FPS)) or 16.0
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
    cap.release()
    return frames, fps


def _musiq_values(metric, frames, device):
    import torch

    vals = []
    with torch.no_grad():
        for f in frames:
            vals.append(float(metric(_tensor(f).to(device)).item()))
    return vals


@app.function(image=image, volumes={R_DATA: r_vol}, cpu=4, memory=8192, timeout=7200,
              max_containers=4)
def score_tag(set: str, model: str, tag: str, clips: list, out_job: str) -> dict:
    import io
    import time

    import numpy as np
    import pyiqa
    import torch
    from PIL import Image

    out_path = Path(R_DATA) / "t13" / "quality" / f"{out_job}.json"
    if out_path.exists():
        return json.loads(out_path.read_text())
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    musiq = pyiqa.create_metric("musiq", device=dev)
    t0 = time.time()
    out = {"set": set, "model": model, "tag": tag, "out_job": out_job, "clips": {}}
    for item in clips:
        cid = item["clip_id"]
        rec: dict = {"clip_id": cid}
        mp4 = Path(R_DATA) / "t13" / model / tag / cid / "clip.mp4"
        if mp4.exists():
            frames, fps = _decode_video(mp4)
            n1 = max(1, int(round(fps)))
            first = frames[:n1]
            last = frames[-n1:] if frames else []
            fv = _musiq_values(musiq, first, dev)
            lv = _musiq_values(musiq, last, dev)
            rec.update({
                "frames": len(frames), "fps": fps,
                "first_s": fv, "first_s_med": float(np.median(fv)) if fv else None,
                "last_s": lv, "last_s_med": float(np.median(lv)) if lv else None,
            })
        else:
            rec["error"] = "missing_clip"
        pic = item.get("image")
        if pic:
            arr = np.asarray(Image.open(io.BytesIO(pic)).convert("RGB"))
            vals = _musiq_values(musiq, [arr], dev)
            rec["start"] = vals[0]
            rec["start_med"] = float(np.median(vals))
        else:
            rec["start"] = None
            rec["start_med"] = None
        out["clips"][cid] = rec
        print(cid, rec.get("first_s_med"), rec.get("last_s_med"), rec.get("start_med"),
              flush=True)
    out["seconds"] = time.time() - t0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(out_path.name + ".tmp")
    tmp.write_text(json.dumps(out, indent=1))
    tmp.replace(out_path)
    r_vol.commit()
    return out


def _clips(set_name: str, model: str) -> list[dict]:
    root = INPUTS_ROOT / set_name / model
    if not root.is_dir():
        raise SystemExit(f"no inputs folder {root}")
    out = []
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        img = d / "image.png"
        out.append({"clip_id": d.name,
                    "image": img.read_bytes() if img.exists() else None})
    return out


@app.local_entrypoint()
def main(set: str = "", model: str = "solarwm", tag: str = "t13", wait: bool = False):
    if not set:
        raise SystemExit("--set is required")
    if model not in ("solarwm", "sana"):
        raise SystemExit(f"--model must be solarwm or sana, got {model}")
    clips = _clips(set, model)
    if not clips:
        raise SystemExit(f"no clips under {INPUTS_ROOT / set / model}")
    out_job = f"{set}__{model}__{tag}"
    call = score_tag.spawn(set, model, tag, clips, out_job)
    info = {"set": set, "model": model, "tag": tag, "out_job": out_job,
            "clips": [c["clip_id"] for c in clips],
            "volume_path": f"/r/t13/quality/{out_job}.json",
            "call_id": call.object_id}
    print(json.dumps(info, indent=1), flush=True)
    if wait:
        print(json.dumps(call.get(), indent=1)[:4000])
