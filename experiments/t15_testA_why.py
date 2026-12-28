"""T15 test A, explanation only (never changes the score): where does the camera reader lose the turning?"""
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from experiments.t13_real import TRUTH
from src.depicted.camera_tilt import load_frames, rotations

out = {}
for row in json.loads(Path("results/t15/testA.json").read_text())["windows"]:
    seq, start = row["flight"], int(row["window"].rsplit("_", 1)[1])
    K = json.loads((TRUTH / seq / "meta.json").read_text())["intrinsics_pinhole"]
    frames = load_frames(f"data/t15/testA/clips/{row['window']}.mp4")
    R, inliers = rotations(frames, K["fx"], K["cx"], K["cy"])
    z = np.load(TRUTH / seq / "truth.npz")
    q = z["quat"][start:start + 81]
    Rb = Rotation.from_quat(q / np.linalg.norm(q, axis=1)[:, None])
    true_step = np.degrees((Rb[1:].inv() * Rb[:-1]).magnitude())
    seen_step = np.degrees(Rotation.from_matrix(R[1:] @ R[:-1].transpose(0, 2, 1)).magnitude())
    miss = np.abs(seen_step - true_step)
    out[row["window"]] = dict(
        median_true_step_deg=float(np.median(true_step)), max_true_step_deg=float(true_step.max()),
        median_step_miss_deg=float(np.median(miss)), steps_missed_by_3_deg=int((miss > 3).sum()),
        lost_tracking_frames=int((inliers == 0).sum()),
        dropped_frame_steps=int((np.diff(z["t_unix"][start:start + 81]) > 0.1).sum()),
        mean_grey=float(frames.mean()))
    print(row["window"], f"err {row['tilt_error_deg']:.1f}", {k: round(v, 2) for k, v in out[row["window"]].items()})
Path("results/t15/testA_why.json").write_text(json.dumps(out, indent=1))
