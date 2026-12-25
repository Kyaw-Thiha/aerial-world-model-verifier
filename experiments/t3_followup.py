"""Post hoc checks for Task 3: command yaw flip, image motion, focal, path following, drift.

Exploratory only; no registered verdict changes. Reads the T01 pose files, reader rows and
the cached T01 clip.mp4s (scratch/t3/t01_clips) and writes results/t3/followup.json and
results/t3/followup.csv, then records the summary in results/t3/summary.json.

    OMP_NUM_THREADS=4 PYTHONPATH=. pixi run -e gpu python experiments/t3_followup.py
"""
from __future__ import annotations

import csv
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation
from scipy.stats import spearmanr

try:
    import cv2
except ImportError:
    cv2 = None

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from experiments.r02_pose_adherence import pose_metrics  # noqa: E402
from experiments.t3_common import interval, score  # noqa: E402
from experiments.t3_second_method import (H04_PATHS, H04_POSES, H04_POSES_90, R_CB,  # noqa: E402
                                          T01_POSES, T01_POSES_90, body_rotation,
                                          h04_token, load_pose, propagated, t01_path_table)
from src.verdict.lean import depicted_lean_from_gravity  # noqa: E402

OUT = ROOT / "results/t3"
CLIPS = ROOT / "data/t01/clips"
E3 = np.array([0.0, 0.0, 1.0])


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=float))


def write_csv(path: Path, rows: list[dict]) -> None:
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def t01_manifest() -> list[dict]:
    rows = list(csv.DictReader(open(ROOT / "results/t/manifest.csv")))
    return [{"model": r["model"], "tag": r["tag"], "path": r["path"], "family": r["family"],
             "in_envelope": r["in_envelope"] == "True",
             "clip_id": f"{r['path']}__{r['scene']}"}
            for r in rows if r["model"] in ("sana", "solarwm")]


# ------------------------------------------------------------------ 1 command fault
def command_fault(req: dict) -> dict:
    designed = [k for k, v in req.items() if v["family"] != "real"]
    base_paths = sorted({k.replace("__S2", "") for k in designed})
    trans = defaultdict(list)
    max_steps, frames_max = [], []
    for k in designed:
        y = np.degrees(np.unwrap(np.asarray(req[k]["yaw"], float)))
        d = np.abs(np.diff(y))
        max_steps.append(float(d.max()))
        frames_max.append(int(d.argmax()))
        for i in np.where(d > 45.0)[0]:
            trans[int(i)].append(float(d[i]))
    transitions = [{"frame": i, "n_paths": len(v), "min_step_deg": float(np.min(v)),
                    "max_step_deg": float(np.max(v))}
                   for i, v in sorted(trans.items())]
    # delivered poses vs table: every clip whose table exists, both models
    eq = {}
    for model in ("sana", "solarwm"):
        errs, n = [], 0
        for d in sorted((ROOT / f"data/t01/{model}").iterdir()):
            if not d.is_dir() or d.name == "frames":
                continue
            cid = d.name
            key = cid if cid in req else (cid[:-4] if cid.endswith("__S1") else None)
            if key is None or key not in req:
                continue
            p = np.load(d / "poses.npy").astype(float)
            r = req[key]
            Rtab = body_rotation(r["yaw"], r["pitch"], r["roll"]) @ R_CB[None]
            rel = Rotation.from_matrix(np.einsum("nji,njk->nik", p[:81, :3, :3], Rtab[:81]))
            e = rel.magnitude() * 180 / np.pi
            errs.append(float(e.max()))
            n += 1
        eq[model] = {"clips_compared": n, "max_angle_diff_deg": float(np.max(errs)) if errs else None}
    # H04 and X01 yaw steps
    def yaw_steps(path):
        d = np.load(ROOT / path, allow_pickle=True)
        keys = [k for k in d.files if k.endswith("__yaw")]
        rows = []
        for k in keys:
            y = np.degrees(np.unwrap(np.asarray(d[k], float)))
            if not np.isfinite(y).all():
                continue
            step = np.abs(np.diff(y))
            rows.append((float(step.max()), k))
        return keys, rows
    h04_keys, h04_rows = yaw_steps("results/h04/paths/paths.npz")
    x01_keys, x01_rows = yaw_steps("results/x01/paths.npz")
    h04_bad = [k for v, k in h04_rows if v > 45]
    x01_bad = [(k, v) for v, k in x01_rows if v > 45]
    return {
        "n_designed_keys": len(designed), "n_designed_base_paths": len(base_paths),
        "all_flip_at_frame_6_to_7": bool(all(f == 6 for f in frames_max)),
        "max_step_over_designed_deg": {"min": float(np.min(max_steps)),
                                       "median": float(np.median(max_steps)),
                                       "max": float(np.max(max_steps))},
        "transitions_over_45_deg": transitions,
        "delivered_vs_table": eq,
        "h04": {"n_yaw_arrays": len(h04_keys), "n_over_45_deg": len(h04_bad),
                "max_step_deg": float(max(v for v, _ in h04_rows)) if h04_rows else None},
        "x01": {"n_yaw_arrays": len(x01_keys), "n_over_45_deg": len(x01_bad),
                "arrays_over_45_deg": [{"key": k, "max_step_deg": v} for k, v in x01_bad]},
        "line_cause": "experiments/t01_paths.py:292 calls x01.attitude on SG derivatives (line 291); x01_common_paths.py:200 yaw=unwrap(arctan2(vel_y,vel_x)) flips by 180 deg when the near-zero hover velocity is a ~2e-6 m/s numerical artifact",
    }


