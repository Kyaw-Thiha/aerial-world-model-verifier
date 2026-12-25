"""Track R, R04: the R1/R2/R3 tables.

Reads only the committed result CSVs (results/r/*.csv, results/x01/score.json) and writes
results/r/r1_*.csv, r2_generated.csv, r3_quality_vs_gain.csv + r_summary.json.

    PYTHONPATH=. pixi run python experiments/r04_tables.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results/r"
RNG = np.random.default_rng(1)
NBOOT = 5000


# ------------------------------------------------------------------ helpers
def q90(v):
    v = np.asarray([x for x in v if np.isfinite(x)], float)
    return float(np.quantile(v, 0.90)) if len(v) >= 8 else float("nan")


def loso_flags(df, score, cluster="seed", feasible="condition"):
    """Threshold = 90th percentile of the other clusters' feasible scores (leave-one-out)."""
    feas = df[df[feasible] == "feasible"]
    out = np.zeros(len(df), bool)
    tau = np.full(len(df), np.nan)
    for i, row in df.iterrows():
        other = feas[feas[cluster] != row[cluster]][score].dropna()
        t = q90(other)
        tau[i] = t
        s = row[score]
        out[i] = bool(np.isfinite(s) and np.isfinite(t) and s > t)
    return out, tau


def lofo_threshold(df, score, cluster="flight", feasible="condition", q=0.90,
                   feas_value="feasible"):
    feas = df[df[feasible] == feas_value]
    return {c: float(np.quantile(g[score].dropna(), q)) if g[score].notna().sum() >= 5
            else float("nan") for c, g in feas.groupby(cluster)}


def rate(k, n):
    return {"k": int(k), "n": int(n), "rate": float(k) / n if n else float("nan")}


def boot_rate(flags, clusters, keep=None):
    """Cluster bootstrap of a proportion: resample clusters with replacement."""
    flags = np.asarray(flags, bool)
    clusters = np.asarray(clusters)
    if keep is not None:
        flags, clusters = flags[keep], clusters[keep]
    uniq = np.unique(clusters)
    if len(uniq) < 2:
        return (float("nan"), float("nan"), len(uniq))
    rates = []
    for _ in range(NBOOT):
        pick = RNG.choice(uniq, size=len(uniq), replace=True)
        idx = np.concatenate([np.flatnonzero(clusters == p) for p in pick])
        rates.append(flags[idx].mean() if len(idx) else np.nan)
    lo, hi = np.nanquantile(rates, [0.025, 0.975])
    return (float(lo), float(hi), len(uniq))


def auc_score(pos, neg):
    """Rank AUC: P(score_pos > score_neg), ties at one half."""
    pos = np.asarray([x for x in pos if np.isfinite(x)], float)
    neg = np.asarray([x for x in neg if np.isfinite(x)], float)
    n1, n0 = len(pos), len(neg)
    if n1 < 3 or n0 < 3:
        return float("nan")
    allv = np.concatenate([pos, neg])
    order = np.argsort(allv, kind="mergesort")
    ranks = np.empty(len(allv), float)
    ranks[order] = np.arange(1, len(allv) + 1)
    # average ranks for ties
    sv = allv[order]
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = (i + 1 + j + 1) / 2.0
        i = j + 1
    u = ranks[:n1].sum() - n1 * (n1 + 1) / 2.0
    return float(u / (n1 * n0))


def boot_auc(pos, neg, pcl, ncl):
    uniq = np.unique(np.concatenate([pcl, ncl]))
    if len(uniq) < 2:
        return (float("nan"), float("nan"))
    out = []
    for _ in range(min(NBOOT, 2000)):
        pick = RNG.choice(uniq, size=len(uniq), replace=True)
        pi = np.concatenate([np.flatnonzero(pcl == p) for p in pick])
        ni = np.concatenate([np.flatnonzero(ncl == p) for p in pick])
        out.append(auc_score(np.asarray(pos)[pi], np.asarray(neg)[ni]))
    lo, hi = np.nanquantile(out, [0.025, 0.975])
    return (float(lo), float(hi))


# ------------------------------------------------------------------ load
def _norm_chk(df):
    df = df.rename(columns={"flagged": "flag"})
    df["flag"] = df["flag"].astype(str).str.lower().eq("true")
    df["testable"] = df["testable"].astype(str).str.lower().eq("true")
    return df


