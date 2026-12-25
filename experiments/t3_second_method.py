"""T3: tilt from DPVO camera motion, a second method to test the reader's tilt gain.
Pre-registration: configs/t3_second_method_prereg.yaml; rebuilds results/t01/second_method.csv and results/t3/*.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from experiments.q_common import propagate  # noqa: E402
from experiments.r02_pose_adherence import pose_metrics  # noqa: E402
from experiments.t01_paths import PATHS, REAL_FLIGHTS, REST_S_CAMERA, SCENE_SWAPS, V0_CAMERA, instantiate  # noqa: E402
from experiments.t3_common import interval, score  # noqa: E402
from experiments.x01_common_paths import real_path  # noqa: E402
from src.generation.attitude import body_rotation  # noqa: E402
from src.perception.frames import camera_to_body_pitched  # noqa: E402
from src.verdict.lean import depicted_lean_from_gravity  # noqa: E402

OUT = ROOT / "results/t3"
T01_POSES = ROOT / "data/t01/poses_fov122"
T01_POSES_90 = ROOT / "data/t01/poses"
H04_POSES = ROOT / "data/n04/poses/gen/fov122"
H04_POSES_90 = ROOT / "data/n04/poses/gen/fov90"
H04_PATHS = ROOT / "results/h04/paths/paths.npz"
R_CB = camera_to_body_pitched(0.0)
E3 = np.array([0.0, 0.0, 1.0])
ARMS = ("A_flatness", "B_level", "C_mirrored_roll")


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=float))


def t01_path_table() -> dict:
    """Required lean/tilt and commanded pose for every T01 path key (same construction as t01_score)."""
    env = {m["path"]: m["in_envelope"]
           for m in json.loads((ROOT / "results/t01/paths_summary.json").read_text())
           if m["model"] == "solarwm"}
    req = {}
    for name, fam, peak in PATHS:
        if name not in env or fam in ("hover", "cruise", "climb", "descend"):
            continue
        if fam == "real":
            try:
                r = real_path(REAL_FLIGHTS[name], 81, 1 / 16, 15.0, (10.0, 28.0))
            except Exception as e:
                print("skipped", name, type(e).__name__)
                continue
        else:
            r = instantiate(fam, float(peak), 81, 1 / 16, REST_S_CAMERA, 80 / 16, V0_CAMERA)
        req[name] = {**r, "family": fam, "in_envelope": env[name]}
    for swap, base in SCENE_SWAPS:
        if base in req:
            req[swap] = req[base]
    return req


def t01_clips() -> list[dict]:
    """The 160 delivered SANA/SolarWM T01 clips from the generation manifest."""
    rows = list(csv.DictReader(open(ROOT / "results/t/manifest.csv")))
    return [{"model": r["model"], "tag": r["tag"], "clip_id": f"{r['path']}__{r['scene']}"}
            for r in rows if r["model"] in ("sana", "solarwm")]


def load_pose(path: Path) -> dict | None:
    if not path.exists():
        return None
    d = np.load(path)
    c2w = np.asarray(d["c2w"], float)
    return {"R": c2w[:, :3, :3], "pos": c2w[:, :3, 3], "c2w": c2w,
            "n_input": int(d["n_input"]), "n_pose": int(d["n_pose"]),
            "fps": float(d["fps"]), "t": np.asarray(d["t"], float)}


def propagated(R: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Shown lean and camera tilt from level start, via propagated world up."""
    ups = propagate(R_CB.T @ E3, R)
    lean = depicted_lean_from_gravity(ups, R_CB)
    up_body = ups @ R_CB.T
    tilt = np.degrees(np.arccos(np.clip(up_body[:, 2], -1.0, 1.0)))
    return lean, tilt


def rot_steps(R: np.ndarray) -> np.ndarray:
    """Per-step rotation angle (deg) between consecutive rotations."""
    rel = np.einsum("nji,njk->nik", R[:-1], R[1:])
    return np.degrees(np.linalg.norm(Rotation.from_matrix(rel).as_rotvec(), axis=1))


def frozen_flag(R_est: np.ndarray, R_cmd: np.ndarray) -> tuple[bool, float, float]:
    """True when estimated rotation step is near zero despite commanded motion."""
    if len(R_est) < 2 or len(R_cmd) < 2:
        return False, float("nan"), float("nan")
    est = float(np.median(rot_steps(R_est)))
    true = float(np.median(rot_steps(R_cmd)))
    return bool(true > 0.02 and est < 0.10 * true), est, true


