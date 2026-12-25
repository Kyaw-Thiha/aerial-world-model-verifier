"""T5 post hoc: yaw-free tilt-only angle error as a harder rival to the tilt gain.

Post hoc check requested after T5 was accepted; not in configs/t5_baselines_prereg.yaml.
Tilt-only angle error is the angle between the shown and target world-up direction in the
camera frame, per clip median over frames (degrees); the score is minus that median so higher
is better. Targets are the commanded attitude per arm and the required attitude (the correct
arm's path attitude, as in T5 score c). Shown attitudes are the reader (raw and with the
per-axis lean offset removed as the gain does) and camera motion at fov122 and fov90.

    OMP_NUM_THREADS=4 PYTHONPATH=. pixi run python experiments/t5_tilt_only.py

Reads eligible clips and primary gain rows from results/t5/h04_scores_*.csv and writes
results/t5/tilt_only.csv.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from experiments.q_common import propagate  # noqa: E402
from experiments.t3_second_method import (  # noqa: E402
    H04_PATHS, H04_POSES, H04_POSES_90, R_CB, h04_token, load_pose, propagated,
)
from experiments.t5_baselines import (  # noqa: E402
    H04_CLIPS, H04_READER, boot_auc_and_diff, h04_reader_leans,
)
from src.generation.attitude import body_rotation  # noqa: E402
from src.verdict.lean import depicted_lean_from_gravity, lean_to_roll_pitch  # noqa: E402

OUT = ROOT / "results/t5/tilt_only.csv"
E3 = np.array([0.0, 0.0, 1.0])
FOCALS = (("fov122", H04_POSES), ("fov90", H04_POSES_90))
CONTRASTS = (("correct_vs_level", "B_level"), ("correct_vs_mirrored", "C_mirrored_roll"))
TARGETS = (("commanded", "cmd"), ("required", "req"))
SOURCES = (("reader_raw", "reader_raw"), ("reader_offset", "reader_offset"),
           ("camera", "camera"))
LEAN_SOURCES = (("reader", "reader"), ("camera", "camera"))
LEAN_METRICS = (("offset", "lean_offset", "offset_removed_median_lean_error"),
                ("norm", "lean_norm", "offset_removed_rms_lean_error_over_required_spread"))
SCORE_COLS = [f"tilt_only_{source}_{target_label}"
              for source, _ in SOURCES for target_label, _ in TARGETS]


def unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n > 0, n, 1.0)


def up_from_attitude(R: np.ndarray) -> np.ndarray:
    """World-up direction in the camera frame for c2w rotations R (n,3,3)."""
    return np.einsum("nij,j->ni", np.asarray(R, float).transpose(0, 2, 1), E3)


def up_from_lean(lean: np.ndarray) -> np.ndarray:
    """Camera-frame world up from yaw-free body lean (inverse of depicted_lean_from_gravity)."""
    roll, pitch = lean_to_roll_pitch(lean)
    u_b = np.column_stack([-np.sin(pitch),
                           np.sin(roll) * np.cos(pitch),
                           np.cos(roll) * np.cos(pitch)])
    return unit(u_b @ R_CB)


def angle_deg(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Angle in degrees between unit direction rows (NaN propagates)."""
    return np.degrees(np.arccos(np.clip(np.sum(unit(u) * unit(v), axis=1), -1.0, 1.0)))


def reader_ups() -> dict:
    """Raw reader gravity_up_cam per clip, indexed by frame (same filter as T5)."""
    frames = defaultdict(dict)
    with open(H04_READER) as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("frame_std", 1) > 0:
                frames[r["clip_id"]][int(Path(r["frame"]).stem)] = np.asarray(
                    r["gravity_up_cam"], float)
    out = {}
    for cid, fr in frames.items():
        ix = sorted(fr)
        u = np.full((max(ix) + 1, 3), np.nan)
        u[ix] = np.asarray([fr[i] for i in ix], float)
        out[cid] = u
    return out


def h04_targets(hp, token: str, arm: str) -> tuple[np.ndarray, np.ndarray]:
    """(commanded, required) camera-to-world rotations, identical to T5 scores a/c."""
    yaw = np.asarray(hp[f"{token}__yaw"], float)
    pitch = np.asarray(hp[f"{token}__pitch"], float)
    roll = np.asarray(hp[f"{token}__roll"], float)
    R_req = body_rotation(yaw, pitch, roll) @ R_CB[None]
    if arm == "B_level":
        pitch_c, roll_c = np.zeros_like(pitch), np.zeros_like(roll)
    elif arm == "C_mirrored_roll":
        pitch_c, roll_c = pitch, -roll
    else:
        pitch_c, roll_c = pitch, roll
    R_cmd = body_rotation(yaw, pitch_c, roll_c) @ R_CB[None]
    return R_cmd, R_req


