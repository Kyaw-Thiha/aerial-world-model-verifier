"""Track S, S1 secondary analyses from the stored results (no new scoring of defects).

* P1-compatible leave-one-out over all four outdoor sequences, beside the pre-registered
  forward-only rule.
* Within-mount operating points (descriptive; P1's exploratory stratification).
* Binomial intervals for the real window false-rejects.
* The post-hoc B_c + B_b combination.
* A synthetic mount-error control for the 45-down diagnosis: perturb a sim 45 deg mount by 5 deg
  and ask whether the constant mount refit recovers it.  This tests the diagnostic itself.

    PYTHONPATH=. pixi run python experiments/s1_secondary.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation
from scipy.stats import beta

from experiments.p_units import UZH_OUTDOOR, iter_units
from experiments.p_common import path_side, sample_at
from src.verdict.rate import E3
from src.verdict.rate_drift import (axis_in_video, axis_rate_in_video, fit_segment_gauges,
                                    mount_refit)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results/s/s1"
VARIANTS = ("B_0", "B_a", "B_b", "B_c", "B_d")
FORWARD = [s for s in UZH_OUTDOOR if s != "outdoor_45_1"]


def binom(k: int, n: int) -> list[float]:
    if n == 0:
        return [float("nan"), float("nan")]
    lo = 0.0 if k == 0 else float(beta.ppf(0.025, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(0.975, k + 1, n - k))
    return [lo, hi]


def frac(k: int, n: int) -> dict:
    return {"k": int(k), "n": int(n), "rate": (k / n if n else float("nan")),
            "ci95": binom(k, n)}


def main() -> None:
    df = pd.read_csv(OUT / "per_clip.csv")
    win = pd.read_csv(OUT / "windows.csv")
    seg = pd.read_csv(OUT / "segments.csv")
    out: dict = {}

    # ---------------------------------------------------------------- all-four LOO (P1 rule)
    uz = df[df.kind == "uzh"]
    all4 = {}
    for v in VARIANTS:
        uw = win[(win.kind == "uzh") & (win.variant == v) & (win.window_s == 0.5)]
        rows = {}
        for seq in UZH_OUTDOOR:
            others = [s for s in UZH_OUTDOOR if s != seq]
            thr = float(np.nanpercentile(uw[uw.unit.isin(others)].abs_deg_s.dropna(), 95))
            mine = uw[uw.unit == seq].abs_deg_s.dropna()
            k = int((mine >= thr).sum())
            rows[seq] = {"threshold_deg_s": thr, "n_windows": int(len(mine)),
                         **frac(k, len(mine))}
        all4[v] = rows
    out["all4_loo"] = all4

    # ---------------------------------------------------------------- forward-only rule
    fwd = {}
    for v in VARIANTS:
        uw = win[(win.kind == "uzh") & (win.variant == v) & (win.window_s == 0.5)]
        rows = {}
        for seq in FORWARD:
            others = [s for s in FORWARD if s != seq]
            thr = float(np.nanpercentile(uw[uw.unit.isin(others)].abs_deg_s.dropna(), 95))
            mine = uw[uw.unit == seq].abs_deg_s.dropna()
            k = int((mine >= thr).sum())
            rows[seq] = {"threshold_deg_s": thr, "n_windows": int(len(mine)),
                         **frac(k, len(mine))}
        fwd[v] = rows
    out["forward_loo"] = fwd

    # ---------------------------------------------------------------- within-mount operating points
    sim = df[(df.kind == "sim")]
    feas = sim[sim.label == "feasible"]
    whole = sim[(sim.interval_fraction.fillna(0) == 1.0)]
    dyn = lambda d: d.peak_tilt_req_deg.fillna(0) >= 15
    mounts = {}
    for v in VARIANTS:
        rows = {}
        for mk in (0.0, 15.0, 30.0, 45.0):
            f = feas[(feas.mount == mk) & feas[f"{v}_score"].notna()]
            if v == "B_c":
                f = f[~f.abstain]
            vals = np.sort(f[f"{v}_score"].to_numpy(float))[::-1]
            kk = max(1, int(round(0.05 * len(vals)))) if len(vals) else 0
            thr = float(vals[kk - 1]) if kk and len(vals) >= kk else float("nan")
            entry = {"feasible_threshold_deg_s": thr,
                     "false_reject": f"{int((f[f'{v}_score'] >= thr).sum())}/{len(f)}"}
            for name, sub in (("removal", whole[whole.defect_family == "tilt_removed"]),
                              ("mirror", whole[whole.defect_family == "mirrored_roll"]),
                              ("scale", whole[whole.defect_family == "tilt_scaled"])):
                s = sub[(sub.mount == mk) & dyn(sub) & sub[f"{v}_score"].notna()]
                if v == "B_c":
                    s = s[~s.abstain]
                entry[name] = f"{int((s[f'{v}_score'] >= thr).sum())}/{len(s)}"
            rows[f"{mk:g}"] = entry
        mounts[v] = rows
    out["within_mount"] = mounts

    # ---------------------------------------------------------------- B_c + B_b post hoc
    combo = {}
    for v in ("B_b", "B_d"):
        f = feas[~feas.abstain]
        vals = np.sort(f[f"{v}_score"].dropna().to_numpy(float))[::-1]
        thr = float(vals[3])
        entry = {"threshold_deg_s": thr}
        for name, sub in (("removal", whole[whole.defect_family == "tilt_removed"]),
                          ("mirror", whole[whole.defect_family == "mirrored_roll"]),
                          ("scale", whole[whole.defect_family == "tilt_scaled"])):
            s = sub[dyn(sub) & sub[f"{v}_score"].notna() & ~sub.abstain]
            entry[name] = f"{int((s[f'{v}_score'] >= thr).sum())}/{len(s)}"
        entry["feasible"] = f"{int((feas[~feas.abstain][f'{v}_score'] >= thr).sum())}/{int((~feas.abstain).sum())}"
        entry["coverage_dynamic"] = f"{int((dyn(feas) & feas[f'{v}_score'].notna() & ~feas.abstain).sum())}/{int((dyn(feas) & feas[f'{v}_score'].notna()).sum())}"
        combo[v] = entry
    out["jit_plus"] = combo

    # ---------------------------------------------------------------- segment fit by mount
    sm = seg[(seg.kind == "sim") & (seg.variant == "B_b") & (seg.fit_deg.notna())]
    sm = sm.merge(df[["kind", "unit", "mount"]], on=["kind", "unit"], how="left")
    out["segment_fit_by_mount"] = {
        f"{mk:g}": {"n_segments": int(len(g)),
                    "fit_deg_median": float(g.fit_deg.median()),
                    "fit_deg_p90": float(g.fit_deg.quantile(0.9)),
                    "spread_deg_median": float(g.spread_deg.median())}
        for mk, g in sm.groupby("mount")}

    # ---------------------------------------------------------------- extractor step error by mount
    from src.verdict.rate import step_errors
    step = {}
    for u in iter_units("sim"):
        if u["row"]["label"] != "feasible":
            continue
        R_true = u["R_bw_v"] @ u["R_cb"]
        n = min(len(u["R_est"]), len(R_true))
        e = step_errors(u["R_est"][:n], R_true[:n], None)
        mk = float(u["row"]["uptilt_deg"])
        step.setdefault(mk, []).append(float(np.median(e)))
    out["step_error_by_mount"] = {
        f"{mk:g}": {"n_clips": len(v), "median_step_deg": float(np.median(v)),
                    "implied_rate_noise_deg_s": float(np.median(v) * 30.0)}
        for mk, v in sorted(step.items())}
    uzh_step = {}
    for seq in UZH_OUTDOOR:
        u = [x for x in iter_units("uzh") if x["unit"] == seq][0]
        R_true = u["R_bw_v"] @ u["R_cb"]
        n = min(len(u["R_est"]), len(R_true))
        e = step_errors(u["R_est"][:n], R_true[:n], None)
        uzh_step[seq] = {"median_step_deg": float(np.median(e)),
                         "p90_step_deg": float(np.percentile(e, 90)),
                         "implied_rate_noise_deg_s": float(np.median(e) * u["fps_video"])}
    out["step_error_uzh"] = uzh_step

    # ---------------------------------------------------------------- synthetic mount-error control
    from src.verdict.rate import kabsch_unit
    from src.verdict.rate_drift import axis_in_video

    def axis_residual(c, b3, seg_s=None):
        ok = np.isfinite(c).all(1) & np.isfinite(b3).all(1)
        if seg_s is None:
            G = kabsch_unit(c, b3)
            a = np.degrees(np.arccos(np.clip(np.sum((c[ok] @ G.T) * b3[ok], 1), -1, 1)))
            return float(np.median(a)), float(np.percentile(a, 90))
        vals = []
        for lo in range(0, len(c), max(1, int(round(seg_s / np.median(np.diff(tv)))))):
            hi = min(len(c), lo + max(1, int(round(seg_s / np.median(np.diff(tv))))))
            m = ok.copy()
            m[:lo] = False
            m[hi:] = False
            if m.sum() < 3:
                continue
            G = kabsch_unit(c[m], b3[m])
            a = np.degrees(np.arccos(np.clip(np.sum((c[m] @ G.T) * b3[m], 1), -1, 1)))
            vals.extend(a.tolist())
        return float(np.median(vals)), float(np.percentile(vals, 90))

    ctrl = []
    for u in iter_units("sim"):
        if u["row"]["label"] != "feasible" or float(u["row"]["uptilt_deg"]) != 45.0:
            continue
        p = path_side(u)
        tv = np.asarray(u["t_video"], float)
        b3 = sample_at(p["tg"], p["b3"], tv)
        b3 /= np.linalg.norm(b3, axis=1, keepdims=True)
        R, R_cb = u["R_est"], u["R_cb"]
        E_true = Rotation.from_rotvec([np.deg2rad(5.0), 0.0, 0.0]).as_matrix()
        c_ok = axis_in_video(R, R_cb)
        c_wrong = axis_in_video(R, np.asarray(R_cb) @ E_true)

        def c_fn(rv):
            E = Rotation.from_rotvec(np.asarray(rv, float)).as_matrix()
            return np.einsum("nij,jk,k->ni", R, E, np.asarray(R_cb).T @ E3)

        # mount_refit always starts from the published mount; on perturbed data its c_fn is
        # rebuilt with the perturbed R_cb so the fit has to recover E_true^T.
        def c_wrong_fn(rv):
            E = Rotation.from_rotvec(np.asarray(rv, float)).as_matrix()
            return np.einsum("nij,jk,k->ni", R, E,
                             (np.asarray(R_cb) @ E_true).T @ E3)

        fit_wrong = mount_refit(c_wrong_fn, b3)
        clip_ok = axis_residual(c_ok, b3)
        clip_wrong = axis_residual(c_wrong, b3)
        seg_ok = axis_residual(c_ok, b3, 2.0)
        seg_wrong = axis_residual(c_wrong, b3, 2.0)
        ctrl.append({
            "unit": u["unit"],
            "clip_residual_correct_mount_deg": clip_ok[0],
            "clip_residual_wrong_mount_deg": clip_wrong[0],
            "seg2_residual_correct_mount_deg": seg_ok[0],
            "seg2_residual_wrong_mount_deg": seg_wrong[0],
            "seg2_over_clip_correct": seg_ok[0] / clip_ok[0] if clip_ok[0] else float("nan"),
            "seg2_over_clip_wrong": seg_wrong[0] / clip_wrong[0] if clip_wrong[0] else float("nan"),
            "refit_recovered_E_deg": fit_wrong["E_deg"],
            "refit_residual_wrong_mount_deg": fit_wrong["residual_deg"],
            "refit_reduction": 1.0 - fit_wrong["residual_deg"] / clip_wrong[0]
            if clip_wrong[0] else float("nan"),
        })
    # noiseless positive control for the mount-refit method itself: with a perfect attitude the
    # 3-DoF camera correction must be recovered exactly.  The drifting data control above shows
    # what happens when that assumption fails.
    t = np.arange(0.0, 10.0, 1 / 30.0)
    R_bw = np.asarray([
        Rotation.from_euler("z", 0.7 * np.sin(0.5 * k)).as_matrix()
        @ Rotation.from_rotvec([0.5 * np.sin(0.8 * k), 0.3 * np.cos(0.6 * k), 0.0]).as_matrix()
        for k in t])
    R_cb = Rotation.from_rotvec([0.2, -0.1, 0.05]).as_matrix()
    L = Rotation.from_rotvec([0.4, 0.3, -0.2]).as_matrix()
    E_true = Rotation.from_rotvec([np.deg2rad(5.0), 0.0, 0.0]).as_matrix()
    R_est = np.einsum("ij,njk->nik", L, R_bw @ R_cb)
    b3n = R_bw[:, :, 2]

    def c_noiseless(rv):
        E = Rotation.from_rotvec(np.asarray(rv, float)).as_matrix()
        return np.einsum("nij,jk,k->ni", R_est, E, (np.asarray(R_cb) @ E_true).T @ E3)

    ref_noiseless = mount_refit(c_noiseless, b3n)
    out["mount_refit_noiseless"] = {
        "E_true_deg": 5.0, "E_recovered_deg": ref_noiseless["E_deg"],
        "residual_deg": ref_noiseless["residual_deg"]}

    out["mount_error_control"] = {
        "n": len(ctrl),
        "clips": ctrl,
        "summary": {
            "seg2_over_clip_correct_median": float(np.median([x["seg2_over_clip_correct"] for x in ctrl])),
            "seg2_over_clip_wrong_median": float(np.median([x["seg2_over_clip_wrong"] for x in ctrl])),
            "recovered_E_deg_median": float(np.median([x["refit_recovered_E_deg"] for x in ctrl])),
            "refit_reduction_median": float(np.median([x["refit_reduction"] for x in ctrl])),
        } if ctrl else {},
    }

    (OUT / "secondary.json").write_text(json.dumps(out, indent=1, default=float))
    print(json.dumps({k: out[k] for k in ("forward_loo", "all4_loo", "within_mount",
                                         "jit_plus", "segment_fit_by_mount")}, indent=1,
                     default=float))


if __name__ == "__main__":
    main()
