"""T13: DPVO camera motion on clip levels chosen per job.

One npz per clip and level under ``/r/t13/motion/<job>/`` on ``awmv-t-results``:

    set -a; . ./.env; set +a
    pixi run modal run --detach remote/t13_motion.py::main --jobs jobs.json --shards 4
"""
from __future__ import annotations

import json
from pathlib import Path

import modal

app = modal.App("awmv-t13-motion")

T_DATA = "/r"
N_DATA = "/n-data"
A_DATA = "/a-data"
t_vol = modal.Volume.from_name("awmv-t-results", create_if_missing=True)
n_vol = modal.Volume.from_name("awmv-n-data", create_if_missing=False)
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
    .add_local_python_source("src")
)

A10_USD_PER_HOUR = 1.10
EST_DPVO_S = 2.0
EST_START_S = 20.0


def _match(name: str, keep: list[str]) -> bool:
    return name in keep or name.split("__")[0] in keep


def _split(items: list, shards: int) -> list[list]:
    if shards < 1:
        raise ValueError("shards must be at least 1")
    return [items[k::shards] for k in range(shards) if items[k::shards]]


def _parse_seeds(seeds) -> list[int]:
    """Parse a comma list (or sequence) of non-negative seeds; default is [0]."""
    if seeds is None:
        raw = []
    elif isinstance(seeds, str):
        raw = [s.strip() for s in seeds.split(",") if s.strip()]
    else:
        raw = list(seeds)
    out: list[int] = []
    for s in raw:
        v = int(s)
        if v < 0:
            raise ValueError(f"seeds must be non-negative, got {v}")
        if v not in out:
            out.append(v)
    return out or [0]


def _npz_name(model: str, tag: str, clip_id: str, level: str, seed: int) -> str:
    suffix = "" if int(seed) == 0 else f"__r{int(seed)}"
    return f"{model}__{tag}__{clip_id}__{level}{suffix}.npz"


def _vol_root(name: str) -> Path:
    name = str(name or "r").strip("/").lower()
    return Path(N_DATA) if name in ("n", "n-data") else Path(T_DATA)


def _mp4_path(job: dict) -> Path:
    src = Path(str(job.get("src") or job.get("path") or ""))
    base = _vol_root(job.get("src_volume", "r"))
    return base / src if src.suffix.lower() == ".mp4" else base / src / "clip.mp4"


def _run_dpvo(frames, intr: tuple[float, float, float, float], fps: float, unit: str,
              kind: str, seed: int = 0) -> dict:
    """Run DPVO over a list of grey numpy frames; return camera-to-world poses."""
    import random
    import sys

    import numpy as np
    import torch

    seed = int(seed)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)

    sys.path.insert(0, DPVO_ROOT)
    from dpvo.config import cfg
    from dpvo.dpvo import DPVO

    h, w = frames[0].shape[:2]
    h, w = h - h % 16, w - w % 16  # DPVO needs sides divisible by 16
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
        q = poses[:, 3:7]  # DPVO rows are x, y, z, qx, qy, qz, qw
        q = q / np.linalg.norm(q, axis=1, keepdims=True)
        c2w[:, :3, :3] = Rotation.from_quat(q).as_matrix()
        c2w[:, :3, 3] = poses[:, :3]
    return {"c2w": c2w, "t": np.arange(len(poses), dtype=np.float64) / fps,
            "n_input": int(len(frames)), "n_pose": int(len(poses)), "wall_s": float(wall),
            "fps": float(fps), "intr": [fx, fy, cx, cy], "kind": kind, "unit": unit,
            "gpu": torch.cuda.get_device_name(0),
            "peak_gpu_gb": float(torch.cuda.max_memory_allocated() / 1e9)}


@app.function(image=image, volumes={T_DATA: t_vol, N_DATA: n_vol, A_DATA: a_vol},
              gpu="A10", timeout=4 * 3600, max_containers=8)