def load_sim():
    chk = _norm_chk(pd.read_csv(R / "checka_sim.csv"))
    pose = pd.read_csv(R / "pose_sim.csv")
    orc = pd.read_csv(R / "pose_sim_oracle.csv")
    qual = pd.read_csv(R / "quality_sim.csv") if (R / "quality_sim.csv").exists() else None
    base = pose[["clip_id", "ate_norm", "auc30", "auc30_rot", "auc30_trans", "rot_med_deg",
                 "cos_sim", "error"]].rename(columns={"error": "pose_error"})
    d = chk.merge(base, on="clip_id", how="left", suffixes=("", "_pose"))
    o = orc[["clip_id", "auc30", "auc30_rot", "auc30_trans", "rot_med_deg"]].rename(
        columns={"auc30": "oracle_auc30", "auc30_rot": "oracle_auc30_rot",
                 "auc30_trans": "oracle_auc30_trans", "rot_med_deg": "oracle_rot_med"})
    d = d.merge(o, on="clip_id", how="left")
    if qual is not None:
        q = qual[["clip_id", "musiq_med", "lpips_t", "lpips_drift", "error"]].rename(
            columns={"error": "quality_error"})
        d = d.merge(q, on="clip_id", how="left")
    return d


def load_real():
    chk = _norm_chk(pd.read_csv(R / "checka_real.csv"))
    pose = pd.read_csv(R / "pose_real.csv")
    qual = pd.read_csv(R / "quality_real.csv") if (R / "quality_real.csv").exists() else None
    d = chk.merge(pose[["clip_id", "condition", "ate_norm", "auc30_trans", "trans_med_deg"]],
                  on=["clip_id", "condition"], how="left")
    if qual is not None:
        d = d.merge(qual[["clip_id", "condition", "musiq_med", "lpips_t", "lpips_drift"]],
                    on=["clip_id", "condition"], how="left")
    return d


# ------------------------------------------------------------------ R1
SCORES = {
    "B1_ate_norm": ("ate_norm", True),
    "B1_1minusAUC30": ("auc30", False),
    "B1_rot_med_deg": ("rot_med_deg", True),
    "B1_cos_sim": ("cos_sim", False),
    "B1_oracle_1minusAUC30": ("oracle_auc30", False),
    "B1_oracle_rot_med_deg": ("oracle_auc30_rot", False),
    "B1_oracle_rotation_error_deg": ("oracle_rot_med", True),
    "B3_musiq_neg": ("musiq_med", False),
    "B3_lpips_t": ("lpips_t", True),
    "B3_lpips_drift": ("lpips_drift", True),
}