# ------------------------------------------------------------------ equality with Task 1
def reproduce_reader(req: dict) -> dict:
    frames = defaultdict(dict)
    for f in sorted((ROOT / "results/t01/depicted").rglob("*.jsonl")):
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if (r["model"] in ("solarwm", "sana") and not r["tag"].startswith("probe")
                    and r.get("frame_std", 1) > 0):
                frames[(r["model"], r["tag"], r["clip_id"])][int(Path(r["frame"]).stem)] = r["gravity_up_cam"]
    recs = []
    for (model, tag, cid), fr in sorted(frames.items()):
        path = cid[:-4] if cid.endswith("__S1") else cid
        if path not in req:
            continue
        y = np.full((max(fr) + 1, 2), np.nan)
        ix = sorted(fr)
        y[ix] = depicted_lean_from_gravity(np.array([fr[i] for i in ix], float), R_CB)
        r = req[path]
        sc = score(r["lean_req"], y, r["tilt_req"])
        recs.append(dict(model=model, tag=tag, clip_id=cid, path=path.replace("__S2", ""),
                         family=r["family"], in_envelope=r["in_envelope"], **sc))
    t = pd.DataFrame(recs).round(4)
    t.to_csv(OUT / "equality_tilt_gain.csv", index=False)
    orig = pd.read_csv(ROOT / "results/t01/tilt_gain.csv")
    same_shape = t.shape == orig.shape and list(t.columns) == list(orig.columns)
    diffs = {}
    if same_shape:
        for c in t.columns:
            a, b = t[c], orig[c]
            if a.dtype.kind in "fi" and b.dtype.kind in "fi":
                diffs[c] = float(np.nanmax(np.abs(a.to_numpy(float) - b.to_numpy(float))))
            else:
                diffs[c] = 0.0 if (a.astype(str).to_numpy() == b.astype(str).to_numpy()).all() else float("nan")
    out = {"rows_reproduced": int(len(t)), "rows_original": int(len(orig)),
           "columns_match": same_shape, "max_abs_diff_by_column": diffs,
           "exact_match_4dp": bool(same_shape and all(v == 0.0 for v in diffs.values()))}
    # also reproduce the Task 1 intervals
    ints = {}
    for model, g in t[t.eligible & t.in_envelope].groupby("model"):
        for label, col in (("both axes", "gain"), ("roll only", "roll_gain")):
            h = g[g[col].notna()]
            m, lo, hi, k = interval(h[col], h.path)
            ints[f"{model}|{label}"] = {"n_clips": int(len(h)), "n_paths": int(k),
                                        "median": float(m), "lo": float(lo), "hi": float(hi)}
    out["intervals"] = ints
    write_json(OUT / "equality.json", out)
    return out


# ------------------------------------------------------------------ T01
def score_t01(req: dict, root: Path) -> tuple[list[dict], list[dict]]:
    rows, failures = [], []
    for c in t01_clips():
        key = c["clip_id"] if c["clip_id"] in req else c["clip_id"][:-4]
        if key not in req:
            continue
        r = req[key]
        pose = load_pose(root / c["model"] / c["tag"] / f"{c['clip_id']}.npz")
        if pose is None:
            failures.append({**c, "status": "crash"})
            continue
        if pose["n_pose"] < 0.9 * pose["n_input"]:
            failures.append({**c, "status": "partial_poses"})
            continue
        R = pose["R"]
        y, _ = propagated(R)
        sc = score(r["lean_req"], y, r["tilt_req"])
        R_cmd = body_rotation(r["yaw"], r["pitch"], r["roll"]) @ R_CB[None]
        fz, est, true = frozen_flag(R, R_cmd[:len(R)])
        rec = dict(model=c["model"], tag=c["tag"], clip_id=c["clip_id"],
                   path=key.replace("__S2", ""), family=r["family"],
                   in_envelope=r["in_envelope"], **sc)
        rec["eligible"] = bool(sc["eligible"] and r["in_envelope"])
        rec.update(frozen=fz, est_step=est, true_step=true, status="ok")
        rows.append(rec)
    return rows, failures


