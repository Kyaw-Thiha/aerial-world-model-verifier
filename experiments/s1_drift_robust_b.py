"""Track S, S1: drift-robust variants of the body-rate consistency check (Check B).

Pre-registration `configs/s1_drift_robust_b_prereg.yaml`, committed before any variant was
scored.  Development data only; the 100 held-out sim clips and TII 13p/07a are never opened.

    PYTHONPATH=. pixi run python experiments/s1_drift_robust_b.py
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation

from experiments.p_common import (clip_score, path_side, sample_at, video_side, window_stats)
from experiments.p_units import (H04_PATHS, TII_DEV, UZH_OUTDOOR, iter_units, sim_manifest)
from src.perception.frames import camera_to_body_pitched
from src.verdict.rate import (E3, central_axis_rate, depicted_axis_rate, residuals,
                              rotation_rates, window_scores)
from src.verdict.rate_drift import (axis_in_video, axis_rate_in_video, fit_segment_gauges,
                                    increment_jit, kabsch_vectors, mount_refit, rate_gauge_fit,
                                    window_rows_with_gauge)

warnings.filterwarnings("ignore", category=RuntimeWarning)
warnings.filterwarnings("ignore", category=UserWarning)
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results/s/s1"
PRIMARY = 0.5
SEG_SECONDS = 2.0
SEG_SENS = (1.0, 4.0)
BUDGETS = (2, 4, 6, 8, 10)
FLOOR = {"sim": 3 * 2.20, "uzh": 3 * 1.07, "tii": 3 * 25.15, "gen": 3 * 2.20}
BOOT = 5000
RNG = np.random.default_rng(1)
VARIANTS = ("B_0", "B_a", "B_b", "B_c", "B_d")
JIT_BUDGET = 0.10


# ------------------------------------------------------------------ unit data
def unit_data(u: dict, path: dict | None = None) -> dict:
    """Shared arrays: required axis/rate, video axis, video axis rate (increments only)."""
    path = path if path is not None else path_side(u)
    tv = np.asarray(u["t_video"], float)
    b3 = sample_at(path["tg"], path["b3"], tv)
    n = np.linalg.norm(b3, axis=1, keepdims=True)
    b3 = np.where(n > 1e-9, b3 / np.maximum(n, 1e-12), np.nan)
    c = axis_in_video(u["R_est"], u["R_cb"])
    u_rate = axis_rate_in_video(c, tv)
    rb = central_axis_rate(b3, tv)
    inside = (tv >= path["tg"][0]) & (tv <= path["tg"][-1])
    for arr in (rb, u_rate):
        arr[~inside] = np.nan
    return {"path": path, "tv": tv, "b3": b3, "c": c, "u": u_rate, "rb": rb,
            "inside": inside}


def _res_with_t(rb, rd, tv, inside):
    res = residuals(rb, rd)
    res["t"] = tv
    res["inside"] = inside
    res["err_deg_s"][~inside] = np.nan
    res["cos"][~inside] = np.nan
    res["req_deg_s"][~inside] = np.nan
    res["dep_deg_s"][~inside] = np.nan
    return res


def lag_from_res(res: dict, max_lag: float = 0.5) -> float:
    t = np.asarray(res["t"], float)
    rb = np.asarray(res["req_deg_s"], float)
    rd = np.asarray(res["dep_deg_s"], float)
    ok = np.isfinite(rb) & np.isfinite(rd)
    if ok.sum() < 8:
        return float("nan")
    t, rb, rd = t[ok], rb[ok], rd[ok]
    dt = float(np.median(np.diff(t)))
    best, best_lag = -np.inf, float("nan")
    for lag in np.arange(-max_lag, max_lag + 1e-9, dt):
        r = np.interp(t, t + lag, rd, left=np.nan, right=np.nan)
        m = np.isfinite(r)
        if m.sum() < 8 or np.std(rb[m]) < 1e-9 or np.std(r[m]) < 1e-9:
            continue
        c = float(np.corrcoef(rb[m], r[m])[0, 1])
        if c > best:
            best, best_lag = c, float(lag)
    return best_lag


# ------------------------------------------------------------------ variant scoring
def score_all(u: dict, kind: str, data: dict | None = None) -> dict:
    """Every pre-registered variant on one unit.  B_0 is the exact P1 implementation."""
    path = data["path"] if data else path_side(u)
    floor = FLOOR[kind]
    out = {}
    v0 = video_side(u, path)
    r0 = v0["res"]
    rows0 = [r for r in window_scores(r0, PRIMARY, min_req_deg_s=floor) if r["testable"]]
    out["B_0"] = {
        "rows": rows0, "res": r0,
        "score": clip_score(rows0, "abs_deg_s"),
        "rel": clip_score(rows0, "rel"), "cos": clip_score(rows0, "cos"),
        "gauge_fit_deg": v0["gauge"]["fit_deg"],
        "gauge_spread_deg": v0["gauge"]["spread_deg"],
        "lag_s": lag_from_res(r0),
        "n_windows": len(rows0), "n_frames": len(data["tv"]) if data else len(r0["t"]),
    }

    d = data if data is not None else unit_data(u, path)
    rb, ur, tv, inside = d["rb"], d["u"], d["tv"], d["inside"]

    # ---- (a) clip-level gauge fitted on increments
    ga = rate_gauge_fit(ur, rb)
    rd_a = ur @ ga["G"].T if np.isfinite(ga["G"]).all() else np.full_like(ur, np.nan)
    ra = _res_with_t(rb, rd_a, tv, inside)
    rowsa = [r for r in window_scores(ra, PRIMARY, min_req_deg_s=floor) if r["testable"]]
    out["B_a"] = {"rows": rowsa, "res": ra, "score": clip_score(rowsa, "abs_deg_s"),
                  "rel": clip_score(rowsa, "rel"), "cos": clip_score(rowsa, "cos"),
                  "gauge_fit_deg": ga["fit_deg"], "gauge_fit_active_deg": ga["fit_deg_active"],
                  "gauge_spread_deg": float("nan"), "lag_s": lag_from_res(ra),
                  "n_windows": len(rowsa), "n_frames": len(tv)}

    # ---- (b) 2 s axis gauge; (d) 2 s rate gauge
    for name, mode in (("B_b", "axis"), ("B_d", "rate")):
        segs = fit_segment_gauges(d["c"], ur, d["b3"], rb, tv, SEG_SECONDS, mode=mode,
                                  min_rate_deg_s=floor)
        rows = [r for r in window_rows_with_gauge(ur, rb, tv, segs, PRIMARY,
                                                  min_req_deg_s=floor) if r["testable"]]
        rd = np.full_like(ur, np.nan)
        for g in segs:
            m = np.zeros(len(tv), bool)
            m[g["lo"]:g["hi"]] = True
            if np.isfinite(g["G"]).all():
                rd[m] = ur[m] @ g["G"].T
        rr = _res_with_t(rb, rd, tv, inside)
        out[name] = {
            "rows": rows, "res": rr, "score": clip_score(rows, "abs_deg_s"),
            "rel": clip_score(rows, "rel"), "cos": clip_score(rows, "cos"),
            "gauge_fit_deg": float(np.nanmedian([g["fit_deg"] for g in segs]))
            if segs else float("nan"),
            "gauge_spread_deg": float(np.nanmedian([g["spread_deg"] for g in segs]))
            if segs and "spread_deg" in segs[0] else float("nan"),
            "n_segments": len(segs), "lag_s": lag_from_res(rr),
            "n_windows": len(rows), "n_frames": len(tv),
        }
        out[name]["segments"] = segs

    # pre-registered descriptive sensitivity: the same two gauges at 1 s and 4 s
    for name, base, mode in (("B_b", "B_b", "axis"), ("B_d", "B_d", "rate")):
        for sec in SEG_SENS:
            segs = fit_segment_gauges(d["c"], ur, d["b3"], rb, tv, sec, mode=mode,
                                      min_rate_deg_s=floor)
            rows = [r for r in window_rows_with_gauge(ur, rb, tv, segs, PRIMARY,
                                                      min_req_deg_s=floor) if r["testable"]]
            out[f"{name}@{sec:g}s"] = {"rows": rows,
                                       "score": clip_score(rows, "abs_deg_s"),
                                       "n_windows": len(rows), "n_segments": len(segs)}

    # B_c is B_0 plus an abstention flag supplied by the caller
    out["B_c"] = dict(out["B_0"])
    out["B_c"]["abstain"] = False
    return out


def jit_table(units: list[dict]) -> dict[str, float]:
    return {u["unit"]: increment_jit(u["R_est"]) for u in units}


# ------------------------------------------------------------------ thresholds and rates
def threshold(vals, k: int = 4) -> float:
    v = np.sort(np.asarray([x for x in vals if np.isfinite(x)], float))[::-1]
    return float(v[k - 1]) if len(v) >= k else float("nan")


def flags(df: pd.DataFrame, variant: str, tau: float) -> pd.Series:
    col = f"{variant}_score"
    f = (df[col] >= tau).astype(float)
    f[df[col].isna()] = np.nan
    if variant == "B_c":
        f[df["abstain"].fillna(False)] = np.nan
    return f


def rate_str(series: pd.Series) -> str:
    v = series.to_numpy(float)
    ok = np.isfinite(v)
    return f"{int(np.nansum(v))}/{int(ok.sum())}"


def cluster_bootstrap(flags: np.ndarray, clusters: np.ndarray, n: int = BOOT) -> dict:
    flags = np.asarray(flags, float)
    clusters = np.asarray(clusters)
    uniq = np.unique(clusters)
    if len(uniq) < 2:
        return {"rate": float(np.nanmean(flags)) if len(flags) else float("nan"),
                "lo": float("nan"), "hi": float("nan"), "clusters": int(len(uniq)),
                "descriptive": True}
    vals = []
    for _ in range(n):
        pick = RNG.choice(uniq, len(uniq), replace=True)
        idx = np.concatenate([np.flatnonzero(clusters == c) for c in pick])
        vals.append(np.nanmean(flags[idx]))
    return {"rate": float(np.nanmean(flags)), "lo": float(np.nanpercentile(vals, 2.5)),
            "hi": float(np.nanpercentile(vals, 97.5)), "clusters": int(len(uniq)),
            "descriptive": bool(len(uniq) < 10)}


# ------------------------------------------------------------------ generated clips
def generated_units() -> list[dict]:
    d = np.load(H04_PATHS, allow_pickle=True)
    poses_dir = ROOT / "data/n04/poses/gen/fov90"
    R_cb = camera_to_body_pitched(0.0)
    keys = sorted({k.split("__")[0] for k in d.keys()}, key=len, reverse=True)
    out = []
    for p in sorted(poses_dir.glob("*.npz")):
        clip = p.stem
        key = next((k for k in keys if f"_{k}_" in clip), None)
        if key is None or f"{key}__t_1khz" not in d:
            continue
        t = np.asarray(d[f"{key}__t_1khz"], float)
        pos = np.asarray(d[f"{key}__pos_1khz"], float)
        arm = {"A": "A_flatness", "B": "B_level", "C": "C_mirrored_roll"}.get(
            clip.split("_")[-3], clip.split("_")[-3])
        P = np.load(p)
        R_est = np.asarray(P["c2w"], float)[:, :3, :3]
        tq = np.asarray(P["t"], float) if "t" in P else np.arange(len(R_est)) / 16.0
        yaw = np.asarray(d[f"{key}__yaw"], float)
        out.append({"kind": "gen", "unit": clip, "row": {"arm": arm, "path": key},
                    "t": t, "pos": pos, "vel": None, "acc": None,
                    "yaw": np.interp(tq, np.asarray(d[f"{key}__t"], float), yaw),
                    "R_cb": R_cb, "t_video": tq,
                    "fps_video": float(1.0 / np.median(np.diff(tq))), "R_est": R_est,
                    "duration_s": float(t[-1])})
    return out


# ------------------------------------------------------------------ 45-down diagnosis
def diagnose_45(uzh: list[dict], sim: list[dict]) -> dict:
    """Drift vs mount geometry on outdoor_45_1, with sim 45 deg as the exact-mount control."""
    def one(u: dict, path: dict) -> dict:
        d = unit_data(u, path)
        tv, c, b3, R, R_cb = d["tv"], d["c"], d["b3"], u["R_est"], u["R_cb"]
        from src.verdict.rate import kabsch_unit, align_e3_to
        G = kabsch_unit(c, b3)
        ok = np.isfinite(c).all(1) & np.isfinite(b3).all(1)
        ang0 = np.degrees(np.arccos(np.clip(np.sum((c[ok] @ G.T) * b3[ok], 1), -1, 1)))
        segs = fit_segment_gauges(c, d["u"], b3, d["rb"], tv, SEG_SECONDS, mode="axis")
        ang2 = []
        for g in segs:
            m = np.zeros(len(tv), bool)
            m[g["lo"]:g["hi"]] = True
            if np.isfinite(g["G"]).all():
                sel = m & ok
                ang2.extend(np.degrees(np.arccos(np.clip(
                    np.sum((c[sel] @ g["G"].T) * b3[sel], 1), -1, 1))).tolist())

        def c_fn(rv):
            E = Rotation.from_rotvec(np.asarray(rv, float)).as_matrix()
            return np.einsum("nij,jk,k->ni", R, E, np.asarray(R_cb, float).T @ E3)

        refit = mount_refit(c_fn, b3)
        return {
            "n_frames": int(ok.sum()),
            "clip_gauge_fit_deg_median": float(np.median(ang0)),
            "clip_gauge_fit_deg_p90": float(np.percentile(ang0, 90)),
            "seg2_gauge_fit_deg_median": float(np.median(ang2)) if ang2 else float("nan"),
            "seg2_gauge_fit_deg_p90": float(np.percentile(ang2, 90)) if ang2 else float("nan"),
            "mount_refit": refit,
            "seg2_over_clip": float(np.median(ang2) / np.median(ang0))
            if ang2 and np.median(ang0) > 0 else float("nan"),
        }

    out = {"outdoor_45_1": None, "sim_45_control": []}
    for u in uzh:
        if u["unit"] == "outdoor_45_1":
            out["outdoor_45_1"] = one(u, path_side(u))
    for u in sim:
        if u["row"]["label"] == "feasible" and float(u["row"]["uptilt_deg"]) == 45.0:
            out["sim_45_control"].append({"unit": u["unit"], **one(u, path_side(u))})
    ctrl = out["sim_45_control"]
    out["sim_45_control_summary"] = {
        "n": len(ctrl),
        "E_deg_median": float(np.median([x["mount_refit"]["E_deg"] for x in ctrl]))
        if ctrl else float("nan"),
        "E_deg_p95": float(np.percentile([x["mount_refit"]["E_deg"] for x in ctrl], 95))
        if ctrl else float("nan"),
        "seg2_over_clip_median": float(np.median([x["seg2_over_clip"] for x in ctrl]))
        if ctrl else float("nan"),
    }
    if out["outdoor_45_1"]:
        c45 = out["outdoor_45_1"]
        p95 = out["sim_45_control_summary"]["E_deg_p95"]
        drift = bool(c45["seg2_over_clip"] <= 0.25
                     and c45["mount_refit"]["E_deg"] <= p95
                     and c45["mount_refit"]["residual_deg"]
                     > 0.5 * c45["clip_gauge_fit_deg_median"])
        out["decision"] = ("drift" if drift else "mount-geometry-or-unresolved")
        out["decision_inputs"] = {
            "seg2_over_clip": c45["seg2_over_clip"],
            "E_deg": c45["mount_refit"]["E_deg"],
            "E_p95_sim_control": p95,
            "refit_residual_vs_clip": c45["mount_refit"]["residual_deg"]
            / c45["clip_gauge_fit_deg_median"],
        }
    return out


# ------------------------------------------------------------------ main
def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sim = iter_units("sim")
    uzh = iter_units("uzh")
    tii = iter_units("tii")
    gen = generated_units()
    print(f"units sim={len(sim)} uzh={len(uzh)} tii={len(tii)} gen={len(gen)}")

    jit = jit_table(sim)
    jit_vals = sorted([(v, k) for k, v in jit.items() if np.isfinite(v)], reverse=True)
    n_flag = int(round(JIT_BUDGET * len(sim)))
    abstain = {k for _, k in jit_vals[:n_flag]}
    print(f"jit abstain {len(abstain)} clips; cut {jit_vals[n_flag - 1][0]:.3f} deg")

    scored, windows, segrows = [], [], []
    for group, kind in ((sim, "sim"), (uzh, "uzh"), (tii, "tii"), (gen, "gen")):
        for u in group:
            path = path_side(u)
            data = unit_data(u, path)
            s = score_all(u, kind, data)
            rec = {"kind": kind, "unit": u["unit"]}
            for v in VARIANTS:
                rec[f"{v}_score"] = s[v]["score"]
                rec[f"{v}_rel"] = s[v]["rel"]
                rec[f"{v}_cos"] = s[v]["cos"]
                rec[f"{v}_gauge_fit"] = s[v].get("gauge_fit_deg", float("nan"))
                rec[f"{v}_nwin"] = s[v]["n_windows"]
                rec[f"{v}_lag"] = s[v]["lag_s"]
                for r in s[v]["rows"]:
                    windows.append({"kind": kind, "unit": u["unit"], "variant": v,
                                    "window_s": PRIMARY, **{k: r.get(k) for k in
                                                            ("lo", "hi", "t_mid_s", "segment",
                                                             "abs_deg_s", "rel", "cos",
                                                             "req_deg_s", "dep_deg_s",
                                                             "frac_ok", "gauge_fit_deg")}})
                for g in s[v].get("segments", []):
                    segrows.append({"kind": kind, "unit": u["unit"], "variant": v,
                                    "window_s": SEG_SECONDS, "lo": g["lo"], "hi": g["hi"],
                                    "t0": g["t0"], "t1": g["t1"],
                                    "fit_deg": g.get("fit_deg"), "spread_deg": g.get("spread_deg"),
                                    "n_fit": g.get("n_fit")})
            for v in ("B_b@1s", "B_b@4s", "B_d@1s", "B_d@4s"):
                rec[f"{v}_score"] = s[v]["score"]
                rec[f"{v}_nwin"] = s[v]["n_windows"]
            rec["abstain"] = u["unit"] in abstain
            rec["jit"] = jit.get(u["unit"], float("nan"))
            rec["n_frames"] = len(u["t_video"])
            if kind == "sim":
                m = u["row"]
                rec.update({"label": m["label"], "violation": m["violation"],
                            "defect_family": m["defect_family"], "family": m["family"],
                            "scene_seed": int(m["scene_seed"]),
                            "maneuver": m["maneuver"], "mount": float(m["uptilt_deg"]),
                            "peak_tilt_req_deg": float(m["peak_tilt_req_deg"]),
                            "interval_start_s": m["interval_start_s"],
                            "interval_end_s": m["interval_end_s"],
                            "interval_fraction": float(m["interval_fraction"]),
                            "magnitude_unit": m["magnitude_unit"],
                            "magnitude_deg": float(m["magnitude_deg"] or 0.0)})
            elif kind == "gen":
                rec.update({"arm": u["row"]["arm"], "path": u["row"]["path"],
                            "label": "generated", "violation": "", "defect_family": "",
                            "family": "generated", "maneuver": "", "mount": float("nan"),
                            "peak_tilt_req_deg": float("nan"), "interval_fraction": 0.0})
            else:
                rec.update({"family": "outdoor" if u["unit"] in UZH_OUTDOOR else "indoor",
                            "maneuver": "", "mount": float("nan"), "label": "real",
                            "violation": "", "defect_family": "feasible",
                            "peak_tilt_req_deg": float("nan"),
                            "interval_start_s": "", "interval_end_s": "",
                            "interval_fraction": 1.0, "magnitude_unit": "",
                            "magnitude_deg": 0.0})
            scored.append(rec)
    df = pd.DataFrame(scored)
    win = pd.DataFrame(windows)
    seg = pd.DataFrame(segrows)
    df.to_csv(OUT / "per_clip.csv", index=False)
    win.to_csv(OUT / "windows.csv", index=False)
    seg.to_csv(OUT / "segments.csv", index=False)

    summary: dict = {"prereg": "configs/s1_drift_robust_b_prereg.yaml",
                     "primary_window_s": PRIMARY, "segment_s": SEG_SECONDS,
                     "floor_deg_s": FLOOR, "jit_abstain_cut": jit_vals[n_flag - 1][0],
                     "jit_abstain_clips": sorted(abstain)}

    feas = df[(df.kind == "sim") & (df.label == "feasible")]
    dyn_mask = df.peak_tilt_req_deg.fillna(0) >= 15
    whole = df[(df.kind == "sim") & (df.interval_fraction.fillna(0) == 1.0)]
    dyn_whole = (whole.peak_tilt_req_deg.fillna(0) >= 15).to_numpy()
    blocks = {
        "feasible": feas,
        "feasible_dynamic": feas[feas.peak_tilt_req_deg >= 15],
        "removal": whole[(whole.defect_family == "tilt_removed").to_numpy() & dyn_whole],
        "mirror": whole[(whole.defect_family == "mirrored_roll").to_numpy() & dyn_whole],
        "scale": whole[(whole.defect_family == "tilt_scaled").to_numpy() & dyn_whole],
        "scale_0.5": whole[(whole.defect_family == "tilt_scaled").to_numpy() & dyn_whole
                           & whole.magnitude_unit.fillna("").str.contains("x0.5").to_numpy()],
        "scale_1.5": whole[(whole.defect_family == "tilt_scaled").to_numpy() & dyn_whole
                           & whole.magnitude_unit.fillna("").str.contains("x1.5").to_numpy()],
        "partial": df[(df.kind == "sim") & (df.interval_fraction > 0)
                      & (df.interval_fraction < 1.0)],
        "thrust_limit": whole[whole.defect_family == "thrust_limit"],
    }
    summary["thresholds"] = {}
    summary["sim_detection"] = {}
    for v in VARIANTS:
        tau_v = threshold(feas.loc[~feas.abstain, f"{v}_score"] if v == "B_c"
                          else feas[f"{v}_score"], 4)
        summary["thresholds"][v] = tau_v
        for name, sub in blocks.items():
            f = flags(sub, v, tau_v)
            summary["sim_detection"].setdefault(name, {})[v] = rate_str(f)
        # the handoff denominator: 4/80 with untestable/abstained clips not flagged
        if v == "B_c":
            f80 = ((feas[f"{v}_score"] >= tau_v) & ~feas.abstain).astype(float)
        else:
            f80 = (feas[f"{v}_score"] >= tau_v).astype(float)
        summary["sim_detection"].setdefault("feasible_over80", {})[v] = \
            f"{int(np.nansum(f80))}/{len(feas)}"
        dyn = blocks["feasible_dynamic"]
        if v == "B_c":
            base = dyn["B_0_score"].notna()
            judged = base & ~dyn.abstain
            cov = f"{int(judged.sum())}/{int(base.sum())}"
        else:
            cov = f"{int(dyn[f'{v}_score'].notna().sum())}/{len(dyn)}"
        summary["sim_detection"].setdefault("coverage", {})[v] = cov
    # threshold curve at several budgets for every variant
    curve = {}
    for v in VARIANTS:
        vals = feas.loc[~feas.abstain, f"{v}_score"] if v == "B_c" else feas[f"{v}_score"]
        row = {}
        for k in BUDGETS:
            tau_k = threshold(vals, k)
            row[str(k)] = {name: rate_str(flags(sub, v, tau_k)) for name, sub in blocks.items()
                           if name in ("feasible", "removal", "mirror", "scale", "partial")}
        curve[v] = row
    summary["sim_budget_curve"] = curve
    # per-mount descriptive
    by_mount = {}
    for v in VARIANTS:
        tau_v = summary["thresholds"][v]
        by_mount[v] = {
            f"{mk:g}": {
                "feasible": rate_str(flags(feas[feas.mount == mk], v, tau_v)),
                "removal": rate_str(flags(blocks["removal"][blocks["removal"].mount == mk], v, tau_v)),
                "mirror": rate_str(flags(blocks["mirror"][blocks["mirror"].mount == mk], v, tau_v)),
                "scale": rate_str(flags(blocks["scale"][blocks["scale"].mount == mk], v, tau_v)),
            } for mk in (0.0, 15.0, 30.0, 45.0)}
    summary["by_mount"] = by_mount

    # descriptive segment-length sensitivity (never confirmatory)
    sens = {}
    for v in ("B_b@1s", "B_b@4s", "B_d@1s", "B_d@4s"):
        tau_v = threshold(feas[f"{v}_score"], 4)
        sens[v] = {"threshold_deg_s": tau_v,
                   "feasible": rate_str(flags(feas, v, tau_v)),
                   "feasible_over80": f"{int(np.nansum((feas[f'{v}_score'] >= tau_v).to_numpy(float)))}/80",
                   **{name: rate_str(flags(sub, v, tau_v)) for name, sub in blocks.items()
                      if name in ("removal", "mirror", "scale", "scale_0.5", "scale_1.5",
                                  "partial")}}
    summary["segment_sensitivity"] = sens

    # controls: compute the warped/null scores once, then threshold under each variant
    yaw_scores, null_scores, base_abstain = {}, {}, {}
    for u in sim:
        if u["row"]["label"] != "feasible":
            continue
        base = df[(df.kind == "sim") & (df.unit == u["unit"])].iloc[0]
        base_abstain[u["unit"]] = bool(base.abstain)
        R = _yaw_warp(u, u["R_est"])
        sy = score_all({**u, "R_est": R}, "sim")
        yaw_scores[u["unit"]] = {v: sy[v]["score"] for v in VARIANTS}
        p2 = ROOT / "data/n05/poses/sim200/scale1_rep2" / f"{u['unit']}.npz"
        if p2.exists():
            R2 = np.asarray(np.load(p2)["c2w"], float)[:, :3, :3]
            sn = score_all({**u, "R_est": R2}, "sim")
            null_scores[u["unit"]] = {v: sn[v]["score"] for v in VARIANTS}
    summary["controls"] = {}
    for v in VARIANTS:
        tau_v = summary["thresholds"][v]
        use = [k for k in yaw_scores if not (v == "B_c" and base_abstain[k])]
        yaw_arr = np.asarray([yaw_scores[k][v] for k in use], float)
        null_arr = np.asarray([null_scores[k][v] for k in use if k in null_scores], float)
        summary["controls"][v] = {
            "yaw_flagged": f"{int(np.nansum(yaw_arr >= tau_v))}/{int(np.isfinite(yaw_arr).sum())}",
            "yaw_abstained": int(sum(base_abstain[k] for k in yaw_scores)) if v == "B_c" else 0,
            "null_flagged": f"{int(np.nansum(null_arr >= tau_v))}/{int(np.isfinite(null_arr).sum())}",
        }

    # partial localisation
    summary["partial"] = {}
    for v in VARIANTS:
        tau_v = summary["thresholds"][v]
        part = df[(df.kind == "sim") & (df.interval_fraction > 0)
                  & (df.interval_fraction < 1.0)]
        io = []
        for _, r in part.iterrows():
            ws = win[(win.kind == "sim") & (win.unit == r.unit) & (win.variant == v)
                     & (win.window_s == PRIMARY)]
            if not len(ws):
                continue
            flagged = ws[ws.abs_deg_s >= tau_v]
            lo, hi = float(r.interval_start_s), float(r.interval_end_s)
            on = flagged[(flagged.t_mid_s + PRIMARY / 2 >= lo)
                         & (flagged.t_mid_s - PRIMARY / 2 <= hi)]
            iou = 0.0
            if len(flagged):
                inter = np.clip(np.minimum(flagged.t_mid_s + PRIMARY / 2, hi)
                                - np.maximum(flagged.t_mid_s - PRIMARY / 2, lo), 0, None).sum()
                union = ((flagged.t_mid_s + PRIMARY / 2) - (flagged.t_mid_s - PRIMARY / 2)).sum() \
                    + (hi - lo) - inter
                iou = float(inter / union) if union > 0 else 0.0
            io.append({"unit": r.unit, "fraction": r.interval_fraction,
                       "hit": int(len(on) > 0), "iou": iou, "n_flagged": int(len(flagged))})
        iodf = pd.DataFrame(io)
        summary["partial"][v] = {
            str(f): {"n": int(len(g)), "hit": f"{int(g['hit'].sum())}/{len(g)}",
                     "median_iou": float(g["iou"].median()) if len(g) else float("nan")}
            for f, g in iodf.groupby("fraction")} if len(iodf) else {}

    # real UZH leave-one-sequence-out (forward only; 45-down descriptive)
    forward = [s for s in UZH_OUTDOOR if s != "outdoor_45_1"]
    summary["uzh"] = {}
    for v in VARIANTS:
        uw = win[(win.kind == "uzh") & (win.variant == v) & (win.window_s == PRIMARY)]
        uz = df[(df.kind == "uzh")]
        loo = {}
        for seq in forward:
            others = [s for s in forward if s != seq]
            thr = float(np.nanpercentile(uw[uw.unit.isin(others)].abs_deg_s.dropna(), 95))
            mine = uw[uw.unit == seq]
            fr = float((mine.abs_deg_s >= thr).mean()) if len(mine) else float("nan")
            cthr = float(np.nanpercentile(uz[uz.unit.isin(others)][f"{v}_score"].dropna(), 95))
            cscore = float(uz[uz.unit == seq][f"{v}_score"].iloc[0])
            loo[seq] = {"window_threshold_deg_s": thr, "window_false_reject": fr,
                        "n_windows": int(len(mine)), "clip_threshold_deg_s": cthr,
                        "clip_score_deg_s": cscore,
                        "clip_rejected": bool(np.isfinite(cscore) and cscore >= cthr)}
        thr_fwd = float(np.nanpercentile(uw[uw.unit.isin(forward)].abs_deg_s.dropna(), 95))
        m45 = uw[uw.unit == "outdoor_45_1"]
        loo["outdoor_45_1"] = {
            "window_threshold_deg_s": thr_fwd,
            "window_false_reject": float((m45.abs_deg_s >= thr_fwd).mean()) if len(m45) else float("nan"),
            "n_windows": int(len(m45)),
            "clip_score_deg_s": float(uz[uz.unit == "outdoor_45_1"][f"{v}_score"].iloc[0]),
            "descriptive": True,
        }
        summary["uzh"][v] = loo
    summary["uzh_clip_scores"] = {
        v: {r.unit: (float(r[f"{v}_score"]) if np.isfinite(r[f"{v}_score"]) else None)
            for _, r in df[df.kind == "uzh"].iterrows()} for v in VARIANTS}

    # TII descriptive
    summary["tii"] = {v: {r.unit: (float(r[f"{v}_score"]) if np.isfinite(r[f"{v}_score"]) else None)
                          for _, r in df[df.kind == "tii"].iterrows()} for v in VARIANTS}

    # generated SolarWM, exploratory
    g = df[df.kind == "gen"]
    summary["generated"] = {v: {
        arm: {"n": int(len(sub)), "testable": int(sub[f"{v}_score"].notna().sum()),
              "median_clip_score": float(sub[f"{v}_score"].median())
              if sub[f"{v}_score"].notna().any() else None,
              "flagged_at_sim_4of80": f"{int((sub[f'{v}_score'] >= summary['thresholds'][v]).sum())}"
                                      f"/{int(sub[f'{v}_score'].notna().sum())}"}
        for arm, sub in g.groupby("arm")} for v in VARIANTS}

    # lag (exploratory)
    summary["lag"] = {}
    for v in VARIANTS:
        summary["lag"][v] = {
            "sim_feasible_median": float(feas[f"{v}_lag"].median()),
            "uzh_outdoor_median": float(df[(df.kind == "uzh") & df.unit.isin(UZH_OUTDOOR)][f"{v}_lag"].median()),
            "gen_median": float(g[f"{v}_lag"].median()),
            "tii_median": float(df[df.kind == "tii"][f"{v}_lag"].median()),
        }

    # cluster bootstrap (6 scene seeds, descriptive)
    summary["bootstrap"] = {}
    for v in VARIANTS:
        tau_v = summary["thresholds"][v]
        summary["bootstrap"][v] = {
            name: cluster_bootstrap(flags(sub, v, tau_v).to_numpy(float),
                                    sub.scene_seed.to_numpy())
            for name, sub in (("removal", blocks["removal"]), ("mirror", blocks["mirror"]),
                              ("scale", blocks["scale"]))}

    # 45-down diagnosis
    diag = diagnose_45(uzh, sim)
    (OUT / "uzh_45_diagnosis.json").write_text(json.dumps(diag, indent=1, default=float))
    summary["uzh_45_diagnosis"] = {
        "decision": diag.get("decision"),
        "decision_inputs": diag.get("decision_inputs"),
        "clip_fit_median": diag["outdoor_45_1"]["clip_gauge_fit_deg_median"] if diag.get("outdoor_45_1") else None,
        "seg2_fit_median": diag["outdoor_45_1"]["seg2_gauge_fit_deg_median"] if diag.get("outdoor_45_1") else None,
        "sim_control": diag.get("sim_45_control_summary"),
    }

    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    print(json.dumps({k: summary[k] for k in ("thresholds", "sim_detection", "controls",
                                             "uzh_45_diagnosis")}, indent=1, default=float))


def _yaw_warp(u: dict, R_est: np.ndarray, amplitude_deg: float = 20.0,
              period_s: float = 2.0, axis: str = "thrust") -> np.ndarray:
    t = np.asarray(u["t_video"], float)
    psi = np.deg2rad(amplitude_deg) * np.sin(2 * np.pi * t / period_s)
    R_cb = u["R_cb"]
    if axis == "thrust":
        axis_vec = np.einsum("nij,j->ni", R_est, np.asarray(R_cb, float).T @ E3)
    else:
        axis_vec = np.einsum("nij,j->ni", R_est, E3)
    out = np.empty_like(R_est)
    for k in range(len(R_est)):
        a = axis_vec[k] / max(np.linalg.norm(axis_vec[k]), 1e-12)
        out[k] = Rotation.from_rotvec(a * psi[k]).as_matrix() @ R_est[k]
    return out


if __name__ == "__main__":
    main()