def load_reader_frames() -> dict:
    frames = defaultdict(dict)
    for f in sorted((ROOT / "results/t01/depicted").rglob("*.jsonl")):
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if (r["model"] in ("solarwm", "sana") and not r["tag"].startswith("probe")
                    and r.get("frame_std", 1) > 0):
                frames[(r["model"], r["tag"], r["clip_id"])][int(Path(r["frame"]).stem)] = r["gravity_up_cam"]
    return frames


def command_fault_sensitivity(req: dict) -> dict:
    frames = load_reader_frames()
    masks = {"all_frames": lambda v: np.ones(len(v), bool),
             "speed_ge_0.2": lambda v: v >= 0.2,
             "frames_12_to_78": lambda v: (np.arange(len(v)) >= 12) & (np.arange(len(v)) <= 78)}
    recs = []
    for (model, tag, cid), fr in sorted(frames.items()):
        key = cid if cid in req else cid[:-4]
        if key not in req:
            continue
        p = req[key]
        if not p["in_envelope"] or p["family"] == "real":
            continue
        y = np.full((81, 2), np.nan)
        ix = [i for i in sorted(fr) if i < 81]
        y[ix] = depicted_lean_from_gravity(np.array([fr[i] for i in ix], float), R_CB)
        x = np.asarray(p["lean_req"][:81], float)
        tilt = np.asarray(p["tilt_req"][:81], float)
        full = score(x, y, tilt)
        if not full["eligible"]:
            continue
        sources = {"reader": y}
        for name, root in (("cam_picture", T01_POSES), ("cam_90", T01_POSES_90)):
            pose = load_pose(root / model / tag / f"{cid}.npz")
            if pose is None:
                continue
            sources[name] = propagated(pose["R"])[0][:81]
        v = np.linalg.norm(np.asarray(p["vel"][:81], float), axis=1)
        for mask_name, mf in masks.items():
            keep = mf(v)
            for source, yy in sources.items():
                yy2 = yy[:len(x)] if len(yy) < len(x) else yy
                n = min(len(x), len(yy2))
                s = score(x[:n][keep[:n]], yy2[:n][keep[:n]], tilt[:n][keep[:n]])
                recs.append({"model": model, "tag": tag, "clip_id": cid, "path": key.replace("__S2", ""),
                             "source": source, "mask": mask_name, "gain": s["gain"],
                             "roll_gain": s["roll_gain"]})
    out = {}
    for mask_name in masks:
        for model in ("sana", "solarwm"):
            for source in ("reader", "cam_picture", "cam_90"):
                sub = [r for r in recs if r["mask"] == mask_name and r["model"] == model
                       and r["source"] == source and np.isfinite(r["gain"])]
                if sub:
                    med, lo, hi, k = interval([r["gain"] for r in sub], [r["path"] for r in sub])
                else:
                    med = lo = hi = float("nan")
                    k = 0
                out[f"{model}|{mask_name}|{source}"] = {
                    "n_clips": len(sub), "n_paths": int(k), "median_gain": float(med),
                    "lo": float(lo), "hi": float(hi),
                    "median_roll_gain": float(np.nanmedian([r["roll_gain"] for r in sub])) if sub else None}
            reader = {r["clip_id"] + r["tag"]: r["gain"] for r in recs
                      if r["mask"] == mask_name and r["model"] == model and r["source"] == "reader"}
            for source in ("cam_picture", "cam_90"):
                cam = {r["clip_id"] + r["tag"]: r["gain"] for r in recs
                       if r["mask"] == mask_name and r["model"] == model and r["source"] == source}
                common = sorted(set(reader) & set(cam))
                if len(common) >= 3:
                    out[f"{model}|{mask_name}|reader_vs_{source}_rho"] = float(
                        spearmanr([reader[k] for k in common], [cam[k] for k in common]).statistic)
    return out


