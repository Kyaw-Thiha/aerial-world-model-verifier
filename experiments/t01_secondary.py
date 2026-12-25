"""Secondary T01 results promised by docs/scoring_rule_t01.md, from the stored tilt-gain CSV.

Usage:  pixi run python experiments/t01_secondary.py REPO
Writes REPO/results/t01/tilt_gain_secondary.csv. The main result stays results/t01/tilt_gain.csv.
"""
import json, sys
from collections import defaultdict
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]
from src.perception.frames import camera_to_body_pitched
from src.verdict import depicted_lean_from_gravity
import t01_paths as t1, x01_common_paths as x1

R_CB = camera_to_body_pitched(0.0)
SAME_SHAPE = {"arc", "arc_neg", "climb_turn"}
CSV = ROOT / "results/t01/tilt_gain.csv"
OUT = ROOT / "results/t01/tilt_gain_secondary.csv"


def required():
    """path -> (required lean, required tilt deg, family, in design envelope); camera models share it."""
    env = {m["path"]: m["in_envelope"] for m in json.loads(
        (ROOT / "results/t01/paths_summary.json").read_text()) if m["model"] == "solarwm"}
    req = {}
    for name, fam, peak in t1.PATHS:
        if name not in env or fam in ("hover", "cruise", "climb", "descend"):
            continue
        if fam == "real":
            try:
                r = x1.real_path(t1.REAL_FLIGHTS[name], 81, 1 / 16, 15.0, (10.0, 28.0))
            except Exception:
                continue
        else:
            r = t1.instantiate(fam, float(peak), 81, 1 / 16, t1.REST_S_CAMERA, 80 / 16, t1.V0_CAMERA)
        req[name] = (r["lean_req"], r["tilt_req"], fam, env[name])
    for swap, base in t1.SCENE_SWAPS:
        if base in req:
            req[swap] = req[base]
    return req


def axis_gain(x, y):
    """Both-axes signal-weighted gain and the roll-only slope, with the main score's 2 deg roll gate."""
    n = min(len(x), len(y)); x, y = np.asarray(x)[:n], np.asarray(y)[:n]
    ok = np.isfinite(x).all(1) & np.isfinite(y).all(1); x, y = x[ok], y[ok]
    a, b = x - x.mean(0), y - y.mean(0)
    xy, xx = (a * b).sum(0), (a * a).sum(0)
    roll = float(xy[1] / xx[1]) if np.degrees(a[:, 1].std()) >= 2 else np.nan
    return float(xy.sum() / xx.sum()), roll


def boot_median(values, clusters, n=5000):
    """Path-clustered median and 95% interval, the rule's seed 1 and 5,000 resamples."""
    values, clusters = np.asarray(values, float), np.asarray(clusters)
    u = np.unique(clusters); grp = {k: values[clusters == k] for k in u}
    rng = np.random.default_rng(1)
    d = [np.median(np.concatenate([grp[k] for k in rng.choice(u, len(u))])) for _ in range(n)]
    return float(np.median(values)), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5)), len(u)


rows = []


def add(analysis, model, group, value, lo=np.nan, hi=np.nan, n_clips=np.nan, n_paths=np.nan, note=""):
    rows.append(dict(analysis=analysis, model=model, group=group, n_clips=n_clips, n_paths=n_paths,
                     value=round(float(value), 4) if np.isfinite(value) else np.nan,
                     lo=round(float(lo), 4) if np.isfinite(lo) else np.nan,
                     hi=round(float(hi), 4) if np.isfinite(hi) else np.nan, note=note))


def add_median(analysis, model, group, sub, col, note=""):
    h = sub[sub[col].notna()]
    if h.empty:
        return
    m, lo, hi, k = boot_median(h[col].values, h.path.values)
    add(analysis, model, group, m, lo, hi, len(h), k, note)


t = pd.read_csv(CSV)
sel = t[t.eligible & t.in_envelope].copy()
main = sel[sel.family != "real"].copy()
req = required()