def write_t01_main(rows: list[dict], path: Path) -> None:
    cols = ["model", "tag", "clip_id", "path", "family", "in_envelope", "gain",
            "pitch_gain", "roll_gain", "frames", "eligible"]
    out = []
    for r in rows:
        out.append({**{k: r[k] for k in cols}, "gain": round(r["gain"], 4),
                    "pitch_gain": round(r["pitch_gain"], 4),
                    "roll_gain": "" if not np.isfinite(r["roll_gain"]) else round(r["roll_gain"], 4)})
    write_csv(path, out)


def agreement(rows: list[dict], reader: pd.DataFrame, models=("sana", "solarwm")) -> list[dict]:
    out = []
    for model in models:
        rd = reader[reader.model == model]
        reader_map = {(r.tag, r.clip_id): float(r.gain)
                      for r in rd.itertuples() if bool(r.eligible) and bool(r.in_envelope)}
        cam_map = {(r["tag"], r["clip_id"]): r["gain"] for r in rows
                   if r["model"] == model and r["status"] == "ok" and r["eligible"]}
        path_map = {(r["tag"], r["clip_id"]): r["path"] for r in rows
                    if r["model"] == model and r["status"] == "ok"}
        common = sorted(set(reader_map) & set(cam_map))
        if not common:
            out.append({"model": model, "n_clips": 0, "n_paths": 0})
            continue
        rv = np.array([reader_map[k] for k in common])
        cv = np.array([cam_map[k] for k in common])
        paths = np.array([path_map[k] for k in common])
        rm, rlo, rhi, k = interval(rv, paths)
        cm, clo, chi, _ = interval(cv, paths)
        diff = abs(rm - cm)
        rho = float(spearmanr(rv, cv).statistic) if len(common) >= 3 else float("nan")
        out.append({"model": model, "n_clips": len(common), "n_paths": int(k),
                    "reader_median": float(rm), "reader_lo": float(rlo), "reader_hi": float(rhi),
                    "camera_median": float(cm), "camera_lo": float(clo), "camera_hi": float(chi),
                    "abs_diff": float(diff), "spearman": rho,
                    "pass_diff": bool(diff <= 0.15), "pass_spearman": bool(rho >= 0.5),
                    "pass": bool(diff <= 0.15 and rho >= 0.5)})
    return out


# ------------------------------------------------------------------ H04 control
def h04_token(path: str) -> str:
    """H04 path token: drop the main_/swap_ prefix and _F<k> suffix."""
    q = path[5:] if path.startswith(("main_", "swap_")) else path
    return re.sub(r"_F\d+$", "", q)


def score_h04(root: Path) -> tuple[list[dict], list[dict]]:
    hp = np.load(H04_PATHS, allow_pickle=True)
    rows, failures = [], []
    for r in csv.DictReader(open(ROOT / "results/n04/clips.csv")):
        token = h04_token(r["path"])
        lr = np.asarray(hp[f"{token}__lean_req_w037"], float)
        tilt = np.asarray(hp[f"{token}__tilt_req_w037"], float)
        pose = load_pose(root / f"{r['clip']}.npz")
        if pose is None:
            failures.append({"clip": r["clip"], "arm": r["arm"], "status": "crash"})
            continue
        if pose["n_pose"] < 0.9 * pose["n_input"]:
            failures.append({"clip": r["clip"], "arm": r["arm"], "status": "partial_poses"})
            continue
        R = pose["R"]
        y, tiltcam = propagated(R)
        sc = score(lr, y, tilt)
        yaw = np.asarray(hp[f"{token}__yaw"], float)
        pitch = np.asarray(hp[f"{token}__pitch"], float)
        roll = np.asarray(hp[f"{token}__roll"], float)
        if r["arm"] == "B_level":
            pitch = np.zeros_like(pitch)
            roll = np.zeros_like(roll)
        elif r["arm"] == "C_mirrored_roll":
            roll = -roll
        R_cmd = body_rotation(yaw, pitch, roll) @ R_CB[None]
        fz, est, true = frozen_flag(R, R_cmd[:len(R)])
        rows.append({"clip": r["clip"], "path": token, "arm": r["arm"], "draw": r["draw"],
                     **sc, "frozen": fz, "est_step": est, "true_step": true,
                     "status": "ok", "median_tilt_deg": float(np.nanmedian(tiltcam))})
    return rows, failures