# ------------------------------------------------------------------ 2 image motion / braking
def image_motion_one(path: Path) -> dict:
    if cv2 is None:
        raise RuntimeError("cv2 is required for the image-motion check; run with pixi -e gpu")
    cap = cv2.VideoCapture(str(path))
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(cv2.resize(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY), (160, 90),
                                 interpolation=cv2.INTER_AREA).astype(float))
    cap.release()
    if len(frames) < 2:
        return {"frames": len(frames), "mad_median": float("nan"), "mad_mean": float("nan"),
                "mad_max": float("nan"), "moving_pair_fraction": float("nan"),
                "flow_median": float("nan"), "flow_mean": float("nan"), "still": False}
    mads = np.array([float(np.mean(np.abs(frames[i + 1] - frames[i])))
                     for i in range(len(frames) - 1)])
    flows = []
    for i in range(len(frames) - 1):
        f = cv2.calcOpticalFlowFarneback(frames[i].astype(np.uint8), frames[i + 1].astype(np.uint8),
                                         None, 0.5, 3, 15, 3, 5, 1.2, 0)
        flows.append(float(np.mean(np.linalg.norm(f, axis=2))))
    flows = np.array(flows)
    return {"frames": len(frames), "mad_median": float(np.median(mads)),
            "mad_mean": float(np.mean(mads)), "mad_max": float(mads.max()),
            "moving_pair_fraction": float(np.mean(mads >= 1.0)),
            "flow_median": float(np.median(flows)), "flow_mean": float(np.mean(flows)),
            "still": bool(np.median(mads) < 1.0 and np.mean(mads >= 1.0) < 0.25)}


def image_motion_all() -> tuple[list[dict], dict]:
    rows = []
    for c in t01_manifest():
        p = CLIPS / c["model"] / c["tag"] / f"{c['clip_id']}.mp4"
        m = image_motion_one(p) if p.exists() else {"frames": 0, "still": None}
        rows.append({**c, **m})
    summary = {}
    for model in ("sana", "solarwm"):
        sub = [r for r in rows if r["model"] == model]
        summary[model] = {"n_clips": len(sub),
                          "n_still": int(sum(bool(r["still"]) for r in sub)),
                          "median_mad_median": float(np.nanmedian([r["mad_median"] for r in sub])),
                          "median_flow_median": float(np.nanmedian([r["flow_median"] for r in sub]))}
        for tag in sorted({r["tag"] for r in sub}):
            s2 = [r for r in sub if r["tag"] == tag]
            summary[f"{model}|{tag}"] = {"n_clips": len(s2),
                                         "n_still": int(sum(bool(r["still"]) for r in s2))}
    return rows, summary


