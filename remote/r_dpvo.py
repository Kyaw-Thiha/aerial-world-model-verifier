"""Track R: DPVO on the X01 generated clips (pose-adherence baseline, B1).

The estimator is Track A/N's build and settings (commit ``0ac95b6``, 48 patches, removal 12,
optimisation 8, lifetime 5), the only estimator cached for the other populations, so the
baseline uses one estimator everywhere.  Intrinsics are unknown for generated video; 90 deg
horizontal field of view is assumed, exactly as Track N04 did (its focal sensitivity moved the
5 s propagated error by <= 0.5 deg).

Inputs: ``awmv-x-results`` read-only (clip.mp4 for SolarWM/SANA; frames/*.png for ANWM).
Outputs: ``awmv-r-data`` under ``/r/poses/gen/<model>/<clip>.npz`` + ``/r/runs/``.

Cost estimate posted before the run: 76 clips, each 16-81 frames, ~3-6 s of measured DPVO
wall time at 1.10 USD/h -> under 0.10 USD of compute; the container start dominates.  Cap for
this run: 0.60 USD.

    modal run remote/r_dpvo.py
    modal run remote/r_dpvo.py --models solarwm
"""
from __future__ import annotations

import json
from pathlib import Path

import modal

app = modal.App("awmv-r-dpvo")

r_vol = modal.Volume.from_name("awmv-r-data", create_if_missing=True)
x_vol = modal.Volume.from_name("awmv-x-results")
a_vol = modal.Volume.from_name("awmv-a-data")

R_DATA = "/r-data"
X_DATA = "/x-data"
A_DATA = "/a-data"
DPVO_COMMIT = "0ac95b656d1fda91c271d2a106460d19ad966fc7"
DPVO_ROOT = "/root/DPVO"
EIGEN_ZIP = "https://gitlab.com/libeigen/eigen/-/archive/3.4.0/eigen-3.4.0.zip"

image = (
    modal.Image.from_registry("nvidia/cuda:12.4.1-devel-ubuntu22.04", add_python="3.10")
    .apt_install("git", "wget", "unzip", "build-essential", "clang", "libgl1", "libglib2.0-0")
    .pip_install("wheel", "setuptools")
    .pip_install("torch==2.3.0", "torchvision==0.18.0",
                 index_url="https://download.pytorch.org/whl/cu121")
    .run_commands("pip install torch-scatter -f https://data.pyg.org/whl/torch-2.3.0+cu121.html")
    .pip_install("numpy==1.26.4", "pandas", "pyyaml", "einops",
                 "pypose", "kornia", "plyfile", "yacs", "evo", "tqdm", "numba", "matplotlib",
                 "scipy")
    .env({"TORCH_CUDA_ARCH_LIST": "8.6"})
    .run_commands(
        f"git clone https://github.com/princeton-vl/DPVO {DPVO_ROOT}",
        f"cd {DPVO_ROOT} && git checkout {DPVO_COMMIT}",
        f"cd {DPVO_ROOT} && wget -q {EIGEN_ZIP} -O eigen.zip && unzip -q eigen.zip -d thirdparty",
        f"cd {DPVO_ROOT} && pip install --no-build-isolation .",
    )
    .pip_install("opencv-python-headless==4.10.0.84")
)


