"""T5: compare the tilt gain with rotation-error and camera-path baselines.

Pre-registration: configs/t5_baselines_prereg.yaml. Rebuilds results/t5/ from the H04
known-answer clips and the T01 hover-start clips; no GPU, no video decode.

    OMP_NUM_THREADS=4 PYTHONPATH=. pixi run python experiments/t5_baselines.py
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

from experiments.r02_pose_adherence import pose_metrics  # noqa: E402
from experiments.t3_common import N_BOOT, SEED, score  # noqa: E402
from experiments.t3_second_method import (  # noqa: E402
    H04_PATHS, H04_POSES, H04_POSES_90, R_CB, T01_POSES, T01_POSES_90,
    h04_token, load_pose, propagated, t01_clips, t01_path_table, write_csv, write_json,
)
from src.generation.attitude import body_rotation  # noqa: E402
from src.verdict.lean import depicted_lean_from_gravity  # noqa: E402

OUT = ROOT / "results/t5"
H04_CLIPS = ROOT / "results/n04/clips.csv"
H04_READER = ROOT / "results/h04/depicted_main/depicted.jsonl"
T01_READER = ROOT / "results/t01/tilt_gain.csv"
T01_SECOND = ROOT / "results/t01/second_method.csv"
REAL_POSE = ROOT / "results/r/pose_real.csv"
AUC_R2_LIMIT = 0.29
GAIN_LO, GAIN_HI = 0.5, 1.5
FOCALS = (("fov122", "primary"), ("fov90", "sensitivity"))
CONTRASTS = (("correct_vs_level", "B_level"), ("correct_vs_mirrored", "C_mirrored_roll"))
SCORE_COLS = [
    "a_rot_command", "b_auc30", "b_auc30_trans", "b_auc30_rot", "c_rot_required",
    "d_reader_gain", "d_reader_roll", "d_reader_dist",
    "d_cam_gain", "d_cam_roll", "d_cam_dist",
]
EXISTING = ("a_rot_command", "b_auc30", "b_auc30_trans", "b_auc30_rot", "c_rot_required")
D_COLS = ("d_reader_gain", "d_reader_roll", "d_reader_dist",
          "d_cam_gain", "d_cam_roll", "d_cam_dist")


def required_eligible(x, tilt) -> bool:
    """Task 1 eligibility on the required series alone (independent of the shown series)."""
    x, tilt = np.asarray(x, float), np.asarray(tilt, float)
    ok = np.isfinite(x).all(1) & np.isfinite(tilt)
    x, tilt = x[ok], tilt[ok]
    if len(x) < 24:
        return False
    spread = np.degrees(np.sqrt(np.linalg.eigvalsh(np.cov(x.T))[-1]))
    return bool(spread >= 2 and (tilt >= 10).sum() >= 12 and (tilt >= 10).mean() >= .2)


def r2_rotation_threshold() -> tuple[float, int]:
    """R2's real-flight 10 % false-reject operating point applied to median rotation error."""
    rows = [r for r in csv.DictReader(open(REAL_POSE))
            if r["condition"] == "real" and r["rot_med_deg"]]
    vals = np.array([float(r["rot_med_deg"]) for r in rows], float)
    return float(np.quantile(vals, 0.90)), len(vals)


def h04_reader_leans() -> dict:
    frames = defaultdict(dict)
    with open(H04_READER) as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("frame_std", 1) > 0:
                frames[r["clip_id"]][int(Path(r["frame"]).stem)] = r["gravity_up_cam"]
    out = {}
    for cid, fr in frames.items():
        ix = sorted(fr)
        y = np.full((max(ix) + 1, 2), np.nan)
        y[ix] = depicted_lean_from_gravity(np.array([fr[i] for i in ix], float), R_CB)
        out[cid] = y
    return out


def h04_reader_gains(leans: dict) -> dict:
    hp = np.load(H04_PATHS, allow_pickle=True)
    out = {}
    for r in csv.DictReader(open(H04_CLIPS)):
        token = h04_token(r["path"])
        y = leans.get(r["clip"])
        if y is None:
            continue
        lr = np.asarray(hp[f"{token}__lean_req_w037"], float)
        tilt = np.asarray(hp[f"{token}__tilt_req_w037"], float)
        out[r["clip"]] = score(lr, y, tilt)
    return out