def r1(sim, real):
    rows, det = [], []
    # real thresholds (leave-one-flight-out on feasible real clips)
    real_thr = {}
    for name, (col, high) in SCORES.items():
        if col not in real.columns:
            continue
        r = real.copy()
        if col.startswith("oracle") or col == "rot_med_deg":
            continue
        r["score"] = r[col] if high else -r[col]
        thr = lofo_threshold(r, "score", "flight", "condition", feas_value="real")
        real_thr[name] = thr
        feas = r[r.condition == "real"].dropna(subset=["score"])
        flags = [bool(s > thr.get(f, np.nan)) if np.isfinite(thr.get(f, np.nan)) else False
                 for s, f in zip(feas.score, feas.flight)]
        lo, hi, nc = boot_rate(flags, feas.flight.values)
        rows.append({"baseline": name, "population": "real_feasible_TII",
                     "k": int(np.sum(flags)), "n": len(flags),
                     "rate": float(np.mean(flags)) if flags else np.nan,
                     "lo": lo, "hi": hi, "clusters": nc, "rule": "LOFO q90"})
    # sim: LOSO thresholds and detection
    for name, (col, high) in SCORES.items():
        if col not in sim.columns:
            continue
        s = sim[sim.arm == "A_reader"].copy()       # one row per clip
        s["score"] = s[col] if high else -s[col]
        flags, tau = loso_flags(s, "score", "seed", "condition")
        s = s.assign(flag=flags, tau=tau)
        feas = s.condition == "feasible"
        lo, hi, nc = boot_rate(s.flag.values, s.seed.values, feas.values)
        rows.append({"baseline": name, "population": "sim_feasible",
                     "k": int(s.flag[feas].sum()), "n": int(feas.sum()),
                     "rate": float(s.flag[feas].mean()), "lo": lo, "hi": hi, "clusters": nc,
                     "rule": "LOSO q90"})
        feas_med = float(np.nanmedian(s[feas].score))
        for cond, g in s[s.condition != "feasible"].groupby("condition"):
            lo, hi, nc = boot_rate(g.flag.values, g.seed.values)
            det.append({"baseline": name, "condition": cond, "k": int(g.flag.sum()),
                        "n": len(g), "rate": float(g.flag.mean()), "lo": lo, "hi": hi,
                        "clusters": nc, "rule": "LOSO q90",
                        "median_score": float(np.nanmedian(g.score)),
                        "feasible_median_score": feas_med,
                        "separation": float(np.nanmedian(g.score)) - feas_med})
        # detection restricted to the clips where Check A has a defined verdict
        chk = sim[sim.arm == "A_reader"][["clip_id", "testable", "condition"]]
        s2 = s.merge(chk[["clip_id", "testable"]], on="clip_id", how="left", suffixes=("", "_ca"))
        for cond in ("tilt_removed", "mirrored_roll"):
            g = s2[(s2.condition == cond) & (s2.testable_ca == True)]  # noqa: E712
            if len(g):
                det.append({"baseline": name, "condition": f"CHECK_A_TESTABLE:{cond}",
                            "k": int(g.flag.sum()), "n": len(g),
                            "rate": float(g.flag.mean()), "lo": np.nan, "hi": np.nan,
                            "clusters": g.seed.nunique(), "rule": "LOSO q90, Check-A-testable only",
                            "median_score": float(np.nanmedian(g.score)),
                            "feasible_median_score": feas_med,
                            "separation": float(np.nanmedian(g.score)) - feas_med})
        # AUC over seeds (declared anomalies only)
        for cond in ("tilt_removed", "mirrored_roll"):
            p = s[s.condition == cond]
            n = s[feas]
            a = auc_score(p.score, n.score)
            lo, hi = boot_auc(p.score.values, n.score.values, p.seed.values, n.seed.values)
            det.append({"baseline": name, "condition": f"AUC_vs_feasible:{cond}",
                        "k": "", "n": f"{len(p)}/{len(n)}", "rate": a, "lo": lo, "hi": hi,
                        "clusters": len(set(p.seed) | set(n.seed)), "rule": "rank AUC"})
        # transfer: real LOFO threshold applied to sim defects
        if name in real_thr:
            thr_vals = np.array([real_thr[name].get(s.flight.iloc[0] if "flight" in s else "", np.nan)])
            # a single pooled real threshold when the sim clips have no flight
            pooled = np.nanquantile([v for v in real_thr[name].values() if np.isfinite(v)], 0.90) \
                if any(np.isfinite(list(real_thr[name].values()))) else np.nan
            tf = s.score > pooled if np.isfinite(pooled) else pd.Series(False, index=s.index)
            for cond, g in s.assign(tf=tf).groupby("condition"):
                det.append({"baseline": name, "condition": f"transfer_real_q90:{cond}",
                            "k": int(g.tf.sum()), "n": len(g), "rate": float(g.tf.mean()),
                            "lo": np.nan, "hi": np.nan, "clusters": g.seed.nunique(),
                            "rule": "pooled real q90"})
    # Check A arms and B2 (binary, no threshold)
    for arm in ("A_reader", "A_prop_anchor", "A_prop_level"):
        s = sim[sim.arm == arm]
        feas = s.condition == "feasible"
        lo, hi, nc = boot_rate(s.flag.values, s.seed.values, feas.values)
        rows.append({"baseline": f"CheckA:{arm}", "population": "sim_feasible",
                     "k": int(s.flag[feas].sum()), "n": int(feas.sum()),
                     "rate": float(s.flag[feas].mean()), "lo": lo, "hi": hi, "clusters": nc,
                     "rule": "BH q=0.10 (its own)"})
        for cond, g in s[s.condition != "feasible"].groupby("condition"):
            lo, hi, nc = boot_rate(g.flag.values, g.seed.values)
            det.append({"baseline": f"CheckA:{arm}", "condition": cond,
                        "k": int(g.flag.sum()), "n": len(g), "rate": float(g.flag.mean()),
                        "lo": lo, "hi": hi, "clusters": nc, "rule": "BH q=0.10"})
        for cond in ("tilt_removed", "mirrored_roll"):
            g = s[(s.condition == cond) & s.testable]
            if len(g):
                det.append({"baseline": f"CheckA:{arm}", "condition": f"CHECK_A_TESTABLE:{cond}",
                            "k": int(g.flag.sum()), "n": len(g), "rate": float(g.flag.mean()),
                            "lo": np.nan, "hi": np.nan, "clusters": g.seed.nunique(),
                            "rule": "BH q=0.10, testable only"})
        testable = s.groupby("condition").testable.agg(["sum", "count"])
        det.append({"baseline": f"CheckA:{arm}", "condition": "TESTABLE",
                    "k": int(testable["sum"].sum()), "n": int(testable["count"].sum()),
                    "rate": float(testable["sum"].sum() / max(testable["count"].sum(), 1)),
                    "lo": np.nan, "hi": np.nan, "clusters": len(s.seed.unique()),
                    "rule": "defined verdict"})
    # real Check A by condition
    rs = real[real.condition.isin(["real", "tilt_removal", "mirror_roll", "scale_0.5",
                                   "scale_1.5", "yaw_control", "null_edit"])]
    for cond, g in rs.groupby("condition"):
        lo, hi, nc = boot_rate(g.flag.values, g.flight.values)
        rows.append({"baseline": "CheckA:A_reader", "population": f"real_TII:{cond}",
                     "k": int(g.flag.sum()), "n": len(g), "rate": float(g.flag.mean()),
                     "lo": lo, "hi": hi, "clusters": nc, "rule": "BH q=0.10"})
    pd.DataFrame(rows).to_csv(R / "r1_rates.csv", index=False)
    pd.DataFrame(det).to_csv(R / "r1_detection.csv", index=False)

    # 2x2: where does each baseline agree with Check A on the clips Check A can score?
    agree = []
    s = sim[sim.arm == "A_reader"].copy()
    s["score_ate"] = s.ate_norm
    s["score_auc"] = -s.auc30
    s["score_musiq"] = -s.musiq_med if "musiq_med" in s else np.nan
    for name, col in (("B1_ate_norm", "score_ate"), ("B1_1minusAUC30", "score_auc"),
                      ("B3_musiq_neg", "score_musiq")):
        if col not in s:
            continue
        flags, tau = loso_flags(s.assign(score=s[col]), "score", "seed", "condition")
        t = s.assign(bflag=flags)
        for cond in ("tilt_removed", "mirrored_roll", "tilt_scaled", "partial"):
            g = t[(t.condition == cond) & t.testable]
            agree.append({"baseline": name, "condition": cond,
                          "checkA_and_baseline": int((g.flag & g.bflag).sum()),
                          "checkA_only": int((g.flag & ~g.bflag).sum()),
                          "baseline_only": int((~g.flag & g.bflag).sum()),
                          "neither": int((~g.flag & ~g.bflag).sum()), "n": len(g)})
    pd.DataFrame(agree).to_csv(R / "r1_agreement.csv", index=False)