def lean_error_metrics(shown: np.ndarray, target: np.ndarray,
                       required: np.ndarray) -> tuple[float, float]:
    """(offset-removed median lean error deg, offset-removed RMS / required RMS spread).

    Follows the coordinator's quick check: per axis center shown and target separately
    (the same per-axis offset removal as the gain's score), then d = shown_c - target_c.
    The median is in degrees norm(d) per frame; the ratio is sqrt(sum d^2 / sum required_c^2),
    where required_c is the centered REQUIRED lean on the same finite frames.
    """
    if shown is None:
        return float("nan"), float("nan")
    n = min(len(shown), len(target), len(required))
    if n < 3:
        return float("nan"), float("nan")
    s, t, r = shown[:n], target[:n], required[:n]
    ok = np.isfinite(s).all(1) & np.isfinite(t).all(1) & np.isfinite(r).all(1)
    if ok.sum() < 3:
        return float("nan"), float("nan")
    sc = s[ok] - s[ok].mean(0)
    tc = t[ok] - t[ok].mean(0)
    rc = r[ok] - r[ok].mean(0)
    d = sc - tc
    med = float(np.median(np.degrees(np.linalg.norm(d, axis=1))))
    den = float((rc ** 2).sum())
    ratio = float(np.sqrt((d ** 2).sum() / den)) if den > 0 else float("nan")
    return med, ratio


def tilt_only_row(hp, token: str, clip: str, arm: str, reader_up: np.ndarray,
                  reader_lean: np.ndarray, pose_dir: Path, pose_cache: dict) -> dict:
    R_cmd, R_req = h04_targets(hp, token, arm)
    required_lean = np.asarray(hp[f"{token}__lean_req_w037"], float)
    pose = pose_cache.get((pose_dir, clip))
    cam_lean = propagated(pose["R"])[0] if pose is not None else None
    out = {}
    for target_label, key in TARGETS:
        up_t = up_from_attitude(R_cmd if key == "cmd" else R_req)
        # raw reader: angle between shown up_cam and target up_cam
        if reader_up is None:
            out[f"reader_raw_{key}_err_deg"] = float("nan")
        else:
            out[f"reader_raw_{key}_err_deg"] = float(
                np.nanmedian(angle_deg(reader_up, up_t)))
        out[f"reader_raw_{key}"] = -out[f"reader_raw_{key}_err_deg"]
        # per-axis offset removed as our gain does: lean bias delta = mean(y - t) per axis
        t_lean = depicted_lean_from_gravity(unit(up_t), R_CB)
        if reader_lean is None:
            ok = np.zeros(len(t_lean), bool)
        else:
            ok = np.isfinite(reader_lean).all(1) & np.isfinite(t_lean).all(1)
        if ok.sum() >= 3:
            delta = np.mean(reader_lean[ok] - t_lean[ok], axis=0)
            up_corr = up_from_lean(reader_lean - delta)
            out[f"reader_offset_{key}_err_deg"] = float(
                np.nanmedian(angle_deg(up_corr, up_t)))
        else:
            out[f"reader_offset_{key}_err_deg"] = float("nan")
        out[f"reader_offset_{key}"] = -out[f"reader_offset_{key}_err_deg"]
        # camera motion: propagated world up from level start
        if pose is not None:
            ups = propagate(R_CB.T @ E3, pose["R"])
            n = min(len(ups), len(up_t))
            out[f"camera_{key}_err_deg"] = float(np.nanmedian(angle_deg(ups[:n], up_t[:n])))
        else:
            out[f"camera_{key}_err_deg"] = float("nan")
        out[f"camera_{key}"] = -out[f"camera_{key}_err_deg"]
        # offset-removed lean metrics: target required = the gain's required lean series
        # (lean_req_w037); commanded = the commanded-attitude lean for this arm.
        target_lean = required_lean if key == "req" else t_lean
        for source_label, shown_lean in (("reader", reader_lean), ("camera", cam_lean)):
            off_med, ratio = lean_error_metrics(shown_lean, target_lean, required_lean)
            out[f"lean_offset_{source_label}_{key}"] = -off_med
            out[f"lean_norm_{source_label}_{key}"] = -ratio
    return out


def score_label(source_key: str, target_label: str) -> str:
    return f"tilt_only_{source_key}_{target_label}"