def h04_scores(pose_dir: Path, reader_gains: dict) -> tuple[list[dict], list[dict]]:
    hp = np.load(H04_PATHS, allow_pickle=True)
    rows, failures = [], []
    for r in csv.DictReader(open(H04_CLIPS)):
        token = h04_token(r["path"])
        pose = load_pose(pose_dir / f"{r['clip']}.npz")
        if pose is None:
            failures.append({**r, "status": "crash"})
            continue
        if pose["n_pose"] < 0.9 * pose["n_input"]:
            failures.append({**r, "status": "partial_poses"})
            continue
        lr = np.asarray(hp[f"{token}__lean_req_w037"], float)
        tilt = np.asarray(hp[f"{token}__tilt_req_w037"], float)
        y_cam, _ = propagated(pose["R"])
        sc_cam = score(lr, y_cam, tilt)
        rg = reader_gains.get(r["clip"])
        eligible = bool(required_eligible(lr, tilt) and sc_cam["eligible"]
                        and rg is not None and rg["eligible"])
        yaw = np.asarray(hp[f"{token}__yaw"], float)
        pitch = np.asarray(hp[f"{token}__pitch"], float)
        roll = np.asarray(hp[f"{token}__roll"], float)
        R_req = body_rotation(yaw, pitch, roll) @ R_CB[None]
        if r["arm"] == "B_level":
            R_cmd = body_rotation(yaw, np.zeros_like(pitch), np.zeros_like(roll)) @ R_CB[None]
        elif r["arm"] == "C_mirrored_roll":
            R_cmd = body_rotation(yaw, pitch, -roll) @ R_CB[None]
        else:
            R_cmd = R_req
        pos = np.asarray(hp[f"{token}__pos"], float)
        n = min(len(pose["R"]), len(pos), len(R_cmd))
        pm_cmd = pose_metrics(pose["pos"][:n], pos[:n], pose["R"][:n], R_cmd[:n])
        pm_req = pose_metrics(pose["pos"][:n], pos[:n], pose["R"][:n], R_req[:n])
        rgain = float(rg["gain"]) if rg is not None else np.nan
        rroll = float(rg["roll_gain"]) if rg is not None else np.nan
        row = {
            "clip": r["clip"], "path": token, "arm": r["arm"], "draw": r["draw"],
            "eligible": eligible, "status": "ok",
            "rot_err_command_deg": pm_cmd.get("rot_med_deg", np.nan),
            "rot_err_required_deg": pm_req.get("rot_med_deg", np.nan),
            "auc30": pm_cmd.get("auc30", np.nan),
            "auc30_trans": pm_cmd.get("auc30_trans", np.nan),
            "auc30_rot": pm_cmd.get("auc30_rot", np.nan),
            "reader_gain": rgain, "reader_roll_gain": rroll,
            "cam_gain": sc_cam["gain"], "cam_roll_gain": sc_cam["roll_gain"],
        }
        row.update({
            "a_rot_command": -row["rot_err_command_deg"],
            "b_auc30": row["auc30"], "b_auc30_trans": row["auc30_trans"],
            "b_auc30_rot": row["auc30_rot"],
            "c_rot_required": -row["rot_err_required_deg"],
            "d_reader_gain": rgain, "d_reader_roll": rroll,
            "d_reader_dist": -abs(rgain - 1.0) if np.isfinite(rgain) else np.nan,
            "d_cam_gain": row["cam_gain"], "d_cam_roll": row["cam_roll_gain"],
            "d_cam_dist": -abs(row["cam_gain"] - 1.0) if np.isfinite(row["cam_gain"]) else np.nan,
        })
        rows.append(row)
    return rows, failures


def _finite_pair_groups(corr: list[dict], wrong: list[dict], col1: str, col2: str):
    """Group the two scores' values by path on the same clip rows (both finite)."""
    gc, gw = defaultdict(lambda: ([], [])), defaultdict(lambda: ([], []))
    for src, out in ((corr, gc), (wrong, gw)):
        for r in src:
            v1, v2 = float(r.get(col1, np.nan)), float(r.get(col2, np.nan))
            if np.isfinite(v1) and np.isfinite(v2):
                out[r["path"]][0].append(v1)
                out[r["path"]][1].append(v2)
    return gc, gw