def control_summary(rows: list[dict], failures: list[dict], label: str) -> dict:
    out = {"label": label, "arms": {}}
    for arm in ARMS:
        sub = [r for r in rows if r["arm"] == arm and r["status"] == "ok"]
        el = [r for r in sub if r["eligible"]]
        gains = np.array([r["gain"] for r in el], float)
        paths = np.array([r["path"] for r in el])
        if len(el):
            med, lo, hi, k = interval(gains, paths)
        else:
            med = lo = hi = float("nan")
            k = 0
        rolls = np.array([r["roll_gain"] for r in el if np.isfinite(r["roll_gain"])], float)
        no_frozen = [r for r in el if not r["frozen"]]
        nf_med = float(np.median([r["gain"] for r in no_frozen])) if no_frozen else float("nan")
        out["arms"][arm] = {
            "n_clips": len(el), "n_paths": int(k), "median_gain": float(med),
            "lo": float(lo), "hi": float(hi),
            "median_roll_gain": float(np.median(rolls)) if len(rolls) else float("nan"),
            "n_roll": len(rolls),
            "frozen_flagged": int(sum(1 for r in sub if r["frozen"])),
            "median_gain_without_frozen": nf_med,
            "n_without_frozen": len(no_frozen),
            "failed_crash": sum(1 for f in failures if f["arm"] == arm and f["status"] == "crash"),
            "failed_partial": sum(1 for f in failures if f["arm"] == arm and f["status"] == "partial_poses"),
        }
    lvl = out["arms"]["B_level"]["median_gain"]
    mir = out["arms"]["C_mirrored_roll"]["median_roll_gain"]
    out["level_median_gain"] = lvl
    out["mirrored_median_roll_gain"] = mir
    out["control_pass"] = bool(np.isfinite(lvl) and np.isfinite(mir) and lvl < 0.2 and mir < 0)
    return out


# ------------------------------------------------------------------ path following
def path_following(req: dict, rows: list[dict], root: Path) -> tuple[list[dict], dict]:
    detail, summary = [], {}
    for r in rows:
        if r["status"] != "ok" or not r["eligible"]:
            continue
        key = r["clip_id"] if r["clip_id"] in req else r["clip_id"][:-4]
        p = req[key]
        pose = load_pose(root / r["model"] / r["tag"] / f"{r['clip_id']}.npz")
        R_cmd = body_rotation(p["yaw"], p["pitch"], p["roll"]) @ R_CB[None]
        n = min(len(pose["c2w"]), len(p["pos"]))
        pm = pose_metrics(pose["c2w"][:n, :3, 3], p["pos"][:n],
                          pose["c2w"][:n, :3, :3], R_cmd[:n])
        follows = bool(not pm.get("error") and np.isfinite(pm.get("auc30_trans", np.nan))
                       and 1.0 - pm["auc30_trans"] <= 0.29)
        detail.append({"model": r["model"], "tag": r["tag"], "clip_id": r["clip_id"],
                       "path": r["path"], "family": r["family"], "gain": r["gain"],
                       "auc30_trans": pm.get("auc30_trans", float("nan")),
                       "auc30_rot": pm.get("auc30_rot", float("nan")),
                       "n": pm.get("n", 0), "error": pm.get("error", ""),
                       "follows": follows})
    for model in ("sana", "solarwm"):
        elig = [d for d in detail if d["model"] == model]
        fol = [d for d in elig if d["follows"]]
        gains = np.array([d["gain"] for d in fol], float)
        paths = np.array([d["path"] for d in fol])
        if len(fol):
            med, lo, hi, k = interval(gains, paths)
        else:
            med = lo = hi = float("nan")
            k = 0
        auc = np.array([d["auc30_trans"] for d in elig], float)
        summary[model] = {"eligible_clips": len(elig), "eligible_paths": len({d["path"] for d in elig}),
                          "following_clips": len(fol), "following_paths": int(k),
                          "dropped_clips": len(elig) - len(fol),
                          "dropped_clip_ids": sorted(d["clip_id"] for d in elig if not d["follows"]),
                          "median_auc30_trans": float(np.nanmedian(auc)),
                          "max_auc30_trans": float(np.nanmax(auc)),
                          "min_auc30_trans": float(np.nanmin(auc)),
                          "gain_median": float(med), "gain_lo": float(lo), "gain_hi": float(hi)}
    return detail, summary


