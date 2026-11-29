"""T01e: the three hover-start inputs for the Voyager smoke test.

Voyager's native conditioning is a per-frame OpenCV world-to-camera trajectory plus one reference
image and its monocular depth; the release's ``data_engine/create_input.py`` renders the
conditioning cache by reprojecting that single-view point cloud into every camera.  That render
only covers the surface the reference frame saw, so a trajectory that *yaws* by 100-300 deg (every
T01 arc does: a 20 deg coordinated turn at 1-2 m/s yaws at 2-3 rad/s) renders mostly empty and the
release code divides by an empty mask.  Measured here: the arc_20 trajectory produces an empty
conditioning render on at least one frame.

So the smoke test uses the *lateral-acceleration* form of the same lean ladder: the aircraft keeps
its heading and translates sideways with a_y(t) = g tan(peak sin^2(pi s)), which needs exactly the
roll the arc needs (the thrust axis is b3 = (a + g e3 + k_d v)/|...| with no yaw rate) while the
camera never turns away from the scene.  Start from hover, 49 frames at 24 fps (Voyager's native
clip), same peak ladders as the T01 set.

    pixi run python experiments/t01_voyager_inputs.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import x01_common_paths as x01  # noqa: E402

from src.generation.attitude import roll_pitch_from_thrust  # noqa: E402
from src.physics.flatness import G0, implied_thrust_axis  # noqa: E402

FRAMES = 49
FPS = 24.0
DT = 1.0 / FPS
REST_S = 0.6
PEAKS = [("lat_20", 20.0), ("lat_10", 10.0), ("hover_00", 0.0)]
SIZE = (1280, 720)
K_D = x01.K_D


def _path(peak_deg: float) -> dict:
    span = (FRAMES - 1) * DT
    t = np.arange(0.0, span + 2 * DT, x01.DT)
    tf = np.arange(FRAMES) * DT
    s = np.clip((t - REST_S) / (span - REST_S), 0.0, 1.0)
    bank = np.deg2rad(peak_deg) * np.sin(np.pi * s) ** 2
    a_y = G0 * np.tan(bank)
    v_y = np.cumsum(a_y) * x01.DT
    pos_d = np.zeros((len(t), 3))
    pos_d[:, 1] = np.cumsum(v_y) * x01.DT
    d = x01.dense_derivatives(pos_d, x01.DT)
    idx = np.round(tf / x01.DT).astype(int)
    pos = pos_d[idx]
    vel, acc = d["vel"][idx], d["acc"][idx]
    z = implied_thrust_axis(acc, vel, K_D, G0)
    z = z / np.linalg.norm(z, axis=1, keepdims=True)
    yaw = np.zeros(len(tf))
    roll, pitch = roll_pitch_from_thrust(z, yaw)
    tilt = np.degrees(np.arccos(np.clip(z[:, 2], -1, 1)))
    q = acc + G0 * np.array([0.0, 0.0, 1.0]) + K_D * vel
    lean = np.degrees(np.arctan2(np.linalg.norm(q[:, :2], axis=1), q[:, 2]))
    h = tf <= 0.5 + 1e-9
    return {"pos": pos, "vel": vel, "acc": acc, "yaw": yaw, "roll": roll, "pitch": pitch,
            "z": z, "tilt_deg": tilt,
            "peak_tilt_deg": float(np.max(tilt)),
            "peak_bank_deg": float(np.degrees(np.max(np.abs(roll)))),
            "peak_pitch_deg": float(np.degrees(np.max(np.abs(pitch)))),
            "hover": {"n_frames": int(h.sum()),
                      "max_speed_ms": float(np.linalg.norm(vel[h], axis=1).max()),
                      "max_horiz_accel_ms2": float(np.linalg.norm(acc[h][:, :2], axis=1).max()),
                      "max_required_lean_deg": float(lean[h].max()),
                      "pass": bool(np.linalg.norm(vel[h], axis=1).max() <= 0.2
                                   and np.linalg.norm(acc[h][:, :2], axis=1).max() <= 0.2
                                   and lean[h].max() <= 1.0)}}


def main() -> int:
    out = ROOT / "data/t01/voyager"
    out.mkdir(parents=True, exist_ok=True)
    scene = x01.SCENES["S1"]
    src = ROOT / "data/raw/anwm_frames" / scene / sorted(
        (ROOT / "data/raw/anwm_frames" / scene).glob("*.jpg"),
        key=lambda p: int(p.stem))[0].name
    im = Image.open(src).convert("RGB").resize(SIZE, Image.BICUBIC)
    rows = []
    for name, peak in PEAKS:
        r = _path(peak)
        poses = x01.c2w_positions(r["pos"], r["yaw"], r["roll"], r["pitch"])
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        im.save(d / "image.png")
        np.save(d / "c2w.npy", poses.astype(np.float32))
        (d / "prompt.txt").write_text(x01.PROMPT)
        info = {k: r[k] for k in ("peak_tilt_deg", "peak_bank_deg", "peak_pitch_deg", "hover")}
        info.update({"path": name, "requested_peak_deg": peak, "frames": FRAMES, "fps": FPS,
                     "family": "lateral", "rest_s": REST_S,
                     "max_rel_translation_m": float(np.linalg.norm(
                         r["pos"] - r["pos"][0], axis=1).max())})
        rows.append(info)
        print(f"{name:9s} tilt {info['peak_tilt_deg']:6.2f} roll {info['peak_bank_deg']:6.2f} "
              f"pitch {info['peak_pitch_deg']:6.2f} rel {info['max_rel_translation_m']:5.2f} "
              f"hover {info['hover']['pass']}")
    (out / "summary.json").write_text(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