def merge_scores() -> dict:
    hp = np.load(H04_PATHS, allow_pickle=True)
    r_up = reader_ups()
    r_lean = h04_reader_leans()
    rows_by_focal = {}
    for focal, pose_dir in FOCALS:
        base_csv = ROOT / f"results/t5/h04_scores_{focal}.csv"
        base = {r["clip"]: r for r in csv.DictReader(open(base_csv))}
        poses = {}
        rows = []
        for r in csv.DictReader(open(H04_CLIPS)):
            token = h04_token(r["path"])
            clip = r["clip"]
            pose = load_pose(pose_dir / f"{clip}.npz") if clip in base else None
            poses[(pose_dir, clip)] = pose
            extra = tilt_only_row(hp, token, clip, r["arm"], r_up.get(clip), r_lean.get(clip),
                                  pose_dir, poses)
            b = base.get(clip, {})
            row = {
                "clip": clip, "path": token, "arm": r["arm"], "focal": focal,
                "eligible": b.get("eligible", "False") == "True",
                "reader_gain": b.get("d_reader_gain", np.nan),
                "reader_roll_gain": b.get("d_reader_roll", np.nan),
                "cam_gain": b.get("d_cam_gain", np.nan),
                "cam_roll_gain": b.get("d_cam_roll", np.nan),
                **extra,
            }
            for source_key, _ in SOURCES:
                for target_label, target_key in TARGETS:
                    row[score_label(source_key, target_label)] = extra[
                        f"{source_key}_{target_key}"]
            for metric_key, _, _ in LEAN_METRICS:
                for source_key, _ in LEAN_SOURCES:
                    for target_label, target_key in TARGETS:
                        row[f"lean_{metric_key}_{source_key}_{target_label}"] = extra[
                            f"lean_{metric_key}_{source_key}_{target_key}"]
            rows.append(row)
        rows_by_focal[focal] = rows
    return rows_by_focal


def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def main() -> int:
    rows_by_focal = merge_scores()
    out_rows = []

    def add_rows(focal, contrast, reader_gain_col, cam_gain_col, corr, wrong, metric,
                 source_label, target_label, col):
        st = boot_auc_and_diff(corr, wrong, col)
        sr = boot_auc_and_diff(corr, wrong, col, reader_gain_col)
        sc = boot_auc_and_diff(corr, wrong, col, cam_gain_col)
        out_rows.append({
            "focal": focal, "contrast": contrast, "metric": metric,
            "target": target_label, "source": source_label,
            "score": col,
            "n_correct": st["n_correct"], "n_wrong": st["n_wrong"],
            "n_paths": st["n_paths"],
            "auroc": st.get("auc1", np.nan),
            "lo": st.get("auc1_lo", np.nan), "hi": st.get("auc1_hi", np.nan),
            "primary_reader_score": reader_gain_col,
            "reader_gain_auroc": sr.get("auc2", np.nan),
            "diff_tilt_minus_reader_gain": sr.get("diff", np.nan),
            "diff_reader_lo": sr.get("diff_lo", np.nan),
            "diff_reader_hi": sr.get("diff_hi", np.nan),
            "as_well_reader_gain": bool(sr.get("diff_hi", np.nan) >= 0)
            if "diff_hi" in sr else np.nan,
            "paired_reader_n_paths": sr.get("n_paths", np.nan),
            "paired_reader_n_correct": sr.get("n_correct", np.nan),
            "paired_reader_n_wrong": sr.get("n_wrong", np.nan),
            "primary_cam_score": cam_gain_col,
            "cam_gain_auroc": sc.get("auc2", np.nan),
            "diff_tilt_minus_cam_gain": sc.get("diff", np.nan),
            "diff_cam_lo": sc.get("diff_lo", np.nan),
            "diff_cam_hi": sc.get("diff_hi", np.nan),
            "as_well_cam_gain": bool(sc.get("diff_hi", np.nan) >= 0)
            if "diff_hi" in sc else np.nan,
            "paired_cam_n_paths": sc.get("n_paths", np.nan),
            "paired_cam_n_correct": sc.get("n_correct", np.nan),
            "paired_cam_n_wrong": sc.get("n_wrong", np.nan),
        })

    for focal, _ in FOCALS:
        rows = rows_by_focal[focal]
        for r in rows:
            for k in ("reader_gain", "reader_roll_gain", "cam_gain", "cam_roll_gain"):
                r[k] = _f(r[k])
        for contrast, wrong_arm in CONTRASTS:
            corr = [r for r in rows if r["eligible"] and r["arm"] == "A_flatness"]
            wrong = [r for r in rows if r["eligible"] and r["arm"] == wrong_arm]
            reader_gain_col = "reader_gain" if contrast == "correct_vs_level" else "reader_roll_gain"
            cam_gain_col = "cam_gain" if contrast == "correct_vs_level" else "cam_roll_gain"
            for source_key, source_label in SOURCES:
                for target_label, target_key in TARGETS:
                    add_rows(focal, contrast, reader_gain_col, cam_gain_col, corr, wrong,
                             "gravity_angle_median_deg", source_label, target_label,
                             score_label(source_key, target_label))
            for metric_key, metric_label, metric_name in LEAN_METRICS:
                for source_key, source_label in LEAN_SOURCES:
                    for target_label, target_key in TARGETS:
                        add_rows(focal, contrast, reader_gain_col, cam_gain_col, corr, wrong,
                                 metric_name, source_label, target_label,
                                 f"{metric_label}_{source_key}_{target_label}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    keys = list(out_rows[0].keys())
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in out_rows:
            w.writerow(r)
    print(f"T5 post hoc: wrote {len(out_rows)} tilt-only rows to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