def _pair_matrix(gc: dict, gw: dict, tokens: list, idx: int):
    """Pairwise comparison matrix P[i,j] = P(correct clip of path i > wrong clip of path j)."""
    k = len(tokens)
    P = np.zeros((k, k))
    nc = np.array([len(gc.get(t, ([], []))[idx]) for t in tokens], float)
    nw = np.array([len(gw.get(t, ([], []))[idx]) for t in tokens], float)
    for i, ti in enumerate(tokens):
        ci = np.asarray(gc.get(ti, ([], []))[idx], float)
        if len(ci) == 0:
            continue
        for j, tj in enumerate(tokens):
            wj = np.asarray(gw.get(tj, ([], []))[idx], float)
            if len(wj) == 0:
                continue
            P[i, j] = ((ci[:, None] > wj[None, :]).astype(float)
                       + 0.5 * (ci[:, None] == wj[None, :])).mean()
    return P, nc, nw


def _auc_from_P(P, nc, nw):
    den = nc.sum() * nw.sum()
    return float((nc @ P @ nw) / den) if den > 0 else np.nan


def boot_auc_and_diff(corr: list[dict], wrong: list[dict], col1: str, col2: str | None = None):
    """Path-cluster bootstrap AUROC (col1) and AUROC difference col1-col2 on identical clips."""
    gc, gw = _finite_pair_groups(corr, wrong, col1, col2 if col2 is not None else col1)
    tokens = sorted(set(gc) | set(gw))
    n_c = sum(len(gc[k][0]) for k in tokens)
    n_w = sum(len(gw[k][0]) for k in tokens)
    if len(tokens) < 2 or n_c < 3 or n_w < 3:
        return {"n_correct": n_c, "n_wrong": n_w, "n_paths": len(tokens)}
    P1, nc, nw = _pair_matrix(gc, gw, tokens, 0)
    auc1 = _auc_from_P(P1, nc, nw)
    Q1 = nc[:, None] * P1 * nw[None, :]
    rng = np.random.default_rng(SEED)
    counts = rng.multinomial(len(tokens), np.full(len(tokens), 1.0 / len(tokens)),
                             size=N_BOOT).astype(float)
    denom = (counts @ nc) * (counts @ nw)
    ok = denom > 0
    if col2 is None:
        a1 = np.einsum("bi,ij,bj->b", counts, Q1, counts) / np.where(ok, denom, 1.0)
        a1 = a1[ok]
        lo1, hi1 = (tuple(float(x) for x in np.percentile(a1, [2.5, 97.5]))
                    if len(a1) else (np.nan, np.nan))
        return {"n_correct": n_c, "n_wrong": n_w, "n_paths": len(tokens),
                "auc1": auc1, "auc1_lo": lo1, "auc1_hi": hi1}
    P2, _, _ = _pair_matrix(gc, gw, tokens, 1)
    auc2 = _auc_from_P(P2, nc, nw)
    Q2 = nc[:, None] * P2 * nw[None, :]
    diffs = np.einsum("bi,ij,bj->b", counts, Q1 - Q2, counts) / np.where(ok, denom, 1.0)
    diffs = diffs[ok]
    dlo, dhi = (tuple(float(x) for x in np.percentile(diffs, [2.5, 97.5]))
                if len(diffs) else (np.nan, np.nan))
    return {"n_correct": n_c, "n_wrong": n_w, "n_paths": len(tokens),
            "auc1": auc1, "auc2": auc2,
            "diff": float(auc1 - auc2), "diff_lo": dlo, "diff_hi": dhi}


def role_of(contrast: str, col: str) -> str:
    if col in EXISTING:
        return "baseline"
    if contrast == "correct_vs_level":
        return "primary" if col in ("d_reader_gain", "d_cam_gain") else "secondary"
    return "primary" if col in ("d_reader_roll", "d_cam_roll") else "secondary"