def motion_jobs(jobs: list[dict], seeds: list[int] | None = None) -> dict:
    import time

    import cv2
    import numpy as np

    from src.depicted.retilt import retilt_frames, retilt_maps, safe_crop

    seeds = _parse_seeds(seeds)
    t_start = time.time()
    n_done = n_skipped = n_missing = 0
    skipped_retilt: list = []
    crops: dict = {}
    for job in jobs:
        model, tag, clip_id = job["model"], job["tag"], job["clip_id"]
        out_dir = Path(T_DATA) / "t13" / "motion" / job["job"]
        levels = list(job.get("levels") or ["orig"])
        files_by_level = {
            lv: [(s, out_dir / _npz_name(model, tag, clip_id, lv, s)) for s in seeds]
            for lv in levels
        }
        todo = [lv for lv in levels
                if any(not f.exists() for _, f in files_by_level[lv])]
        n_skipped += sum(1 for lv in levels for _, f in files_by_level[lv] if f.exists())
        if not todo:
            continue
        mp4 = _mp4_path(job)
        if not mp4.exists():
            n_missing += len(todo)
            print("missing", str(mp4), flush=True)
            continue
        cap = cv2.VideoCapture(str(mp4))
        fps = float(cap.get(cv2.CAP_PROP_FPS)) or 16.0
        frames = []
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            frames.append(fr)
        cap.release()
        if not frames:
            raise RuntimeError(f"{clip_id}: no frames in {mp4}")
        frames = np.stack(frames)
        h, w = frames.shape[1:3]
        f_px = float(job["f_px"])
        key = (int(w), int(h), f_px)
        if key not in crops:
            crops[key] = safe_crop(w, h, f_px)
        crop = crops[key]
        lean_req = job.get("lean_req")
        if lean_req is not None:
            lean_req = np.asarray(lean_req, dtype=float)
            # hover and last-frame rows have no heading; treat them as level
            lean_req = np.where(np.isfinite(lean_req), lean_req, 0.0)
        R_cb = job.get("R_cb")
        if R_cb is not None:
            R_cb = np.asarray(R_cb, dtype=float)
        out_dir.mkdir(parents=True, exist_ok=True)
        for level in todo:
            try:
                if level == "orig":
                    lvl = frames
                else:
                    if lean_req is None:
                        raise ValueError(f"{clip_id}: level {level} needs lean_req")
                    M = retilt_maps(lean_req, level, R_cb=R_cb)
                    lvl = retilt_frames(frames, M, f_px, crop)
            except ValueError as e:
                print("skip retilt", clip_id, level, e, flush=True)
                skipped_retilt.append({"clip_id": clip_id, "level": level,
                                       "reason": str(e)})
                continue
            h_l, w_l = lvl.shape[1:3]
            # principal point sits at the centre of the full level frame / crop
            intr = (f_px, f_px, w_l / 2.0, h_l / 2.0)
            grey = [cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY) for fr in lvl]
            for seed, out_file in files_by_level[level]:
                if out_file.exists():
                    continue
                rec = _run_dpvo(grey, intr, fps, f"{model}/{tag}/{clip_id}/{level}",
                                f"{model}/{tag}", seed=seed)
                tmp = out_file.with_suffix(".tmp.npz")
                np.savez_compressed(tmp, c2w=rec["c2w"], t=rec["t"],
                                    n_input=rec["n_input"], n_pose=rec["n_pose"],
                                    fps=rec["fps"])
                tmp.replace(out_file)
                n_done += 1
                print(clip_id, level, f"seed={seed}", rec["wall_s"], n_done, flush=True)
        t_vol.commit()
    return {"n_jobs": len(jobs), "seeds": seeds,
            "n_levels_done": n_done, "n_levels_skipped": n_skipped,
            "n_runs_done": n_done, "n_runs_skipped": n_skipped,
            "n_levels_missing_source": n_missing, "skipped_retilt": skipped_retilt,
            "seconds": time.time() - t_start}


def _estimate(jobs: list[dict], seeds: list[int] | None = None) -> dict:
    seed_list = _parse_seeds(seeds)
    level_clips = sum(len(list(job.get("levels") or ["orig"])) for job in jobs)
    n_runs = level_clips * len(seed_list)
    seconds = EST_START_S + n_runs * EST_DPVO_S
    return {"n_jobs": len(jobs), "seeds": seed_list, "level_clips": level_clips,
            "n_seed_runs": n_runs,
            "frames_per_clip_assumed": 81, "est_seconds": seconds,
            "est_cost_usd": seconds * A10_USD_PER_HOUR / 3600.0,
            "rate_usd_per_hour": A10_USD_PER_HOUR,
            "est_sec_per_level": EST_DPVO_S}


@app.local_entrypoint()
def main(jobs: str = "", shards: int = 4, seeds: str = "0", dry: bool = False,
         wait: bool = False):
    if not jobs:
        raise SystemExit("--jobs is required")
    job_list = json.loads(Path(jobs).read_text())
    seed_list = _parse_seeds(seeds)
    if dry:
        info = _estimate(job_list, seed_list)
        info["parts"] = [len(p) for p in _split(job_list, shards)]
        print(json.dumps(info, indent=1))
        return
    shards = min(int(shards), 8)
    calls = [motion_jobs.spawn(part, seeds=seed_list)
             for part in _split(job_list, shards)]
    print(json.dumps({"n_jobs": len(job_list), "seeds": seed_list, "shards": shards,
                      "call_ids": [c.object_id for c in calls]}, indent=1))
    if wait:
        print(json.dumps([c.get() for c in calls], indent=1))
