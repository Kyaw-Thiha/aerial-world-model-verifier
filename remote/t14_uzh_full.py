"""T14: full UZH-FPV forward flights on awmv-t-results, truth and window clips.

Writes under ``/t14/uzh_full/<seq>/`` on awmv-t-results:
  truth.npz   t, pos, quat, t_unix, gt, gt_t0 for every stride-2 frame inside the truth interval
  meta.json   intrinsics, frame names and timestamps, Kalibr chains and provenance
and, for a json list of windows, under ``/t14/real/clips/<window_id>/clip.mp4``:
  81 pinhole-undistorted grey frames start..start+80, libx264 crf 10 yuv420p.

Zips are read from the cached copies on awmv-e-data or awmv-c-data; neither volume is written.
All other state comes from awmv-t-results.

    pixi run modal run remote/t14_uzh_full.py --seqs indoor_forward_3 --offsets indoor_forward_3=0
    pixi run modal run remote/t14_uzh_full.py --windows data/t14/real/windows.json
"""
from __future__ import annotations

import modal

app = modal.App("awmv-t14-uzh")

T_DATA = "/r"
E_DATA = "/e-data"
C_DATA = "/c-data"

t_vol = modal.Volume.from_name("awmv-t-results", create_if_missing=True)
e_vol = modal.Volume.from_name("awmv-e-data", create_if_missing=False)
c_vol = modal.Volume.from_name("awmv-c-data", create_if_missing=False)

# name -> (zip stem, rig, environment, published vmax m/s, notes), the 9 forward flights
SEQUENCES = {
    "indoor_forward_3": ("indoor_forward_3_snapdragon_with_gt", "indoor_forward", "indoor", 9.50, "easy"),
    "indoor_forward_5": ("indoor_forward_5_snapdragon_with_gt", "indoor_forward", "indoor", 4.87, "medium"),
    "indoor_forward_6": ("indoor_forward_6_snapdragon_with_gt", "indoor_forward", "indoor", 12.52, "medium"),
    "indoor_forward_7": ("indoor_forward_7_snapdragon_with_gt", "indoor_forward", "indoor", 12.78, "hard"),
    "indoor_forward_9": ("indoor_forward_9_snapdragon_with_gt", "indoor_forward", "indoor", 11.42, "easy"),
    "indoor_forward_10": ("indoor_forward_10_snapdragon_with_gt", "indoor_forward", "indoor", 9.49, "easy"),
    "outdoor_forward_1": ("outdoor_forward_1_snapdragon_with_gt", "outdoor_forward", "outdoor", 8.55, "easy"),
    "outdoor_forward_3": ("outdoor_forward_3_snapdragon_with_gt", "outdoor_forward", "outdoor", 14.04, "medium"),
    "outdoor_forward_5": ("outdoor_forward_5_snapdragon_with_gt", "outdoor_forward", "outdoor", 20.73, "hard"),
}

CALIB_FOR_RIG = {
    "indoor_forward": "indoor_forward_calib_snapdragon.zip",
    "outdoor_forward": "outdoor_forward_calib_snapdragon.zip",
}

WINDOW_FRAMES = 81
STRIDE = 2

image = (
    modal.Image.debian_slim(python_version="3.10")
    .apt_install("ffmpeg")
    .pip_install("numpy<2", "scipy", "opencv-python-headless", "pyyaml")
)


def _local_or_fetch(zip_name: str, cache: str):
    """Copy a cached zip from the read-only volumes to a local /tmp path."""
    import shutil
    from pathlib import Path

    local = Path("/tmp") / zip_name
    if local.exists() and local.stat().st_size > 0:
        return local
    for cand in (Path(cache), Path(C_DATA) / "zips"):
        p = cand / zip_name
        if p.exists() and p.stat().st_size > 0:
            shutil.copyfile(p, local)
            return local
    raise FileNotFoundError(f"{zip_name} is not cached on the volumes")


def _read_yaml_from_zip(path, needle: str, exclude: str = "") -> dict:
    import zipfile

    import yaml

    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist()
                    if needle in n and n.endswith((".yaml", ".yml"))
                    and (not exclude or exclude not in n))
        return yaml.safe_load(z.read(name)), name


def _gt_rows(text: str):
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        v = [float(x) for x in line.split()]
        if len(v) >= 8:
            rows.append(v[:8])
    return rows


def _frame_rows(text: str) -> list[tuple[float, str]]:
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        p = line.split()
        if len(p) >= 3:
            rows.append((float(p[1]), p[2]))
    rows.sort(key=lambda r: r[0])
    return rows


@app.function(image=image, volumes={T_DATA: t_vol,
                                    E_DATA: e_vol.with_mount_options(read_only=True),
                                    C_DATA: c_vol.with_mount_options(read_only=True)},
              timeout=1800, cpu=2, memory=4096)