def braking_posthoc(motion_rows: list[dict]) -> tuple[list[dict], dict]:
    target = ("accel_brake_15", "accel_brake_18", "accel_brake_20")
    reg = {(r["model"], r["tag"], r["clip_id"]): r for r in csv.DictReader(open(OUT / "braking.csv"))}
    detail = []
    for r in motion_rows:
        if r["path"] not in target or r["model"] not in ("sana", "solarwm"):
            continue
        rr = reg.get((r["model"], r["tag"], r["clip_id"]))
        if rr is None:
            continue
        pose = load_pose(T01_POSES / r["model"] / r["tag"] / f"{r['clip_id']}.npz")
        step = np.linalg.norm(np.diff(pose["pos"], axis=0), axis=1)
        detail.append({"model": r["model"], "tag": r["tag"], "clip_id": r["clip_id"],
                       "path": r["path"], "still": r["still"],
                       "mad_median": r["mad_median"], "mad_mean": r["mad_mean"],
                       "moving_pair_fraction": r["moving_pair_fraction"],
                       "flow_median": r["flow_median"],
                       "dpvo_total_path_len": float(step.sum()),
                       "dpvo_median_step": float(np.median(step)),
                       "registered_speeds_up_and_brakes": rr["speeds_up_and_brakes"] == "True",
                       "median_tilt_deg": float(rr["median_tilt_deg"]),
                       "gain": float(rr["gain"])})
    summary = {}
    for model in ("sana", "solarwm"):
        sub = [d for d in detail if d["model"] == model]
        summary[model] = {"n_clips": len(sub),
                          "n_still": int(sum(bool(d["still"]) for d in sub)),
                          "median_mad_median": float(np.nanmedian([d["mad_median"] for d in sub])) if sub else None,
                          "median_moving_pair_fraction": float(np.nanmedian([d["moving_pair_fraction"] for d in sub])) if sub else None,
                          "median_flow_median": float(np.nanmedian([d["flow_median"] for d in sub])) if sub else None,
                          "median_dpvo_median_step": float(np.nanmedian([d["dpvo_median_step"] for d in sub])) if sub else None,
                          "median_tilt_deg": float(np.nanmedian([d["median_tilt_deg"] for d in sub])) if sub else None}
    return detail, summary


# ------------------------------------------------------------------ 3 focal comparison
def rot_step_slopes(R_est: np.ndarray, R_cmd: np.ndarray) -> tuple[float, list[float]]:
    n = min(len(R_est), len(R_cmd))
    re = np.einsum("nji,njk->nik", R_est[:n - 1], R_est[1:n])
    rc = np.einsum("nji,njk->nik", R_cmd[:n - 1], R_cmd[1:n])
    ae = Rotation.from_matrix(re).as_rotvec()
    ac = Rotation.from_matrix(rc).as_rotvec()
    out = []
    for i in range(3):
        den = float(ac[:, i] @ ac[:, i])
        out.append(float(ae[:, i] @ ac[:, i] / den) if den > 1e-3 else float("nan"))
    return out


