"""Signal-weighted tilt gain for generated clips, from stored tilt-reader rows.

Usage:  python score_tilt_gain.py REPO x01|t01 READER_ROWS_DIR OUT_CSV
REPO is a checkout of branch track-t-generator-scaleup. No video or GPU is needed.

gain = sum_axes cov(required, shown) / sum_axes var(required), pitch and roll pooled, each axis
with its own offset. An axis with no commanded signal gets no weight. The earlier score averaged
the two axis slopes equally, which is unstable when one axis barely moves.
Eligibility is the earlier rule, unchanged: >=24 frames, >=2 deg spread of required lean, >=12
frames and >=20% of frames needing >=10 deg of tilt.
"""
import json, sys
from collections import defaultdict
from pathlib import Path
import numpy as np, pandas as pd

repo, which, rows_dir, out = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]), sys.argv[4]
sys.dont_write_bytecode = True
sys.path[:0] = [str(repo), str(repo / "experiments")]
from src.perception.frames import camera_to_body_pitched
from src.verdict import depicted_lean_from_gravity
import t01_paths as t1, x01_common_paths as x1
R_CB = camera_to_body_pitched(0.0)
SAME_SHAPE = {"arc", "arc_neg", "climb_turn"}


def required():
    """path -> (required lean, required tilt deg, family, in design envelope); camera models share it."""
    if which == "x01":
        d = np.load(repo / "results/x01/paths.npz")
        s = json.loads((repo / "results/x01/paths_summary.json").read_text())
        return {m["path"]: (d[f"solarwm__{m['path']}__lean_req"], d[f"solarwm__{m['path']}__tilt_req"],
                            m["family"], m["in_envelope"]) for m in s if m["model"] == "solarwm"}
    env = {m["path"]: m["in_envelope"] for m in json.loads(
        (repo / "results/t01/paths_summary.json").read_text()) if m["model"] == "solarwm"}
    req = {}
    for name, fam, peak in t1.PATHS:
        if name not in env or fam in ("hover", "cruise", "climb", "descend"):
            continue
        if fam == "real":   # needs the UZH truth logs, so skipped where they are absent
            try:
                r = x1.real_path(t1.REAL_FLIGHTS[name], 81, 1 / 16, 15.0, (10.0, 28.0))
            except Exception as e:
                print("skipped", name, type(e).__name__); continue
        else:
            r = t1.instantiate(fam, float(peak), 81, 1 / 16, t1.REST_S_CAMERA, 80 / 16, t1.V0_CAMERA)
        req[name] = (r["lean_req"], r["tilt_req"], fam, env[name])
    for swap, base in t1.SCENE_SWAPS:
        if base in req:
            req[swap] = req[base]
    return req


def score(x, y, tilt):
    n = min(len(x), len(y)); x, y, tilt = x[:n], y[:n], np.asarray(tilt)[:n]
    ok = np.isfinite(x).all(1) & np.isfinite(y).all(1); x, y, tilt = x[ok], y[ok], tilt[ok]
    a, b = x - x.mean(0), y - y.mean(0)
    xy, xx = (a * b).sum(0), (a * a).sum(0)
    axis = [xy[i] / xx[i] if np.degrees(a[:, i].std()) >= 2 else np.nan for i in (0, 1)]
    spread = np.degrees(np.sqrt(np.linalg.eigvalsh(np.cov(x.T))[-1]))
    return dict(gain=xy.sum() / xx.sum(), pitch_gain=axis[0], roll_gain=axis[1], frames=len(x),
                eligible=bool(len(x) >= 24 and spread >= 2 and (tilt >= 10).sum() >= 12 and (tilt >= 10).mean() >= .2))


def interval(v, c, n=5000):
    v, c = np.asarray(v), np.asarray(c); u = np.unique(c); rng = np.random.default_rng(1)
    g = {k: v[c == k] for k in u}
    d = [np.median(np.concatenate([g[k] for k in rng.choice(u, len(u))])) for _ in range(n)]
    return np.median(v), *np.percentile(d, [2.5, 97.5]), len(u)


frames = defaultdict(dict)
for f in sorted(rows_dir.rglob("*.jsonl")):
    for line in f.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            if (r["model"] in ("solarwm", "sana") and not r["tag"].startswith("probe")
                        and r.get("frame_std", 1) > 0):   # drops probe clips and black frames
                frames[(r["model"], r["tag"], r["clip_id"])][int(Path(r["frame"]).stem)] = r["gravity_up_cam"]
req, recs, shown = required(), [], {}
for (model, tag, cid), fr in sorted(frames.items()):
    path = cid[:-4] if cid.endswith("__S1") else cid
    if path not in req:
        continue
    y = np.full((max(fr) + 1, 2), np.nan); ix = sorted(fr)
    y[ix] = depicted_lean_from_gravity(np.array([fr[i] for i in ix], float), R_CB)
    x, tilt, fam, env = req[path]
    shown[(model, tag, cid)] = y
    recs.append(dict(model=model, tag=tag, clip_id=cid, path=path.replace("__S2", ""), family=fam,
                     in_envelope=env, **score(x, y, tilt)))
t = pd.DataFrame(recs); t.round(4).to_csv(out, index=False)
for model, g in t[t.eligible & t.in_envelope].groupby("model"):
    pairs = [score(req[b.path][0], shown[(a.model, a.tag, a.clip_id)], req[b.path][1])
             for a in g.itertuples() for b in g.drop_duplicates("path").itertuples()
             if a.family != b.family and not {a.family, b.family} <= SAME_SHAPE]
    # The 50-path set gives every turning path the same forward-tilt profile, so only the roll
    # axis tells one path from another there: read the mismatched-path null on roll.
    for label, col in (("both axes", "gain"), ("roll only", "roll_gain")):
        h = g[g[col].notna()]
        m, lo, hi, k = interval(h[col], h.path)
        print(f"{model}, {label}: {len(h)} clips, {k} paths, gain {m:.2f} [{lo:.2f}, {hi:.2f}]"
              f"{' (descriptive, under 10 paths)' if k < 10 else ''}; "
              f"mismatched-path null {np.nanmedian([q[col] for q in pairs]):.2f}")