# ------------------------------------------------------------------ R2
def r2(sim, real):
    score = json.loads((ROOT / "results/x01/score.json").read_text())
    pose = pd.read_csv(R / "pose_gen.csv") if (R / "pose_gen.csv").exists() else pd.DataFrame()
    qual = pd.read_csv(R / "quality_gen.csv") if (R / "quality_gen.csv").exists() else pd.DataFrame()
    # real-flight acceptance thresholds (the baselines' own deployed rules)
    # the real flights have a translation-only AUC, so the acceptance rule is set on that
    # channel; the generated clips report both the published aggregate and the like-for-like
    # translation channel, and both pass rules are tabulated.
    real_auc_t = real[real.condition == "real"].auc30_trans.dropna()
    thr_auc_t = float(np.quantile(real_auc_t, 0.10)) if len(real_auc_t) >= 8 else np.nan
    thr_auc = thr_auc_t
    mus = real[real.condition == "real"].get("musiq_med", pd.Series(dtype=float)).dropna()
    thr_mus = float(np.quantile(mus, 0.05)) if len(mus) >= 8 else np.nan
    lpt = real[real.condition == "real"].get("lpips_t", pd.Series(dtype=float)).dropna()
    thr_lpt = float(np.quantile(lpt, 0.95)) if len(lpt) >= 8 else np.nan
    rows = []
    for model, m in score["models"].items():
        for c in m["clips"]:
            clip = c["clip_id"]
            path = c.get("path", clip.split("__")[0])
            row = {"model": model, "clip_id": clip, "path": path,
                   "family": c.get("family"), "gain": c.get("gain"),
                   "testable": c.get("testable"), "in_envelope": c.get("in_envelope"),
                   "peak_tilt_req_deg": c.get("peak_tilt_req_deg")}
            p = pose[(pose.model == model) & (pose.clip_id == clip)] if len(pose) else pd.DataFrame()
            if len(p):
                row["B1_1minusAUC30"] = 1 - p.auc30.iloc[0]
                row["B1_1minusAUC30_trans"] = 1 - p.auc30_trans.iloc[0]
                row["B1_ate_norm"] = p.ate_norm.iloc[0]
                row["B1_pass"] = bool(p.auc30_trans.iloc[0] >= thr_auc) if np.isfinite(thr_auc) else np.nan
                row["B1_pass_published"] = bool(p.auc30.iloc[0] >= thr_auc) if np.isfinite(thr_auc) else np.nan
            q = qual[(qual.model == model) & (qual.clip_id == clip)] if len(qual) else pd.DataFrame()
            if len(q):
                row["musiq"] = q.musiq_med.iloc[0]
                row["lpips_t"] = q.lpips_t.iloc[0]
                row["B3_musiq_pass"] = bool(q.musiq_med.iloc[0] >= thr_mus) if np.isfinite(thr_mus) else np.nan
                row["B3_lpips_pass"] = bool(q.lpips_t.iloc[0] <= thr_lpt) if np.isfinite(thr_lpt) else np.nan
            g = row.get("gain")
            row["checkA_near_zero_gain"] = bool(np.isfinite(g) and abs(g) < 0.2) if g == g else np.nan
            row["checkA_in_band"] = bool(np.isfinite(g) and 0.5 <= g <= 1.5) if g == g else np.nan
            rows.append(row)
    g = pd.DataFrame(rows)
    g.to_csv(R / "r2_clips.csv", index=False)
    cells = {"thresholds": {"B1_auc30_accept_min": thr_auc, "B3_musiq_accept_min": thr_mus,
                            "B3_lpips_t_accept_max": thr_lpt}}
    tab = []
    for model, m in g.groupby("model"):
        for bname, pcol in (("B1_pose_adherence", "B1_pass"),
                            ("B1_pose_adherence_published_AUC30", "B1_pass_published"),
                            ("B3_musiq", "B3_musiq_pass"),
                            ("B3_lpips_t", "B3_lpips_pass")):
            if pcol not in m:
                continue
            sub = m[m[pcol].notna() & m.checkA_near_zero_gain.notna()]
            tab.append({"model": model, "baseline": bname,
                        "pass_baseline_fail_tilt": int((sub[pcol] & sub.checkA_near_zero_gain).sum()),
                        "fail_baseline_fail_tilt": int((~sub[pcol] & sub.checkA_near_zero_gain).sum()),
                        "pass_both": int((sub[pcol] & sub.checkA_in_band).sum()),
                        "fail_baseline_pass_tilt": int((~sub[pcol] & sub.checkA_in_band).sum()),
                        "n": len(sub),
                        "n_near_zero_gain": int(sub.checkA_near_zero_gain.sum()),
                        "n_in_band": int(sub.checkA_in_band.sum()),
                        "n_neither": int(len(sub) - sub.checkA_near_zero_gain.sum()
                                         - sub.checkA_in_band.sum())})
    pd.DataFrame(tab).to_csv(R / "r2_table.csv", index=False)
    cells["table"] = tab
    (R / "r2_summary.json").write_text(json.dumps(cells, indent=1, default=float))