# ------------------------------------------------------------------ braking example
def braking_example(req: dict, rows: list[dict], root: Path) -> tuple[list[dict], dict]:
    target = ("accel_brake_15", "accel_brake_18", "accel_brake_20")
    detail = []
    for r in rows:
        if r["status"] != "ok" or not r["eligible"] or r["path"] not in target:
            continue
        key = r["clip_id"] if r["clip_id"] in req else r["clip_id"][:-4]
        p = req[key]
        pose = load_pose(root / r["model"] / r["tag"] / f"{r['clip_id']}.npz")
        pos = pose["pos"]
        fps = pose["fps"]
        speed = np.linalg.norm(np.diff(pos, axis=0), axis=1) * fps
        sm = np.convolve(speed, np.ones(5) / 5, mode="valid")
        peak = float(sm.max())
        first5, last5 = float(sm[:5].mean()), float(sm[-5:].mean())
        cmd_speed = np.linalg.norm(np.diff(p["pos"], axis=0), axis=1) * fps
        cmd_sm = np.convolve(cmd_speed, np.ones(5) / 5, mode="valid")
        m = min(len(sm), len(cmd_sm))
        corr = float(np.corrcoef(sm[:m], cmd_sm[:m])[0, 1]) if m >= 3 else float("nan")
        R = pose["R"]
        _, tiltcam = propagated(R)
        R_cmd = body_rotation(p["yaw"], p["pitch"], p["roll"]) @ R_CB[None]
        n = min(len(pose["c2w"]), len(p["pos"]))
        pm = pose_metrics(pose["c2w"][:n, :3, 3], p["pos"][:n],
                          pose["c2w"][:n, :3, :3], R_cmd[:n])
        scale = float(pm.get("scale", np.nan))
        est_len = float(np.sum(np.linalg.norm(np.diff(pos[:n], axis=0), axis=1)))
        detail.append({"model": r["model"], "tag": r["tag"], "clip_id": r["clip_id"],
                       "path": r["path"], "peak_speed": peak, "first5_speed": first5,
                       "last5_speed": last5, "first5_over_peak": first5 / peak if peak > 0 else float("nan"),
                       "last5_over_peak": last5 / peak if peak > 0 else float("nan"),
                       "speeds_up_and_brakes": bool(peak > 0 and first5 <= 0.5 * peak and last5 <= 0.5 * peak),
                       "speed_corr_cmd": corr, "scale": scale,
                       "scaled_path_len_m": scale * est_len if np.isfinite(scale) else float("nan"),
                       "cmd_path_len_m": float(pm.get("path_len_m", np.nan)),
                       "median_tilt_deg": float(np.nanmedian(tiltcam)),
                       "gain": r["gain"], "roll_gain": r["roll_gain"], "frames": r["frames"]})
    summary = {}
    for model in ("sana", "solarwm"):
        sub = [d for d in detail if d["model"] == model]
        summary[model] = {
            "n_clips": len(sub),
            "n_speeds_up_and_brakes": int(sum(d["speeds_up_and_brakes"] for d in sub)),
            "median_speed_corr_cmd": float(np.nanmedian([d["speed_corr_cmd"] for d in sub])) if sub else None,
            "median_scaled_path_len_m": float(np.nanmedian([d["scaled_path_len_m"] for d in sub])) if sub else None,
            "median_tilt_deg": float(np.nanmedian([d["median_tilt_deg"] for d in sub])) if sub else None,
            "median_gain": float(np.nanmedian([d["gain"] for d in sub])) if sub else None,
            "n_stays_level": int(sum(d["median_tilt_deg"] <= 5.0 for d in sub)),
            "min_tilt_deg": float(np.nanmin([d["median_tilt_deg"] for d in sub])) if sub else None,
            "max_tilt_deg": float(np.nanmax([d["median_tilt_deg"] for d in sub])) if sub else None,
            "min_gain": float(np.nanmin([d["gain"] for d in sub])) if sub else None,
            "max_gain": float(np.nanmax([d["gain"] for d in sub])) if sub else None,
        }
    return detail, summary