def h04_auroc_tables(rows_by_focal: dict) -> tuple[list[dict], list[dict]]:
    auroc_rows, diff_rows = [], []
    for focal, _ in FOCALS:
        rows = rows_by_focal[focal]
        for contrast, wrong_arm in CONTRASTS:
            corr = [r for r in rows if r["eligible"] and r["arm"] == "A_flatness"]
            wrong = [r for r in rows if r["eligible"] and r["arm"] == wrong_arm]
            for col in SCORE_COLS:
                st = boot_auc_and_diff(corr, wrong, col)
                auroc_rows.append({
                    "focal": focal, "contrast": contrast, "score": col,
                    "role": role_of(contrast, col),
                    "n_correct": st["n_correct"], "n_wrong": st["n_wrong"],
                    "n_paths": st["n_paths"],
                    "auroc": st.get("auc1", np.nan),
                    "lo": st.get("auc1_lo", np.nan), "hi": st.get("auc1_hi", np.nan),
                })
            for base in EXISTING:
                for dcol in D_COLS:
                    st = boot_auc_and_diff(corr, wrong, base, dcol)
                    if "diff" not in st:
                        continue
                    diff_rows.append({
                        "focal": focal, "contrast": contrast,
                        "existing_score": base, "d_score": dcol,
                        "d_role": role_of(contrast, dcol),
                        "n_correct": st["n_correct"], "n_wrong": st["n_wrong"],
                        "n_paths": st["n_paths"],
                        "auc_existing": st["auc1"], "auc_d": st["auc2"],
                        "diff_existing_minus_d": st["diff"],
                        "lo": st["diff_lo"], "hi": st["diff_hi"],
                        "favors": ("existing" if st["diff_lo"] > 0 else
                                   "d" if st["diff_hi"] < 0 else "includes_0"),
                        "as_well": bool(st["diff_hi"] >= 0),
                    })
    return auroc_rows, diff_rows


def _accept_existing(row: dict, score_name: str, window: str, thr_rot: float) -> float:
    if score_name == "a_rot_command":
        v = row["rot_err_command_deg"] if window == "all" else row.get("rot_err_command_w_deg")
        return None if v is None else bool(np.isfinite(v) and v <= thr_rot)
    if score_name == "c_rot_required":
        v = row["rot_err_required_deg"] if window == "all" else row.get("rot_err_required_w_deg")
        return None if v is None else bool(np.isfinite(v) and v <= thr_rot)
    v = row["auc30_trans"] if window == "all" else row.get("auc30_trans_w")
    return None if v is None else bool(np.isfinite(v) and (1.0 - v) <= AUC_R2_LIMIT)


def _accept_gain(row: dict, source: str) -> float:
    g = row.get("reader_gain" if source == "reader" else "cam_gain", np.nan)
    return None if g is None or not np.isfinite(g) else bool(GAIN_LO <= g <= GAIN_HI)


def t01_focal_rows(pose_dir: Path, reader: dict, req: dict) -> tuple[list[dict], list[dict]]:
    rows, failures = [], []
    for c in t01_clips():
        key = c["clip_id"] if c["clip_id"] in req else c["clip_id"][:-4]
        if key not in req:
            continue
        r = req[key]
        pose = load_pose(pose_dir / c["model"] / c["tag"] / f"{c['clip_id']}.npz")
        if pose is None:
            failures.append({**c, "status": "crash"})
            continue
        if pose["n_pose"] < 0.9 * pose["n_input"]:
            failures.append({**c, "status": "partial_poses"})
            continue
        y_cam, _ = propagated(pose["R"])
        sc_cam = score(r["lean_req"], y_cam, r["tilt_req"])
        rd = reader.get((c["model"], c["tag"], c["clip_id"]))
        R_cmd = body_rotation(r["yaw"], r["pitch"], r["roll"]) @ R_CB[None]
        pos = np.asarray(r["pos"], float)
        n = min(len(pose["R"]), len(pos), len(R_cmd))
        pm = pose_metrics(pose["pos"][:n], pos[:n], pose["R"][:n], R_cmd[:n])
        pm_w = (pose_metrics(pose["pos"][12:79], pos[12:79], pose["R"][12:79], R_cmd[12:79])
                if n >= 79 else {})
        cam_eligible = bool(sc_cam["eligible"] and r["in_envelope"])
        rd_eligible = bool(rd is not None and str(rd["eligible"]).lower() == "true"
                           and str(rd["in_envelope"]).lower() == "true")
        eligible = bool(cam_eligible and rd_eligible)
        rows.append({
            "model": c["model"], "tag": c["tag"], "clip_id": c["clip_id"],
            "path": key.replace("__S2", ""), "family": r["family"],
            "in_envelope": r["in_envelope"], "eligible": eligible, "status": "ok",
            "rot_err_command_deg": pm.get("rot_med_deg", np.nan),
            "rot_err_required_deg": pm.get("rot_med_deg", np.nan),
            "auc30": pm.get("auc30", np.nan),
            "auc30_trans": pm.get("auc30_trans", np.nan),
            "auc30_rot": pm.get("auc30_rot", np.nan),
            "rot_err_command_w_deg": pm_w.get("rot_med_deg", np.nan),
            "rot_err_required_w_deg": pm_w.get("rot_med_deg", np.nan),
            "auc30_w": pm_w.get("auc30", np.nan),
            "auc30_trans_w": pm_w.get("auc30_trans", np.nan),
            "auc30_rot_w": pm_w.get("auc30_rot", np.nan),
            "reader_gain": float(rd["gain"]) if rd is not None else np.nan,
            "reader_roll_gain": float(rd["roll_gain"]) if rd is not None and rd["roll_gain"] != "" else np.nan,
            "cam_gain": sc_cam["gain"], "cam_roll_gain": sc_cam["roll_gain"],
        })
    return rows, failures