def focal_t01_and_published() -> tuple[dict, dict, dict]:
    man = t01_manifest()
    detail = []
    for c in man:
        cid = c["clip_id"]
        for variant, root in (("picture", T01_POSES), ("fov90", T01_POSES_90)):
            pose = load_pose(root / c["model"] / c["tag"] / f"{cid}.npz")
            cmd = ROOT / f"data/t01/{c['model']}/{cid}/poses.npy"
            if pose is None or not cmd.exists():
                continue
            dl = np.load(cmd).astype(float)[:81]
            n = min(len(pose["c2w"]), len(dl))
            pm = pose_metrics(pose["c2w"][:n, :3, 3], dl[:n, :3, 3],
                              pose["c2w"][:n, :3, :3], dl[:n, :3, :3])
            slopes = rot_step_slopes(pose["R"][:n], dl[:n, :3, :3])
            detail.append({"model": c["model"], "tag": c["tag"], "clip_id": cid,
                           "path": c["path"], "family": c["family"],
                           "in_envelope": c["in_envelope"], "variant": variant,
                           "n": pm.get("n", 0), "error": pm.get("error", ""),
                           "rot_med_deg": pm.get("rot_med_deg", float("nan")),
                           "pitch_slope": slopes[0], "slope_y": slopes[1], "slope_z": slopes[2],
                           "auc30_trans": pm.get("auc30_trans", float("nan")),
                           "auc30_rot": pm.get("auc30_rot", float("nan")),
                           "auc30": pm.get("auc30", float("nan")),
                           "scale": pm.get("scale", float("nan")),
                           "ate_norm": pm.get("ate_norm", float("nan"))})
    focal = {}
    for variant in ("picture", "fov90"):
        for model in ("sana", "solarwm"):
            sub = [d for d in detail if d["variant"] == variant and d["model"] == model]
            focal[f"{model}|{variant}"] = {
                "n_clips": len(sub),
                "median_rot_med_deg": float(np.nanmedian([d["rot_med_deg"] for d in sub])),
                "median_pitch_slope": float(np.nanmedian([d["pitch_slope"] for d in sub])),
                "median_auc30_trans": float(np.nanmedian([d["auc30_trans"] for d in sub])),
                "median_auc30_rot": float(np.nanmedian([d["auc30_rot"] for d in sub])),
                "median_auc30": float(np.nanmedian([d["auc30"] for d in sub])),
            }
            for tag in sorted({d["tag"] for d in sub}):
                s2 = [d for d in sub if d["tag"] == tag]
                focal[f"{model}|{tag}|{variant}"] = {
                    "n_clips": len(s2),
                    "median_rot_med_deg": float(np.nanmedian([d["rot_med_deg"] for d in s2])),
                    "median_pitch_slope": float(np.nanmedian([d["pitch_slope"] for d in s2]))}
    # published AUC@30 (min of rotation and translation) path-following count on eligible T01
    rows_sec = list(csv.DictReader(open(ROOT / "results/t01/second_method.csv")))
    eligible = {(r["model"], r["tag"], r["clip_id"]) for r in rows_sec
                if r["eligible"] == "True" and r["in_envelope"] == "True"}
    pub = {}
    for model in ("sana", "solarwm"):
        el = [d for d in detail if d["variant"] == "picture" and d["model"] == model
              and (d["model"], d["tag"], d["clip_id"]) in eligible]
        follow = [d for d in el if np.isfinite(d["auc30"]) and 1.0 - d["auc30"] <= 0.29]
        pub[model] = {"eligible_clips": len(el),
                      "published_following_clips": len(follow),
                      "median_auc30": float(np.nanmedian([d["auc30"] for d in el])) if el else None,
                      "median_auc30_trans": float(np.nanmedian([d["auc30_trans"] for d in el])) if el else None}
    pub["total"] = {"eligible_clips": sum(pub[m]["eligible_clips"] for m in ("sana", "solarwm")),
                    "published_following_clips": sum(pub[m]["published_following_clips"] for m in ("sana", "solarwm"))}
    return focal, {"detail": detail, "focal": focal}, pub


