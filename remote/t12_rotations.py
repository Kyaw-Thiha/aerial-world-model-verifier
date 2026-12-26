"""T12: DPVO camera rotations on the clean clips at the picture's focal length.

A copy of ``remote/t3_rotations.py`` with the T12 prefixes, the exact field of view in the
pose folder name (``poses_fov<fov>``), an ``--ids`` subset and finished-clip skipping.
``--fov-deg`` is horizontal: 121.89 (SolarWM current picture, 240 px), 90 (SolarWM matching
picture, 432 px) and 122.38 (SANA-WM, 352 px).

Reads ``/r/t12/<model>/<tag>/<clip>/clip.mp4`` on ``awmv-t-results`` and writes
``/r/t12/poses_fov<fov>/<model>/<tag>/<clip>.npz`` (c2w, t, n_input, n_pose, fps) plus a run
JSON under ``/r/t12/runs/poses_fov<fov>/``.

    pixi run modal run --detach remote/t12_rotations.py::main --model solarwm --tag t12p_cur --fov-deg 121.89
"""
from __future__ import annotations

import json
from pathlib import Path

import modal

app = modal.App("awmv-t12-rotations")

T_DATA = "/t-data"
A_DATA = "/a-data"
t_vol = modal.Volume.from_name("awmv-t-results", create_if_missing=True)
a_vol = modal.Volume.from_name("awmv-a-data", create_if_missing=False)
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
    # installed after DPVO's own setup so its resolver cannot drop it
    .pip_install("opencv-python-headless==4.10.0.84")
)


def _fov_tag(fov_deg: float) -> str:
    return f"{float(fov_deg):g}"


def _match(name: str, keep: list[str]) -> bool:
    return name in keep or name.split("__")[0] in keep


def _run_dpvo(frames, intr: tuple[float, float, float, float], fps: float, unit: str,
              kind: str) -> dict:
    """Run DPVO over a list of BGR/grey numpy frames; return camera-to-world poses."""
    import sys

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
    import time
    t0 = time.time()
    with torch.no_grad():
        for t, f in enumerate(frames):
            arr = np.ascontiguousarray(f[:h, :w])
            if arr.ndim == 2:
                im = torch.from_numpy(arr)[None].repeat(3, 1, 1)
            else:
                im = torch.from_numpy(arr).permute(2, 0, 1)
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
            "fps": float(fps), "intr": [fx, fy, cx, cy], "kind": kind, "unit": unit,
            "gpu": torch.cuda.get_device_name(0),
            "peak_gpu_gb": float(torch.cuda.max_memory_allocated() / 1e9)}


@app.function(image=image, volumes={T_DATA: t_vol, A_DATA: a_vol}, gpu="A10",
              timeout=3600, max_containers=6)
def clip(model: str, tag: str, name: str, fov_deg: float, force: bool = False) -> dict:
    """DPVO on one generated clip; focal from the clip's own width and the given field of view."""
    import cv2
    import numpy as np

    sub = f"poses_fov{_fov_tag(fov_deg)}"
    out_npz = Path(T_DATA) / "t12" / sub / model / tag / f"{name}.npz"
    out_json = Path(T_DATA) / "t12" / "runs" / sub / f"{model}__{tag}__{name}.json"
    if out_npz.exists() and not force:
        return json.loads(out_json.read_text())
    base = Path(T_DATA) / "t12" / model / tag / name
    video = base / "clip.mp4"
    frames, fps = [], 16.0
    if video.exists():
        cap = cv2.VideoCapture(str(video))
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
        fps = 1.0
    if not frames:
        raise RuntimeError(f"{name}: no frames")
    h, w = frames[0].shape[:2]
    f = (w / 2.0) / np.tan(np.deg2rad(fov_deg / 2.0))
    rec = _run_dpvo(frames, (f, f, w / 2.0, h / 2.0), fps, name, f"{model}/{tag}")
    rec.update({"clip_id": name, "model": model, "tag": tag, "fov_deg": fov_deg,
                "source": "mp4" if video.exists() else "frames",
                "size_hw": [int(h), int(w)], "video": str(video),
                "dpvo_commit": DPVO_COMMIT})
    c2w, tt = rec.pop("c2w"), rec.pop("t")
    out_npz.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out_npz, c2w=c2w, t=tt, n_input=rec["n_input"],
                        n_pose=rec["n_pose"], fps=rec["fps"])
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(rec, indent=1))
    t_vol.commit()
    return rec


@app.function(image=image, volumes={T_DATA: t_vol}, cpu=2, memory=4096, timeout=1800)
def list_clips(model: str, tag: str, fov_deg: float) -> dict:
    root = Path(T_DATA) / "t12" / model / tag
    if not root.exists():
        return {"model": model, "tag": tag, "clips": [], "finished": []}
    clips = sorted(str(p.relative_to(root)) for p in root.rglob("*")
                   if p.is_dir() and ((p / "clip.mp4").exists()
                                      or ((p / "frames").is_dir()
                                          and any((p / "frames").glob("*.png")))))
    sub = f"poses_fov{_fov_tag(fov_deg)}"
    finished = [n for n in clips
                if (Path(T_DATA) / "t12" / sub / model / tag / f"{n}.npz").exists()]
    return {"model": model, "tag": tag, "clips": clips, "finished": finished}


@app.local_entrypoint()
def main(model: str, tag: str, fov_deg: float, ids: str = "", limit: int = 0):
    listing = list_clips.remote(model, tag, fov_deg)
    names = listing["clips"]
    keep = [s for s in ids.split(",") if s]
    if keep:
        names = [n for n in names if _match(n, keep)]
    skipped = [n for n in names if n in set(listing["finished"])]
    todo = [n for n in names if n not in set(listing["finished"])]
    if limit:
        todo = todo[:limit]
    calls = [clip.spawn(model, tag, c, fov_deg) for c in todo]
    print(json.dumps({"model": model, "tag": tag, "fov_deg": fov_deg,
                      "requested": len(names), "skipped": len(skipped),
                      "spawned": [c.object_id for c in calls]}, indent=1))