# ------------------------------------------------------------------ R3
def spearman(a, b):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 5:
        return float("nan")
    from scipy.stats import spearmanr
    return float(spearmanr(a[ok], b[ok]).statistic)


def boot_spearman(a, b, cl):
    a, b, cl = np.asarray(a, float), np.asarray(b, float), np.asarray(cl)
    uniq = np.unique(cl)
    out = []
    for _ in range(2000):
        pick = RNG.choice(uniq, size=len(uniq), replace=True)
        idx = np.concatenate([np.flatnonzero(cl == p) for p in pick])
        out.append(spearman(a[idx], b[idx]))
    lo, hi = np.nanquantile(out, [0.025, 0.975])
    return float(lo), float(hi)


def r3():
    g = pd.read_csv(R / "r2_clips.csv")
    rows = []
    for metric in ("musiq", "lpips_t"):
        if metric not in g:
            continue
        for model, m in g.groupby("model"):
            sub = m.dropna(subset=[metric, "gain"])
            sub = sub[sub.testable == True]  # noqa: E712
            if len(sub) < 5:
                continue
            rho = spearman(sub[metric], sub.gain)
            lo, hi = boot_spearman(sub[metric], sub.gain, sub.path)
            rows.append({"metric": metric, "model": model, "n": len(sub),
                         "paths": sub.path.nunique(), "spearman": rho, "lo": lo, "hi": hi,
                         "descriptive": sub.path.nunique() < 10})
    pd.DataFrame(rows).to_csv(R / "r3_quality_vs_gain.csv", index=False)


def main():
    sim = load_sim()
    real = load_real()
    r1(sim, real)
    r2(sim, real)
    r3()
    print("wrote", sorted(p.name for p in R.glob("r[123]_*")))


if __name__ == "__main__":
    main()
