"""T15 test A: camera-motion tilt reader on the five UZH-FPV 45 degree flights, scored once.

Rules in configs/t15_quick_prereg.yaml.
"""
import json
import subprocess
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from experiments.t3_common import score
from experiments.t13_real import TRUTH, flight_leans, window_stats
from src.depicted.camera_tilt import (GAP_LIMIT_DEG, angle_deg, load_frames, rotations,
                                      self_check_deg, up_series)
from src.verdict.lean import depicted_lean_from_gravity

FLIGHTS = ["outdoor_45_1", "indoor_45_2", "indoor_45_4", "indoor_45_9", "indoor_45_13"]
LENGTH = 81
CLIPS = Path("data/t15/testA/clips")
OUT = Path("results/t15/testA.json")


def thrust(lean):
    """Unit thrust axis from the horizontal lean."""
    return np.c_[lean, np.sqrt(np.clip(1 - (lean ** 2).sum(1), 0, 1))]


def windows():
    """Eligible windows by the night 4 rule, and the count left out by the measured-gain rule."""
    found = []
    for seq in FLIGHTS:
        d = flight_leans(seq)
        for s in range(0, d["n"] - LENGTH + 1, LENGTH):
            sl = slice(s, s + LENGTH)
            peak, spread = window_stats(d["lean"][sl])
            if not (np.isfinite(peak) and 5 <= peak <= 45 and spread >= 2):
                continue
            g = float(score(d["lean"][sl], d["truth_lean"][sl], d["tilt"][sl])["gain"])
            found.append(dict(seq=seq, start=s, d=d, measured_gain=g))
    outside = [w for w in found if not 0.8 <= w["measured_gain"] <= 1.2]
    if len(outside) > len(found) / 4:
        kept = [w for w in found if 0.8 <= w["measured_gain"] <= 1.2]
        return kept, len(found) - len(kept), len(outside)
    return found, 0, len(outside)


def clip(seq, start, fps):
    out = CLIPS / f"{seq}_{start:03d}.mp4"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-n", "-framerate", f"{fps:.6f}",
                        "-start_number", str(start), "-i", str(TRUTH / seq / "frames_pinhole/%05d.png"),
                        "-frames:v", str(LENGTH), "-c:v", "libx264", "-crf", "10",
                        "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def gains(w, shown):
    d, sl = w["d"], slice(w["start"], w["start"] + LENGTH)
    s = score(d["lean"][sl], shown, d["tilt"][sl])
    err = float(np.median(angle_deg(thrust(shown), thrust(d["truth_lean"][sl]))))
    return dict(tilt_error_deg=err, tilt_gain=float(s["gain"]), bank_gain=float(s["roll_gain"]))


