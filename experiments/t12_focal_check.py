"""T12 Step 6 case C, cause 1: reader at SolarWM's own focal on H04 and T12.

POST HOC. Reads T12 paths/poses/depicted, H04 correct-arm clips/poses/old depicted and the
new fov58.11 readings (T12 cur_s42; H04 from awmv-t-results mirrored locally). Writes
results/t12/focal_check.json and .csv. Never changes Step 5's own-mistake count.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import experiments.t12_score as ts  # noqa: E402
from experiments.t3_common import interval, score  # noqa: E402
from experiments.t3_second_method import (R_CB, h04_token, load_pose,  # noqa: E402
                                          propagated)
from src.verdict.lean import depicted_lean_from_gravity  # noqa: E402

T12_DEPICTED = ROOT / "results/t12/depicted"
H04_CLIPS = ROOT / "results/n04/clips.csv"
H04_PATHS = ROOT / "results/h04/paths/paths.npz"
H04_OLD_DEPICTED = ROOT / "results/h04/depicted_main/depicted.jsonl"
H04_POSES = ROOT / "data/n04/poses/gen"
T12_POSES = ROOT / "data/t12/poses"
OUT_JSON = ROOT / "results/t12/focal_check.json"
OUT_CSV = ROOT / "results/t12/focal_check.csv"
MEDIAN_DIFF_MAX = 0.15
RHO_MIN = 0.5
BAND_LO, BAND_HI = 0.5, 1.5

CONDITIONS = [
    {"id": "a1_cur_picture", "set": "T12", "clip_set": "t12f_cur_s42", "view": "picture_focal",
     "reader_fov": 90.0, "camera_fov": 121.89, "pose_fov_dir": "121.89"},
    {"id": "a2_cur_own", "set": "T12", "clip_set": "t12f_cur_s42", "view": "own_focal",
     "reader_fov": 58.11, "camera_fov": 90.0, "pose_fov_dir": "90"},
    {"id": "b1_h04_picture", "set": "H04_correct", "clip_set": "H04_A_flatness",
     "view": "picture_focal", "reader_fov": 90.0, "camera_fov": 121.89,
     "pose_fov_dir": "fov122"},
    {"id": "b2_h04_own", "set": "H04_correct", "clip_set": "H04_A_flatness",
     "view": "own_focal", "reader_fov": 58.11, "camera_fov": 90.0, "pose_fov_dir": "fov90"},
    {"id": "c_own_reference", "set": "T12", "clip_set": "t12f_own_s42", "view": "reference",
     "reader_fov": 58.11, "camera_fov": 90.0, "pose_fov_dir": "90"},
]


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


def _reader_score(frames: dict[int, list] | None, lean: np.ndarray,
                  tilt: np.ndarray) -> dict:
    if not frames:
        return {"gain": float("nan"), "roll_gain": float("nan"), "eligible": False,
                "frames": 0}
    ix = sorted(frames)
    y = np.full((max(ix) + 1, 2), np.nan)
    y[ix] = depicted_lean_from_gravity(np.array([frames[i] for i in ix], float), R_CB)
    return score(lean, y, tilt)


def _cam_score(pose_path: Path, lean: np.ndarray, tilt: np.ndarray) -> dict:
    pose = load_pose(pose_path)
    if pose is None:
        return {"gain": float("nan"), "roll_gain": float("nan"), "eligible": False}
    y, _ = propagated(pose["R"])
    return score(lean, y, tilt)


def _load_jsonl_frames(files: list[Path], clip_filter: set[str] | None = None,
                       fov_deg: float | None = None) -> dict[str, dict[int, list]]:
    frames: dict[str, dict[int, list]] = defaultdict(dict)
    for f in files:
        if not f.exists():
            continue
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            cid = str(r.get("clip_id", ""))
            if clip_filter is not None and cid not in clip_filter:
                continue
            if _num(r.get("frame_std", 1.0)) <= 0:
                continue
            if fov_deg is not None and "fov_deg" in r:
                if abs(_num(r["fov_deg"]) - fov_deg) > 0.05:
                    continue
            frames[cid][int(Path(str(r.get("frame", "0"))).stem)] = r.get("gravity_up_cam")
    return dict(frames)


def _t12_reader_frames(rows: list[dict], tag: str, fov_deg: float) -> dict:
    return ts.reader_frames_by_clip(rows, "solarwm", tag, fov_deg)


def _t12_rows(tag: str, pose_fov_dir: str, pa: dict, env: dict, frames: dict,
              fam: dict) -> list[dict]:
    rows = []
    for path in sorted(env):
        cid = f"{path}__S1"
        lean = np.asarray(pa[f"solarwm__{path}__lean_req"], float)
        tilt = np.asarray(pa[f"solarwm__{path}__tilt_req"], float)
        rsc = _reader_score(frames.get(cid, {}), lean, tilt)
        pose_path = T12_POSES / f"poses_fov{pose_fov_dir}" / "solarwm" / tag / f"{cid}.npz"
        csc = _cam_score(pose_path, lean, tilt)
        rows.append({
            "set_id": "T12", "clip_set": tag, "clip_id": cid, "path": path,
            "family": fam.get(path, ""),
            "reader_gain": _num(rsc.get("gain")),
            "reader_roll_gain": _num(rsc.get("roll_gain")),
            "reader_eligible": bool(rsc.get("eligible", False)),
            "cam_gain": _num(csc.get("gain")),
            "cam_roll_gain": _num(csc.get("roll_gain")),
            "cam_score_eligible": bool(csc.get("eligible", False)),
        })
    return rows


def _h04_clip_rows() -> list[dict]:
    return [r for r in csv.DictReader(open(H04_CLIPS)) if r.get("arm") == "A_flatness"]


def _h04_rows(clips: list[dict], reader_frames: dict, pose_fov_dir: str,
              hp: np.ndarray) -> list[dict]:
    rows = []
    for c in clips:
        clip = c["clip"]
        token = h04_token(c["path"])
        lean = np.asarray(hp[f"{token}__lean_req_w037"], float)
        tilt = np.asarray(hp[f"{token}__tilt_req_w037"], float)
        rsc = _reader_score(reader_frames.get(clip, {}), lean, tilt)
        pose_path = H04_POSES / pose_fov_dir / f"{clip}.npz"
        csc = _cam_score(pose_path, lean, tilt)
        rows.append({
            "set_id": "H04_correct", "clip_set": "H04_A_flatness", "clip_id": clip,
            "path": token, "family": "",
            "reader_gain": _num(rsc.get("gain")),
            "reader_roll_gain": _num(rsc.get("roll_gain")),
            "reader_eligible": bool(rsc.get("eligible", False)),
            "cam_gain": _num(csc.get("gain")),
            "cam_roll_gain": _num(csc.get("roll_gain")),
            "cam_score_eligible": bool(csc.get("eligible", False)),
        })
    return rows


def _h04_new_dir(fov_deg: float) -> Path | None:
    name = f"fov{float(fov_deg):g}"
    cands = [
        ROOT / "results/t12/depicted_h04" / name,
        ROOT / "results/h04/depicted_h04" / name,
        ROOT / "results/h04/depicted_h04_reader" / name,
        ROOT / "results/t12/depicted" / f"depicted_h04_{name}",
    ]
    for c in cands:
        if c.exists() and any(c.glob("*.jsonl")):
            return c
    for c in sorted((ROOT / "results").glob(f"**/depicted_h04/{name}")):
        if c.exists() and any(c.glob("*.jsonl")):
            return c
    return None


def median_ci(values, paths) -> dict:
    v = np.asarray(values, float)
    p = np.asarray(paths, dtype=object)
    ok = np.isfinite(v)
    v, p = v[ok], p[ok]
    if len(v) == 0:
        return {"n": 0, "n_paths": 0, "median": float("nan"),
                "lo": float("nan"), "hi": float("nan")}
    med, lo, hi, npaths = interval(v, p)
    return {"n": int(len(v)), "n_paths": int(npaths), "median": float(med),
            "lo": float(lo), "hi": float(hi)}


def metric_stats(rows: list[dict], measure: str) -> dict:
    """agreement/difference/band counts for combined or roll gains."""
    if measure == "combined":
        rk, ck = "reader_gain", "cam_gain"
    elif measure == "roll":
        rk, ck = "reader_roll_gain", "cam_roll_gain"
    else:
        raise ValueError(measure)
    sub = [r for r in rows if np.isfinite(_num(r.get(rk))) and np.isfinite(_num(r.get(ck)))]
    if not sub:
        return {"measure": measure, "n_clips": 0, "n_paths": 0,
                "median_reader": float("nan"), "reader_lo": float("nan"),
                "reader_hi": float("nan"), "median_camera": float("nan"),
                "camera_lo": float("nan"), "camera_hi": float("nan"),
                "median_diff_signed": float("nan"), "median_abs_diff": float("nan"),
                "spearman": float("nan"), "agreement_pass": False,
                "reader_inside_0.5_1.5": 0, "camera_inside_0.5_1.5": 0,
                "both_inside_0.5_1.5": 0}
    rg = np.array([_num(r[rk]) for r in sub], float)
    cg = np.array([_num(r[ck]) for r in sub], float)
    paths = [str(r["path"]) for r in sub]
    rci = median_ci(rg, paths)
    cci = median_ci(cg, paths)
    diff = float(rci["median"] - cci["median"])
    rho = float("nan")
    if len(rg) >= 2 and np.std(rg) > 0 and np.std(cg) > 0:
        rho = float(spearmanr(rg, cg).statistic)
    r_in = int(np.sum((rg >= BAND_LO) & (rg <= BAND_HI)))
    c_in = int(np.sum((cg >= BAND_LO) & (cg <= BAND_HI)))
    b_in = int(np.sum((rg >= BAND_LO) & (rg <= BAND_HI)
                      & (cg >= BAND_LO) & (cg <= BAND_HI)))
    return {
        "measure": measure, "n_clips": len(sub), "n_paths": len(set(paths)),
        "median_reader": rci["median"], "reader_lo": rci["lo"], "reader_hi": rci["hi"],
        "median_camera": cci["median"], "camera_lo": cci["lo"], "camera_hi": cci["hi"],
        "median_diff_signed": diff, "median_abs_diff": abs(diff),
        "spearman": rho,
        "agreement_pass": bool(abs(diff) <= MEDIAN_DIFF_MAX and np.isfinite(rho)
                               and rho >= RHO_MIN),
        "reader_inside_0.5_1.5": r_in, "camera_inside_0.5_1.5": c_in,
        "both_inside_0.5_1.5": b_in,
    }


def population_stats(rows: list[dict]) -> dict:
    common = [r for r in rows if r["reader_eligible"] and r["cam_score_eligible"]]
    return {
        "n_delivered": len(rows),
        "n_common_eligible": len(common),
        "common_eligible": {
            "combined": metric_stats(common, "combined"),
            "roll": metric_stats(common, "roll"),
        },
        "all_finite": {
            "combined": metric_stats(rows, "combined"),
            "roll": metric_stats(rows, "roll"),
        },
    }


def paired_path_difference(cur_rows: list[dict], ref_rows: list[dict],
                           measure: str) -> dict:
    if measure == "combined":
        rk, ck = "reader_gain", "cam_gain"
    else:
        rk, ck = "reader_roll_gain", "cam_roll_gain"
    cur = {r["path"]: r for r in cur_rows}
    ref = {r["path"]: r for r in ref_rows}
    paths = sorted(set(cur) & set(ref))
    rows = []
    for p in paths:
        cr, rr = _num(cur[p].get(rk)), _num(ref[p].get(rk))
        cc, rc = _num(cur[p].get(ck)), _num(ref[p].get(ck))
        rows.append({
            "path": p, "measure": measure,
            "cur_reader": cr, "ref_reader": rr,
            "reader_diff": cr - rr if np.isfinite(cr) and np.isfinite(rr) else float("nan"),
            "cur_camera": cc, "ref_camera": rc,
            "camera_diff": cc - rc if np.isfinite(cc) and np.isfinite(rc) else float("nan"),
        })
    rd = median_ci([r["reader_diff"] for r in rows], [r["path"] for r in rows])
    cd = median_ci([r["camera_diff"] for r in rows], [r["path"] for r in rows])
    return {
        "measure": measure, "n_paths": len(rows),
        "reader_diff_median": rd["median"], "reader_diff_lo": rd["lo"],
        "reader_diff_hi": rd["hi"],
        "camera_diff_median": cd["median"], "camera_diff_lo": cd["lo"],
        "camera_diff_hi": cd["hi"],
        "n_reader_positive": sum(1 for r in rows if np.isfinite(r["reader_diff"])
                                 and r["reader_diff"] > 0),
        "n_camera_positive": sum(1 for r in rows if np.isfinite(r["camera_diff"])
                                 and r["camera_diff"] > 0),
        "paths": rows,
    }


def loader_extra_folder_check(all_rows: list[dict]) -> dict:
    """Confirm the extra cur fov58.11 depicted folder does not enter the 90 deg selection."""
    extra = sorted(T12_DEPICTED.glob("solarwm_t12f_cur_s42_fov58.11_s*"))
    rows_with = ts.reader_frames_by_clip(all_rows, "solarwm", "t12f_cur_s42", 90.0)
    only90_rows = []
    for d in sorted(T12_DEPICTED.glob("solarwm_t12f_cur_s42_fov90_s*")):
        only90_rows.extend(ts.load_depicted(d))
    rows_only90 = ts.reader_frames_by_clip(only90_rows, "solarwm", "t12f_cur_s42", 90.0)
    same = rows_with == rows_only90
    extra_rows = sum(1 for d in extra for f in d.glob("*.jsonl")
                     for line in f.read_text().splitlines() if line.strip())
    return {
        "extra_folders": [str(p.relative_to(ROOT)) for p in extra],
        "extra_folder_rows": int(extra_rows),
        "n_clips_90_selected": len(rows_with),
        "same_as_fov90_only": bool(same),
        "note": "t12_score.reader_frames_by_clip filters fov_deg; extra fov58.11 rows must "
                "not change the 90 deg selection for t12f_cur_s42.",
    }


def main() -> int:
    pa, env, fam = ts.load_paths()
    hp = np.load(H04_PATHS, allow_pickle=True)
    t12_rows_all = ts.load_depicted(T12_DEPICTED)
    h04_clips = _h04_clip_rows()
    h04_clip_set = {c["clip"] for c in h04_clips}
    old_h04_frames = _load_jsonl_frames([H04_OLD_DEPICTED], clip_filter=h04_clip_set)
    new_h04_dir = _h04_new_dir(58.11)
    new_h04_frames = _load_jsonl_frames(
        sorted(new_h04_dir.glob("*.jsonl")) if new_h04_dir else [], clip_filter=h04_clip_set,
        fov_deg=58.11)

    cond_rows: dict[str, list[dict]] = {}
    condition_meta = {}
    for cfg in CONDITIONS:
        cid = cfg["id"]
        if cfg["set"] == "T12":
            frames = _t12_reader_frames(t12_rows_all, cfg["clip_set"], cfg["reader_fov"])
            rows = _t12_rows(cfg["clip_set"], cfg["pose_fov_dir"], pa, env, frames, fam)
        else:
            frames = old_h04_frames if abs(cfg["reader_fov"] - 90.0) < 0.05 else new_h04_frames
            rows = _h04_rows(h04_clips, frames, cfg["pose_fov_dir"], hp)
        cond_rows[cid] = rows
        condition_meta[cid] = {**cfg, "n_rows": len(rows),
                               "n_reader_frames_clips": len(frames)}
    # s_20 subsets use the same scored rows, filtered by path token
    for cfg in CONDITIONS:
        cid = cfg["id"]
        cond_rows[cid + "__s20"] = [r for r in cond_rows[cid] if r["path"] == "s_20"]

    conditions = {}
    summary_table = []
    for cfg in CONDITIONS:
        cid = cfg["id"]
        st = population_stats(cond_rows[cid])
        s20 = population_stats(cond_rows[cid + "__s20"])
        conditions[cid] = {**condition_meta[cid], **st,
                           "s20": {"n_clips": s20["n_delivered"],
                                   "combined": s20["common_eligible"]["combined"],
                                   "roll": s20["common_eligible"]["roll"]}}
        for pop_name in ("common_eligible", "all_finite"):
            for measure in ("combined", "roll"):
                m = st[pop_name][measure]
                summary_table.append({
                    "post_hoc": True, "row_type": "summary",
                    "condition": cid, "set": cfg["set"], "clip_set": cfg["clip_set"],
                    "view": cfg["view"], "reader_fov": cfg["reader_fov"],
                    "camera_fov": cfg["camera_fov"], "population": pop_name,
                    "measure": measure, "subset": "all",
                    "n_clips": m["n_clips"], "n_paths": m["n_paths"],
                    "median_reader": m["median_reader"],
                    "reader_lo": m["reader_lo"], "reader_hi": m["reader_hi"],
                    "median_camera": m["median_camera"],
                    "camera_lo": m["camera_lo"], "camera_hi": m["camera_hi"],
                    "median_abs_diff": m["median_abs_diff"],
                    "spearman": m["spearman"], "agreement_pass": m["agreement_pass"],
                    "reader_inside_0.5_1.5": m["reader_inside_0.5_1.5"],
                    "camera_inside_0.5_1.5": m["camera_inside_0.5_1.5"],
                    "both_inside_0.5_1.5": m["both_inside_0.5_1.5"],
                    "path": "", "cur_reader": "", "ref_reader": "", "reader_diff": "",
                    "cur_camera": "", "ref_camera": "", "camera_diff": "",
                })
        for measure in ("combined", "roll"):
            m = s20["common_eligible"][measure]
            summary_table.append({
                "post_hoc": True, "row_type": "s_20",
                "condition": cid, "set": cfg["set"], "clip_set": cfg["clip_set"],
                "view": cfg["view"], "reader_fov": cfg["reader_fov"],
                "camera_fov": cfg["camera_fov"], "population": "common_eligible",
                "measure": measure, "subset": "s_20",
                "n_clips": m["n_clips"], "n_paths": m["n_paths"],
                "median_reader": m["median_reader"],
                "reader_lo": m["reader_lo"], "reader_hi": m["reader_hi"],
                "median_camera": m["median_camera"],
                "camera_lo": m["camera_lo"], "camera_hi": m["camera_hi"],
                "median_abs_diff": m["median_abs_diff"],
                "spearman": m["spearman"], "agreement_pass": m["agreement_pass"],
                "reader_inside_0.5_1.5": m["reader_inside_0.5_1.5"],
                "camera_inside_0.5_1.5": m["camera_inside_0.5_1.5"],
                "both_inside_0.5_1.5": m["both_inside_0.5_1.5"],
                "path": "", "cur_reader": "", "ref_reader": "", "reader_diff": "",
                "cur_camera": "", "ref_camera": "", "camera_diff": "",
            })

    ref_rows = cond_rows["c_own_reference"]
    paired = {}
    for label, cur_id in (("picture_focal", "a1_cur_picture"),
                          ("own_focal", "a2_cur_own")):
        paired[label] = {}
        for measure in ("combined", "roll"):
            p = paired_path_difference(cond_rows[cur_id], ref_rows, measure)
            paired[label][measure] = p
            for r in p["paths"]:
                summary_table.append({
                    "post_hoc": True, "row_type": "paired_path",
                    "condition": f"{cur_id}_minus_c_own_reference", "set": "T12",
                    "clip_set": "t12f_cur_s42", "view": label,
                    "reader_fov": 90.0 if label == "picture_focal" else 58.11,
                    "camera_fov": 121.89 if label == "picture_focal" else 90.0,
                    "population": "common_eligible", "measure": measure,
                    "subset": "paired_path",
                    "n_clips": 1, "n_paths": 1,
                    "median_reader": "", "reader_lo": "", "reader_hi": "",
                    "median_camera": "", "camera_lo": "", "camera_hi": "",
                    "median_abs_diff": "", "spearman": "", "agreement_pass": "",
                    "reader_inside_0.5_1.5": "", "camera_inside_0.5_1.5": "",
                    "both_inside_0.5_1.5": "",
                    "path": r["path"],
                    "cur_reader": r["cur_reader"], "ref_reader": r["ref_reader"],
                    "reader_diff": r["reader_diff"],
                    "cur_camera": r["cur_camera"], "ref_camera": r["ref_camera"],
                    "camera_diff": r["camera_diff"],
                })

    loader_check = loader_extra_folder_check(t12_rows_all)
    obj = {
        "post_hoc": True,
        "never_changes_step5_count": True,
        "note": "Focal check for Step 6 case C cause 1 (SolarWM only); post hoc; does not "
                "alter Step 5's own-mistake count or the registered agreement test.",
        "limits": {"median_abs_diff_max": MEDIAN_DIFF_MAX, "spearman_min": RHO_MIN,
                   "gain_band": [BAND_LO, BAND_HI]},
        "populations": {
            "common_eligible": "reader score eligible AND picture-focal camera score eligible "
                               "(same as T12 agreement common eligibility); stills not "
                               "separately removed here",
            "all_finite": "all delivered clips with finite reader and camera gains",
        },
        "sources": {
            "t12_paths": "results/t12/paths.npz",
            "t12_depicted": str(T12_DEPICTED.relative_to(ROOT)),
            "h04_clips": "results/n04/clips.csv (arm A_flatness, 78 clips)",
            "h04_old_depicted": "results/h04/depicted_main/depicted.jsonl (old 90 deg view)",
            "h04_new_fov58_dir": str(new_h04_dir.relative_to(ROOT)) if new_h04_dir else None,
            "h04_paths": "results/h04/paths/paths.npz",
        },
        "definitions": {
            "reader_gain": "t3_common.score(lean_req, depicted shown lean, tilt_req).gain",
            "camera_gain": "t3_common.score(lean_req, propagated camera lean, tilt_req).gain",
            "roll": "the roll axis component (score roll_gain) separately",
            "path_bootstrap": "median over clips with 95% path-cluster bootstrap interval "
                              "(5,000 resamples, seed 1)",
            "agreement": "abs(median reader - median camera) and Spearman rank correlation "
                         "over finite paired clips; pass = diff <= 0.15 and rho >= 0.5",
            "inside_band": "number of clips with gain in [0.5, 1.5] inclusive",
            "paired_difference": "cur minus reference (t12f_own_s42 matching view) per path, "
                                 "separately for picture-focal and own-focal current views",
        },
        "conditions": conditions,
        "paired_difference_cur_minus_ref": paired,
        "loader_check_extra_folder": loader_check,
        "summary_table": summary_table,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(obj, indent=1, default=float))

    cols = list(summary_table[0].keys()) if summary_table else []
    with open(OUT_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for row in summary_table:
            w.writerow({k: row.get(k, "") for k in cols})

    brief = {cid: {k: conditions[cid]["common_eligible"]["combined"][k]
                   for k in ("n_clips", "median_reader", "median_camera",
                             "median_abs_diff", "spearman", "agreement_pass",
                             "reader_inside_0.5_1.5", "camera_inside_0.5_1.5")}
             for cid in conditions}
    print(json.dumps({"conditions_common_eligible_combined": brief,
                      "paired_summary": {
                          v: {m: {k: paired[v][m][k] for k in (
                              "n_paths", "reader_diff_median", "camera_diff_median")}
                              for m in ("combined", "roll")}
                          for v in paired},
                      "loader_check_extra_folder": loader_check,
                      "h04_new_fov58_dir": obj["sources"]["h04_new_fov58_dir"]},
                     indent=1, default=float))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