def _run_dpvo(frames, intr, fps, unit):
    import sys
    import time

    import numpy as np
    import torch

    sys.path.insert(0, DPVO_ROOT)
    from dpvo.config import cfg
    from dpvo.dpvo import DPVO

    h, w = frames[0].shape[:2]
    h, w = h - h % 16, w - w % 16
    fx, fy, cx, cy = [float(v) for v in intr]
    K = np.array([fx, fy, cx, cy], dtype=np.float32)
    weights = Path(A_DATA) / "dpvo_models" / "dpvo.pth"
    cfg.merge_from_file(f"{DPVO_ROOT}/config/default.yaml")
    cfg.PATCHES_PER_FRAME = 48
    cfg.REMOVAL_WINDOW = 12
    cfg.OPTIMIZATION_WINDOW = 8
    cfg.PATCH_LIFETIME = 5
    slam = DPVO(cfg, str(weights), ht=h, wd=w, viz=False)
    t0 = time.time()
    with torch.no_grad():
        for t, f in enumerate(frames):
            arr = np.ascontiguousarray(f[:h, :w])
            im = torch.from_numpy(arr)[None].repeat(3, 1, 1) if arr.ndim == 2 else \
                torch.from_numpy(arr).permute(2, 0, 1)
            if im.shape[0] == 1:
                im = im.repeat(3, 1, 1)
            slam(t, im.cuda(), torch.from_numpy(K).cuda())
    wall = time.time() - t0
    poses, _ = slam.terminate()
    poses = np.asarray(poses, dtype=np.float64)
    from scipy.spatial.transform import Rotation
    c2w = np.tile(np.eye(4), (len(poses), 1, 1))
    if len(poses):
        q = poses[:, 3:7]
        q = q / np.linalg.norm(q, axis=1, keepdims=True)
        c2w[:, :3, :3] = Rotation.from_quat(q).as_matrix()
        c2w[:, :3, 3] = poses[:, :3]
    return {"c2w": c2w, "t": np.arange(len(poses), dtype=np.float64) / fps,
            "n_input": int(len(frames)), "n_pose": int(len(poses)), "wall_s": float(wall),
            "fps": float(fps), "intr": [fx, fy, cx, cy], "unit": unit,
            "gpu": torch.cuda.get_device_name(0),
            "peak_gpu_gb": float(torch.cuda.max_memory_allocated() / 1e9)}


SPECS = [("solarwm", "d42"), ("solarwm", "d43"), ("sana", "full"), ("anwm", "C")]


@app.function(image=image, volumes={R_DATA: r_vol, X_DATA: x_vol, A_DATA: a_vol},
              gpu="A10", timeout=3600, max_containers=4)
def gen(model: str, tag: str, clip: str, fov_deg: float = 90.0, force: bool = False) -> dict:
    import cv2
    import numpy as np

    out_npz = Path(R_DATA) / "r" / "poses" / "gen2" / f"{model}__{tag}" / f"{clip}.npz"
    out_json = Path(R_DATA) / "r" / "runs2" / f"gen__{model}__{tag}__{clip}.json"
    if out_npz.exists() and not force:
        return json.loads(out_json.read_text())
    base = Path(X_DATA) / "x01" / model / tag / clip
    mp4 = base / "clip.mp4"
    frames = []
    if mp4.exists():
        cap = cv2.VideoCapture(str(mp4))
        fps = float(cap.get(cv2.CAP_PROP_FPS)) or 16.0
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            frames.append(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY))
        cap.release()
    else:
        pngs = sorted((base / "frames").glob("*.png"))
        frames = [cv2.imread(str(p), cv2.IMREAD_GRAYSCALE) for p in pngs]
        fps = 1.0                     # ANWM: one frame per action step (1 s)
    frames = [f for f in frames if f is not None]
    if len(frames) < 4:
        raise RuntimeError(f"{model}/{clip}: {len(frames)} frames")
    h, w = frames[0].shape[:2]
    f = (w / 2.0) / np.tan(np.deg2rad(fov_deg / 2.0))
    rec = _run_dpvo(frames, (f, f, w / 2.0, h / 2.0), fps, clip)
    rec.update({"clip_id": clip, "model": model, "tag": tag, "fov_deg": fov_deg,
                "source": str(base), "dpvo_commit": DPVO_COMMIT})
    out_npz.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out_npz, c2w=rec.pop("c2w"), t=rec.pop("t"),
                        n_input=rec["n_input"], n_pose=rec["n_pose"], fps=rec["fps"])
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(rec, indent=1))
    r_vol.commit()
    return rec


@app.local_entrypoint()
def main(models: str = "solarwm,sana,anwm", tags: str = "", force: bool = False):
    # the clip list is the volume's own listing, captured by the caller
    lists = json.loads(Path("data/r/x01_clips.json").read_text())
    jobs = []
    for model, tag in SPECS:
        if model not in models.split(","):
            continue
        if tags and tag not in tags.split(","):
            continue
        for clip in lists.get(f"{model}/{tag}", []):
            jobs.append((model, tag, clip))
    print(f"{len(jobs)} clips")
    out = list(gen.starmap([(m, t, c, 90.0, force) for m, t, c in jobs],
                           return_exceptions=True))
    ok = 0
    for (m, t, c), r in zip(jobs, out):
        if isinstance(r, Exception):
            print("FAIL", m, c, repr(r)[:200])
        else:
            ok += 1
    print(f"done {ok}/{len(jobs)}")