def truth_full(seq: str, offset_s: float = 0.0) -> str:
    """Write truth.npz and meta.json for every stride-2 frame of one full flight."""
    import json
    import zipfile
    from pathlib import Path

    import numpy as np

    stem, rig, env, vmax, note = SEQUENCES[seq]
    e_zip_dir = str(Path(E_DATA) / "zips")
    zpath = _local_or_fetch(f"{stem}.zip", e_zip_dir)
    cpath = _local_or_fetch(CALIB_FOR_RIG[rig], e_zip_dir)

    cam_chain, cam_name = _read_yaml_from_zip(cpath, "camchain-", exclude="imucam")
    imu_chain, imu_name = _read_yaml_from_zip(cpath, "camchain-imucam")
    cam0 = cam_chain["cam0"]
    fx, fy, cx, cy = (float(v) for v in cam0["intrinsics"])
    dist = [float(v) for v in cam0["distortion_coeffs"]]
    w_src, h_src = (int(v) for v in cam0["resolution"])

    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        gt = np.asarray(_gt_rows(z.read("groundtruth.txt").decode()), dtype=np.float64)
        gt = gt[np.argsort(gt[:, 0])]
        img_list = next(n for n in names if Path(n).name == "left_images.txt")
        rows = _frame_rows(z.read(img_list).decode())
        lo, hi = gt[0, 0], gt[-1, 0]
        # frame time on the truth clock = image timestamp + measured clock offset
        rows = [r for r in rows if lo <= r[0] + offset_s <= hi]
        n_in_truth = len(rows)
        rows = rows[::STRIDE]
        if len(rows) < 3:
            raise ValueError(f"{seq}: only {len(rows)} frames inside the truth interval")

        ts_unix = np.array([r[0] for r in rows], dtype=np.float64)
        t = ts_unix - ts_unix[0]
        names_out = [r[1] for r in rows]

    # truth sampled at the frame timestamps (nearest; the tracker is far faster than 30 Hz)
    t_gt = gt[:, 0] - (ts_unix[0] + offset_s)
    idx = np.searchsorted(t_gt, t).clip(1, len(t_gt) - 1)
    left = np.abs(t_gt[idx - 1] - t) < np.abs(t_gt[idx] - t)
    idx = np.where(left, idx - 1, idx)
    pos = gt[idx, 1:4]
    quat = gt[idx, 4:8]
    dt_gt = float(np.median(np.diff(gt[:, 0])))

    out = Path(T_DATA) / "t14" / "uzh_full" / seq
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "truth.npz", t=t, pos=pos, quat=quat, t_unix=ts_unix,
                        gt=gt, gt_t0=float(ts_unix[0]))
    meta = {
        "sequence": seq, "zip_stem": stem, "rig": rig, "environment": env,
        "published_vmax_mps": vmax, "published_difficulty": note,
        "n": int(len(t)), "stride": STRIDE, "max_frames": None, "full_flight": True,
        "n_frames_inside_truth": int(n_in_truth),
        "fps_measured": float(1.0 / np.median(np.diff(t))),
        "image_hw": [h_src, w_src], "image_dtype": "uint8 grey",
        "intrinsics_kb4": {"fx": fx, "fy": fy, "cx": cx, "cy": cy, "k": dist,
                           "model": "pinhole+equidistant(KB4)", "w": w_src, "h": h_src},
        "intrinsics_pinhole": {"fx": fx, "fy": fy, "cx": w_src / 2.0, "cy": h_src / 2.0,
                               "w": w_src, "h": h_src, "model": "pinhole",
                               "note": "cv2.fisheye.undistortImage, same focal, centre crop"},
        "kalibr_cam0": cam0,
        "kalibr_imu_cam0": imu_chain["cam0"],
        "kalibr_files": {"cam": cam_name, "imucam": imu_name},
        "clock_offset_applied_s": float(offset_s),
        "gt_format": "TUM: timestamp tx ty tz qx qy qz qw (xyzw), Leica MS60 world frame",
        "gt_rows": int(len(gt)), "gt_dt_s": dt_gt, "gt_span_s": float(gt[-1, 0] - gt[0, 0]),
        "frame_names": names_out, "t_unix": ts_unix.tolist(),
        "license": "CC BY-NC-SA 3.0 (UZH-FPV dataset page)",
    }
    (out / "meta.json").write_text(json.dumps(meta))
    t_vol.commit()
    rec = {k: meta[k] for k in ("sequence", "n", "fps_measured", "rig", "gt_rows",
                                "gt_dt_s", "gt_span_s", "n_frames_inside_truth")}
    print(json.dumps(rec), flush=True)
    return json.dumps(rec)


@app.function(image=image, volumes={T_DATA: t_vol,
                                    E_DATA: e_vol.with_mount_options(read_only=True),
                                    C_DATA: c_vol.with_mount_options(read_only=True)},
              timeout=4 * 3600, cpu=2, memory=8192)
