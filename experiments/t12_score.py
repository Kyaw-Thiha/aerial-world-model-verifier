"""T12 scoring: pilot verdicts (Step 4), full own-mistake count (Step 5) and agreement (Step 6).

Rule: configs/t12_prereg.yaml. Pilot rows and verdicts come from data/t12 and results/t12/depicted;
full stage imports experiments/t10_own_mistakes.py for the unchanged own-mistake rule and adds
T12's union path/family count, two-model chance test, follow-the-turn fraction and Step 6
agreement limits. Still pictures are left out of primary agreement; the with-stills result and
the roll axis are reported separately. Tilt gain and rotation error never decide the pilot.

    pixi run python experiments/t12_score.py --stage pilot
    pixi run python experiments/t12_score.py --stage full --chosen cur
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import experiments.t10_own_mistakes as t10  # noqa: E402
from experiments.r02_pose_adherence import pose_metrics  # noqa: E402
from experiments.t3_common import score  # noqa: E402
from experiments.t3_second_method import (R_CB, load_pose, propagated, write_csv,
                                          write_json)  # noqa: E402
from src.generation.attitude import body_rotation  # noqa: E402
from src.verdict.lean import depicted_lean_from_gravity  # noqa: E402

RESULTS = ROOT / "results/t12"
DATA = ROOT / "data/t12"
PATHS_NPZ = RESULTS / "paths.npz"
PATHS_SUMMARY = RESULTS / "paths_summary.json"
DEFAULT_CLIPS = DATA / "clips"
DEFAULT_POSES = DATA / "poses"
DEFAULT_DEPICTED = RESULTS / "depicted"

PILOT_PATHS = ["arc_12", "arcn_10", "s_16", "s_20", "slalom_20", "fig8_15",
               "climb_turn_10", "accel_brake_18"]
PILOT_TURNING = [p for p in PILOT_PATHS if p != "accel_brake_18"]
PILOT_GROUPS = ["solarwm_cur", "solarwm_own", "sana"]

GROUP_CFG = {
    "solarwm_cur": {"model": "solarwm", "remote_model": "solarwm",
                    "picture_fov": 121.89, "own_fov": 90.0, "reader_fov": 90.0,
                    "focal_px": 240.0},
    "solarwm_own": {"model": "solarwm", "remote_model": "solarwm",
                    "picture_fov": 90.0, "own_fov": 90.0, "reader_fov": 58.11,
                    "focal_px": 432.0},
    "sana": {"model": "sana", "remote_model": "sana",
             "picture_fov": 122.38, "own_fov": None, "reader_fov": 90.0,
             "focal_px": 352.0},
}
PILOT_TAGS = {"solarwm_cur": "t12p_cur", "solarwm_own": "t12p_own", "sana": "t12p_sana"}
FULL_TAGS = {
    "solarwm_cur": ["t12f_cur_s42", "t12f_cur_s43"],
    "solarwm_own": ["t12f_own_s42", "t12f_own_s43"],
    "sana": ["t12f_sana_s42"],
}
N_PERM, SEED = 5000, 1
GAIN_BAND = (0.5, 1.5)
AGREE_MEDIAN_MAX = 0.15
AGREE_RHO_MIN = 0.5
ROT_LIMIT = 68.56
STILL_MAD = 1.0


# ------------------------------------------------------------------ locating files
def base_path(clip_id: str) -> str:
    return re.sub(r"__S\d+$", "", str(clip_id))


def fov_tag(fov: float) -> str:
    return f"{float(fov):g}"


def find_clip(clips_root: Path, group: str, model: str, tag: str,
              clip_id: str) -> Path | None:
    root = Path(clips_root)
    cands = [
        root / group / tag / f"{clip_id}.mp4",
        root / group / tag / clip_id / "clip.mp4",
        root / model / tag / f"{clip_id}.mp4",
        root / model / tag / clip_id / "clip.mp4",
    ]
    for p in cands:
        if p.exists():
            return p
    want = {f"{clip_id}.mp4", "clip.mp4"}
    for p in sorted(root.rglob("clip.mp4") if root.exists() else []):
        parts = p.parts
        if tag in parts and (group in parts or model in parts) and clip_id in parts:
            return p
    if root.exists():
        for p in sorted(root.rglob(f"{clip_id}.mp4")):
            if tag in p.parts:
                return p
    return None


def find_pose(poses_root: Path, group: str, model: str, tag: str, fov: float,
              clip_id: str) -> Path | None:
    root = Path(poses_root)
    fs = fov_tag(fov)
    names = [f"fov{fs}", f"poses_fov{fs}"]
    for nm in names:
        for sub in (group, model):
            cands = [root / nm / sub / tag / f"{clip_id}.npz",
                     root / sub / tag / nm / f"{clip_id}.npz",
                     root / sub / nm / tag / f"{clip_id}.npz"]
            for p in cands:
                if p.exists():
                    return p
    if not root.exists():
        return None
    for p in sorted(root.rglob(f"{clip_id}.npz")):
        if tag not in p.parts or not (group in p.parts or model in p.parts):
            continue
        if any(part in names or part == fs or part in (f"fov_{fs}",) for part in p.parts):
            return p
    return None


def load_paths() -> tuple[dict, dict, dict]:
    d = np.load(PATHS_NPZ)
    summary = json.loads(PATHS_SUMMARY.read_text())
    env, fam = {}, {}
    for row in summary:
        if row["model"] == "solarwm" and row.get("scene") == "S1":
            env[row["path"]] = bool(row["in_envelope"])
            fam[row["path"]] = row["family"]
    return d, env, fam


def _geometry(pa: dict, path: str) -> dict:
    lr = np.asarray(pa[f"solarwm__{path}__lean_req"], float)
    tilt = np.asarray(pa[f"solarwm__{path}__tilt_req"], float)
    yaw = np.asarray(pa[f"solarwm__{path}__yaw"], float)
    pitch = np.asarray(pa[f"solarwm__{path}__pitch"], float)
    roll = np.asarray(pa[f"solarwm__{path}__roll"], float)
    R_cmd = body_rotation(yaw, pitch, roll) @ R_CB[None]
    pos = np.asarray(pa[f"solarwm__{path}__pos"], float)
    vel = np.asarray(pa[f"solarwm__{path}__vel"], float)
    speed = np.linalg.norm(vel[:, :2], axis=1)
    return {"lr": lr, "tilt": tilt, "R_cmd": R_cmd, "pos": pos, "speed": speed}


def load_depicted(depicted_root: Path) -> list[dict]:
    rows = []
    for f in sorted(Path(depicted_root).rglob("*.jsonl")):
        path_fov = None
        for part in f.parts:
            m = re.search(r"fov([0-9]+(?:\.[0-9]+)?)", part)
            if m:
                path_fov = float(m.group(1))
                break
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            r["_path_fov"] = path_fov
            rows.append(r)
    return rows


def reader_frames_by_clip(rows: list[dict], model: str, tag: str,
                          reader_fov: float) -> dict[str, dict[int, list]]:
    out: dict[str, dict[int, list]] = defaultdict(dict)
    for r in rows:
        if r.get("model") != model or r.get("tag") != tag:
            continue
        if t10._num(r.get("frame_std", 1.0)) <= 0:
            continue
        fov = r.get("fov_deg", r.get("_path_fov"))
        if fov is not None:
            try:
                if abs(float(fov) - reader_fov) > 0.05:
                    continue
            except (TypeError, ValueError):
                pass
        out[str(r["clip_id"])][int(Path(str(r["frame"])).stem)] = r["gravity_up_cam"]
    return out


# ------------------------------------------------------------------ per-clip scores
def _reader_score(frames: dict[int, list] | None, lr: np.ndarray,
                  tilt: np.ndarray) -> dict:
    if not frames:
        return {"gain": float("nan"), "roll_gain": float("nan"), "eligible": False,
                "frames": 0}
    ix = sorted(frames)
    y = np.full((max(ix) + 1, 2), np.nan)
    y[ix] = depicted_lean_from_gravity(np.array([frames[i] for i in ix], float), R_CB)
    return score(lr, y, tilt)


def _camera_view(pose: dict | None, geom: dict) -> dict:
    nan = float("nan")
    if pose is None:
        return {"gain": nan, "roll_gain": nan, "eligible": False,
                "heading_err_deg": nan, "slope": nan, "commanded_turn_deg": nan,
                "n_heading_frames": 0, "rotation_error_deg": nan,
                "rotation_accept_68_56": False, "path_auc30": nan,
                "path_auc30_trans": nan, "path_score_accept": False}
    y, _ = propagated(pose["R"])
    sc = score(geom["lr"], y, geom["tilt"])
    hf = t10.heading_follow(pose["R"], geom["R_cmd"], geom["speed"])
    n = min(len(pose["R"]), len(geom["R_cmd"]), len(geom["pos"]))
    pm = pose_metrics(pose["pos"][:n], geom["pos"][:n], pose["R"][:n], geom["R_cmd"][:n])
    rot = t10._num(pm.get("rot_med_deg"))
    auc_tr = t10._num(pm.get("auc30_trans"))
    return {
        "gain": t10._num(sc.get("gain")),
        "roll_gain": t10._num(sc.get("roll_gain")),
        "eligible": bool(sc.get("eligible", False)),
        "heading_err_deg": hf["heading_err_deg"], "slope": hf["slope"],
        "commanded_turn_deg": hf["commanded_turn_deg"],
        "n_heading_frames": hf["n_heading_frames"],
        "rotation_error_deg": rot,
        "rotation_accept_68_56": bool(np.isfinite(rot) and rot <= ROT_LIMIT),
        "path_auc30": t10._num(pm.get("auc30")),
        "path_auc30_trans": auc_tr,
        "path_score_accept": bool(np.isfinite(auc_tr) and 1.0 - auc_tr <= 0.29),
    }


def _motion_for_paths(paths: list[str]) -> dict:
    return t10.motion_for_paths(paths)


def build_clip_row(group: str, tag: str, clip_id: str, pa: dict, env: dict, fam: dict,
                   reader_rows: list[dict], motion: dict, clips_root: Path,
                   poses_root: Path, set_name: str = "t12") -> dict | None:
    path = base_path(clip_id)
    if path not in env:
        return None
    cfg = GROUP_CFG[group]
    model = cfg["model"]
    g = _geometry(pa, path)
    clip_p = find_clip(clips_root, group, model, tag, clip_id)
    m = motion.get(str(clip_p), {}) if clip_p is not None else {}
    still = bool(m.get("still", False)) if clip_p is not None and m else False
    frames = reader_frames_by_clip(reader_rows, model, tag, cfg["reader_fov"]).get(clip_id)
    rsc = _reader_score(frames, g["lr"], g["tilt"])
    pose_p = find_pose(poses_root, group, model, tag, cfg["picture_fov"], clip_id)
    if pose_p is not None:
        pose_p = load_pose(pose_p)
    cv = _camera_view(pose_p, g)
    own = None
    if model == "solarwm":
        if abs(cfg["own_fov"] - cfg["picture_fov"]) < 1e-9:
            own = cv
        else:
            pose_o = find_pose(poses_root, group, model, tag, cfg["own_fov"], clip_id)
            if pose_o is not None:
                pose_o = load_pose(pose_o)
            own = _camera_view(pose_o, g)
    row = {
        "set": set_name, "group": group, "model": model, "tag": tag, "clip_id": clip_id,
        "path": path, "family": fam.get(path, ""), "picture_fov": cfg["picture_fov"],
        "focal_deg": cfg["picture_fov"], "reader_fov_deg": cfg["reader_fov"],
        "focal_px": cfg["focal_px"], "in_envelope": env.get(path, False),
        "delivered": clip_p is not None,
        "mp4": str(clip_p.relative_to(ROOT) if clip_p.is_relative_to(ROOT) else clip_p) if clip_p is not None else "",
        "still": still,
        "still_frames": m.get("frames", 0),
        "still_mad_median": t10._num(m.get("mad_median")),
        "still_moving_fraction": t10._num(m.get("moving_pair_fraction")),
        "reader_gain": t10._num(rsc.get("gain")),
        "reader_roll_gain": t10._num(rsc.get("roll_gain")),
        "reader_eligible": bool(rsc.get("eligible", False)),
        "cam_gain": cv["gain"], "cam_roll_gain": cv["roll_gain"],
        "cam_score_eligible": cv["eligible"],
        "heading_err_deg": cv["heading_err_deg"], "slope": cv["slope"],
        "turn_deg": cv["commanded_turn_deg"],
        "n_heading_frames": cv["n_heading_frames"],
        "rotation_error_deg": cv["rotation_error_deg"],
        "rotation_accept_68_56": cv["rotation_accept_68_56"],
        "path_auc30": cv["path_auc30"], "path_auc30_trans": cv["path_auc30_trans"],
        "path_score_accept": cv["path_score_accept"],
    }
    if model == "solarwm":
        row.update({
            "cam_gain_own": own["gain"], "cam_roll_gain_own": own["roll_gain"],
            "cam_score_eligible_own": own["eligible"],
            "turn_deg_own": own["commanded_turn_deg"], "slope_own": own["slope"],
            "heading_err_own": own["heading_err_deg"],
            "n_heading_frames_own": own["n_heading_frames"],
            "focal_own_deg": cfg["own_fov"],
        })
    row["eligible"] = bool(row["in_envelope"] and row["reader_eligible"]
                           and row["cam_score_eligible"] and pose_p is not None)
    return row


# ------------------------------------------------------------------ pilot (Step 4)
def _verdict_rank(v: str) -> int:
    return {"Pass": 2, "Partial": 1, "Fail": 0}.get(v, 0)


def pilot_verdict(n_still: int, heading_err: float | None) -> dict:
    still_v = "Pass" if n_still <= 1 else ("Partial" if n_still <= 3 else "Fail")
    if heading_err is None or not np.isfinite(heading_err):
        head_v = "Fail"
    elif heading_err <= 15.0:
        head_v = "Pass"
    elif heading_err <= 30.0:
        head_v = "Partial"
    else:
        head_v = "Fail"
    overall = still_v if _verdict_rank(still_v) <= _verdict_rank(head_v) else head_v
    return {"verdict": overall, "still_verdict": still_v, "heading_verdict": head_v}


def _median(vals) -> float:
    v = [float(x) for x in vals if x is not None and np.isfinite(t10._num(x))]
    return float(np.median(v)) if v else float("nan")


def run_pilot(clips_root: Path, poses_root: Path, depicted_root: Path,
              out_dir: Path) -> dict:
    pa, env, fam = load_paths()
    reader_rows = load_depicted(depicted_root)
    groups = []
    clip_rows = []
    motion_paths = []
    specs = []
    for group in ("solarwm_cur", "solarwm_own", "sana"):
        cfg = GROUP_CFG[group]
        tag = PILOT_TAGS[group]
        for path in PILOT_PATHS:
            clip_id = f"{path}__S1"
            cp = find_clip(clips_root, group, cfg["model"], tag, clip_id)
            if cp is not None:
                motion_paths.append(str(cp))
            specs.append((group, tag, clip_id, cp))
    motion = _motion_for_paths(sorted(set(motion_paths))) if motion_paths else {}
    for group in ("solarwm_cur", "solarwm_own", "sana"):
        tag = PILOT_TAGS[group]
        for (grp, t, clip_id, cp) in [s for s in specs if s[0] == group]:
            row = build_clip_row(group, tag, clip_id, pa, env, fam, reader_rows,
                                 motion, clips_root, poses_root)
            if row is None:
                continue
            row["still"] = bool(row.get("still", False))
            clip_rows.append(row)
    group_out = {}
    for group in ("solarwm_cur", "solarwm_own", "sana"):
        rows = [r for r in clip_rows if r["group"] == group]
        expected = set(PILOT_PATHS)
        delivered = [r for r in rows if r["delivered"]]
        missing = sorted(expected - {r["path"] for r in delivered})
        turning = [r for r in delivered if r["path"] in PILOT_TURNING]
        head_vals = [r["heading_err_deg"] for r in turning
                     if np.isfinite(r["heading_err_deg"])]
        med_head = float(np.median(head_vals)) if head_vals else float("nan")
        n_still = sum(1 for r in delivered if r["still"])
        v = pilot_verdict(n_still, med_head)
        group_out[group] = {
            "group": group, "tag": PILOT_TAGS[group], "model": GROUP_CFG[group]["model"],
            "picture_fov_deg": GROUP_CFG[group]["picture_fov"],
            "reader_fov_deg": GROUP_CFG[group]["reader_fov"],
            "focal_px": GROUP_CFG[group]["focal_px"],
            "n_expected": len(PILOT_PATHS), "n_delivered": len(delivered),
            "n_missing": len(missing), "missing": missing,
            "n_still": int(n_still), "still_verdict": v["still_verdict"],
            "median_heading_error_deg_turning": med_head,
            "n_turning": len(head_vals), "heading_verdict": v["heading_verdict"],
            "verdict": v["verdict"],
            "median_reader_gain": _median([r["reader_gain"] for r in delivered]),
            "median_cam_gain": _median([r["cam_gain"] for r in delivered]),
            "median_rotation_error_deg": _median(
                [r["rotation_error_deg"] for r in delivered]),
            "n_rotation_accept": sum(1 for r in delivered if r["rotation_accept_68_56"]),
            "reported_not_deciding": "tilt gains and rotation error do not decide the pilot",
        }
    cur_v = group_out["solarwm_cur"]["verdict"]
    own_v = group_out["solarwm_own"]["verdict"]
    choice = "cur" if _verdict_rank(cur_v) > _verdict_rank(own_v) else "own"
    winning = group_out["solarwm_cur"] if choice == "cur" else group_out["solarwm_own"]
    summary = {
        "stage": "pilot", "prereg": "configs/t12_prereg.yaml",
        "thresholds": {"still_pass": "<=1", "still_partial": "2 or 3",
                       "still_fail": ">=4", "heading_pass_deg": 15.0,
                       "heading_partial_max_deg": 30.0},
        "groups": group_out,
        "solarwm_picture_choice": choice,
        "solarwm_chosen_group": f"solarwm_{choice}",
        "winner": winning,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(out_dir / "pilot_clips.csv", clip_rows)
    write_json(out_dir / "pilot_summary.json", summary)
    return summary


# ------------------------------------------------------------------ full (Steps 5-6)
def _full_groups(chosen: str) -> tuple[str, str]:
    return ("solarwm_cur", "solarwm_own") if chosen == "cur" else ("solarwm_own", "solarwm_cur")


def follows_the_turn(rows: list[dict]) -> dict:
    pop = [r for r in rows if r["cond1"] and np.isfinite(t10._num(r.get("turn_deg")))
           and t10._num(r.get("turn_deg")) >= 20.0]
    n = len(pop)
    k = sum(1 for r in pop if r["cond2"])
    by_model = {}
    for m in sorted({r["model"] for r in rows}):
        sub = [r for r in pop if r["model"] == m]
        kk = sum(1 for r in sub if r["cond2"])
        by_model[m] = {"n": len(sub), "n_cond2": kk,
                       "fraction": (kk / len(sub)) if sub else float("nan"),
                       "most_follow": bool(sub and 2 * kk > len(sub))}
    return {"n_clips": n, "n_cond2": k,
            "fraction": (k / n) if n else float("nan"),
            "most_follow": bool(n > 0 and 2 * k > n),
            "by_model": by_model}


def _chance_model_prep(rows: list[dict]) -> dict:
    pop = [r for r in rows if r["cond1"] and not r["braking_path"]]
    by_path = {}
    for r in sorted(pop, key=lambda z: (str(z["path"]), str(z["clip_id"]), str(z.get("tag")))):
        by_path.setdefault(str(r["path"]), []).append(r)
    paths = sorted(by_path)
    reader_side = np.array([t10._gain_side(t10._num(r["reader_gain"])) for r in pop],
                           dtype=object)
    cam_side = np.array([t10._gain_side(t10._num(r["cam_gain"])) for r in pop],
                        dtype=object)
    path_idx = np.array([r["path"] for r in pop], dtype=object)
    src_cam = {p: np.array([t10._gain_side(t10._num(r["cam_gain"]))
                            for r in by_path[p]], dtype=object) for p in paths}
    idx_by_path = {p: np.where(path_idx == p)[0] for p in paths}
    same = (reader_side == cam_side) & np.array([x not in ("fit", "") for x in reader_side])
    both = np.array([a not in ("fit", "") and b not in ("fit", "")
                     for a, b in zip(reader_side, cam_side)])
    return {"pop": pop, "paths": paths, "by_path": by_path, "reader_side": reader_side,
            "cam_side": cam_side, "src_cam": src_cam, "idx_by_path": idx_by_path,
            "obs_same": int(same.sum()), "obs_both": int(both.sum())}


def chance_two_models(rows_by_model: dict[str, list[dict]],
                      n_perm: int = N_PERM, seed: int = SEED) -> dict:
    models = sorted(rows_by_model)
    preps = {m: _chance_model_prep(rows_by_model[m]) for m in models}
    rng = np.random.default_rng(seed)
    null_same = {m: np.zeros(n_perm, int) for m in models}
    null_both = {m: np.zeros(n_perm, int) for m in models}
    comb_same = np.zeros(n_perm, int)
    comb_both = np.zeros(n_perm, int)
    for k in range(n_perm):
        cs_total = cb_total = 0
        for m in models:
            pr = preps[m]
            paths = pr["paths"]
            if not paths:
                continue
            perm = rng.permutation(len(paths))
            cs = np.empty(len(pr["pop"]), dtype=object)
            for j, p in enumerate(paths):
                src = pr["src_cam"][paths[perm[j]]]
                n = len(pr["by_path"][p])
                cs[pr["idx_by_path"][p]] = [src[i % len(src)] for i in range(n)]
            rs = pr["reader_side"]
            same = (rs == cs) & np.array([x not in ("fit", "") for x in rs])
            both = np.array([a not in ("fit", "") and b not in ("fit", "")
                             for a, b in zip(rs, cs)], dtype=bool)
            null_same[m][k] = int(same.sum())
            null_both[m][k] = int(both.sum())
            cs_total += int(same.sum())
            cb_total += int(both.sum())
        comb_same[k] = cs_total
        comb_both[k] = cb_total

    def _summ(null, obs):
        p = float((1 + int((null >= obs).sum())) / (1 + len(null)))
        return {"observed": int(obs), "p_one_sided": p,
                "null_mean": float(null.mean()), "null_sd": float(null.std()),
                "null_q95": float(np.percentile(null, 95)),
                "null_q99": float(np.percentile(null, 99)),
                "null_max": int(null.max()),
                "n_shuffled_ge_observed": int((null >= obs).sum())}

    per_model = {}
    for m in models:
        pr = preps[m]
        per_model[m] = {
            "n_clips": len(pr["pop"]), "n_paths": len(pr["paths"]),
            "same_side_primary": _summ(null_same[m], pr["obs_same"]),
            "both_outside_secondary": _summ(null_both[m], pr["obs_both"]),
        }
    obs_comb_same = sum(preps[m]["obs_same"] for m in models)
    obs_comb_both = sum(preps[m]["obs_both"] for m in models)
    return {
        "n_permutations": n_perm, "seed": seed, "unit": "base path",
        "models": models,
        "combined_same_side_primary": _summ(comb_same, obs_comb_same),
        "combined_both_outside_secondary": _summ(comb_both, obs_comb_both),
        "per_model": per_model,
        "shuffle": "camera-motion gain sides shuffled between base paths within each model, "
                   "both models permuted in the same shuffle iteration",
    }


def _agree_stats(rows: list[dict], reader_key: str, cam_key: str) -> dict:
    sub = [r for r in rows
           if np.isfinite(t10._num(r.get(reader_key)))
           and np.isfinite(t10._num(r.get(cam_key)))]
    if not sub:
        return {"n_clips": 0, "median_reader": float("nan"), "median_cam": float("nan"),
                "median_abs_diff": float("nan"), "spearman": float("nan"),
                "passed": False}
    rg = np.array([t10._num(r[reader_key]) for r in sub])
    cg = np.array([t10._num(r[cam_key]) for r in sub])
    diff = abs(float(np.median(rg) - np.median(cg)))
    rho = float("nan")
    if len(sub) >= 2 and np.std(rg) > 0 and np.std(cg) > 0:
        rho = float(spearmanr(rg, cg).statistic)
    passed = bool(np.isfinite(diff) and diff <= AGREE_MEDIAN_MAX
                  and np.isfinite(rho) and rho >= AGREE_RHO_MIN)
    return {"n_clips": len(sub), "median_reader": float(np.median(rg)),
            "median_cam": float(np.median(cg)), "median_abs_diff": diff,
            "spearman": rho, "passed": passed}


def agreement_models(rows_by_label: dict[str, list[dict]]) -> dict:
    out = {}
    verdicts = {}
    for label, rows in rows_by_label.items():
        # T3's agreement population: all common eligible clips, braking paths included;
        # only still pictures are left out of the primary rows.
        common = [r for r in rows
                  if r.get("reader_eligible") and r.get("cam_score_eligible")]
        no_still = [r for r in common if not r.get("still")]
        primary = _agree_stats(no_still, "reader_gain", "cam_gain")
        with_stills = _agree_stats(common, "reader_gain", "cam_gain")
        without_braking = _agree_stats(
            [r for r in no_still if not r.get("braking_path")], "reader_gain", "cam_gain")
        roll_common = [r for r in common
                       if np.isfinite(t10._num(r.get("reader_roll_gain")))
                       and np.isfinite(t10._num(r.get("cam_roll_gain")))]
        roll_no_still = _agree_stats([r for r in roll_common if not r.get("still")],
                                     "reader_roll_gain", "cam_roll_gain")
        roll_with = _agree_stats(roll_common, "reader_roll_gain", "cam_roll_gain")
        out[label] = {
            "primary_stills_left_out": {**primary, "limits":
                                        {"median_diff_max": AGREE_MEDIAN_MAX,
                                         "spearman_min": AGREE_RHO_MIN}},
            "with_stills": with_stills,
            "without_braking_stills_left_out": without_braking,
            "roll_axis_stills_left_out": roll_no_still,
            "roll_axis_with_stills": roll_with,
            "n_common_eligible": len(common), "n_still_in_common": len(common) - len(no_still),
            "n_braking_in_common": sum(1 for r in common if r.get("braking_path")),
        }
        verdicts[label] = primary["passed"]
    passed = [k for k, v in verdicts.items() if v]
    if len(rows_by_label) >= 2 and len(passed) == len(rows_by_label):
        case = "A"
    elif len(passed) >= 1:
        case = "B"
    else:
        case = "C"
    return {"case": case, "models": out, "per_model_pass": verdicts,
            "population_note": "Common eligible clips; braking paths are included in the "
                               "primary agreement population, and only still pictures are "
                               "left out. The without-braking rows are a sensitivity. Braking "
                               "paths remain excluded from the own-mistake count and its "
                               "chance test.",
            "limits": {"median_gain_difference_max": AGREE_MEDIAN_MAX,
                       "rank_correlation_min": AGREE_RHO_MIN,
                       "still_primary": "left out; with-stills also reported",
                       "sensitivity": "without braking paths (stills left out)",
                       "roll_axis": "reported separately; combined gain decides the limits"}}


def _count_paths(rows: list[dict], model: str, strict: bool = False) -> dict:
    sub = [r for r in rows if r["model"] == model]
    count_key = "path_counts_strict" if strict else "path_counts"
    any_key = "path_any_strict" if strict else "path_any"
    counted = sorted({r["path"] for r in sub if r.get(count_key)})
    anyp = sorted({r["path"] for r in sub if r.get(any_key)})
    fams = {r["family"] for r in sub if r.get(count_key)}
    return {"model": model, "n_paths_counted": len(counted),
            "counted_paths": counted, "any_mistake_paths": anyp,
            "n_paths_any": len(anyp), "counted_families": sorted(fams),
            "n_families_counted": len(fams),
            "n_clips": len(sub),
            "n_cond1": sum(1 for r in sub if r.get("cond1")),
            "n_own_mistake_clips": sum(1 for r in sub if r.get("own_mistake"))}


def _path_rows(rows: list[dict]) -> list[dict]:
    groups = {}
    for r in rows:
        groups.setdefault((r["set"], r["model"], r["path"]), []).append(r)
    out = []
    for (set_name, model, path), grp in sorted(groups.items()):
        den = [r for r in grp if r["cond1"] and not r["braking_path"]]
        out.append({
            "set": set_name, "model": model, "path": path,
            "family": grp[0]["family"],
            "braking_path": grp[0]["braking_path"],
            "n_clips": len(grp), "n_nonstill_eligible": len(den),
            "n_own_mistake": sum(1 for r in den if r["own_mistake"]),
            "own_fraction": (sum(1 for r in den if r["own_mistake"]) / len(den))
            if den else float("nan"),
            "path_counts": grp[0]["path_counts"],
            "path_any": grp[0]["path_any"],
            "n_strict": sum(1 for r in den if r["own_mistake_strict"]),
            "path_counts_strict": grp[0]["path_counts_strict"],
            "path_any_strict": grp[0]["path_any_strict"],
        })
    return out


def run_full(clips_root: Path, poses_root: Path, depicted_root: Path, out_dir: Path,
             chosen: str | None = None, n_perm: int = N_PERM) -> dict:
    if chosen is None:
        pilot_path = out_dir / "pilot_summary.json"
        if not pilot_path.exists():
            raise SystemExit("pilot_summary.json missing; run --stage pilot or pass --chosen cur|own")
        pilot = json.loads(pilot_path.read_text())
        vc = _verdict_rank(pilot["groups"]["solarwm_cur"]["verdict"])
        vo = _verdict_rank(pilot["groups"]["solarwm_own"]["verdict"])
        chosen = "cur" if vc > vo else "own"
    if chosen not in ("cur", "own"):
        raise SystemExit(f"--chosen must be cur or own, got {chosen}")
    pa, env, fam = load_paths()
    reader_rows = load_depicted(depicted_root)
    chosen_group, other_group = _full_groups(chosen)

    motion_paths = []
    for group, tags in ((chosen_group, FULL_TAGS[chosen_group]),
                        ("sana", FULL_TAGS["sana"]),
                        (other_group, FULL_TAGS[other_group])):
        cfg = GROUP_CFG[group]
        for tag in tags:
            for path in sorted(env):
                clip_id = f"{path}__S1"
                cp = find_clip(clips_root, group, cfg["model"], tag, clip_id)
                if cp is not None:
                    motion_paths.append(str(cp))
    motion = _motion_for_paths(sorted(set(motion_paths))) if motion_paths else {}

    def build_group(group: str, tags: list[str], set_name: str):
        cfg = GROUP_CFG[group]
        rows, missing = [], []
        for tag in tags:
            for path in sorted(env):
                clip_id = f"{path}__S1"
                cp = find_clip(clips_root, group, cfg["model"], tag, clip_id)
                if cp is None:
                    missing.append({"group": group, "tag": tag, "clip_id": clip_id})
                    continue
                row = build_clip_row(group, tag, clip_id, pa, env, fam, reader_rows,
                                     motion, clips_root, poses_root, set_name=set_name)
                if row is not None:
                    rows.append(row)
        return rows, missing

    chiral_rows = []
    missing_main = []
    for group in (chosen_group, "sana"):
        rows, missing = build_group(group, FULL_TAGS[group], "t12")
        chiral_rows.extend(rows)
        missing_main.extend(missing)
    main_rows = t10.own_mistake_table(chiral_rows)
    main_by_model = defaultdict(list)
    for r in main_rows:
        main_by_model[r["model"]].append(r)

    other_rows_raw, other_missing = build_group(other_group, FULL_TAGS[other_group],
                                                "t12_other_picture")
    other_rows = t10.own_mistake_table(other_rows_raw) if other_rows_raw else []

    counts = {}
    for m in sorted(main_by_model):
        counts[m] = _count_paths(main_by_model[m], m)
    counted_union = sorted({p for m in counts for p in counts[m]["counted_paths"]})
    any_union = sorted({p for m in counts for p in counts[m]["any_mistake_paths"]})
    fam_by_path = {r["path"]: r["family"] for r in main_rows}
    families_union = sorted({fam_by_path.get(p, "") for p in counted_union})
    strict_counts = {m: _count_paths(main_by_model[m], m, strict=True)
                     for m in sorted(main_by_model)}
    strict_union = sorted({p for m in strict_counts
                           for p in strict_counts[m]["counted_paths"]})
    strict_families = sorted({fam_by_path.get(p, "") for p in strict_union})

    other_counts = {}
    if other_rows:
        m = "solarwm"
        other_counts[m] = _count_paths(other_rows, m)
        other_strict = _count_paths(other_rows, m, strict=True)
    else:
        other_strict = {}

    chance = chance_two_models(main_by_model, n_perm=n_perm)
    follows = follows_the_turn(main_rows)

    main_n_paths = len(counted_union)
    main_n_families = len(families_union)
    p_comb = chance["combined_same_side_primary"]["p_one_sided"]
    if main_n_paths == 0:
        result_row = "tilt_correctly" if follows["most_follow"] else "cant_tell"
    elif main_n_paths >= 5 and main_n_families >= 2 and p_comb < 0.05:
        result_row = "gap_closed"
    else:
        result_row = "some_cases"

    agree_labels = {}
    if main_by_model.get("solarwm"):
        agree_labels["solarwm"] = main_by_model["solarwm"]
    if main_by_model.get("sana"):
        agree_labels["sana"] = main_by_model["sana"]
    agreement = agreement_models(agree_labels)
    agreement_other = agreement_models({"solarwm_other_picture": other_rows}) \
        if other_rows else None

    summary = {
        "stage": "full", "prereg": "configs/t12_prereg.yaml",
        "chosen_solarwm_picture": chosen,
        "chosen_group": chosen_group, "other_solarwm_group": other_group,
        "main_models": sorted(main_by_model),
        "main_count": {
            "n_paths_union": main_n_paths, "paths_union": counted_union,
            "n_families_union": main_n_families, "families_union": families_union,
            "n_paths_any_union": len(any_union), "paths_any_union": any_union,
            "per_model": counts,
            "chance_combined": chance["combined_same_side_primary"],
            "per_model_chance": {m: chance["per_model"][m] for m in chance["per_model"]},
            "result_row": result_row,
        },
        "strict_picture_focal_count": {
            "n_paths_union": len(strict_union), "paths_union": strict_union,
            "n_families_union": len(strict_families),
            "per_model": strict_counts,
        },
        "other_solarwm_picture": {
            "group": other_group,
            "n_paths_counted": other_counts.get("solarwm", {}).get("n_paths_counted", 0),
            "counts": other_counts, "strict_counts": other_strict,
            "not_added_to_main_count": True,
        },
        "follows_the_turn": follows,
        "agreement": agreement,
        "agreement_other_picture": agreement_other,
        "missing_clips": {"main": missing_main, "other": other_missing},
        "chance": chance,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(out_dir / "full_clips.csv", main_rows + other_rows)
    write_csv(out_dir / "full_paths.csv", _path_rows(main_rows) + _path_rows(other_rows))
    write_json(out_dir / "full_chance.json", chance)
    write_json(out_dir / "full_agreement.json",
               {"main": agreement, "other_picture": agreement_other})
    write_json(out_dir / "full_summary.json", summary)
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=("pilot", "full"), required=True)
    ap.add_argument("--clips-root", default=str(DEFAULT_CLIPS))
    ap.add_argument("--poses-root", default=str(DEFAULT_POSES))
    ap.add_argument("--depicted-root", default=str(DEFAULT_DEPICTED))
    ap.add_argument("--out", default=str(RESULTS))
    ap.add_argument("--chosen", choices=("cur", "own"), default=None)
    ap.add_argument("--permutations", type=int, default=N_PERM)
    args = ap.parse_args()
    if args.stage == "pilot":
        summary = run_pilot(Path(args.clips_root), Path(args.poses_root),
                            Path(args.depicted_root), Path(args.out))
        print(json.dumps({g: {k: v for k, v in d.items() if k in (
            "verdict", "n_still", "median_heading_error_deg_turning", "n_delivered",
            "median_reader_gain", "median_cam_gain", "median_rotation_error_deg")}
            for g, d in summary["groups"].items()}, indent=1))
        print("solarwm picture choice:", summary["solarwm_picture_choice"])
        return 0
    summary = run_full(Path(args.clips_root), Path(args.poses_root),
                       Path(args.depicted_root), Path(args.out), chosen=args.chosen,
                       n_perm=args.permutations)
    print(json.dumps({"result_row": summary["main_count"]["result_row"],
                      "n_paths_union": summary["main_count"]["n_paths_union"],
                      "n_families_union": summary["main_count"]["n_families_union"],
                      "p_combined": summary["main_count"]["chance_combined"]["p_one_sided"],
                      "agreement_case": summary["agreement"]["case"]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
