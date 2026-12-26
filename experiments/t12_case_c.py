"""T12 Step 6, case C: why do SANA-WM's two methods not agree?

POST HOC. This script never changes Step 5's own-mistake count.
Reads results/t12/full_clips.csv, data/t12 poses/paths and results/t12/depicted.
Writes results/t12/case_c.json and results/t12/case_c.csv.

The registered agreement population is common eligible clips (reader score eligible and
picture-focal camera-motion score eligible), with still pictures left out; braking clips
stay in the primary population. The without-braking rows are a sensitivity.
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

import experiments.t10_own_mistakes as t10  # noqa: E402
import experiments.t12_score as ts  # noqa: E402
from experiments.t3_common import score  # noqa: E402
from experiments.t3_second_method import R_CB, load_pose, propagated  # noqa: E402
from src.verdict.lean import depicted_lean_from_gravity  # noqa: E402

FULL_CLIPS = ROOT / "results/t12/full_clips.csv"
FULL_AGREEMENT = ROOT / "results/t12/full_agreement.json"
OUT_JSON = ROOT / "results/t12/case_c.json"
OUT_CSV = ROOT / "results/t12/case_c.csv"
MEDIAN_DIFF_MAX = 0.15
SPEARMAN_MIN = 0.5
N_BOOT = 5000
SEED = 1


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


def load_clips(path: Path = FULL_CLIPS) -> list[dict]:
    return list(csv.DictReader(open(path)))


def is_common_eligible(r: dict) -> bool:
    return bool(_bool(r.get("reader_eligible")) and _bool(r.get("cam_score_eligible")))


def primary_population(rows: list[dict], model: str) -> list[dict]:
    """Common eligible clips, still pictures left out, braking included."""
    return [r for r in rows
            if r.get("model") == model and is_common_eligible(r)
            and not _bool(r.get("still"))]


def all_common_population(rows: list[dict], model: str) -> list[dict]:
    return [r for r in rows if r.get("model") == model and is_common_eligible(r)]


def _finite_pairs(rows: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    rg, cg = [], []
    for r in rows:
        a, b = _num(r.get("reader_gain")), _num(r.get("cam_gain"))
        if np.isfinite(a) and np.isfinite(b):
            rg.append(a)
            cg.append(b)
    return np.asarray(rg, float), np.asarray(cg, float)


def spread_stats(v: np.ndarray) -> dict:
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    if len(v) == 0:
        return {"n": 0, "min": float("nan"), "p10": float("nan"),
                "q1": float("nan"), "median": float("nan"), "q3": float("nan"),
                "p90": float("nan"), "max": float("nan"), "sd": float("nan"),
                "iqr": float("nan"), "range": float("nan")}
    return {
        "n": int(len(v)),
        "min": float(np.min(v)),
        "p10": float(np.percentile(v, 10)),
        "q1": float(np.percentile(v, 25)),
        "median": float(np.median(v)),
        "q3": float(np.percentile(v, 75)),
        "p90": float(np.percentile(v, 90)),
        "max": float(np.max(v)),
        "sd": float(np.std(v, ddof=1)) if len(v) > 1 else 0.0,
        "iqr": float(np.percentile(v, 75) - np.percentile(v, 25)),
        "range": float(np.max(v) - np.min(v)),
    }


def path_bootstrap(rows: list[dict], n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    """Path-cluster bootstrap 95 % interval for the Spearman rank correlation."""
    by: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for r in rows:
        a, b = _num(r.get("reader_gain")), _num(r.get("cam_gain"))
        if np.isfinite(a) and np.isfinite(b):
            by[str(r.get("path", ""))].append((a, b))
    paths = sorted(by)
    if len(paths) < 2:
        return {"n_paths": len(paths), "n_boot": 0, "median": float("nan"),
                "lo": float("nan"), "hi": float("nan"),
                "contains_0.5": False}
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        pick = rng.choice(paths, size=len(paths), replace=True)
        rg, cg = [], []
        for p in pick:
            for a, b in by[p]:
                rg.append(a)
                cg.append(b)
        if len(rg) >= 2 and np.std(rg) > 0 and np.std(cg) > 0:
            rho = float(spearmanr(rg, cg).statistic)
            if np.isfinite(rho):
                vals.append(rho)
    if not vals:
        return {"n_paths": len(paths), "n_boot": 0, "median": float("nan"),
                "lo": float("nan"), "hi": float("nan"),
                "contains_0.5": False}
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return {
        "n_paths": len(paths), "n_boot": int(len(vals)),
        "median": float(np.median(vals)), "lo": float(lo), "hi": float(hi),
        "contains_0.5": bool(lo <= 0.5 <= hi),
    }


def agreement_stats(rows: list[dict], bootstrap: bool = True) -> dict:
    """Medians, median absolute difference, Spearman rank, spread and optional bootstrap."""
    rg, cg = _finite_pairs(rows)
    n = len(rg)
    if n == 0:
        return {"n_clips": 0, "n_paths": 0, "median_reader": float("nan"),
                "median_cam": float("nan"), "median_abs_diff": float("nan"),
                "spearman": float("nan"), "passed": False,
                "spread_reader": spread_stats(rg), "spread_cam": spread_stats(cg),
                "path_bootstrap": path_bootstrap(rows) if bootstrap else None}
    med_r, med_c = float(np.median(rg)), float(np.median(cg))
    diff = abs(med_r - med_c)
    rho = float("nan")
    if n >= 2 and np.std(rg) > 0 and np.std(cg) > 0:
        rho = float(spearmanr(rg, cg).statistic)
    out = {
        "n_clips": int(n),
        "n_paths": int(len({str(r.get("path", "")) for r in rows})),
        "median_reader": med_r, "median_cam": med_c,
        "median_abs_diff": float(diff), "spearman": rho,
        "passed": bool(np.isfinite(diff) and diff <= MEDIAN_DIFF_MAX
                       and np.isfinite(rho) and rho >= SPEARMAN_MIN),
        "spread_reader": spread_stats(rg), "spread_cam": spread_stats(cg),
    }
    if bootstrap:
        out["path_bootstrap"] = path_bootstrap(rows)
    return out


def leave_one_path_out(rows: list[dict]) -> dict:
    """Drop one base path at a time; rank by absolute Spearman movement."""
    base = agreement_stats(rows, bootstrap=False)
    paths = sorted({str(r.get("path", "")) for r in rows})
    out = []
    for p in paths:
        sub = [r for r in rows if str(r.get("path", "")) != p]
        a = agreement_stats(sub, bootstrap=False)
        out.append({
            "path": p, "n_excluded": len(rows) - len(sub), "n_remaining": len(sub),
            "median_reader": a["median_reader"], "median_cam": a["median_cam"],
            "median_abs_diff": a["median_abs_diff"], "spearman": a["spearman"],
            "delta_spearman": a["spearman"] - base["spearman"],
            "delta_median_abs_diff": a["median_abs_diff"] - base["median_abs_diff"],
            "passed": a["passed"],
        })
    ordered = sorted(out, key=lambda z: (-abs(z["delta_spearman"]), z["path"]))
    passing = sorted([z for z in out if z["passed"]],
                     key=lambda z: (-z["spearman"], z["path"]))
    return {
        "base": base,
        "rows": ordered,
        "top_movers": ordered[:10],
        "paths_that_bring_inside": passing,
        "n_paths_that_bring_inside": len(passing),
    }


def build_reader_cache(reader_rows: list[dict]) -> dict:
    """Index depicted gravity vectors and raw uncertainties by model/tag/clip/fov."""
    cache: dict[tuple, dict] = {}
    for r in reader_rows:
        if _num(r.get("frame_std", 1.0)) <= 0:
            continue
        fov = r.get("fov_deg", r.get("_path_fov"))
        fov_key = round(float(fov), 2) if fov is not None else None
        key = (r.get("model"), r.get("tag"), str(r.get("clip_id")), fov_key)
        d = cache.setdefault(key, {"frames": {}, "roll": [], "pitch": []})
        idx = int(Path(str(r.get("frame", "0"))).stem)
        d["frames"][idx] = r.get("gravity_up_cam")
        rr, pp = _num(r.get("roll_uncertainty_raw")), _num(r.get("pitch_uncertainty_raw"))
        if np.isfinite(rr):
            d["roll"].append(rr)
        if np.isfinite(pp):
            d["pitch"].append(pp)
    return cache


def reader_clip_info(cache: dict, model: str, tag: str, clip_id: str,
                     reader_fov: float) -> tuple[dict, float, float]:
    key = (model, tag, str(clip_id), round(float(reader_fov), 2))
    d = cache.get(key)
    if d is None:
        return {}, float("nan"), float("nan")
    roll = float(np.median(d["roll"])) if d["roll"] else float("nan")
    pitch = float(np.median(d["pitch"])) if d["pitch"] else float("nan")
    return d["frames"], roll, pitch


def heading_error_series(R_est: np.ndarray, R_cmd: np.ndarray, speed: np.ndarray,
                         t: np.ndarray | None = None) -> dict:
    """Heading error over time: first/second half medians and linear slope (deg/s).

    Same yaw convention as configs/t10_own_mistakes_prereg.yaml: world yaw of the camera
    optical axis after resetting R_est to first-frame identity, moving frames only
    (commanded horizontal speed >= 0.2 m/s), median offset removed.
    """
    R_est = np.asarray(R_est, float)
    R_cmd = np.asarray(R_cmd, float)
    speed = np.asarray(speed, float).reshape(-1)
    n = min(len(R_est), len(R_cmd), len(speed))
    nan = float("nan")
    if n < 2:
        return {"heading_err_deg": nan, "first_half_err_deg": nan,
                "second_half_err_deg": nan, "delta_err_deg": nan,
                "slope_deg_per_s": nan, "n_moving": 0}
    R_world = np.einsum("ij,njk->nik", R_cmd[0], R_est[:n])
    yaw_cmd = np.degrees(np.unwrap(np.arctan2(R_cmd[:n, 1, 2], R_cmd[:n, 0, 2])))
    yaw_shown = np.degrees(np.unwrap(np.arctan2(R_world[:, 1, 2], R_world[:, 0, 2])))
    keep = (np.isfinite(yaw_cmd) & np.isfinite(yaw_shown)
            & np.isfinite(speed[:n]) & (speed[:n] >= 0.2))
    if not keep.any():
        return {"heading_err_deg": nan, "first_half_err_deg": nan,
                "second_half_err_deg": nan, "delta_err_deg": nan,
                "slope_deg_per_s": nan, "n_moving": 0}
    diff = yaw_shown - yaw_cmd
    offset = float(np.median(diff[keep]))
    err = np.abs(diff - offset)
    split = n // 2
    first = keep & (np.arange(n) < split)
    second = keep & (np.arange(n) >= split)
    first_err = float(np.median(err[first])) if first.any() else nan
    second_err = float(np.median(err[second])) if second.any() else nan
    if t is None:
        tt = np.arange(n, dtype=float)
    else:
        tt = np.asarray(t, float)[:n]
    slope = nan
    if keep.sum() >= 2 and np.isfinite(tt[keep]).all() and np.ptp(tt[keep]) > 0:
        slope = float(np.polyfit(tt[keep], err[keep], 1)[0])
    return {
        "heading_err_deg": float(np.median(err[keep])),
        "first_half_err_deg": first_err,
        "second_half_err_deg": second_err,
        "delta_err_deg": (second_err - first_err) if (
            np.isfinite(first_err) and np.isfinite(second_err)) else nan,
        "slope_deg_per_s": slope,
        "n_moving": int(keep.sum()),
    }


def compute_geometry_and_halves(rows: list[dict], pa: np.ndarray, reader_cache: dict) -> dict:
    """Per-clip half gains, heading error, and raw reader uncertainty for common clips."""
    out = {}
    for r in rows:
        model, tag, clip_id, path = r["model"], r["tag"], r["clip_id"], r["path"]
        group = r["group"]
        cfg = ts.GROUP_CFG[group]
        g = ts._geometry(pa, path)
        frames, roll_u, pitch_u = reader_clip_info(
            reader_cache, model, tag, clip_id, float(r.get("reader_fov_deg", cfg["reader_fov"])))
        ix = sorted(frames)
        y = np.full((max(ix) + 1, 2), np.nan) if ix else np.empty((0, 2))
        if ix:
            y[ix] = depicted_lean_from_gravity(
                np.array([frames[i] for i in ix], float), R_CB)
        pose = ts.find_pose(ts.DEFAULT_POSES, group, model, tag,
                            float(r.get("picture_fov", cfg["picture_fov"])), clip_id)
        pose = load_pose(pose) if pose is not None else None
        rec = {
            "reader_first_half_gain": float("nan"), "cam_first_half_gain": float("nan"),
            "reader_second_half_gain": float("nan"), "cam_second_half_gain": float("nan"),
            "heading_err_deg": float("nan"), "heading_err_first_half_deg": float("nan"),
            "heading_err_second_half_deg": float("nan"), "heading_err_delta_deg": float("nan"),
            "heading_err_slope_deg_per_s": float("nan"), "n_heading_moving": 0,
            "roll_uncertainty_raw": roll_u, "pitch_uncertainty_raw": pitch_u,
        }
        if pose is not None:
            ycam, _ = propagated(pose["R"])
            n = min(len(g["lr"]), len(y), len(ycam), len(pose["R"]))
            split = n // 2
            for label, sl in (("first", slice(0, split)), ("second", slice(split, n))):
                if n == 0:
                    continue
                rg = score(g["lr"][sl], y[sl], g["tilt"][sl]).get("gain", float("nan"))
                cg = score(g["lr"][sl], ycam[sl], g["tilt"][sl]).get("gain", float("nan"))
                rec[f"reader_{label}_half_gain"] = _num(rg)
                rec[f"cam_{label}_half_gain"] = _num(cg)
            t = pose.get("t")
            hg = heading_error_series(pose["R"][:n], g["R_cmd"][:n],
                                      g["speed"][:n], t[:n] if t is not None else None)
            rec.update({
                "heading_err_deg": hg["heading_err_deg"],
                "heading_err_first_half_deg": hg["first_half_err_deg"],
                "heading_err_second_half_deg": hg["second_half_err_deg"],
                "heading_err_delta_deg": hg["delta_err_deg"],
                "heading_err_slope_deg_per_s": hg["slope_deg_per_s"],
                "n_heading_moving": hg["n_moving"],
            })
        out[(tag, clip_id)] = rec
    return out


def half_agreement(rows: list[dict], recs: dict, half: str) -> dict:
    synth = []
    for r in rows:
        x = recs.get((r["tag"], r["clip_id"]), {})
        synth.append({**r,
                      "reader_gain": x.get(f"reader_{half}_half_gain", float("nan")),
                      "cam_gain": x.get(f"cam_{half}_half_gain", float("nan"))})
    return agreement_stats(synth, bootstrap=False)


def heading_growth_summary(rows: list[dict], recs: dict) -> dict:
    xs = [recs.get((r["tag"], r["clip_id"]), {}) for r in rows]
    def med(k):
        v = [_num(x.get(k)) for x in xs if np.isfinite(_num(x.get(k)))]
        return float(np.median(v)) if v else float("nan")
    deltas = [_num(x.get("heading_err_delta_deg")) for x in xs]
    deltas = [d for d in deltas if np.isfinite(d)]
    return {
        "n_clips": len(xs),
        "heading_err_deg_median": med("heading_err_deg"),
        "first_half_err_deg_median": med("heading_err_first_half_deg"),
        "second_half_err_deg_median": med("heading_err_second_half_deg"),
        "delta_err_deg_median": med("heading_err_delta_deg"),
        "slope_deg_per_s_median": med("heading_err_slope_deg_per_s"),
        "n_positive_delta": sum(1 for d in deltas if d > 0),
        "n_finite_delta": len(deltas),
        "n_positive_slope": sum(1 for x in xs
                                if np.isfinite(_num(x.get("heading_err_slope_deg_per_s")))
                                and _num(x.get("heading_err_slope_deg_per_s")) > 0),
    }


def uncertainty_summary(rows: list[dict], recs: dict) -> dict:
    item = []
    rolls, pitches, absd, signed = [], [], [], []
    for r in rows:
        x = recs.get((r["tag"], r["clip_id"]), {})
        rg, cg = _num(r.get("reader_gain")), _num(r.get("cam_gain"))
        roll = _num(x.get("roll_uncertainty_raw"))
        pitch = _num(x.get("pitch_uncertainty_raw"))
        diff_signed = rg - cg
        diff_abs = abs(diff_signed)
        if np.isfinite(roll):
            rolls.append(roll)
        if np.isfinite(pitch):
            pitches.append(pitch)
        if np.isfinite(diff_abs):
            absd.append(diff_abs)
        if np.isfinite(diff_signed):
            signed.append(diff_signed)
        item.append({
            "model": r["model"], "tag": r["tag"], "clip_id": r["clip_id"],
            "path": r["path"], "reader_gain": rg, "cam_gain": cg,
            "gain_diff_signed": diff_signed, "gain_diff_abs": diff_abs,
            "roll_uncertainty_raw": roll, "pitch_uncertainty_raw": pitch,
        })
    def rho(a, b):
        a, b = np.asarray(a, float), np.asarray(b, float)
        if len(a) < 2 or np.std(a) == 0 or np.std(b) == 0:
            return float("nan")
        return float(spearmanr(a, b).statistic)
    return {
        "n_clips": len(item),
        "roll_uncertainty_raw_median": float(np.median(rolls)) if rolls else float("nan"),
        "pitch_uncertainty_raw_median": float(np.median(pitches)) if pitches else float("nan"),
        "roll_uncertainty_raw_spread": spread_stats(np.asarray(rolls, float)),
        "pitch_uncertainty_raw_spread": spread_stats(np.asarray(pitches, float)),
        "spearman_roll_vs_abs_gain_diff": rho(rolls, absd),
        "spearman_pitch_vs_abs_gain_diff": rho(pitches, absd),
        "spearman_roll_vs_signed_gain_diff": rho(rolls, signed),
        "spearman_pitch_vs_signed_gain_diff": rho(pitches, signed),
        "per_clip": item,
    }


def _summary_flat(model: str, cause: str, analysis: str, variant: str, a: dict,
                  note: str = "", extra: dict | None = None) -> dict:
    row = {
        "model": model, "cause": cause, "analysis": analysis, "variant": variant,
        "n_clips": a.get("n_clips", ""),
        "median_reader": a.get("median_reader", ""),
        "median_cam": a.get("median_cam", ""),
        "median_abs_diff": a.get("median_abs_diff", ""),
        "spearman": a.get("spearman", ""),
        "passed": a.get("passed", ""),
        "reader_sd": (a.get("spread_reader") or {}).get("sd", ""),
        "reader_iqr": (a.get("spread_reader") or {}).get("iqr", ""),
        "cam_sd": (a.get("spread_cam") or {}).get("sd", ""),
        "cam_iqr": (a.get("spread_cam") or {}).get("iqr", ""),
        "path_bootstrap_lo": (a.get("path_bootstrap") or {}).get("lo", ""),
        "path_bootstrap_hi": (a.get("path_bootstrap") or {}).get("hi", ""),
        "uncertainty_roll_median": "",
        "uncertainty_pitch_median": "",
        "uncertainty_roll_spearman_absdiff": "",
        "uncertainty_pitch_spearman_absdiff": "",
        "note": note,
    }
    if extra:
        row.update(extra)
    return row


def main() -> int:
    clips = load_clips()
    pa, env, fam = ts.load_paths()
    depicted = ts.load_depicted(ts.DEFAULT_DEPICTED)
    reader_cache = build_reader_cache(depicted)
    common_rows = [r for r in clips if is_common_eligible(r)
                   and r.get("model") in ("sana", "solarwm")]
    recs = compute_geometry_and_halves(common_rows, pa, reader_cache)

    models = ["sana", "solarwm"]
    pops = {m: primary_population(clips, m) for m in models}
    all_common = {m: all_common_population(clips, m) for m in models}

    # ------------------------------------------------------------ baseline
    baseline = {}
    for m in models:
        primary = agreement_stats(pops[m], bootstrap=True)
        without_braking = agreement_stats(
            [r for r in pops[m] if not _bool(r.get("braking_path"))], bootstrap=True)
        with_stills = agreement_stats(all_common[m], bootstrap=True)
        baseline[m] = {
            "primary_stills_left_out_braking_included": primary,
            "without_braking_stills_left_out": without_braking,
            "with_stills": with_stills,
            "n_common_eligible": len(all_common[m]),
            "n_still_excluded": len(all_common[m]) - len(pops[m]),
            "n_braking_in_primary": sum(1 for r in pops[m] if _bool(r.get("braking_path"))),
        }
    # SolarWM sensitivity explicitly requested: drop fig8_10 and slalom_16 from seed 43
    removals = [("t12f_own_s43", "fig8_10"), ("t12f_own_s43", "slalom_16")]
    sw_sub = [r for r in pops["solarwm"]
              if not any(r.get("tag") == t and r.get("path") == p for t, p in removals)]
    removed_rows = [r for r in pops["solarwm"]
                    if any(r.get("tag") == t and r.get("path") == p for t, p in removals)]
    baseline["solarwm_without_two_clips_s43"] = {
        **agreement_stats(sw_sub, bootstrap=True),
        "removed": [{"tag": r["tag"], "path": r["path"], "clip_id": r["clip_id"],
                     "reader_gain": _num(r["reader_gain"]),
                     "cam_gain": _num(r["cam_gain"]), "slope": _num(r.get("slope"))}
                    for r in removed_rows],
        "note": "remove fig8_10 and slalom_16 from seed 43 (camera barely turned; slope near 0)",
    }

    table: list[dict] = []
    for m in models:
        a = baseline[m]["primary_stills_left_out_braking_included"]
        table.append(_summary_flat(m, "baseline", "primary", "stills_left_out", a))
        table.append(_summary_flat(
            m, "baseline", "sensitivity", "without_braking_stills_left_out",
            baseline[m]["without_braking_stills_left_out"],
            note="braking paths left out; sensitivity only, not the registered primary"))
    table.append(_summary_flat(
        "solarwm", "baseline", "sensitivity", "without_two_clips_s43",
        baseline["solarwm_without_two_clips_s43"],
        note="also drop fig8_10 and slalom_16 from seed 43 (camera barely turned)"))

    # ------------------------------------------------------------ cause 1: focal length
    c1 = {
        "order": 1, "id": "focal_length", "name": "Focal length",
        "sana": {
            "applies": False,
            "decision": "not applicable: SANA-WM is told the picture's own focal (352 px, "
                        "picture fov 122.38 deg); no focal rescore is called for",
            "focal_px": 352.0, "picture_fov_deg": 122.38, "reader_fov_deg": 90.0,
            "agreement": baseline["sana"]["primary_stills_left_out_braking_included"],
        },
        "solarwm": {
            "applies": True,
            "decision": "already at the matching picture: reader at 58.11 deg, camera at "
                        "the picture's own focal (90 deg, 432 px); passed",
            "focal_px": 432.0, "picture_fov_deg": 90.0, "reader_fov_deg": 58.11,
            "agreement": baseline["solarwm"]["primary_stills_left_out_braking_included"],
        },
        "explains_sana": False,
        "stop_here": False,
    }
    for m in models:
        a = baseline[m]["primary_stills_left_out_braking_included"]
        table.append(_summary_flat(m, "1_focal_length", "focal_length", "current_population",
                                   a, note="not a rescore; SANA focal already own 352 px"))

    # ------------------------------------------------------------ cause 2: camera drift
    c2 = {"order": 2, "id": "camera_drift", "name": "Camera drift",
          "per_model": {}}
    for m in models:
        rows = pops[m]
        a_first = half_agreement(rows, recs, "first")
        a_second = half_agreement(rows, recs, "second")
        # add bootstrap for the half rows too
        # build synthetic fractions and use path bootstrap via helper
        synth_first = [{**r, "reader_gain": recs.get((r["tag"], r["clip_id"]), {}).get(
            "reader_first_half_gain", float("nan")),
            "cam_gain": recs.get((r["tag"], r["clip_id"]), {}).get(
                "cam_first_half_gain", float("nan"))} for r in rows]
        synth_second = [{**r, "reader_gain": recs.get((r["tag"], r["clip_id"]), {}).get(
            "reader_second_half_gain", float("nan")),
            "cam_gain": recs.get((r["tag"], r["clip_id"]), {}).get(
                "cam_second_half_gain", float("nan"))} for r in rows]
        a_first["path_bootstrap"] = path_bootstrap(synth_first)
        a_second["path_bootstrap"] = path_bootstrap(synth_second)
        hg = heading_growth_summary(rows, recs)
        c2["per_model"][m] = {
            "first_half": a_first, "second_half": a_second,
            "heading_error_growth": hg,
            "explains": bool(a_first["passed"] or a_second["passed"]),
            "note": "own mean removed independently in each half; eligibility is from the "
                    "whole clip. Half split at frame 40 of 81 (first 0..39, second 40..80).",
        }
        for label, a in (("first_half", a_first), ("second_half", a_second)):
            table.append(_summary_flat(m, "2_camera_drift", label, "stills_left_out", a))
    c2["explains_sana"] = bool(c2["per_model"]["sana"]["explains"])
    c2["stop_here"] = bool(c2["explains_sana"])

    # ------------------------------------------------------------ cause 3: reader uncertainty
    c3 = {"order": 3, "id": "reader_uncertainty", "name": "Reader error by scene / uncertainty",
          "between_scene_test_possible": False,
          "scene_note": "T12 has one scene (S1) per model; a between-scene comparison cannot "
                        "be run. The reader's raw roll and pitch uncertainty per clip is "
                        "reported against the per-clip difference between the methods.",
          "per_model": {}}
    for m in models:
        u = uncertainty_summary(pops[m], recs)
        c3["per_model"][m] = u
        table.append({
            "model": m, "cause": "3_reader_uncertainty", "analysis": "uncertainty",
            "variant": "per_clip_summary", "n_clips": u["n_clips"],
            "median_reader": "", "median_cam": "", "median_abs_diff": "",
            "spearman": "", "passed": "", "reader_sd": "", "reader_iqr": "",
            "cam_sd": "", "cam_iqr": "", "path_bootstrap_lo": "", "path_bootstrap_hi": "",
            "uncertainty_roll_median": u["roll_uncertainty_raw_median"],
            "uncertainty_pitch_median": u["pitch_uncertainty_raw_median"],
            "uncertainty_roll_spearman_absdiff": u["spearman_roll_vs_abs_gain_diff"],
            "uncertainty_pitch_spearman_absdiff": u["spearman_pitch_vs_abs_gain_diff"],
            "note": "single scene; descriptive only; no limit test on uncertainty",
        })
    c3["explains_sana"] = False
    c3["stop_here"] = False

    # ------------------------------------------------------------ cause 4: a few clips
    c4 = {"order": 4, "id": "few_clips", "name": "A few clips",
          "per_model": {}}
    for m in models:
        rows = pops[m]
        loo = leave_one_path_out(rows)
        cond2_rows = [r for r in rows if _bool(r.get("cond2"))]
        cond2 = agreement_stats(cond2_rows, bootstrap=True)
        spread = {
            "reader": baseline[m]["primary_stills_left_out_braking_included"]["spread_reader"],
            "cam": baseline[m]["primary_stills_left_out_braking_included"]["spread_cam"],
        }
        boot = baseline[m]["primary_stills_left_out_braking_included"]["path_bootstrap"]
        c4["per_model"][m] = {
            "leave_one_path_out": loo,
            "only_cond2": cond2,
            "spread": spread,
            "path_bootstrap": boot,
            "explains": bool(loo["n_paths_that_bring_inside"] > 0),
            "note": "leave-one-path-out; only clips whose camera follows the turn (cond2); "
                    "spread of gains and path-bootstrap interval of the correlation.",
        }
        table.append(_summary_flat(
            m, "4_few_clips", "only_cond2", "cond2_true_stills_left_out", cond2))
        for z in loo["rows"]:
            a = {"n_clips": z["n_remaining"], "median_reader": z["median_reader"],
                 "median_cam": z["median_cam"], "median_abs_diff": z["median_abs_diff"],
                 "spearman": z["spearman"], "passed": z["passed"]}
            table.append(_summary_flat(
                m, "4_few_clips", "leave_one_path_out", f"without_{z['path']}", a,
                note=f"excluded {z['n_excluded']} clip(s); delta_rho={z['delta_spearman']:.6f}"))
    c4["explains_sana"] = bool(c4["per_model"]["sana"]["explains"])
    c4["stop_here"] = bool(c4["explains_sana"])

    causes = [c1, c2, c3, c4]
    first_explaining = next((c for c in causes if c["explains_sana"]), None)
    sana_passing = c4["per_model"]["sana"]["leave_one_path_out"]["paths_that_bring_inside"]
    primary_path = sana_passing[0]["path"] if sana_passing else None
    primary_obj = sana_passing[0] if sana_passing else None
    sc2 = c2["per_model"]["sana"]
    sc3 = c3["per_model"]["sana"]
    ruled_out = [
        "focal_length: SANA uses its own 352 px / 122.38 deg picture focal already",
        "camera_drift: neither half meets both limits "
        f"(first diff {sc2['first_half']['median_abs_diff']:.4f}, "
        f"rho {sc2['first_half']['spearman']:.4f}; "
        f"second diff {sc2['second_half']['median_abs_diff']:.4f}, "
        f"rho {sc2['second_half']['spearman']:.4f})",
        "reader_error_by_scene: single scene; uncertainty links are weak "
        f"(roll rho {sc3['spearman_roll_vs_abs_gain_diff']:.3f}, "
        f"pitch rho {sc3['spearman_pitch_vs_abs_gain_diff']:.3f} against |gain difference|)",
    ]
    if primary_obj is not None:
        explanation = (
            f"Leaving out one path brings SANA inside both limits; removing "
            f"{primary_path} ({primary_obj['n_excluded']} clip) gives "
            f"rho {primary_obj['spearman']:.4f} and median difference "
            f"{primary_obj['median_abs_diff']:.4f}. This is post hoc and never changes "
            "the Step 5 own-mistake count.")
    else:
        explanation = ("No single path removal brought SANA inside both limits; "
                       "this is post hoc.")
    sana_conclusion = {
        "post_hoc": True,
        "result": "a few clips" if first_explaining else "unexplained",
        "first_explaining_cause": first_explaining["id"] if first_explaining else None,
        "first_explaining_order": first_explaining["order"] if first_explaining else None,
        "primary_path": primary_path,
        "n_paths_that_bring_inside": len(sana_passing),
        "paths_that_bring_inside": [
            {"path": z["path"], "spearman": z["spearman"],
             "median_abs_diff": z["median_abs_diff"],
             "delta_spearman": z["delta_spearman"]} for z in sana_passing],
        "ruled_out": ruled_out,
        "explanation": explanation,
        "unexplained": bool(first_explaining is None),
    }

    # ------------------------------------------------------------ per-clip table
    per_clip = []
    for r in sorted(common_rows, key=lambda z: (z["model"], z["tag"], z["path"], z["clip_id"])):
        rec = recs.get((r["tag"], r["clip_id"]), {})
        rg, cg = _num(r.get("reader_gain")), _num(r.get("cam_gain"))
        per_clip.append({
            "model": r["model"], "group": r.get("group"), "tag": r["tag"],
            "clip_id": r["clip_id"], "path": r["path"], "family": r.get("family"),
            "still": _bool(r.get("still")), "braking_path": _bool(r.get("braking_path")),
            "cond2": _bool(r.get("cond2")),
            "included_primary": bool(is_common_eligible(r) and not _bool(r.get("still"))),
            "reader_gain": rg, "cam_gain": cg,
            "gain_diff_signed": rg - cg, "gain_diff_abs": abs(rg - cg),
            "reader_roll_gain": _num(r.get("reader_roll_gain")),
            "cam_roll_gain": _num(r.get("cam_roll_gain")),
            "reader_first_half_gain": rec.get("reader_first_half_gain", float("nan")),
            "cam_first_half_gain": rec.get("cam_first_half_gain", float("nan")),
            "reader_second_half_gain": rec.get("reader_second_half_gain", float("nan")),
            "cam_second_half_gain": rec.get("cam_second_half_gain", float("nan")),
            "heading_err_deg": rec.get("heading_err_deg", float("nan")),
            "heading_err_first_half_deg": rec.get("heading_err_first_half_deg", float("nan")),
            "heading_err_second_half_deg": rec.get("heading_err_second_half_deg", float("nan")),
            "heading_err_delta_deg": rec.get("heading_err_delta_deg", float("nan")),
            "heading_err_slope_deg_per_s": rec.get("heading_err_slope_deg_per_s", float("nan")),
            "roll_uncertainty_raw": rec.get("roll_uncertainty_raw", float("nan")),
            "pitch_uncertainty_raw": rec.get("pitch_uncertainty_raw", float("nan")),
            "slope": _num(r.get("slope")), "turn_deg": _num(r.get("turn_deg")),
        })

    # Check ourselves against the registered agreement file when it exists.
    registered_check = None
    if FULL_AGREEMENT.exists():
        fa = json.loads(FULL_AGREEMENT.read_text())["main"]["models"]
        registered_check = {}
        for m in models:
            got = fa.get(m, {}).get("primary_stills_left_out", {})
            mine = baseline[m]["primary_stills_left_out_braking_included"]
            registered_check[m] = {
                "registered_n": got.get("n_clips"), "our_n": mine["n_clips"],
                "registered_spearman": got.get("spearman"), "our_spearman": mine["spearman"],
                "registered_diff": got.get("median_abs_diff"),
                "our_diff": mine["median_abs_diff"],
                "matches": bool(
                    got.get("n_clips") == mine["n_clips"]
                    and np.isfinite(_num(got.get("spearman")))
                    and abs(_num(got.get("spearman")) - mine["spearman"]) < 1e-9
                    and abs(_num(got.get("median_abs_diff")) - mine["median_abs_diff"]) < 1e-9),
            }

    obj = {
        "post_hoc": True,
        "never_changes_step5_count": True,
        "script": "experiments/t12_case_c.py",
        "limits": {"median_abs_diff_max": MEDIAN_DIFF_MAX,
                   "spearman_min": SPEARMAN_MIN},
        "population": {
            "primary": "common eligible clips (reader and picture-focal camera-motion both "
                       "eligible); still pictures left out; braking clips included",
            "sensitivity": "without braking paths (stills left out)",
            "by_model": {m: {"n_common": len(all_common[m]),
                             "n_primary": len(pops[m]),
                             "n_still_excluded": len(all_common[m]) - len(pops[m]),
                             "n_braking_in_primary": sum(
                                 1 for r in pops[m] if _bool(r.get("braking_path")))}
                         for m in models},
            "registered_agreement_check": registered_check,
        },
        "baseline": baseline,
        "causes": causes,
        "sana_conclusion": sana_conclusion,
        "solarwm_comparison": {
            "baseline_passed": baseline["solarwm"]["primary_stills_left_out_braking_included"]["passed"],
            "without_two_clips_s43_passed": baseline["solarwm_without_two_clips_s43"]["passed"],
            "camera_drift_first_half_passed": c2["per_model"]["solarwm"]["first_half"]["passed"],
            "camera_drift_second_half_passed": c2["per_model"]["solarwm"]["second_half"]["passed"],
            "only_cond2_passed": c4["per_model"]["solarwm"]["only_cond2"]["passed"],
            "note": "SolarWM passed at baseline; the requested removal of fig8_10 and "
                    "slalom_16 from seed 43 still passes.",
        },
        "table": table,
        "per_clip": per_clip,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(obj, indent=1, default=float))

    # CSV is the per-clip table; the summary table lives in JSON.
    clip_cols = [
        "model", "group", "tag", "clip_id", "path", "family", "still", "braking_path",
        "cond2", "included_primary", "reader_gain", "cam_gain", "gain_diff_signed",
        "gain_diff_abs", "reader_roll_gain", "cam_roll_gain",
        "reader_first_half_gain", "cam_first_half_gain",
        "reader_second_half_gain", "cam_second_half_gain",
        "heading_err_deg", "heading_err_first_half_deg",
        "heading_err_second_half_deg", "heading_err_delta_deg",
        "heading_err_slope_deg_per_s", "roll_uncertainty_raw",
        "pitch_uncertainty_raw", "slope", "turn_deg",
    ]
    with open(OUT_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=clip_cols)
        w.writeheader()
        for row in per_clip:
            w.writerow({k: row.get(k, "") for k in clip_cols})

    print(json.dumps({
        "post_hoc": True,
        "baseline": {m: {k: baseline[m]["primary_stills_left_out_braking_included"][k]
                         for k in ("n_clips", "median_reader", "median_cam",
                                   "median_abs_diff", "spearman", "passed")}
                     for m in models},
        "solarwm_without_two": {k: baseline["solarwm_without_two_clips_s43"][k]
                                for k in ("n_clips", "median_reader", "median_cam",
                                          "median_abs_diff", "spearman", "passed")},
        "sana_conclusion": sana_conclusion,
        "registered_agreement_check": registered_check,
    }, indent=1, default=float))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
