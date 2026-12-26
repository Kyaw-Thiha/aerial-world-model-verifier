"""Step 1: find the tilt mistakes the video models make by themselves.
Rule in configs/t10_own_mistakes_prereg.yaml; writes results/t10/.
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
from pathlib import Path

import numpy as np

try:
    import cv2
except ImportError:
    cv2 = None

from experiments.r02_pose_adherence import pose_metrics
from experiments.t3_common import score
from experiments.t3_followup import image_motion_one, load_reader_frames
from experiments.t3_second_method import (H04_PATHS, H04_POSES, H04_POSES_90, R_CB,
                                          T01_POSES, T01_POSES_90, h04_token,
                                          load_pose, propagated, t01_path_table,
                                          write_csv, write_json)
from experiments.t5_baselines import h04_reader_leans, required_eligible
from src.generation.attitude import body_rotation
from src.verdict.lean import depicted_lean_from_gravity

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/t10"
H04_CLIPS = ROOT / "results/n04/clips.csv"
H04_MP4 = ROOT / "data/m02_inputs/h04"
H04_MP4_ALT = ROOT / "data/n04/clips"
H04_SUMMARY = ROOT / "results/h04/paths/paths_summary.json"
T01_GAIN = ROOT / "results/t01/tilt_gain.csv"
T01_CLIPS = ROOT / "data/t01/clips"
X01_GAIN = ROOT / "results/x01/tilt_gain.csv"
X01_PATHS = ROOT / "results/x01/paths.npz"
X01_POSES = ROOT / "data/r/r_volume/poses/gen2"
X01_CLIPS = ROOT / "data/r/x01_clips"
THRESHOLDS = ROOT / "results/t5/thresholds.json"

GAIN_LO, GAIN_HI = 0.5, 1.5
TURN_MIN, SLOPE_LO, SLOPE_HI, HEADING_ERR_MAX = 20.0, 0.7, 1.3, 15.0
S20_COMMAND_LO, S20_COMMAND_HI = 0.9, 1.1
N_PERM, SEED = 5000, 1
FOCAL_PICTURE_DEG = {("h04", "solarwm"): 121.89, ("t01", "solarwm"): 121.89,
                     ("t01", "sana"): 122.38}


def _num(v) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return float("nan")
    return x if np.isfinite(x) else float("nan")


def _bool(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in ("true", "1", "yes")
    return bool(v)


def _gain_side(g: float) -> str:
    if not np.isfinite(g):
        return ""
    if g < GAIN_LO:
        return "low"
    if g > GAIN_HI:
        return "high"
    return "fit"


def heading_follow(R_est: np.ndarray, R_cmd: np.ndarray, speed: np.ndarray) -> dict:
    """Heading-follow numbers for one clip (prereg definitions; heading frames at speed >= 0.2 m/s)."""
    R_est = np.asarray(R_est, float)
    R_cmd = np.asarray(R_cmd, float)
    speed = np.asarray(speed, float).reshape(-1)
    n = min(len(R_est), len(R_cmd), len(speed))
    if n < 2:
        return {"commanded_turn_deg": float("nan"), "slope": float("nan"),
                "heading_err_deg": float("nan"), "n_heading_frames": 0}
    R_world = np.einsum("ij,njk->nik", R_cmd[0], R_est[:n])
    yaw_cmd = np.degrees(np.unwrap(np.arctan2(R_cmd[:n, 1, 2], R_cmd[:n, 0, 2])))
    yaw_shown = np.degrees(np.unwrap(np.arctan2(R_world[:, 1, 2], R_world[:, 0, 2])))
    turn = float(np.nanmax(yaw_cmd) - np.nanmin(yaw_cmd)) if np.isfinite(yaw_cmd).all() else float("nan")
    keep = np.isfinite(yaw_cmd) & np.isfinite(yaw_shown) & np.isfinite(speed[:n]) \
        & (speed[:n] >= 0.2)
    slope = err = float("nan")
    if keep.sum() >= 2:
        x, y = yaw_cmd[keep], yaw_shown[keep]
        xm, ym = x - x.mean(), y - y.mean()
        den = float((xm * xm).sum())
        slope = float((xm * ym).sum() / den) if den > 1e-12 else float("nan")
        diff = y - x
        err = float(np.median(np.abs(diff - np.median(diff))))
    return {"commanded_turn_deg": turn, "slope": slope, "heading_err_deg": err,
            "n_heading_frames": int(keep.sum())}


def _cond2(turn, slope, err) -> bool:
    return bool(np.isfinite([turn, slope, err]).all() and turn >= TURN_MIN
                and SLOPE_LO <= slope <= SLOPE_HI and err <= HEADING_ERR_MAX)


def own_mistake_table(rows: list[dict] | "pd.DataFrame") -> list[dict]:
    """Apply the four-condition own-mistake rule and path counting to clip rows.

    Expected row keys: eligible, still, reader_gain, cam_gain, cam_gain_own (SolarWM),
    turn_deg/slope/heading_err_deg (picture focal), and the *_own heading keys for
    SolarWM; optional model, path, family, set, rule_compliant, braking_path.
    Returns copied rows with cond1..cond4, cond2_focal, own_mistake and path fields.
    """
    if hasattr(rows, "to_dict"):
        rows = rows.to_dict("records")
    out = []
    for src in rows:
        r = dict(src)
        model = str(r.get("model", "")).lower()
        eligible = _bool(r.get("eligible"))
        still = _bool(r.get("still"))
        rg, cg = _num(r.get("reader_gain")), _num(r.get("cam_gain"))
        rside, cside = _gain_side(rg), _gain_side(cg)
        c1 = bool(eligible and not still)
        c2p = _cond2(_num(r.get("turn_deg")), _num(r.get("slope")),
                     _num(r.get("heading_err_deg")))
        c2o = False
        c2side = ""
        cgam_own = _num(r.get("cam_gain_own"))
        if model == "solarwm":
            c2o = _cond2(_num(r.get("turn_deg_own")), _num(r.get("slope_own")),
                         _num(r.get("heading_err_own")))
            c2 = bool(c2p or c2o)
            c2side = "both" if (c2p and c2o) else ("picture" if c2p else ("own" if c2o else "none"))
            coside = _gain_side(cgam_own)
            c4 = bool(rside and rside != "fit" and coside == rside)
            c4_app = True
        else:
            c2 = c2p
            c2side = "picture" if c2p else "none"
            coside = ""
            c4 = True
            c4_app = False
        c3 = bool(rside and rside != "fit" and cside == rside)
        fam = str(r.get("family", ""))
        pth = str(r.get("path", ""))
        braking = _bool(r.get("braking_path")) or fam == "accel_brake" \
            or pth.startswith("accel_brake_")
        own = bool(c1 and c2 and c3 and c4 and not braking)
        strict = bool(c1 and c2p and c3 and c4 and not braking)
        r.update({
            "braking_path": braking, "reader_side": rside, "cam_side": cside,
            "cam_side_own": coside, "cond1": c1,
            "cond2_picture": c2p, "cond2_own": c2o if model == "solarwm" else None,
            "cond2": c2, "cond2_focal": c2side, "cond3": c3,
            "cond4": c4, "cond4_applicable": c4_app,
            "own_mistake": own, "own_mistake_strict": strict,
        })
        out.append(r)

    groups = {}
    for r in out:
        groups.setdefault((r.get("set"), r.get("model"), r.get("path")), []).append(r)
    for key, grp in groups.items():
        base = [r for r in grp if not r["braking_path"]]
        den = [r for r in base if r["cond1"]]
        n_den = len(den)
        n_own = sum(1 for r in den if r["own_mistake"])
        n_strict = sum(1 for r in den if r["own_mistake_strict"])
        frac = (n_own / n_den) if n_den else float("nan")
        counts = bool(n_den > 0 and 2 * n_own >= n_den)
        counts_strict = bool(n_den > 0 and 2 * n_strict >= n_den)
        for r in grp:
            r.update({
                "path_n_nonstill_eligible": n_den,
                "path_n_own_mistake": n_own,
                "path_own_fraction": frac,
                "path_counts": counts,
                "path_any": bool(n_own > 0),
                "path_n_strict": n_strict,
                "path_counts_strict": counts_strict,
                "path_any_strict": bool(n_strict > 0),
            })
    return out


def _video_paths(rows: list[dict]) -> list[str]:
    paths = []
    for r in rows:
        p = str(r.get("_mp4", ""))
        if not p:
            raise ValueError(f"missing mp4 path for {r.get('clip_id')}")
        if not Path(p).exists():
            raise FileNotFoundError(p)
        paths.append(p)
    return sorted(set(paths))


def motion_for_paths(paths: list[str]) -> dict:
    """image_motion_one for each path, using cv2 here or the gpu env when default lacks cv2."""
    if not paths:
        return {}
    if cv2 is not None:
        return {p: image_motion_one(Path(p)) for p in paths}
    code = (
        "import json,sys\n"
        "from pathlib import Path\n"
        "from experiments.t3_followup import image_motion_one\n"
        "ps=json.load(sys.stdin)\n"
        "print('T10_JSON:'+json.dumps({p:image_motion_one(Path(p)) for p in ps}))\n"
    )
    env = dict(os.environ, PYTHONPATH=str(ROOT), OMP_NUM_THREADS="4")
    cp = subprocess.run(["pixi", "run", "-e", "gpu", "python", "-c", code],
                        input=json.dumps(paths), text=True, capture_output=True,
                        cwd=ROOT, env=env, check=False)
    if cp.returncode != 0:
        raise RuntimeError(f"image_motion_one subprocess failed: {cp.stderr[-1000:]}")
    line = next((s for s in reversed(cp.stdout.splitlines()) if s.startswith("T10_JSON:")), None)
    if line is None:
        raise RuntimeError(f"image_motion_one subprocess gave no JSON: {cp.stdout[-500:]}")
    return json.loads(line[len("T10_JSON:"):])


def build_h04_rows(hp, motion: dict, rot_limit: float, path_limit: float) -> list[dict]:
    lr_tab = {t.get("path"): t.get("family") for t in json.loads(H04_SUMMARY.read_text())}
    leans = h04_reader_leans()
    rows = []
    for c in csv.DictReader(open(H04_CLIPS)):
        if c["arm"] != "A_flatness":
            continue
        clip, token = c["clip"], h04_token(c["path"])
        lr = np.asarray(hp[f"{token}__lean_req_w037"], float)
        tilt = np.asarray(hp[f"{token}__tilt_req_w037"], float)
        yaw = np.asarray(hp[f"{token}__yaw"], float)
        pitch = np.asarray(hp[f"{token}__pitch"], float)
        roll = np.asarray(hp[f"{token}__roll"], float)
        R_cmd = body_rotation(yaw, pitch, roll) @ R_CB[None]
        pos_cmd = np.asarray(hp[f"{token}__pos"], float)
        vel_cmd = np.asarray(hp[f"{token}__vel"], float)
        speed = np.linalg.norm(vel_cmd[:, :2], axis=1)
        mp4 = H04_MP4 / f"{clip}.mp4"
        if not mp4.exists():
            mp4 = H04_MP4_ALT / f"{clip}.mp4"
        m = motion.get(str(mp4), {})
        y_reader = leans.get(clip)
        reader_sc = score(lr, y_reader, tilt) if y_reader is not None else {}
        pose_p = load_pose(H04_POSES / f"{clip}.npz")
        pose_o = load_pose(H04_POSES_90 / f"{clip}.npz")
        row = {
            "set": "h04", "command_status": "clean", "model": "solarwm",
            "tag": f"g{c['draw']}", "draw": c["draw"], "clip_id": clip,
            "path": token, "family": lr_tab.get(token, ""),
            "focal": "fov122_picture", "focal_deg": FOCAL_PICTURE_DEG[("h04", "solarwm")],
            "focal_own_deg": 90.0, "focal_kind": "picture", "rule_compliant": True,
            "_mp4": str(mp4),
            "still": bool(m.get("still", False)), "still_frames": m.get("frames", 0),
            "still_mad_median": m.get("mad_median", float("nan")),
            "still_moving_fraction": m.get("moving_pair_fraction", float("nan")),
            "reader_gain": _num(reader_sc.get("gain")),
            "reader_eligible": bool(reader_sc.get("eligible", False)),
            "cam_gain": float("nan"), "cam_score_eligible": False,
            "cam_gain_own": float("nan"), "cam_score_eligible_own": False,
            "in_envelope": True,
        }
        if pose_p is not None:
            y_cam, _ = propagated(pose_p["R"])
            cam_sc = score(lr, y_cam, tilt)
            row.update({"cam_gain": _num(cam_sc.get("gain")),
                        "cam_score_eligible": bool(cam_sc.get("eligible", False))})
            hf = heading_follow(pose_p["R"], R_cmd, speed)
            row.update({"turn_deg": hf["commanded_turn_deg"], "slope": hf["slope"],
                        "heading_err_deg": hf["heading_err_deg"],
                        "n_heading_frames": hf["n_heading_frames"]})
            n = min(len(pose_p["R"]), len(R_cmd), len(pos_cmd))
            pm = pose_metrics(pose_p["pos"][:n], pos_cmd[:n],
                              pose_p["R"][:n], R_cmd[:n])
            rot = _num(pm.get("rot_med_deg"))
            auc_tr = _num(pm.get("auc30_trans"))
            row.update({
                "rotation_error_deg": rot,
                "rotation_accept_68_56": bool(np.isfinite(rot) and rot <= rot_limit),
                "path_auc30": _num(pm.get("auc30")), "path_auc30_trans": auc_tr,
                "path_auc30_rot": _num(pm.get("auc30_rot")),
                "path_score_accept": bool(np.isfinite(auc_tr) and 1.0 - auc_tr <= path_limit),
            })
        else:
            row.update({"cam_gain": float("nan"), "rotation_error_deg": float("nan"),
                        "rotation_accept_68_56": False, "path_auc30": float("nan"),
                        "path_auc30_trans": float("nan"), "path_auc30_rot": float("nan"),
                        "path_score_accept": False})
        if pose_o is not None:
            y_cam_o, _ = propagated(pose_o["R"])
            cam_o = score(lr, y_cam_o, tilt)
            row.update({"cam_gain_own": _num(cam_o.get("gain")),
                        "cam_score_eligible_own": bool(cam_o.get("eligible", False))})
            hfo = heading_follow(pose_o["R"], R_cmd, speed)
            row.update({"turn_deg_own": hfo["commanded_turn_deg"],
                        "slope_own": hfo["slope"],
                        "heading_err_own": hfo["heading_err_deg"],
                        "n_heading_frames_own": hfo["n_heading_frames"]})
        else:
            row.update({"turn_deg_own": float("nan"), "slope_own": float("nan"),
                        "heading_err_own": float("nan"), "n_heading_frames_own": 0})
        row["eligible"] = bool(
            required_eligible(lr, tilt) and row["reader_eligible"]
            and row["cam_score_eligible"] and pose_p is not None)
        rows.append(row)
    return rows


def build_t01_rows(req: dict, motion: dict, rot_limit: float, path_limit: float) -> list[dict]:
    frames = load_reader_frames()
    rows = []
    for c in csv.DictReader(open(T01_GAIN)):
        model, tag, clip_id = c["model"], c["tag"], c["clip_id"]
        path = c["path"].replace("__S2", "")
        key = clip_id if clip_id in req else clip_id[:-4]
        if key not in req:
            continue
        r = req[key]
        lr, tilt = np.asarray(r["lean_req"], float), np.asarray(r["tilt_req"], float)
        yaw, pitch, roll = (np.asarray(r[k], float) for k in ("yaw", "pitch", "roll"))
        R_cmd = body_rotation(yaw, pitch, roll) @ R_CB[None]
        pos_cmd, vel_cmd = np.asarray(r["pos"], float), np.asarray(r["vel"], float)
        speed = np.linalg.norm(vel_cmd[:, :2], axis=1)
        mp4 = T01_CLIPS / model / tag / f"{clip_id}.mp4"
        m = motion.get(str(mp4), {})
        fr = frames.get((model, tag, clip_id), {})
        reader_sc = {}
        if fr:
            ix = sorted(fr)
            y_reader = np.full((max(ix) + 1, 2), np.nan)
            y_reader[ix] = depicted_lean_from_gravity(np.array([fr[i] for i in ix], float), R_CB)
            reader_sc = score(lr, y_reader, tilt)
        in_env = _bool(c["in_envelope"])
        row = {
            "set": "t01", "command_status": "faulty command", "model": model,
            "tag": tag, "draw": "", "clip_id": clip_id, "path": path,
            "family": c["family"], "focal": "fov122_picture",
            "focal_deg": FOCAL_PICTURE_DEG[("t01", model)], "focal_own_deg": 90.0,
            "focal_kind": "picture", "rule_compliant": True,
            "_mp4": str(mp4),
            "still": bool(m.get("still", False)), "still_frames": m.get("frames", 0),
            "still_mad_median": m.get("mad_median", float("nan")),
            "still_moving_fraction": m.get("moving_pair_fraction", float("nan")),
            "reader_gain": _num(reader_sc.get("gain")),
            "reader_eligible": bool(reader_sc.get("eligible", False)),
            "cam_gain": float("nan"), "cam_score_eligible": False,
            "cam_gain_own": float("nan"), "cam_score_eligible_own": False,
            "in_envelope": in_env,
        }
        pose_p = load_pose(T01_POSES / model / tag / f"{clip_id}.npz")
        if pose_p is not None:
            y_cam, _ = propagated(pose_p["R"])
            cam_sc = score(lr, y_cam, tilt)
            row.update({"cam_gain": _num(cam_sc.get("gain")),
                        "cam_score_eligible": bool(cam_sc.get("eligible", False))})
            hf = heading_follow(pose_p["R"], R_cmd, speed)
            row.update({"turn_deg": hf["commanded_turn_deg"], "slope": hf["slope"],
                        "heading_err_deg": hf["heading_err_deg"],
                        "n_heading_frames": hf["n_heading_frames"]})
            n = min(len(pose_p["R"]), len(R_cmd), len(pos_cmd))
            pm = pose_metrics(pose_p["pos"][:n], pos_cmd[:n],
                              pose_p["R"][:n], R_cmd[:n])
            rot, auc_tr = _num(pm.get("rot_med_deg")), _num(pm.get("auc30_trans"))
            row.update({
                "rotation_error_deg": rot,
                "rotation_accept_68_56": bool(np.isfinite(rot) and rot <= rot_limit),
                "path_auc30": _num(pm.get("auc30")), "path_auc30_trans": auc_tr,
                "path_auc30_rot": _num(pm.get("auc30_rot")),
                "path_score_accept": bool(np.isfinite(auc_tr) and 1.0 - auc_tr <= path_limit),
            })
        else:
            row.update({"rotation_error_deg": float("nan"), "rotation_accept_68_56": False,
                        "path_auc30": float("nan"), "path_auc30_trans": float("nan"),
                        "path_auc30_rot": float("nan"), "path_score_accept": False})
        if model == "solarwm":
            pose_o = load_pose(T01_POSES_90 / model / tag / f"{clip_id}.npz")
            if pose_o is not None:
                y_cam_o, _ = propagated(pose_o["R"])
                cam_o = score(lr, y_cam_o, tilt)
                row.update({"cam_gain_own": _num(cam_o.get("gain")),
                            "cam_score_eligible_own": bool(cam_o.get("eligible", False))})
                hfo = heading_follow(pose_o["R"], R_cmd, speed)
                row.update({"turn_deg_own": hfo["commanded_turn_deg"],
                            "slope_own": hfo["slope"],
                            "heading_err_own": hfo["heading_err_deg"],
                            "n_heading_frames_own": hfo["n_heading_frames"]})
            else:
                row.update({"turn_deg_own": float("nan"), "slope_own": float("nan"),
                            "heading_err_own": float("nan"), "n_heading_frames_own": 0})
        row["eligible"] = bool(
            in_env and row["reader_eligible"] and row["cam_score_eligible"]
            and pose_p is not None)
        rows.append(row)
    return rows


def build_x01_rows(xp, motion: dict, rot_limit: float, path_limit: float) -> list[dict]:
    rows = []
    for c in csv.DictReader(open(X01_GAIN)):
        model, tag, clip_id, path = c["model"], c["tag"], c["clip_id"], c["path"].replace("__S2", "")
        lr = np.asarray(xp[f"{model}__{path}__lean_req"], float)
        tilt = np.asarray(xp[f"{model}__{path}__tilt_req"], float)
        yaw = np.asarray(xp[f"{model}__{path}__yaw"], float)
        pitch = np.asarray(xp[f"{model}__{path}__pitch"], float)
        roll = np.asarray(xp[f"{model}__{path}__roll"], float)
        R_cmd = body_rotation(yaw, pitch, roll) @ R_CB[None]
        pos_cmd = np.asarray(xp[f"{model}__{path}__pos"], float)
        vel_cmd = np.asarray(xp[f"{model}__{path}__vel"], float)
        speed = np.linalg.norm(vel_cmd[:, :2], axis=1)
        mp4 = X01_CLIPS / model / tag / clip_id / "clip.mp4"
        m = motion.get(str(mp4), {})
        in_env = _bool(c["in_envelope"])
        row = {
            "set": "x01", "command_status": "as generated (90 deg poses only)",
            "model": model, "tag": tag, "draw": "", "clip_id": clip_id, "path": path,
            "family": c["family"], "focal": "fov90_available", "focal_deg": 90.0,
            "focal_own_deg": 90.0 if model == "solarwm" else float("nan"),
            "focal_kind": "available_90_only", "rule_compliant": False,
            "_mp4": str(mp4),
            "still": bool(m.get("still", False)), "still_frames": m.get("frames", 0),
            "still_mad_median": m.get("mad_median", float("nan")),
            "still_moving_fraction": m.get("moving_pair_fraction", float("nan")),
            "reader_gain": _num(c["gain"]), "reader_eligible": _bool(c["eligible"]),
            "cam_gain": float("nan"), "cam_score_eligible": False,
            "cam_gain_own": float("nan"), "cam_score_eligible_own": False,
            "in_envelope": in_env,
        }
        pose = load_pose(X01_POSES / f"{model}__{tag}" / f"{clip_id}.npz")
        if pose is not None:
            y_cam, _ = propagated(pose["R"])
            cam_sc = score(lr, y_cam, tilt)
            row.update({"cam_gain": _num(cam_sc.get("gain")),
                        "cam_score_eligible": bool(cam_sc.get("eligible", False))})
            hf = heading_follow(pose["R"], R_cmd, speed)
            row.update({"turn_deg": hf["commanded_turn_deg"], "slope": hf["slope"],
                        "heading_err_deg": hf["heading_err_deg"],
                        "n_heading_frames": hf["n_heading_frames"]})
            if model == "solarwm":
                # only 90 deg exists: report it as the own-focal view too, flagged non-compliant
                row.update({"cam_gain_own": row["cam_gain"],
                            "cam_score_eligible_own": row["cam_score_eligible"],
                            "turn_deg_own": hf["commanded_turn_deg"],
                            "slope_own": hf["slope"],
                            "heading_err_own": hf["heading_err_deg"],
                            "n_heading_frames_own": hf["n_heading_frames"]})
            n = min(len(pose["R"]), len(R_cmd), len(pos_cmd))
            pm = pose_metrics(pose["pos"][:n], pos_cmd[:n],
                              pose["R"][:n], R_cmd[:n])
            rot, auc_tr = _num(pm.get("rot_med_deg")), _num(pm.get("auc30_trans"))
            row.update({
                "rotation_error_deg": rot,
                "rotation_accept_68_56": bool(np.isfinite(rot) and rot <= rot_limit),
                "path_auc30": _num(pm.get("auc30")), "path_auc30_trans": auc_tr,
                "path_auc30_rot": _num(pm.get("auc30_rot")),
                "path_score_accept": bool(np.isfinite(auc_tr) and 1.0 - auc_tr <= path_limit),
            })
        else:
            row.update({"rotation_error_deg": float("nan"), "rotation_accept_68_56": False,
                        "path_auc30": float("nan"), "path_auc30_trans": float("nan"),
                        "path_auc30_rot": float("nan"), "path_score_accept": False})
        row["eligible"] = bool(
            in_env and row["reader_eligible"] and row["cam_score_eligible"]
            and pose is not None)
        rows.append(row)
    return rows


def chance_for(rows: list[dict]) -> dict:
    """Path-block shuffle chance test for one set/model (pre-registered statistic)."""
    pop = [r for r in rows if r["cond1"] and not r["braking_path"]]
    by_path = {}
    for r in sorted(pop, key=lambda z: (str(z["path"]), str(z["clip_id"]), str(z.get("tag")))):
        by_path.setdefault(str(r["path"]), []).append(r)
    paths = sorted(by_path)
    reader_side = np.array([_gain_side(_num(r["reader_gain"])) for r in pop], dtype=object)
    cam_side = np.array([_gain_side(_num(r["cam_gain"])) for r in pop], dtype=object)
    path_idx = np.array([r["path"] for r in pop], dtype=object)

    def _stat(rs, cs):
        same = (rs == cs) & np.array([x != "fit" and x != "" for x in rs])
        b_out = np.array([a != "fit" and a != "" and b != "fit" and b != "" for a, b in zip(rs, cs)])
        return int(same.sum()), int(b_out.sum())

    obs_same, obs_both = _stat(reader_side, cam_side)
    path_lists = {p: [r for r in by_path[p]] for p in paths}
    src_cam = {p: np.array([_gain_side(_num(r["cam_gain"])) for r in path_lists[p]], dtype=object)
               for p in paths}
    src_read = {p: np.array([_gain_side(_num(r["reader_gain"])) for r in path_lists[p]], dtype=object)
                for p in paths}
    idx_by_path = {p: np.where(path_idx == p)[0] for p in paths}

    def _null_cams():
        rng = np.random.default_rng(SEED)
        null_same = np.zeros(N_PERM, int)
        null_both = np.zeros(N_PERM, int)
        for k in range(N_PERM):
            perm = rng.permutation(len(paths))
            cs = np.empty(len(pop), dtype=object)
            for j, p in enumerate(paths):
                src = src_cam[paths[perm[j]]]
                n = len(path_lists[p])
                vals = [src[i % len(src)] for i in range(n)]
                cs[idx_by_path[p]] = vals
            null_same[k], null_both[k] = _stat(reader_side, cs)
        return null_same, null_both

    null_same, null_both = _null_cams()
    p_same = float((1 + int((null_same >= obs_same).sum())) / (1 + N_PERM))
    p_both = float((1 + int((null_both >= obs_both).sum())) / (1 + N_PERM))

    # sensitivity: shuffle reader gains between paths instead (same-side statistic)
    rng = np.random.default_rng(SEED)
    null_reader = np.zeros(N_PERM, int)
    for k in range(N_PERM):
        perm = rng.permutation(len(paths))
        rs = np.empty(len(pop), dtype=object)
        for j, p in enumerate(paths):
            src = src_read[paths[perm[j]]]
            n = len(path_lists[p])
            rs[idx_by_path[p]] = [src[i % len(src)] for i in range(n)]
        null_reader[k] = _stat(rs, cam_side)[0]
    p_reader = float((1 + int((null_reader >= obs_same).sum())) / (1 + N_PERM))

    def _summ(null, obs, p):
        return {"observed": int(obs), "p_one_sided": p,
                "null_mean": float(null.mean()), "null_sd": float(null.std()),
                "null_q95": float(np.percentile(null, 95)),
                "null_q99": float(np.percentile(null, 99)),
                "null_max": int(null.max()),
                "n_shuffled_ge_observed": int((null >= obs).sum())}
    return {
        "n_permutations": N_PERM, "seed": SEED, "unit": "base path",
        "n_clips": len(pop), "n_paths": len(paths),
        "same_side_primary": {**_summ(null_same, obs_same, p_same),
                              "shuffle": "camera-motion gain between base paths; fix reader gain"},
        "both_outside_secondary": _summ(null_both, obs_both, p_both),
        "reader_shuffle_sensitivity": {**_summ(null_reader, obs_same, p_reader),
                                       "shuffle": "reader gain between base paths; fix camera-motion gain"},
    }


def _funnel_rows(rows: list[dict]) -> list[dict]:
    out = []
    for set_name in sorted({r["set"] for r in rows}):
        for model in sorted({r["model"] for r in rows if r["set"] == set_name}):
            sub = [r for r in rows if r["set"] == set_name and r["model"] == model]
            specs = [
                (1, "eligible and not still", "cond1"),
                (2, "heading: turn, slope and median error", "cond2"),
                (3, "reader and camera-motion both outside on the same side", "cond3"),
                (4, "SolarWM point 3 at both focal lengths", "cond4"),
            ]
            for num, name, col in specs:
                if col == "cond4":
                    vals = [r["cond4"] if r["cond4_applicable"] else None for r in sub]
                    n_na = sum(1 for v in vals if v is None)
                    n_pass = sum(1 for v in vals if v is True)
                    n_fail = sum(1 for v in vals if v is False)
                else:
                    vals = [bool(r[col]) for r in sub]
                    n_na = 0
                    n_pass = sum(1 for v in vals if v)
                    n_fail = len(vals) - n_pass
                out.append({"set": set_name, "model": model, "condition": num,
                            "condition_name": name, "n_clips": len(sub),
                            "n_pass": int(n_pass), "n_fail": int(n_fail),
                            "n_na": int(n_na)})
    return out


def _path_rows(rows: list[dict]) -> list[dict]:
    out = []
    keys = sorted({(r["set"], r["model"], r["path"]) for r in rows},
                  key=lambda k: (k[0], k[1], bool(next(
                      r["braking_path"] for r in rows
                      if (r["set"], r["model"], r["path"]) == k)), k[2]))
    for set_name, model, path in keys:
        sub = [r for r in rows if (r["set"], r["model"], r["path"]) == (set_name, model, path)]
        first = sub[0]
        den = [r for r in sub if r["cond1"] and not r["braking_path"]]
        n_own = sum(1 for r in den if r["own_mistake"])
        n_st = sum(1 for r in den if r["own_mistake_strict"])
        out.append({
            "set": set_name, "model": model, "rule_compliant": first.get("rule_compliant", True),
            "path": path, "family": first.get("family", ""),
            "group": "braking_straight" if first["braking_path"] else "turn",
            "braking_path": first["braking_path"], "n_clips": len(sub),
            "n_eligible": sum(1 for r in sub if r["eligible"]),
            "n_still": sum(1 for r in sub if r["still"]),
            "n_eligible_nonstill": len(den),
            "n_own_mistake": n_own,
            "fraction": (n_own / len(den)) if den else float("nan"),
            "path_counts": bool(den and 2 * n_own >= len(den)),
            "path_any": bool(n_own > 0),
            "n_own_mistake_strict": n_st,
            "path_counts_strict": bool(den and 2 * n_st >= len(den)),
            "path_any_strict": bool(n_st > 0),
        })
    return out


def _s20_command(hp) -> dict:
    tokens = sorted({k.rsplit("__", 1)[0] for k in hp.files if k.endswith("__yaw")})
    out = []
    for token in tokens:
        lr = np.asarray(hp[f"{token}__lean_req_w037"], float)
        tilt = np.asarray(hp[f"{token}__tilt_req_w037"], float)
        yaw = np.asarray(hp[f"{token}__yaw"], float)
        pitch = np.asarray(hp[f"{token}__pitch"], float)
        roll = np.asarray(hp[f"{token}__roll"], float)
        R_cmd = body_rotation(yaw, pitch, roll) @ R_CB[None]
        y_cmd, _ = propagated(R_cmd)
        sc = score(lr, y_cmd, tilt)
        g = _num(sc.get("gain"))
        out.append({"path": token, "gain": g, "eligible": bool(sc.get("eligible", False)),
                    "near_one": bool(np.isfinite(g) and S20_COMMAND_LO <= g <= S20_COMMAND_HI)})
    s20 = next(x for x in out if x["path"] == "s_20")
    return {"band": [S20_COMMAND_LO, S20_COMMAND_HI], "all_paths_near_one":
            bool(all(x["near_one"] for x in out)),
            "paths_not_near_one": [x for x in out if not x["near_one"]],
            "s20": s20, "paths": out}


def _viz_list(rows: list[dict]) -> dict:
    def entry(r, reason):
        mp4 = r.get("_mp4", "")
        if mp4:
            mp4 = str(Path(mp4).relative_to(ROOT))
        return {"set": r["set"], "model": r["model"], "tag": r.get("tag", ""),
                "clip_id": r["clip_id"], "path": r["path"], "family": r.get("family", ""),
                "reason": reason, "mp4": mp4,
                "reader_gain": r.get("reader_gain"), "cam_gain": r.get("cam_gain"),
                "cam_gain_own": r.get("cam_gain_own"),
                "focal": r.get("focal"), "rotation_error_deg": r.get("rotation_error_deg"),
                "rotation_accept_68_56": r.get("rotation_accept_68_56"),
                "path_score_accept": r.get("path_score_accept"),
                "rule_compliant": r.get("rule_compliant", True)}
    registered = [r for r in rows if r.get("rule_compliant", True) and r["own_mistake"]]
    s20 = [r for r in rows if r["set"] == "h04" and r["path"] == "s_20"]
    x01_avail = [r for r in rows if r["set"] == "x01" and r["own_mistake"]]
    items, seen = [], set()
    for r in sorted(registered, key=lambda z: (z["set"], z["model"], z["path"], z["clip_id"])):
        items.append(entry(r, "own_mistake"))
        seen.add((r["set"], r["model"], r["clip_id"]))
    for r in sorted(s20, key=lambda z: z["clip_id"]):
        k = (r["set"], r["model"], r["clip_id"])
        if k not in seen:
            items.append(entry(r, "s_20_always_added"))
            seen.add(k)
    for r in sorted(x01_avail, key=lambda z: (z["model"], z["path"], z["clip_id"])):
        k = (r["set"], r["model"], r["clip_id"])
        if k not in seen:
            items.append(entry(r, "x01_available_focal_only"))
            seen.add(k)
    return {"fixed_before_viewing": True,
            "suspected_paths": sorted({(r["set"], r["model"], r["path"])
                                       for r in registered}),
            "clips": items}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    thr = json.loads(THRESHOLDS.read_text())
    rot_limit = float(thr["r2_rotation_error_rule"]["threshold_deg"])
    path_limit = float(thr["r2_auc30_translation_rule"]["threshold"])

    hp = np.load(H04_PATHS, allow_pickle=True)
    xp = np.load(X01_PATHS, allow_pickle=True)
    req = t01_path_table()
    raw = build_h04_rows(hp, {}, rot_limit, path_limit)
    raw += build_t01_rows(req, {}, rot_limit, path_limit)
    raw += build_x01_rows(xp, {}, rot_limit, path_limit)
    motion = motion_for_paths(_video_paths(raw))
    for r in raw:
        m = motion.get(str(r.get("_mp4", "")), {})
        r["still"] = bool(m.get("still", False))
        r["still_frames"] = m.get("frames", 0)
        r["still_mad_median"] = m.get("mad_median", float("nan"))
        r["still_moving_fraction"] = m.get("moving_pair_fraction", float("nan"))
    rows = own_mistake_table(raw)
    for r in rows:
        if r["set"] == "x01" and r["cond2"]:
            r["cond2_focal"] = "available_90_only"

    clip_cols = [
        "set", "command_status", "model", "tag", "draw", "clip_id", "path", "family",
        "focal", "focal_deg", "focal_kind", "focal_own_deg", "rule_compliant",
        "in_envelope", "eligible", "still", "still_frames", "still_mad_median",
        "still_moving_fraction", "reader_gain", "reader_eligible", "cam_gain",
        "cam_score_eligible", "cam_gain_own", "cam_score_eligible_own",
        "reader_side", "cam_side", "cam_side_own",
        "turn_deg", "slope", "heading_err_deg", "n_heading_frames",
        "turn_deg_own", "slope_own", "heading_err_own", "n_heading_frames_own",
        "cond1", "cond2", "cond2_picture", "cond2_own", "cond2_focal", "cond3", "cond4",
        "cond4_applicable", "braking_path", "own_mistake", "own_mistake_strict",
        "rotation_error_deg", "rotation_accept_68_56", "path_auc30", "path_auc30_trans",
        "path_auc30_rot", "path_score_accept",
        "path_n_nonstill_eligible", "path_n_own_mistake", "path_own_fraction",
        "path_counts", "path_any", "path_n_strict", "path_counts_strict", "path_any_strict",
    ]
    write_csv(OUT / "clips.csv", [{k: r.get(k) for k in clip_cols} for r in rows])

    funnel = _funnel_rows(rows)
    write_csv(OUT / "funnel.csv", funnel)
    path_rows = _path_rows(rows)
    write_csv(OUT / "paths.csv", path_rows)

    chance = {}
    for set_name in ("h04", "t01", "x01"):
        for model in sorted({r["model"] for r in rows if r["set"] == set_name}):
            chance[f"{set_name}|{model}"] = chance_for(
                [r for r in rows if r["set"] == set_name and r["model"] == model])
    write_json(OUT / "chance.json", chance)

    s20 = _s20_command(hp)
    write_json(OUT / "s20_command.json", s20)

    per = {}
    for set_name in ("h04", "t01", "x01"):
        for model in sorted({r["model"] for r in rows if r["set"] == set_name}):
            sub = [r for r in rows if r["set"] == set_name and r["model"] == model]
            own = [r for r in sub if r["own_mistake"] and not r["braking_path"]]
            own_st = [r for r in sub if r["own_mistake_strict"] and not r["braking_path"]]
            pr = [p for p in path_rows if p["set"] == set_name and p["model"] == model]
            per[f"{set_name}|{model}"] = {
                "rule_compliant": sub[0].get("rule_compliant", True) if sub else True,
                "n_clips": len(sub),
                "n_eligible": sum(1 for r in sub if r["eligible"]),
                "n_still": sum(1 for r in sub if r["still"]),
                "n_eligible_nonstill": sum(1 for r in sub if r["cond1"]),
                "n_own_mistake": len(own),
                "n_own_mistake_strict_picture_only": len(own_st),
                "n_paths": len(pr),
                "n_braking_paths_separate": sum(1 for p in pr if p["braking_path"]),
                "n_paths_any": sum(1 for p in pr if p["path_any"]),
                "n_paths_counted": sum(1 for p in pr if p["path_counts"]),
                "n_paths_any_strict": sum(1 for p in pr if p["path_any_strict"]),
                "n_paths_counted_strict": sum(1 for p in pr if p["path_counts_strict"]),
                "paths_any": [p["path"] for p in pr if p["path_any"]],
                "paths_counted": [p["path"] for p in pr if p["path_counts"]],
                "paths_any_strict": [p["path"] for p in pr if p["path_any_strict"]],
                "paths_counted_strict": [p["path"] for p in pr if p["path_counts_strict"]],
                "own_mistake_clips": [r["clip_id"] for r in own],
                "own_mistake_paths_by_focal": {
                    "picture": sum(1 for r in own if r["cond2_picture"]),
                    "own": sum(1 for r in own if r["cond2_own"]),
                    "both": sum(1 for r in own if r["cond2_focal"] == "both"),
                },
                "baseline_accept_on_mistakes": {
                    "rotation_error_68_56": sum(1 for r in own if r["rotation_accept_68_56"]),
                    "camera_path_0.29": sum(1 for r in own if r["path_score_accept"]),
                },
            }

    h04 = per["h04|solarwm"]
    s20_gain = s20["s20"]["gain"]
    if not (S20_COMMAND_LO <= s20_gain <= S20_COMMAND_HI):
        result_row = "s_20 command gain is not 0.9 to 1.1"
        deciding = s20_gain
    elif h04["n_paths_counted"] >= 3:
        result_row = "3 or more paths"
        deciding = h04["n_paths_counted"]
    elif h04["n_paths_counted"] >= 1:
        result_row = "1 or 2 paths"
        deciding = h04["n_paths_counted"]
    else:
        h04_rows = [r for r in rows if r["set"] == "h04" and r["cond1"]
                    and not r["braking_path"]]
        c2_fail = [r for r in h04_rows if r["cond3"] and r["cond4"] and not r["cond2"]]
        cond2_clips = [r for r in h04_rows if r["cond2"]]
        disagree = [r for r in cond2_clips
                    if r["reader_side"] != r["cam_side"]
                    and (r["reader_side"] in ("low", "high")
                         or r["cam_side"] in ("low", "high"))]
        if c2_fail:
            result_row = "0 paths, because condition 2 fails"
        elif disagree:
            result_row = "0 paths, because the methods disagree"
        else:
            result_row = "no misfit found"
        deciding = 0

    viz = _viz_list(rows)
    write_json(OUT / "viz_list.json", viz)

    summary = {
        "prereg": "configs/t10_own_mistakes_prereg.yaml",
        "thresholds": {"gain_band": [GAIN_LO, GAIN_HI],
                       "rotation_error_limit_deg": rot_limit,
                       "path_score_limit": path_limit,
                       "s20_command_band": [S20_COMMAND_LO, S20_COMMAND_HI]},
        "per_set_model": per,
        "result_table_row": result_row,
        "deciding_number": deciding,
        "s20_command": {"gain": s20_gain, "eligible": s20["s20"]["eligible"],
                        "near_one": s20["s20"]["near_one"],
                        "all_h04_paths_near_one": s20["all_paths_near_one"],
                        "paths_not_near_one": [x["path"] for x in s20["paths_not_near_one"]]},
        "braking_paths_separate": [
            {"set": p["set"], "model": p["model"], "path": p["path"],
             "family": p["family"], "n_clips": p["n_clips"]}
            for p in path_rows if p["braking_path"]
        ],
        "x01_focal_note": "X01 poses exist only at 90 deg (fov90); picture focal and SolarWM both-focal condition are not available. X01 rows are available-focal only and rule_compliant=false.",
        "viz_list_n": len(viz["clips"]),
    }
    write_json(OUT / "summary.json", summary)
    print(json.dumps({"result_table_row": result_row, "deciding_number": deciding,
                      "s20_gain": s20_gain, "per_set_model": {
                          k: {"n_clips": v["n_clips"], "n_eligible": v["n_eligible"],
                              "n_still": v["n_still"], "n_own": v["n_own_mistake"],
                              "n_paths_counted": v["n_paths_counted"],
                              "n_paths_any": v["n_paths_any"]}
                          for k, v in per.items()}}, indent=1, default=float))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