def focal_h04() -> dict:
    hp = np.load(H04_PATHS, allow_pickle=True)
    clips = list(csv.DictReader(open(ROOT / "results/n04/clips.csv")))
    out = {}
    for variant, root in (("picture", H04_POSES), ("fov90", H04_POSES_90)):
        per = defaultdict(list)
        for r in clips:
            token = h04_token(r["path"])
            pose = load_pose(root / f"{r['clip']}.npz")
            if pose is None:
                continue
            yaw = np.asarray(hp[f"{token}__yaw"], float)
            pitch = np.asarray(hp[f"{token}__pitch"], float)
            roll = np.asarray(hp[f"{token}__roll"], float)
            if r["arm"] == "B_level":
                pitch = np.zeros_like(pitch)
                roll = np.zeros_like(roll)
            elif r["arm"] == "C_mirrored_roll":
                roll = -roll
            R_cmd = body_rotation(yaw, pitch, roll) @ R_CB[None]
            pos_cmd = np.asarray(hp[f"{token}__pos"], float)
            n = min(len(pose["c2w"]), len(pos_cmd))
            pm = pose_metrics(pose["c2w"][:n, :3, 3], pos_cmd[:n],
                              pose["c2w"][:n, :3, :3], R_cmd[:n])
            slopes = rot_step_slopes(pose["R"][:n], R_cmd[:n])
            per[r["arm"]].append((pm.get("rot_med_deg", np.nan), slopes[0],
                                  pm.get("auc30_trans", np.nan), pm.get("auc30", np.nan)))
        for arm, vals in per.items():
            arr = np.array(vals, float)
            out[f"{arm}|{variant}"] = {
                "n_clips": len(vals),
                "median_rot_med_deg": float(np.nanmedian(arr[:, 0])),
                "median_pitch_slope": float(np.nanmedian(arr[:, 1])),
                "median_auc30_trans": float(np.nanmedian(arr[:, 2])),
                "median_auc30": float(np.nanmedian(arr[:, 3])),
                "published_following_clips": int(np.sum(1.0 - arr[:, 3] <= 0.29)),
            }
    return out


# ------------------------------------------------------------------ 5 convention drift
def convention_drift() -> dict:
    man = [r for r in csv.DictReader(open(ROOT / "results/i02/manifest.csv")) if r["split"] == "dev"]
    full, steps, early, late, durs, nframes = [], [], [], [], [], []
    for r in man:
        cid = r["clip_id"]
        g = np.load(ROOT / f"data/n05/gt/{cid}.npz")
        p = np.load(ROOT / f"data/n05/poses/sim200/scale1/{cid}.npz")
        R = np.asarray(p["c2w"], float)[:, :3, :3]
        fps = float(p["fps"])
        tg = np.asarray(g["t"], float)
        Rcw = np.einsum("nij,jk->nik", np.asarray(g["R_bw"], float), np.asarray(g["R_cb"], float))
        t = np.arange(len(R)) / fps
        idx = np.clip(np.searchsorted(tg, t), 0, len(tg) - 1)
        rel_e = np.einsum("nji,njk->nik", R, R[0][None])
        rel_t = np.einsum("nji,njk->nik", Rcw[idx], Rcw[idx[0]][None])
        e = Rotation.from_matrix(np.einsum("nji,njk->nik", rel_e, rel_t)).magnitude() * 180 / np.pi
        re = np.einsum("nji,njk->nik", R[:-1], R[1:])
        rt = np.einsum("nji,njk->nik", Rcw[idx[:-1]], Rcw[idx[1:]])
        es = Rotation.from_matrix(np.einsum("nji,njk->nik", re, rt)).magnitude() * 180 / np.pi
        full.append(float(np.median(e)))
        steps.append(float(np.median(es)))
        early.append(float(np.median(e[1:min(len(e), 60)])))
        late.append(float(np.median(e[-min(len(e), 60):])))
        durs.append(float(r["duration_s"]))
        nframes.append(len(R))
    full, steps, early, late = map(np.array, (full, steps, early, late))
    return {"n_clips": len(man),
            "median_full_err_deg": float(np.median(full)),
            "median_step_err_deg": float(np.median(steps)),
            "median_early_2s_err_deg": float(np.median(early)),
            "median_late_2s_err_deg": float(np.median(late)),
            "corr_full_vs_late": float(np.corrcoef(full, late)[0, 1]),
            "median_duration_s": float(np.median(durs)),
            "median_n_frames": float(np.median(nframes)),
            "explanation": "per-frame DPVO step error is 0.32 deg but error relative to frame 0 accumulates over the 12-20 s simulated clips (early 2.9 deg -> late 22.4 deg; corr full/late 0.87); the 17.9 deg median is cumulative orientation drift, not an axis/sign error"}