# ------------------------------------------------------------------ convention check
def convention_check() -> dict:
    man = [r for r in csv.DictReader(open(ROOT / "results/i02/manifest.csv")) if r["split"] == "dev"]
    rel_errs, rel_errs_T, up_dots, gains = [], [], [], []
    for r in man:
        cid = r["clip_id"]
        g = np.load(ROOT / f"data/n05/gt/{cid}.npz")
        p = np.load(ROOT / f"data/n05/poses/sim200/scale1/{cid}.npz")
        sc = np.load(ROOT / f"data/n05/scores/{cid}.npz")
        R = np.asarray(p["c2w"], float)[:, :3, :3]
        fps = float(p["fps"])
        tg = np.asarray(g["t"], float)
        Rbw = np.asarray(g["R_bw"], float)
        Rcb = np.asarray(g["R_cb"], float)
        Rcw = np.einsum("nij,jk->nik", Rbw, Rcb)
        t = np.arange(len(R)) / fps
        idx = np.clip(np.searchsorted(tg, t), 0, len(tg) - 1)
        rel_e = np.einsum("nji,njk->nik", R, R[0][None])
        rel_t = np.einsum("nji,njk->nik", Rcw[idx], Rcw[idx[0]][None])
        rr = np.einsum("nji,njk->nik", rel_e, rel_t)
        rel_errs.append(float(np.median(Rotation.from_matrix(rr).magnitude() * 180 / np.pi)))
        RT = np.transpose(R, (0, 2, 1))
        rel_eT = np.einsum("nji,njk->nik", RT, RT[0][None])
        rrT = np.einsum("nji,njk->nik", rel_eT, rel_t)
        rel_errs_T.append(float(np.median(Rotation.from_matrix(rrT).magnitude() * 180 / np.pi)))
        u0 = Rcb.T @ Rbw[idx[0]].T @ E3
        ups = propagate(u0, R)
        fidx = np.asarray(sc["frame"], int)
        ok = fidx < len(R)
        up_gt = np.asarray(sc["up_gt"], float)[ok]
        dot = np.sum(ups[fidx[ok]] * up_gt, axis=1)
        up_dots.append(float(np.median(dot)))
        if float(r["peak_tilt_req_deg"] or 0) > 3.0:
            y = depicted_lean_from_gravity(ups[fidx[ok]], Rcb)
            x = np.asarray(sc["lean_req"], float)[ok]
            tf = fidx[ok] / fps
            tilt = np.interp(tf, tg, np.asarray(g["tilt_req"], float))
            s = score(x, y, tilt)
            if s["eligible"]:
                gains.append(s["gain"])
    out = {"population": "dev split only (results/i02/manifest.csv split==dev)",
           "n_clips": len(man),
           "median_rel_rot_err_deg": float(np.median(rel_errs)),
           "max_clip_median_rel_rot_err_deg": float(np.max(rel_errs)),
           "median_rel_rot_err_wrong_transpose_deg": float(np.median(rel_errs_T)),
           "median_up_dot": float(np.median(up_dots)),
           "min_clip_median_up_dot": float(np.min(up_dots)),
           "n_gain_clips": len(gains),
           "median_lean_gain": float(np.median(gains)) if gains else None,
           "pass": bool(np.median(rel_errs) < 0.5 * np.median(rel_errs_T)
                        and np.median(up_dots) > 0.9
                        and (not gains or np.median(gains) > 0.5))}
    write_json(OUT / "convention_check.json", out)
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    req = t01_path_table()
    eq = reproduce_reader(req)
    print("equality:", eq["exact_match_4dp"], eq["rows_reproduced"])

    conv = convention_check()
    print("convention:", conv["median_rel_rot_err_deg"], conv["median_up_dot"], conv["median_lean_gain"])

    # T01 primary and sensitivity
    t01_rows, t01_fail = score_t01(req, T01_POSES)
    write_t01_main(t01_rows, ROOT / "results/t01/second_method.csv")
    write_csv(OUT / "t01_detail.csv", t01_rows)
    write_csv(OUT / "t01_failures.csv", t01_fail)
    t01_90, t01_90_fail = score_t01(req, T01_POSES_90)
    write_csv(OUT / "t01_sensitivity_detail.csv", t01_90)

    # H04 control primary and sensitivity
    ctrl_rows, ctrl_fail = score_h04(H04_POSES)
    write_csv(OUT / "control.csv", ctrl_rows)
    write_csv(OUT / "control_failures.csv", ctrl_fail)
    ctrl = control_summary(ctrl_rows, ctrl_fail, "primary fov122")
    write_json(OUT / "control.json", ctrl)
    ctrl90_rows, ctrl90_fail = score_h04(H04_POSES_90)
    write_csv(OUT / "control_sensitivity.csv", ctrl90_rows)
    ctrl90 = control_summary(ctrl90_rows, ctrl90_fail, "sensitivity fov90")
    write_json(OUT / "control_sensitivity.json", ctrl90)
    print("control:", ctrl["control_pass"], ctrl["level_median_gain"],
          ctrl["mirrored_median_roll_gain"])

    # T01 agreement primary + SolarWM default-focal sensitivity
    reader = pd.read_csv(ROOT / "results/t01/tilt_gain.csv")
    agree = agreement(t01_rows, reader)
    write_json(OUT / "agreement.json", agree)
    write_csv(OUT / "agreement.csv", agree)
    agree90 = agreement(t01_90, reader, models=("solarwm",))
    write_json(OUT / "agreement_sensitivity.json", agree90)
    sens_rows = []
    for row in agree:
        sens_rows.append({"analysis": "t01_agreement", "variant": "primary_fov122",
                          "model": row["model"], **row})
    for row in agree90:
        sens_rows.append({"analysis": "t01_agreement", "variant": "solarwm_default_fov90",
                          "model": row["model"], **row})
    for tag, cs in (("primary_fov122", ctrl), ("solarwm_default_fov90", ctrl90)):
        sens_rows.append({"analysis": "h04_control", "variant": tag, "model": "solarwm",
                          "level_median_gain": cs["level_median_gain"],
                          "mirrored_median_roll_gain": cs["mirrored_median_roll_gain"],
                          "control_pass": cs["control_pass"]})
    frozen_sens = []
    for variant, table in (("primary_fov122", t01_rows), ("solarwm_default_fov90", t01_90)):
        models = ("solarwm",) if variant.endswith("fov90") else ("sana", "solarwm")
        for model in models:
            el = [r for r in table if r["model"] == model and r["status"] == "ok"
                  and r["eligible"] and not r["frozen"]]
            if el:
                med, lo, hi, k = interval([r["gain"] for r in el], [r["path"] for r in el])
            else:
                med = lo = hi = float("nan")
                k = 0
            frozen_sens.append({"analysis": "t01_gain_without_frozen", "variant": variant,
                                "model": model, "n_clips": len(el), "n_paths": int(k),
                                "median_gain": float(med), "lo": float(lo), "hi": float(hi),
                                "excluded_frozen": sum(1 for r in table if r["model"] == model
                                                       and r["status"] == "ok" and r["eligible"]
                                                       and r["frozen"])})
            sens_rows.append(frozen_sens[-1])
    write_csv(OUT / "sensitivity.csv", sens_rows)

    # path following
    pf_rows, pf = path_following(req, t01_rows, T01_POSES)
    write_csv(OUT / "path_following.csv", pf_rows)
    write_json(OUT / "path_following.json", pf)

    # braking example
    br_rows, br = braking_example(req, t01_rows, T01_POSES)
    write_csv(OUT / "braking.csv", br_rows)
    write_json(OUT / "braking.json", br)

    summary = {
        "equality": eq,
        "convention": conv,
        "control": ctrl,
        "control_sensitivity": ctrl90,
        "agreement": agree,
        "agreement_sensitivity": agree90,
        "frozen_sensitivity": frozen_sens,
        "path_following": pf,
        "braking": br,
        "t01_failures": len(t01_fail),
        "t01_90_failures": len(t01_90_fail),
        "t01_frozen_flagged": int(sum(1 for r in t01_rows if r["frozen"])),
        "t01_frozen_flagged_90": int(sum(1 for r in t01_90 if r["frozen"])),
        "counts": {
            "t01_rows": len(t01_rows),
            "t01_eligible": int(sum(1 for r in t01_rows if r["eligible"])),
            "t01_eligible_sana": int(sum(1 for r in t01_rows if r["eligible"] and r["model"] == "sana")),
            "t01_eligible_solarwm": int(sum(1 for r in t01_rows if r["eligible"] and r["model"] == "solarwm")),
            "h04_rows": len(ctrl_rows),
        },
        "design": {
            "primary_fov_deg": {"solarwm": 121.89, "sana": 122.38, "h04": 121.89},
            "sensitivity_fov_deg": {"solarwm": 90.0, "f_px_at_864": 432.0},
            "solarwm_default_fixed_px": {"fx_at_864": 436.36, "fy_at_480": 430.98},
        },
    }
    write_json(OUT / "summary.json", summary)
    print("agreement:", json.dumps(agree))
    print("path_following:", json.dumps(pf))
    print("braking:", json.dumps(br))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