def main():
    if OUT.exists():
        raise SystemExit(f"{OUT} exists: test A is scored once")
    kept, n_left, n_outside = windows()
    rows, turns = [], {}
    for w in kept:
        seq, start, d = w["seq"], w["start"], w["d"]
        sl = slice(start, start + LENGTH)
        K = json.loads((TRUTH / seq / "meta.json").read_text())["intrinsics_pinhole"]
        frames = load_frames(clip(seq, start, d["fps"]))
        assert len(frames) == LENGTH
        R, _ = rotations(frames, K["fx"], K["cx"], K["cy"])
        up0, R_cb = d["up_cam"][start], d["R_cb"]

        def lean(u):
            return depicted_lean_from_gravity(up_series(R, u), R_cb)

        shown = lean(up0)
        gap = self_check_deg(frames, R, up0, K["fx"], K["cx"], K["cy"])
        row = dict(window=f"{seq}_{start:03d}", flight=seq, measured_gain=w["measured_gain"],
                   self_check_gap_deg=gap, refused=bool(not gap <= GAP_LIMIT_DEG), **gains(w, shown))
        truth = d["lean"][sl]
        row["required_bank_sd_deg"] = float(np.degrees(truth[:, 1].std()))
        no_bank = shown.copy()
        no_bank[:, 1] -= d["truth_lean"][sl][:, 1]  # keeps only the reader's error
        row["bank_gain_mirrored"] = -row["bank_gain"]
        row["bank_gain_no_bank"] = float(score(truth, no_bank, d["tilt"][sl])["roll_gain"])
        # start wrong: up0 turned about the drone's roll (x) or pitch (y) axis
        for off in (2, 5):
            row[f"start_off_{off}"] = [
                gains(w, lean(R_cb.T @ Rotation.from_euler(axis, sign * off, degrees=True).apply(R_cb @ up0)))
                for axis in "xy" for sign in (1, -1)]
        rows.append(row)
        print(row["window"], f"err {row['tilt_error_deg']:.2f} bank {row['bank_gain']:.3f} gap {gap:.2f}",
              flush=True)
        # frame-to-frame turning: camera (from pictures) and body (measured), for the mount fit
        z = np.load(TRUTH / seq / "truth.npz")
        q = z["quat"][sl]
        Rb = Rotation.from_quat(q / np.linalg.norm(q, axis=1)[:, None]).as_matrix()
        a = Rotation.from_matrix(R[1:] @ R[:-1].transpose(0, 2, 1)).as_rotvec()
        b = Rotation.from_matrix(Rb[1:].transpose(0, 2, 1) @ Rb[:-1]).as_rotvec()
        if not row["refused"]:
            turns.setdefault(seq, []).append((a, b, R_cb))

    mount = {}
    for seq, parts in turns.items():
        a = np.vstack([p[0] for p in parts])
        b = np.vstack([p[1] for p in parts])
        U, _, Vt = np.linalg.svd(b.T @ a)
        M = U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt
        mount[seq] = float(np.degrees(Rotation.from_matrix(M @ parts[0][2].T).magnitude()))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("x") as fh:
        json.dump(dict(left_out=n_left, outside_measured_gain=n_outside,
                       summary=summarise(rows), mount_fit_deg=mount,
                       mount_over_3_deg=[f for f, v in mount.items() if v > 3], windows=rows), fh, indent=1)
    print(json.dumps(summarise(rows), indent=1), mount, "left out", n_left)


def marks(rows):
    """The four pass marks on the windows the reader agrees to read."""
    read = [r for r in rows if not r["refused"]]
    bank = [r for r in read if np.isfinite(r["bank_gain"])]
    n, nb = len(read), len(bank)
    ok = sum(r["tilt_error_deg"] <= 2 for r in read)
    wrong = sum(r["bank_gain"] < 0.2 for r in bank)
    mirr = sum(r["bank_gain_mirrored"] < 0.2 for r in bank)
    none = sum(r["bank_gain_no_bank"] < 0.2 for r in bank)
    refused = len(rows) - n
    return dict(
        windows=len(rows),
        tilt_within_2=dict(count=ok, of=n, passed=bool(n and ok >= 0.9 * n)),
        bank_below_02=dict(count=wrong, of=nb, passed=bool(nb and wrong <= 0.05 * nb)),
        mirrored_caught=dict(count=mirr, of=nb, passed=bool(nb and mirr >= 0.9 * nb)),
        no_bank_caught=dict(count=none, of=nb, passed=bool(nb and none >= 0.9 * nb)),
        refused=dict(count=refused, of=len(rows), passed=bool(rows and refused <= 0.25 * len(rows))))


def summarise(rows):
    out = dict(all=marks(rows))
    out["by_flight"] = {f: marks([r for r in rows if r["flight"] == f])
                        for f in FLIGHTS if any(r["flight"] == f for r in rows)}
    for off in (2, 5):
        moved = [dict(r, **g, bank_gain_mirrored=-g["bank_gain"])
                 for r in rows for g in r[f"start_off_{off}"]]
        m = marks(moved)
        # "no bank" is not recomputed for a wrong start
        del m["no_bank_caught"]
        out[f"start_off_{off}"] = m
    return out


if __name__ == "__main__":
    main()
