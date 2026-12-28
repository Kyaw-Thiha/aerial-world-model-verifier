"""T14: more real UZH-FPV forward windows, chosen from the full flights.

--prepare selects every eligible 81-frame window, applies the reading case and measured-gain
rule of configs/t14_real_rule.yaml, and writes data/t14/real/windows.json and windows.npz
plus the read and camera-motion job lists for remote/t13_read.py and remote/t13_motion.py.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.q_common import E3, G0, KD_FIXED, ang_lean  # noqa: E402
from experiments.t13_real import tilt_from_lean, window_stats  # noqa: E402
from experiments.t3_common import score  # noqa: E402
from src.depicted.uzh import all_sequences, is_forward, published_mount  # noqa: E402
from src.verdict.lean import (  # noqa: E402
    depicted_lean_from_gravity, required_lean, world_to_yaw_frame)

TRUTH_ROOT = ROOT / "data/t14/real/uzh_full"
OUT_DIR = ROOT / "data/t14/real"
WINDOWS_NPZ = OUT_DIR / "windows.npz"
WINDOWS_JSON = OUT_DIR / "windows.json"
JOBS_DIR = ROOT / "data/t14/jobs"
READ_JOBS = JOBS_DIR / "real_read.json"
MOTION_JOBS = JOBS_DIR / "real_motion.json"
RULE = "configs/t14_real_rule.yaml"

WINDOW_FRAMES = 81
SIZES = (0.0, 5.0, 10.0)
MIN_PEAK_DEG, MAX_PEAK_DEG, MIN_SPREAD_DEG = 5.0, 45.0, 2.0
GAIN_LO, GAIN_HI = 0.8, 1.2
GAIN_OUT_FRACTION = 0.25
HALF_OVERLAP_STEP = 41
MIN_WINDOWS_USE_ALL = 30
MIN_FLIGHTS_USE_ALL = 7
MIN_WINDOWS_COUNTS = 15
MODEL, TAG, JOB = "uzh", "forward", "t14_real"


def flight_data(seq: str, truth_root: Path = TRUTH_ROOT) -> dict:
    """Required lean, measured lean and kinematics per frame for one full flight."""
    meta = json.loads((Path(truth_root) / seq / "meta.json").read_text())
    z = np.load(Path(truth_root) / seq / "truth.npz")
    gt = np.asarray(z["gt"], float)
    t0 = float(z["gt_t0"])
    t500 = gt[:, 0] - t0
    quat = gt[:, 4:8]
    quat = quat / np.linalg.norm(quat, axis=1, keepdims=True)
    yaw500 = Rotation.from_quat(quat).as_euler("ZYX")[:, 0]
    rl = required_lean(gt[:, 1:4], yaw500, t500, window_s=0.37)
    q = rl.acc + G0 * E3 + KD_FIXED * rl.vel
    u = q / np.maximum(np.linalg.norm(q, axis=1), 1e-9)[:, None]
    lean500 = world_to_yaw_frame(u[:, :2], yaw500)
    frame_rel = np.asarray(z["t_unix"], float) - t0
    lean = np.column_stack([np.interp(frame_rel, t500, lean500[:, k]) for k in range(2)])
    vel = np.column_stack([np.interp(frame_rel, t500, rl.vel[:, k]) for k in range(3)])
    acc = np.column_stack([np.interp(frame_rel, t500, rl.acc[:, k]) for k in range(3)])

    qf = np.asarray(z["quat"], float)
    qf = qf / np.linalg.norm(qf, axis=1, keepdims=True)
    R_bw = Rotation.from_quat(qf).as_matrix()
    yaw = Rotation.from_quat(qf).as_euler("ZYX")[:, 0]
    R_cb, _ = published_mount(meta)
    up_body = np.einsum("nji,j->ni", R_bw, E3)
    up_cam = up_body @ R_cb
    truth_lean = depicted_lean_from_gravity(up_cam, R_cb)
    return {
        "lean": lean, "tilt": tilt_from_lean(lean), "truth_lean": truth_lean,
        "pos": np.asarray(z["pos"], float), "vel": vel, "acc": acc, "yaw": yaw,
        "R_bw": R_bw, "up_cam": up_cam, "R_cb": R_cb,
        "f_px": float(meta["intrinsics_pinhole"]["fx"]),
        "fps": float(meta["fps_measured"]), "n": len(frame_rel),
    }


def evaluate_flight(seq: str, data: dict, step: int = WINDOW_FRAMES) -> list[dict]:
    """Eligibility and measured-data metrics for every window of one flight."""
    out = []
    for start in range(0, data["n"] - WINDOW_FRAMES + 1, step):
        lean = data["lean"][start:start + WINDOW_FRAMES]
        peak, spread = window_stats(lean)
        eligible = bool(np.isfinite(lean).all() and np.isfinite(peak) and np.isfinite(spread)
                        and MIN_PEAK_DEG <= peak <= MAX_PEAK_DEG
                        and spread >= MIN_SPREAD_DEG)
        gain = rms = float("nan")
        ok = False
        if eligible:
            tilt = data["tilt"][start:start + WINDOW_FRAMES]
            truth_lean = data["truth_lean"][start:start + WINDOW_FRAMES]
            gain = float(score(lean, truth_lean, tilt).get("gain"))
            ang = ang_lean(truth_lean, lean)
            rms = float(np.sqrt(np.mean(ang ** 2))) if np.isfinite(ang).all() else float("nan")
            ok = bool(np.isfinite(gain) and GAIN_LO <= gain <= GAIN_HI)
        out.append({"seq": seq, "start": start, "peak_deg": peak, "spread_deg": spread,
                    "eligible": eligible, "measured_gain": gain,
                    "rms_angle_deg": rms, "gain_ok": ok})
    return out


def reading_case(n_windows: int, n_flights: int) -> str:
    """Which reading of the rule applies to this window and flight count."""
    if n_windows >= MIN_WINDOWS_USE_ALL and n_flights >= MIN_FLIGHTS_USE_ALL:
        return "use_all"
    if n_windows >= MIN_WINDOWS_COUNTS:
        return "counts_only"
    return "under_15"


def select_windows(flights: dict[str, dict]) -> tuple[list[dict], dict]:
    """All eligible windows, the under-15 half-overlap fallback and the gain filter."""
    def collect(step: int) -> list[dict]:
        items = []
        for seq in sorted(flights):
            items.extend(evaluate_flight(seq, flights[seq], step=step))
        return sorted((c for c in items if c["eligible"]),
                      key=lambda c: (c["seq"], c["start"]))

    kept = collect(WINDOW_FRAMES)
    case = reading_case(len(kept), len({c["seq"] for c in kept}))
    step = WINDOW_FRAMES
    if case == "under_15":
        step = HALF_OVERLAP_STEP
        kept = collect(step)

    n_before = len(kept)
    n_flights_before = len({c["seq"] for c in kept})
    n_out = sum(1 for c in kept if not c["gain_ok"])
    filtered = n_before > 0 and (n_out / n_before) > GAIN_OUT_FRACTION
    if filtered:
        kept = [c for c in kept if c["gain_ok"]]
    info = {
        "reading_case": case, "step_frames": step,
        "n_windows_before_gain_filter": n_before,
        "n_flights_before_gain_filter": n_flights_before,
        "n_gain_out": n_out, "gain_filtered": filtered,
        "n_left_out": n_out if filtered else 0,
        "n_windows": len(kept),
        "n_flights": len({c["seq"] for c in kept}),
    }
    return kept, info


def levels_for(index: int) -> tuple[str, list[str]]:
    """Kind alternating over the sorted window list and its version names."""
    kind = "little" if index % 2 == 0 else "much"
    return kind, ["zero_0"] + [f"{kind}_{s:g}" for s in SIZES if s > 0]


def prepare(truth_root: Path = TRUTH_ROOT, out_dir: Path = OUT_DIR,
            jobs_dir: Path = JOBS_DIR, seqs: list[str] | None = None) -> list[dict]:
    """Write windows.json, windows.npz and the read and motion job lists."""
    out_dir, jobs_dir = Path(out_dir), Path(jobs_dir)
    targets = [out_dir / "windows.npz", out_dir / "windows.json",
               jobs_dir / "real_read.json", jobs_dir / "real_motion.json"]
    existing = [p for p in targets if p.exists()]
    if len(existing) == len(targets):
        meta = json.loads((out_dir / "windows.json").read_text())
        windows = meta["windows"]
        info = meta.get("reading", {})
        print(f"{len(windows)} windows from {len({w['seq'] for w in windows})} flights "
              f"(existing; reading case {info.get('reading_case', 'unknown')})")
        return windows
    if existing:
        raise SystemExit("refusing to overwrite existing: " +
                         ", ".join(str(p) for p in existing))

    if seqs is None:
        seqs = sorted(s for s in all_sequences() if is_forward(s))
    flights = {seq: flight_data(seq, truth_root) for seq in seqs}
    kept, info = select_windows(flights)

    windows = []
    arrays: dict[str, np.ndarray] = {}
    read_jobs = []
    motion_jobs = []
    for i, c in enumerate(kept):
        seq, start = c["seq"], c["start"]
        data = flights[seq]
        clip_id = f"{seq}_{start:03d}"
        kind, levels = levels_for(i)
        sl = slice(start, start + WINDOW_FRAMES)
        lean, tilt, truth_lean = data["lean"][sl], data["tilt"][sl], data["truth_lean"][sl]
        pos, vel, acc = data["pos"][sl], data["vel"][sl], data["acc"][sl]
        yaw, R_bw = data["yaw"][sl], data["R_bw"][sl]
        speed = np.linalg.norm(vel, axis=1)
        arrays[f"{clip_id}__lean_req"] = lean
        arrays[f"{clip_id}__tilt_req"] = tilt
        arrays[f"{clip_id}__truth_lean"] = truth_lean
        arrays[f"{clip_id}__pos"] = pos
        arrays[f"{clip_id}__vel"] = vel
        arrays[f"{clip_id}__acc"] = acc
        arrays[f"{clip_id}__yaw"] = yaw
        arrays[f"{clip_id}__R_bw"] = R_bw
        windows.append({
            "id": clip_id, "model": MODEL, "tag": TAG, "seq": seq, "start": int(start),
            "peak_deg": float(c["peak_deg"]), "spread_deg": float(c["spread_deg"]),
            "kind": kind, "levels": levels, "f_px": data["f_px"], "fps": data["fps"],
            "R_cb": data["R_cb"].tolist(),
            "up_cam_start": data["up_cam"][start].tolist(),
            "measured_gain": float(c["measured_gain"]),
            "rms_angle_deg": float(c["rms_angle_deg"]),
            "gain_ok": bool(c["gain_ok"]),
            "median_speed_mps": float(np.median(speed)),
            "min_speed_mps": float(np.min(speed)),
        })
        job = {"job": JOB, "model": MODEL, "tag": TAG, "clip_id": clip_id,
               "f_px": data["f_px"], "src": f"t14/real/clips/{clip_id}",
               "src_volume": "r", "levels": levels, "lean_req": lean.tolist(),
               "R_cb": data["R_cb"].tolist()}
        read_jobs.append({**job, "inputs": ["center", "whole"]})
        motion_jobs.append(job)

    out_dir.mkdir(parents=True, exist_ok=True)
    jobs_dir.mkdir(parents=True, exist_ok=True)
    np.savez(out_dir / "windows.npz", **arrays)
    (out_dir / "windows.json").write_text(json.dumps({
        "rule": RULE, "window_frames": WINDOW_FRAMES, "sizes_deg": list(SIZES),
        "g": G0, "k_d": KD_FIXED, "reading": info, "windows": windows}, indent=1))
    (jobs_dir / "real_read.json").write_text(json.dumps(read_jobs, indent=1))
    (jobs_dir / "real_motion.json").write_text(json.dumps(motion_jobs, indent=1))

    print(f"{len(windows)} windows from {info['n_flights']} flights; "
          f"reading case {info['reading_case']}; "
          f"{info['n_left_out']} left out by measured-gain filter")
    for w in windows:
        print(f"  {w['id']} peak {w['peak_deg']:.2f} deg spread {w['spread_deg']:.2f} "
              f"deg gain {w['measured_gain']:.3f} rms {w['rms_angle_deg']:.2f} deg "
              f"{w['kind']}")
    return windows


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--truth-root", type=Path, default=TRUTH_ROOT)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    ap.add_argument("--jobs-dir", type=Path, default=JOBS_DIR)
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.prepare:
        prepare(args.truth_root, args.out_dir, args.jobs_dir)
    else:
        raise SystemExit("pass --prepare")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