frames = defaultdict(dict)
need = set(zip(sel.model, sel.tag, sel.clip_id))
for f in sorted((ROOT / "results/t01/depicted").rglob("*.jsonl")):
    for line in f.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        key = (r["model"], r["tag"], r["clip_id"])
        if key in need and r.get("frame_std", 1) > 0:
            frames[key][int(Path(r["frame"]).stem)] = r["gravity_up_cam"]

shown = {}
for key, fr in frames.items():
    ix = sorted(fr)
    y = np.full((max(fr) + 1, 2), np.nan)
    y[ix] = depicted_lean_from_gravity(np.array([fr[i] for i in ix], float), R_CB)
    shown[key] = y

# Main score, the real UZH path, and the mismatched-path null.
main_stats = {}
for model, sub in main.groupby("model"):
    for col, label in (("gain", "both_axes"), ("roll_gain", "roll_only")):
        h = sub[sub[col].notna()]
        m, lo, hi, k = boot_median(h[col].values, h.path.values)
        main_stats[(model, label)] = (m, lo, hi)
        add("main", model, label, m, lo, hi, len(h), k, "designed paths only")
    fits = int(((sub.gain >= 0.5) & (sub.gain <= 1.5)).sum())
    add("main_fits", model, "gain_0.5_to_1.5", fits / len(sub), n_clips=len(sub),
        n_paths=sub.path.nunique(), note=f"{fits} of {len(sub)} clips")

for model, sub in sel.groupby("model"):
    for col, label in (("gain", "both_axes"), ("roll_gain", "roll_only")):
        h = sub[sub[col].notna()]
        m, lo, hi, k = boot_median(h[col].values, h.path.values)
        add("main_with_real_path", model, label, m, lo, hi, len(h), k,
            "designed paths plus real_uzh_of3")

for r in sel[sel.path == "real_uzh_of3"].itertuples():
    add("real_uzh_of3", r.model, f"{r.tag}_both_axes", r.gain, n_clips=1, n_paths=1,
        note=f"tag {r.tag}, path real_uzh_of3")
    add("real_uzh_of3", r.model, f"{r.tag}_roll_only", r.roll_gain, n_clips=1, n_paths=1,
        note=f"tag {r.tag}, path real_uzh_of3")

nulls = {}
for model, g in sel.groupby("model"):
    pairs = []
    for a in g.itertuples():
        ya = shown[(a.model, a.tag, a.clip_id)]
        for b in g.drop_duplicates("path").itertuples():
            if a.family != b.family and not {a.family, b.family} <= SAME_SHAPE:
                pairs.append(axis_gain(req[b.path][0], ya))
    for i, label in ((0, "both_axes"), (1, "roll_only")):
        val = float(np.nanmedian([p[i] for p in pairs]))
        nulls[(model, label)] = val
        add("mismatched_path_null", model, label, val, n_clips=len(g), n_paths=g.path.nunique(),
            note="with real_uzh_of3; cyclic cross-family pairing")

for model in sorted(main.model.unique()):
    m, lo, hi = main_stats[(model, "both_axes")]
    rlo = main_stats[(model, "roll_only")][1]
    null_roll = nulls[(model, "roll_only")]
    response = "responds to the path" if rlo > max(0.0, null_roll) else "unclear"
    amount = ("under-tilts" if hi < 0.7 else
              "about right" if lo >= 0.7 and hi <= 1.3 else "unclear")
    add("verdict", model, "response", np.nan, note=response)
    add("verdict", model, "amount", np.nan, note=amount)