def main() -> int:
    req = t01_path_table()
    cf = command_fault(req)
    cf["sensitivity"] = command_fault_sensitivity(req)
    motion_rows, motion_summary = image_motion_all()
    braking_detail, braking_summary = braking_posthoc(motion_rows)
    focal_t01, focal_detail, published = focal_t01_and_published()
    focal_h04_res = focal_h04()
    conv = convention_drift()
    out = {"post_hoc": True, "registered_verdict_unchanged":
           "H04 control PASS; T01 agreement FAIL; no amounts claimed",
           "command_fault": cf, "image_motion": {
               "still_rule": "median consecutive-frame MAD < 1.0 (0-255, 160x90 grey) and fraction of pairs with MAD >= 1.0 under 0.25; flow = mean Farneback magnitude",
               "summary": motion_summary, "clips": motion_rows},
           "braking": {"summary": braking_summary, "clips": braking_detail},
           "focal": {"t01": focal_t01, "h04": focal_h04_res, "published_auc30_following": published},
           "path_following": {"registered": "0 of 105 eligible T01 clips by 1-auc30_trans<=0.29",
                              "published_auc30": published},
           "convention_check": conv}
    write_json(OUT / "followup.json", out)
    rows = []
    def add(section, model, group, metric, value, n_clips=None, n_paths=None, lo=None, hi=None, note=""):
        rows.append({"section": section, "model": model, "group": group, "metric": metric,
                     "value": value, "n_clips": n_clips, "n_paths": n_paths,
                     "lo": lo, "hi": hi, "note": note})
    add("command_fault", "all", "designed", "n_keys", cf["n_designed_keys"])
    add("command_fault", "all", "designed", "n_base_paths", cf["n_designed_base_paths"])
    add("command_fault", "all", "designed", "max_step_median_deg", cf["max_step_over_designed_deg"]["median"])
    add("command_fault", "all", "designed", "max_step_max_deg", cf["max_step_over_designed_deg"]["max"])
    add("command_fault", "all", "designed", "all_flip_at_6_to_7", cf["all_flip_at_frame_6_to_7"])
    for t in cf["transitions_over_45_deg"]:
        add("command_fault", "all", "designed", f"transition_{t['frame']}", t["n_paths"],
            note=f"min {t['min_step_deg']:.2f} max {t['max_step_deg']:.2f}")
    for model, v in cf["delivered_vs_table"].items():
        add("command_fault", model, "delivered_vs_table", "max_angle_diff_deg",
            v["max_angle_diff_deg"], n_clips=v["clips_compared"])
    add("command_fault", "h04", "yaw", "max_step_deg", cf["h04"]["max_step_deg"],
        n_clips=cf["h04"]["n_yaw_arrays"])
    add("command_fault", "x01", "yaw", "n_over_45_deg", cf["x01"]["n_over_45_deg"],
        n_clips=cf["x01"]["n_yaw_arrays"])
    for k, v in cf["sensitivity"].items():
        if k.endswith("_rho"):
            add("command_fault_sensitivity", k.split("|")[0], k.split("|")[1], k.split("|")[2], v)
        else:
            model, mask, source = k.split("|")
            add("command_fault_sensitivity", model, mask, source + "_gain", v["median_gain"],
                n_clips=v["n_clips"], n_paths=v["n_paths"], lo=v["lo"], hi=v["hi"],
                note=f"roll {v['median_roll_gain']}")
    for model, v in motion_summary.items():
        if "|" in model:
            m, tag = model.split("|")
            add("image_motion", m, tag, "n_still", v["n_still"], n_clips=v["n_clips"])
        else:
            add("image_motion", model, "all", "n_still", v["n_still"], n_clips=v["n_clips"])
            add("image_motion", model, "all", "median_mad_median", v["median_mad_median"])
            add("image_motion", model, "all", "median_flow_median", v["median_flow_median"])
    for r in motion_rows:
        add("image_motion_clip", r["model"], f"{r['tag']}|{r['path']}", "mad_median",
            r["mad_median"], note=f"still={r['still']} flow_median={r['flow_median']:.3f} moving_pair_fraction={r['moving_pair_fraction']:.2f}")
    for model, v in braking_summary.items():
        for k in ("n_clips", "n_still", "median_mad_median", "median_moving_pair_fraction",
                  "median_flow_median", "median_dpvo_median_step", "median_tilt_deg"):
            add("braking", model, "accel_brake_15_18_20", k, v[k])
    for d in braking_detail:
        add("braking_clip", d["model"], d["clip_id"], "mad_median", d["mad_median"],
            note=f"still={d['still']} flow_median={d['flow_median']:.3f} dpvo_total_len={d['dpvo_total_path_len']:.4f} tilt={d['median_tilt_deg']:.3f} gain={d['gain']:.4f}")
    for k, v in focal_t01.items():
        parts = k.split("|")
        group = "|".join(parts[1:])
        add("focal_t01", parts[0], group, "median_rot_med_deg", v["median_rot_med_deg"], n_clips=v["n_clips"])
        add("focal_t01", parts[0], group, "median_pitch_slope", v["median_pitch_slope"], n_clips=v["n_clips"])
        if "auc30_trans" in v:
            add("focal_t01", parts[0], group, "median_auc30_trans", v["median_auc30_trans"], n_clips=v["n_clips"])
    for k, v in focal_h04_res.items():
        arm, variant = k.split("|")
        add("focal_h04", "solarwm", f"{arm}|{variant}", "median_rot_med_deg", v["median_rot_med_deg"], n_clips=v["n_clips"])
        add("focal_h04", "solarwm", f"{arm}|{variant}", "median_pitch_slope", v["median_pitch_slope"], n_clips=v["n_clips"])
        add("focal_h04", "solarwm", f"{arm}|{variant}", "published_following_clips", v["published_following_clips"], n_clips=v["n_clips"])
    for model in ("sana", "solarwm", "total"):
        add("path_following_published", model, "eligible", "published_following_clips",
            published[model]["published_following_clips"], n_clips=published[model]["eligible_clips"])
        add("path_following_published", model, "eligible", "median_auc30",
            published[model].get("median_auc30"))
    for k, v in conv.items():
        if isinstance(v, (int, float)):
            add("convention_drift", "dev", "all", k, v)
    write_csv(OUT / "followup.csv", rows)
    summary = json.loads((OUT / "summary.json").read_text())
    summary["followup"] = {
        "post_hoc": True, "file": "results/t3/followup.json",
        "verdict": "registered H04 control PASS; T01 agreement FAIL; no amounts claimed",
        "command_fault": {"designed_keys": cf["n_designed_keys"],
                          "all_flip_at_6_to_7": cf["all_flip_at_frame_6_to_7"],
                          "max_step_deg": cf["max_step_over_designed_deg"],
                          "delivered_vs_table": cf["delivered_vs_table"]},
        "image_motion": {m: motion_summary[m] for m in ("sana", "solarwm")},
        "braking": braking_summary,
        "focal_t01": {k: focal_t01[k] for k in focal_t01 if k.count("|") == 1},
        "focal_h04": focal_h04_res,
        "published_auc30_following": published,
        "convention": conv,
    }
    write_json(OUT / "summary.json", summary)
    print(json.dumps({"cf": cf["n_designed_keys"], "sensitivity_keys": len(cf["sensitivity"]),
                      "motion": motion_summary, "braking": braking_summary,
                      "focal_t01": focal_t01, "focal_h04": focal_h04_res,
                      "published": published, "convention": conv}, indent=1, default=float))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