def t01_counts(rows: list[dict], focal: str, thr_rot: float) -> list[dict]:
    out = []
    for model in ("all", "sana", "solarwm"):
        sub = [r for r in rows if r["eligible"] and (model == "all" or r["model"] == model)]
        for score_name in ("a_rot_command", "b_auc30_trans", "c_rot_required"):
            for window in ("all", "frames_12_78"):
                for source in ("reader", "camera"):
                    ea, er = [], []
                    n_missing = 0
                    for r in sub:
                        ex = _accept_existing(r, score_name, window, thr_rot)
                        ours = _accept_gain(r, source)
                        if ex is None or ours is None:
                            n_missing += 1
                            continue
                        ea.append(ex)
                        er.append(ours)
                    ea, er = np.array(ea, bool), np.array(er, bool)
                    out.append({
                        "focal": focal, "model": model, "score": score_name,
                        "window": window, "ours_source": source,
                        "n_clips": int(len(sub)),
                        "n_paths": int(len(set(r["path"] for r in sub))),
                        "n_classified": int(len(ea)),
                        "existing_accept_ours_reject": int((ea & ~er).sum()),
                        "existing_reject_ours_accept": int((~ea & er).sum()),
                        "both_accept": int((ea & er).sum()),
                        "both_reject": int((~ea & ~er).sum()),
                        "missing": int(n_missing),
                    })
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    thr_rot, n_real = r2_rotation_threshold()
    thresholds = {
        "r2_auc30_translation_rule": {
            "rule": "1 - auc30_trans <= 0.29", "threshold": AUC_R2_LIMIT,
            "source": "reports/R2_generated_pass_fail.md"},
        "r2_rotation_error_rule": {
            "rule": "rot_med_deg <= q90 over real feasible clips (results/r/pose_real.csv condition == 'real')",
            "threshold_deg": thr_rot, "n_real_clips": n_real,
            "note": "R2 report gives no numeric rotation-error line; its real-flight 10% false-reject rule applied to the rotation-error column"},
        "gain_band": [GAIN_LO, GAIN_HI],
    }
    write_json(OUT / "thresholds.json", thresholds)

    # H04 known-answer arms: reader gains once, camera motion at both focals.
    leans = h04_reader_leans()
    reader_gains = h04_reader_gains(leans)
    rows_by_focal, failures = {}, {}
    for (focal, _), pose_dir in zip(FOCALS, (H04_POSES, H04_POSES_90)):
        rows, fails = h04_scores(pose_dir, reader_gains)
        rows_by_focal[focal] = rows
        failures[focal] = fails
        write_csv(OUT / f"h04_scores_{focal}.csv", [
            {k: (bool(v) if isinstance(v, (bool, np.bool_)) else v) for k, v in r.items()}
            for r in rows])
    auroc_rows, diff_rows = h04_auroc_tables(rows_by_focal)
    write_csv(OUT / "h04_auroc.csv", auroc_rows)
    write_csv(OUT / "h04_paired_diffs.csv", diff_rows)

    # T01 secondary: accept/reject counts for the existing scores against our gain band.
    req = t01_path_table()
    reader = {(r["model"], r["tag"], r["clip_id"]): r
              for r in csv.DictReader(open(T01_READER))}
    second = {(r["model"], r["tag"], r["clip_id"]): float(r["gain"])
              for r in csv.DictReader(open(T01_SECOND))} if T01_SECOND.exists() else {}
    t01_rows, t01_fails = [], {}
    for (focal, _), pose_dir in zip(FOCALS, (T01_POSES, T01_POSES_90)):
        rows, fails = t01_focal_rows(pose_dir, reader, req)
        t01_fails[focal] = fails
        for r in rows:
            r["focal"] = focal
        t01_rows.extend(rows)
    write_csv(OUT / "t01_scores.csv", t01_rows)
    counts = []
    for focal in ("fov122", "fov90"):
        counts.extend(t01_counts([r for r in t01_rows if r["focal"] == focal], focal, thr_rot))
    write_csv(OUT / "t01_counts.csv", counts)

    cam_check = []
    for r in t01_rows:
        if r["focal"] != "fov122" or not r["eligible"]:
            continue
        ref = second.get((r["model"], r["tag"], r["clip_id"]))
        if ref is not None and np.isfinite(r["cam_gain"]):
            cam_check.append(abs(r["cam_gain"] - ref))
    summary = {
        "thresholds": thresholds,
        "h04": {
            "n_clips": int(sum(len(v) for v in rows_by_focal.values()) / len(rows_by_focal)),
            "failures": {k: len(v) for k, v in failures.items()},
            "total_per_arm": {arm: int(sum(1 for r in rows_by_focal["fov122"]
                                           if r["arm"] == arm))
                              for arm in ("A_flatness", "B_level", "C_mirrored_roll")},
            "eligible_per_arm_by_focal": {
                focal: {arm: int(sum(1 for r in rows if r["eligible"] and r["arm"] == arm))
                        for arm in ("A_flatness", "B_level", "C_mirrored_roll")}
                for focal, rows in rows_by_focal.items()},
            "paths_eligible_by_focal": {
                focal: int(len(set(r["path"] for r in rows if r["eligible"])))
                for focal, rows in rows_by_focal.items()},
            "median_gains_by_focal": {
                focal: {arm: {
                    "reader_gain": float(np.nanmedian([r["reader_gain"] for r in rows
                                                       if r["eligible"] and r["arm"] == arm])),
                    "reader_roll_gain": float(np.nanmedian([r["reader_roll_gain"] for r in rows
                                                            if r["eligible"] and r["arm"] == arm])),
                    "cam_gain": float(np.nanmedian([r["cam_gain"] for r in rows
                                                    if r["eligible"] and r["arm"] == arm])),
                    "cam_roll_gain": float(np.nanmedian([r["cam_roll_gain"] for r in rows
                                                         if r["eligible"] and r["arm"] == arm])),
                } for arm in ("A_flatness", "B_level", "C_mirrored_roll")}
                for focal, rows in rows_by_focal.items()},
        },
        "t01": {
            "common_eligible_by_focal": {
                focal: int(sum(1 for r in t01_rows if r["focal"] == focal and r["eligible"]))
                for focal in ("fov122", "fov90")},
            "paths_common_eligible_fov122": int(len(set(
                r["path"] for r in t01_rows if r["focal"] == "fov122" and r["eligible"]))),
            "failures": {k: len(v) for k, v in t01_fails.items()},
            "camera_gain_max_abs_diff_vs_second_method_fov122": (
                float(max(cam_check)) if cam_check else None),
            "n_checked_against_second_method": len(cam_check),
        },
        "primary_h04_auroc": {
            f"{r['focal']}|{r['contrast']}|{r['score']}": {
                "auroc": r["auroc"], "lo": r["lo"], "hi": r["hi"],
                "role": r["role"]}
            for r in auroc_rows if r["focal"] == "fov122"},
        "primary_h04_as_well_fov122": {
            f"{r['contrast']}|{r['existing_score']}_vs_{r['d_score']}": {
                "diff": r["diff_existing_minus_d"], "lo": r["lo"], "hi": r["hi"],
                "as_well": r["as_well"], "d_role": r["d_role"]}
            for r in diff_rows if r["focal"] == "fov122" and r["d_role"] == "primary"},
    }
    write_json(OUT / "summary.json", summary)
    print(f"T5: wrote {len(auroc_rows)} AUROC rows, {len(diff_rows)} paired-difference rows, "
          f"{len(counts)} T01 count rows to {OUT.relative_to(ROOT)}")
    print(f"thresholds: auc 1-auc30_trans <= {AUC_R2_LIMIT}; rot_med_deg <= {thr_rot:.2f} deg "
          f"(q90 of {n_real} real feasible clips)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