# Old equal-weight score (both axis slopes ungated, as X01/R2/Q4) and tilt-magnitude correlation.
recs = []
for r in main.itertuples():
    fr = frames.get((r.model, r.tag, r.clip_id))
    if not fr:
        continue
    y = shown[(r.model, r.tag, r.clip_id)]
    key_path = r.clip_id[:-4] if r.clip_id.endswith("__S1") else r.clip_id
    x, tilt, _, _ = req[key_path]
    n = min(len(x), len(y)); xx, yy, tt = x[:n], y[:n], np.asarray(tilt)[:n]
    ok = np.isfinite(xx).all(1) & np.isfinite(yy).all(1); xx, yy, tt = xx[ok], yy[ok], tt[ok]
    slopes = []
    for k in (0, 1):
        A = np.column_stack([xx[:, k], np.ones(len(xx))])
        slopes.append(float(np.linalg.lstsq(A, yy[:, k], rcond=None)[0][0]))
    shown_tilt = np.degrees(np.arcsin(np.clip(np.linalg.norm(yy, axis=1), 0, 1)))
    corr = (float(np.corrcoef(tt, shown_tilt)[0, 1])
            if np.std(tt) > 1e-9 and np.std(shown_tilt) > 1e-9 else np.nan)
    recs.append(dict(model=r.model, tag=r.tag, clip_id=r.clip_id, path=r.path, family=r.family,
                     old=0.5 * (slopes[0] + slopes[1]), corr=corr))
sec = pd.DataFrame(recs)
for model, sub in sec.groupby("model"):
    add_median("old_equal_weight", model, "designed", sub, "old")
    add_median("tilt_magnitude_correlation", model, "designed", sub, "corr")
for (model, fam), sub in sec.groupby(["model", "family"]):
    add_median("old_equal_weight_by_manoeuvre", model, fam, sub, "old")

for (model, fam), sub in main.groupby(["model", "family"]):
    add_median("gain_by_manoeuvre", model, fam, sub, "gain")

ps = pd.DataFrame(json.loads((ROOT / "results/t01/paths_summary.json").read_text()))
peaks = ps[ps.model == "solarwm"].set_index("path")["peak_tilt_deg"].to_dict()
main = main.copy()
main["peak_tilt"] = main.path.map(peaks)
bins = pd.cut(main.peak_tilt, [0, 15, 22, 100], right=False, labels=["<15", "15-22", ">=22"])
for (model, b), sub in main.groupby(["model", bins], observed=True):
    add_median("gain_by_peak_tilt", model, str(b), sub, "gain")

for col, label in (("gain", "both_axes"), ("roll_gain", "roll_only")):
    s42 = main[(main.model == "solarwm") & (main.tag == "s42") & main.clip_id.str.endswith("__S1")].set_index("path")[col]
    s43 = main[(main.model == "solarwm") & (main.tag == "s43") & main.clip_id.str.endswith("__S1")].set_index("path")[col]
    common = sorted(set(s42.index) & set(s43.index))
    d = (s43.loc[common] - s42.loc[common]).dropna()
    m, lo, hi, k = boot_median(d.values, d.index.values)
    rho = float(spearmanr(s42.loc[d.index], s43.loc[d.index]).statistic)
    add("solarwm_seed_agreement", "solarwm", f"{label}_seed43_minus_seed42_median", m, lo, hi,
        2 * len(d), k, f"median_abs_diff={np.median(np.abs(d.values)):.4f}; spearman_rho={rho:.4f}")
    add("solarwm_seed_agreement", "solarwm", f"{label}_spearman_rho", rho, n_paths=k,
        note="seed 42 vs 43 on the same S1 paths")

ns = main[~main.clip_id.str.endswith("__S2")]
for model, sub in ns.groupby("model"):
    add_median("without_scene_swaps", model, "both_axes", sub, "gain")
    add_median("without_scene_swaps", model, "roll_only", sub, "roll_gain")

s42 = main[main.tag == "s42"]
for col, label in (("gain", "both_axes"), ("roll_gain", "roll_only")):
    pv = s42.groupby(["model", "path"])[col].median().unstack("model").dropna()
    common = pv.index
    d = (pv.loc[common, "solarwm"] - pv.loc[common, "sana"]).values
    m, lo, hi, k = boot_median(d, common)
    add("model_paired_difference", "solarwm_minus_sana", f"{label}_seed42_same_paths", m, lo, hi,
        int(s42[s42.path.isin(common)].shape[0]), k, "per-path medians; solarwm minus sana")

out = pd.DataFrame(rows).sort_values(["analysis", "model", "group"]).reset_index(drop=True)
out.to_csv(OUT, index=False)
print(f"wrote {OUT} ({len(out)} rows)")
print(out[out.analysis == "verdict"].to_string(index=False))