def clips(windows: list[dict]) -> str:
    """Write one pinhole clip.mp4 per window from the cached flight zip."""
    import json
    import shutil
    import subprocess
    import tempfile
    import zipfile
    from pathlib import Path

    import cv2
    import numpy as np

    by_seq: dict[str, list[dict]] = {}
    for w in windows:
        by_seq.setdefault(w["seq"], []).append(w)

    n_done = n_skipped = 0
    written = []
    e_zip_dir = str(Path(E_DATA) / "zips")
    for seq in sorted(by_seq):
        meta = json.loads((Path(T_DATA) / "t14" / "uzh_full" / seq / "meta.json").read_text())
        intr = meta["intrinsics_kb4"]
        fx, fy, cx, cy = (float(intr[k]) for k in ("fx", "fy", "cx", "cy"))
        w_src, h_src = int(intr["w"]), int(intr["h"])
        K_in = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
        K_out = np.array([[fx, 0, w_src / 2.0], [0, fy, h_src / 2.0], [0, 0, 1.0]])
        d4 = np.asarray(intr["k"], dtype=np.float64)
        fps = float(meta["fps_measured"])
        frame_names = meta["frame_names"]

        todo = [w for w in by_seq[seq]
                if not (Path(T_DATA) / "t14" / "real" / "clips" /
                        w["id"] / "clip.mp4").exists()]
        n_skipped += len(by_seq[seq]) - len(todo)
        if not todo:
            continue

        stem, rig = SEQUENCES[seq][0], SEQUENCES[seq][1]
        zpath = _local_or_fetch(f"{stem}.zip", e_zip_dir)
        with zipfile.ZipFile(zpath) as z:
            for w in todo:
                wid, start = w["id"], int(w["start"])
                frames = frame_names[start:start + WINDOW_FRAMES]
                if len(frames) < WINDOW_FRAMES:
                    raise ValueError(f"{wid}: only {len(frames)} frames from start {start}")
                out = Path(T_DATA) / "t14" / "real" / "clips" / wid / "clip.mp4"
                out.parent.mkdir(parents=True, exist_ok=True)
                tmp = Path(tempfile.mkdtemp(prefix=f"t14_{wid}_"))
                try:
                    for i, name in enumerate(frames):
                        img = cv2.imdecode(np.frombuffer(z.read(name), dtype=np.uint8),
                                           cv2.IMREAD_GRAYSCALE)
                        und = cv2.fisheye.undistortImage(img, K_in, d4, Knew=K_out,
                                                        new_size=(w_src, h_src))
                        cv2.imwrite(str(tmp / f"{start + i:05d}.png"), und)
                    # same encoder settings and fps rule as experiments/t13_real.py::_write_clip
                    cmd = ["ffmpeg", "-v", "error", "-n", "-threads", "2",
                           "-framerate", f"{fps:.6f}", "-start_number", str(start),
                           "-i", str(tmp / "%05d.png"), "-frames:v", str(WINDOW_FRAMES),
                           "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", str(out)]
                    subprocess.run(cmd, check=True)
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
                n_done += 1
                written.append(wid)
                print(wid, n_done, flush=True)
        t_vol.commit()
    return json.dumps({"n_windows": len(windows), "n_done": n_done, "n_skipped": n_skipped,
                       "written": written})


def _estimate_clips(windows: list[dict]) -> dict:
    n_flights = len({w["seq"] for w in windows})
    seconds = 25.0 * n_flights + 12.0 * len(windows)
    return {"n_windows": len(windows), "n_flights": n_flights,
            "est_seconds": seconds, "est_cost_usd": seconds * 0.00005}


@app.local_entrypoint()
def main(seqs: str = "", offsets: str = "", windows: str = "", dry: bool = False):
    import json
    from pathlib import Path

    want = {kv.split("=")[0]: float(kv.split("=")[1])
            for kv in offsets.split(",") if "=" in kv}
    if windows:
        raw = json.loads(Path(windows).read_text())
        items = raw["windows"] if isinstance(raw, dict) else raw
        job = [{"id": w.get("id") or w["clip_id"], "seq": w["seq"],
                "start": int(w["start"])} for w in items]
        if dry:
            print(json.dumps(_estimate_clips(job), indent=1))
            return
        print("clips", clips.remote(job), flush=True)
        return
    wanted = [s for s in seqs.split(",") if s] or list(SEQUENCES)
    if dry:
        print(json.dumps({"n_seqs": len(wanted), "seqs": wanted}, indent=1))
        return
    handles = [(s, truth_full.spawn(s, want.get(s, 0.0))) for s in wanted]
    for s, h in handles:
        try:
            print("truth", json.loads(h.get()), flush=True)
        except Exception as exc:
            print(f"FAILED {s}: {exc}", flush=True)
