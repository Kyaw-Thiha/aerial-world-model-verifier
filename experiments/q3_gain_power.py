"""Track Q, Part C: the error budget and the power of the tilt-gain estimator.

Pre-registration ``configs/q_start_power_prereg.yaml`` (part_C).  Development data only.

    PYTHONPATH=. pixi run python experiments/q3_gain_power.py --part budget
    PYTHONPATH=. pixi run python experiments/q3_gain_power.py --part power
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.q_common import (OUT, per_axis_slope, sim_clip, sim_rows,  # noqa: E402
                                  spread_deg, write_json)

MIN_REQ_DEG = 3.0
MIN_FRAMES = 24
MIN_SPREAD_DEG = 2.0
MIN_SIGNAL = 12
MIN_SIGNAL_FRAC = 0.2
BLOCK = 17                 # 0.56 s at 30.13 Hz (the measured lean-noise correlation time)
N_BLOCK = 300
G_VALUES = (1.0, 1.1, 1.2, 1.3, 1.5, 0.9, 0.8, 0.7, 0.6, 0.5)
REPLICATES = 200
DYNAMIC_PEAK_DEG = 10.0
MDD_Z = 2.80               # z_0.975 + z_0.80


def eligible(x: np.ndarray) -> dict:
    """X01 amendment-1 eligibility on (n, 2) required-lean frames."""
    tr = np.degrees(np.arcsin(np.clip(np.linalg.norm(x, axis=1), 0.0, 1.0)))
    n = len(x)
    nsig = int((tr >= 10.0).sum())
    sp = spread_deg(x)
    return {"n": n, "n_signal": nsig, "spread_deg": sp,
            "ok": bool(n >= MIN_FRAMES and sp >= MIN_SPREAD_DEG and nsig >= MIN_SIGNAL
                       and nsig / max(n, 1) >= MIN_SIGNAL_FRAC)}


def gain_and_se(x, y) -> tuple[float, float]:
    g, se, _ = per_axis_slope(x, y)
    good = np.isfinite(g) & np.isfinite(se)
    if not good.any():
        return float("nan"), float("nan")
    return float(np.mean(g[good])), float(0.5 * np.sqrt(np.sum(se[good] ** 2)))


def block_se(x, y, rng, n_block=N_BLOCK) -> float:
    """Circular block bootstrap SE of the two-parameter gain, block = 17 frames."""
    n = len(x)
    nb = int(np.ceil(n / BLOCK))
    gains = np.empty(n_block)
    for b in range(n_block):
        starts = rng.integers(0, n, size=nb)
        idx = np.concatenate([(np.arange(s, s + BLOCK) % n) for s in starts])[:n]
        g, _ = gain_and_se(x[idx], y[idx])
        gains[b] = g
    gains = gains[np.isfinite(gains)]
    return float(np.std(gains, ddof=1)) if len(gains) > 1 else float("inf")


def load_sim() -> list[dict]:
    rows = sim_rows()
    out = []
    for r in rows:
        if r["condition"] != "feasible":
            continue
        c = sim_clip(r)
        ok = c["mask"] & np.isfinite(c["lean_reader"]).all(1)
        ok &= np.isfinite(c["lean_true"]).all(1)
        ok &= np.linalg.norm(c["lr"], axis=1) >= MIN_REQ_DEG / 57.3
        x = c["lr"][ok]
        el = eligible(x)
        if not el["ok"]:
            out.append({"clip": r["clip_id"], "cluster": r["cluster"],
                        "maneuver": r["maneuver"], "family": r["family"],
                        "peak": r["peak_tilt_req_deg"], "eligible": False, **el})
            continue
        # the reader's error, orthogonalised against the required lean per axis, so the
        # injected series has gain exactly g (the pre-registration's assertion; the raw
        # reader error is not orthogonal — the reader's own gain on sim is 0.86)
        noise = c["lean_reader"][ok] - c["lean_true"][ok]
        noise_perp = np.empty_like(noise)
        for ax in range(2):
            A = np.column_stack([x[:, ax], np.ones(len(x))])
            beta, *_ = np.linalg.lstsq(A, noise[:, ax], rcond=None)
            noise_perp[:, ax] = noise[:, ax] - A @ beta
        out.append({"clip": r["clip_id"], "cluster": r["cluster"],
                    "maneuver": r["maneuver"], "family": r["family"],
                    "peak": r["peak_tilt_req_deg"], "eligible": True,
                    "x": x, "y1": c["lean_reader"][ok], "yt": c["lean_true"][ok],
                    "noise": noise_perp,
                    "base_gain": gain_and_se(x, c["lean_reader"][ok])[0],
                    "truth_gain": gain_and_se(x, c["lean_true"][ok])[0], **el})
    return out


def load_uzh() -> list[dict]:
    """Reader lean on the UZH blocks; required side from the cached schema-v3 clip tables."""
    clips = list(csv.DictReader(open(ROOT / "results/n02b/clips.csv")))
    out = []
    for r in clips:
        if r["condition"] != "real" or r["seq"] != "outdoor_forward_1":
            continue
    # The v3 edit clips are 60 frames of a sequence; the real condition uses the reader lean
    # stored in data/clips_v3/<seq>/<clip>.npz.  Only 'real' clips are used.
    seqs = sorted({r["seq"] for r in clips})
    cache: dict = {}
    for r in clips:
        if r["condition"] != "real":
            continue
        seq = r["seq"]
        if seq not in cache:
            from experiments.n02b_part2_verdicts import sequence_truth, required_v3
            st = sequence_truth(seq)
            req = required_v3(*st[:3])
            lean500, vreg500, mask500 = req
            frame_rel = st[4]
            t500 = st[2]
            lean_f = np.column_stack([np.interp(frame_rel, t500, lean500[:, k])
                                      for k in range(2)])
            idx = np.clip(np.searchsorted(t500, frame_rel), 0, len(t500) - 1)
            cache[seq] = (lean_f, mask500[idx])
        lean_f, mask_f = cache[seq]
        d = np.load(ROOT / f"data/clips_v3/{seq}/{r['clip_id']}.npz")
        import json as _json
        meta = _json.loads((ROOT / f"data/clips_v3/{seq}/{r['clip_id']}.meta.json").read_text())
        a, b = meta["index"]
        lr = lean_f[a:b]
        mask = mask_f[a:b] & np.isfinite(lr).all(1)
        ld = np.asarray(d["depicted_lean"], float)[:len(lr)]
        mask &= np.isfinite(ld).all(1)
        mask &= np.linalg.norm(lr, axis=1) >= MIN_REQ_DEG / 57.3
        x = lr[mask]
        el = eligible(x)
        out.append({"clip": r["clip_id"], "cluster": seq, "peak": float("nan"),
                    "eligible": el["ok"], **el,
                    **({"x": x, "y1": ld[mask]} if el["ok"] else {})})
    return out


def budget() -> dict:
    rng = np.random.default_rng(1)
    sim = load_sim()
    elig = [c for c in sim if c["eligible"]]
    for c in elig:
        g1, se1 = gain_and_se(c["x"], c["y1"])
        c["gain"] = g1
        c["se_naive"] = se1
        c["se_block"] = block_se(c["x"], c["y1"], rng)
        c["mdd_naive"] = MDD_Z * se1
        c["mdd_block"] = MDD_Z * c["se_block"]
    dyn = [c for c in elig if c["peak"] >= DYNAMIC_PEAK_DEG]
    frac_naive = float(np.mean([c["mdd_naive"] > 0.5 for c in dyn])) if dyn else float("nan")
    frac_block = float(np.mean([c["mdd_block"] > 0.5 for c in dyn])) if dyn else float("nan")
    uzh = load_uzh()
    uzh_el = [c for c in uzh if c["eligible"]]
    for c in uzh_el:
        g1, se1 = gain_and_se(c["x"], c["y1"])
        c.update({"gain": g1, "se_naive": se1,
                  "se_block": block_se(c["x"], c["y1"], rng),
                  "mdd_naive": MDD_Z * se1})
        c["mdd_block"] = MDD_Z * c["se_block"]
    out = {
        "sim": {"eligible": len(elig), "of_feasible": len(sim),
                "clusters": len({c["cluster"] for c in elig}),
                "dynamic": len(dyn),
                "median_mdd_naive": float(np.nanmedian([c["mdd_naive"] for c in elig])),
                "median_mdd_block": float(np.nanmedian([c["mdd_block"] for c in elig])),
                "median_mdd_block_dynamic": float(np.nanmedian([c["mdd_block"] for c in dyn])),
                "frac_dynamic_mdd_gt_0.5_naive": frac_naive,
                "frac_dynamic_mdd_gt_0.5_block": frac_block,
                "per_clip": [{k: v for k, v in c.items() if k in
                              ("clip", "cluster", "maneuver", "peak", "n", "spread_deg",
                               "n_signal", "gain", "se_naive", "se_block", "mdd_naive",
                               "mdd_block")} for c in elig]},
        "uzh": {"eligible": len(uzh_el), "of_real": len(uzh),
                "clusters": len({c["cluster"] for c in uzh_el}),
                "median_mdd_block": float(np.nanmedian([c["mdd_block"] for c in uzh_el]))
                if uzh_el else None,
                "per_clip": [{k: v for k, v in c.items() if k in
                              ("clip", "cluster", "n", "spread_deg", "gain", "se_naive",
                               "se_block", "mdd_naive", "mdd_block")} for c in uzh_el]},
        "stop_rule": {
            "definition": "MDD = 2.80 x SE_gain; fires if > half of the dynamic clips have "
                          "MDD > 0.5",
            "fires_naive": bool(frac_naive > 0.5) if np.isfinite(frac_naive) else None,
            "fires_block": bool(frac_block > 0.5) if np.isfinite(frac_block) else None,
            "decision": "STOP" if (np.isfinite(frac_block) and frac_block > 0.5) else "PROCEED",
        },
    }
    return out


# ------------------------------------------------------------------ power
def _padded(vals, clusters):
    uniq = np.unique(clusters)
    groups = [vals[clusters == c] for c in uniq]
    maxm = max(len(g) for g in groups)
    V = np.full((len(uniq), maxm), np.nan)
    for i, g in enumerate(groups):
        V[i, :len(g)] = g
    return uniq, V


def median_ci(vals, clusters, rng, n_boot=500) -> dict:
    uniq, V = _padded(vals, clusters)
    draws = np.nanmedian(
        V[rng.integers(0, len(uniq), size=(n_boot, len(uniq)))].reshape(n_boot, -1), axis=1)
    return {"est": float(np.nanmedian(vals)), "lo": float(np.percentile(draws, 2.5)),
            "hi": float(np.percentile(draws, 97.5))}


def weighted_ci(vals, weights, clusters, rng, n_boot=500) -> dict:
    uniq = np.unique(clusters)
    ests = np.empty(n_boot)
    W = np.zeros(len(uniq))
    for _ in range(1):
        for i, c in enumerate(uniq):
            W[i] = np.sum(weights[clusters == c])
    Vw = np.zeros(len(uniq))
    for i, c in enumerate(uniq):
        sel = clusters == c
        Vw[i] = float(np.sum(vals[sel] * weights[sel])) if np.sum(weights[sel]) > 0 else np.nan
    pick = rng.integers(0, len(uniq), size=(n_boot, len(uniq)))
    num = np.nansum(Vw[pick], axis=1)
    den = np.nansum(W[pick], axis=1)
    ests = num / den
    est = float(np.sum(vals * weights) / np.sum(weights))
    return {"est": est, "lo": float(np.percentile(ests, 2.5)),
            "hi": float(np.percentile(ests, 97.5))}


def gain_series(c: dict, g: float) -> tuple[np.ndarray, np.ndarray]:
    """The injected series: g x truth attitude + the reader's own (orthogonalised) noise.

    Its gain against the required lean is exactly g by construction, which is what makes
    ``coverage`` and ``power`` well defined.
    """
    return c["x"], g * c["yt"] + c["noise"]


def power_part() -> dict:
    rng = np.random.default_rng(1)
    sim = [c for c in load_sim() if c["eligible"]]
    clusters = np.array([c["cluster"] for c in sim])
    uniq = np.unique(clusters)
    idx = {c: np.where(clusters == c)[0] for c in uniq}
    # per (clip, g): gain, naive SE, block-bootstrap draws, per-window sequence
    per: dict[str, dict] = {}
    for g in G_VALUES:
        table = []
        for c in sim:
            x, y = gain_series(c, g)
            gain, se = gain_and_se(x, y)
            _, _, _ = 0, 0, 0
            # block bootstrap draws for the gain
            n = len(x)
            nb = int(np.ceil(n / BLOCK))
            bdraws = np.empty(N_BLOCK)
            for b in range(N_BLOCK):
                starts = rng.integers(0, n, size=nb)
                sel = np.concatenate([(np.arange(s, s + BLOCK) % n) for s in starts])[:n]
                gg, _ = gain_and_se(x[sel], y[sel])
                bdraws[b] = gg
            # sequential statistic: 24-frame windows, hop 8, standardised accumulation
            W, H = 24, 8
            z = []
            for s in range(0, n - W + 1, H):
                gw, sew = gain_and_se(x[s:s + W], y[s:s + W])
                if np.isfinite(gw) and np.isfinite(sew) and sew > 0:
                    z.append((gw - 1.0) / sew)
            z = np.asarray(z)
            seq = float(np.max(np.abs(np.cumsum(z)) / np.sqrt(np.arange(1, len(z) + 1)))
                        ) if len(z) >= 3 else 0.0
            weight = float(np.sum(x ** 2))
            table.append({"clip": c["clip"], "cluster": c["cluster"], "gain": gain,
                          "se": se, "bdraws": bdraws, "seq": seq, "weight": weight})
        per[str(g)] = table

    # calibration of the sequential boundary on g = 1
    seq1 = np.array([t["seq"] for t in per["1.0"]])
    seq_boundary = float(np.percentile(seq1, 95))
    weights = np.array([t["weight"] for t in per["1.0"]])

    out = {"variants": {}, "seq_boundary": seq_boundary, "n_clips": len(sim),
           "n_clusters": int(len(uniq))}
    for name in ("i_current", "ii_block", "iv_weighted", "iii_sequential"):
        out["variants"][name] = {}
    for g in G_VALUES:
        table = per[str(g)]
        vals = np.array([t["gain"] for t in table])
        for name in ("i_current", "ii_block", "iv_weighted"):
            det = 0
            cov = 0
            ests, widths, los, his = [], [], [], []
            for r in range(REPLICATES):
                pick = rng.choice(uniq, size=len(uniq), replace=True)
                sel = np.concatenate([idx[c] for c in pick])
                if name == "i_current":
                    res = median_ci(vals[sel], clusters[sel], rng, n_boot=500)
                elif name == "ii_block":
                    v = np.array([rng.choice(table[i]["bdraws"]) for i in sel])
                    res = median_ci(v, clusters[sel], rng, n_boot=500)
                else:
                    res = weighted_ci(vals[sel], weights[sel], clusters[sel], rng,
                                      n_boot=500)
                ests.append(res["est"])
                widths.append(res["hi"] - res["lo"])
                los.append(res["lo"])
                his.append(res["hi"])
                det += int(res["lo"] > 1.0 or res["hi"] < 1.0)
                cov += int(res["lo"] <= g <= res["hi"])
            out["variants"][name][f"g{g:g}"] = {
                "power": det / REPLICATES, "coverage": cov / REPLICATES,
                "mean_est": float(np.mean(ests)), "mean_width": float(np.mean(widths)),
                "mean_lo": float(np.mean(los)), "mean_hi": float(np.mean(his))}
        seq = np.array([t["seq"] for t in table])
        reps = []
        for r in range(REPLICATES):
            pick = rng.choice(uniq, size=len(uniq), replace=True)
            sel = np.concatenate([idx[c] for c in pick])
            per_cluster = [float(np.median(seq[clusters == c])) for c in np.unique(clusters[sel])]
            reps.append(float(np.median(per_cluster)))
        out.setdefault("seq_reps", {})[f"g{g:g}"] = reps
        out["variants"]["iii_sequential"][f"g{g:g}"] = {
            "power": None, "coverage": None, "mean_est": float(np.median(reps)),
            "mean_width": None}
    # the sequential boundary is the 95th percentile of the SAME statistic over the g = 1
    # replicate campaigns (a boundary calibrating on the observed data alone cannot have a
    # 5 % false-alarm rate by construction)
    if "seq_reps" in out:
        b = float(np.percentile(out["seq_reps"]["g1"], 95))
        out["seq_boundary_replicates"] = b
        for g in G_VALUES:
            reps = np.array(out["seq_reps"][f"g{g:g}"])
            out["variants"]["iii_sequential"][f"g{g:g}"]["power"] = float(np.mean(reps > b))
    # the deviation at 80 % power, per variant
    out["mdd80"] = {}
    for name, cells in out["variants"].items():
        best = None
        for g in sorted(G_VALUES, key=lambda x: abs(x - 1.0)):
            p = cells[f"g{g:g}"]["power"]
            if p >= 0.8:
                best = abs(g - 1.0)
                break
        out["mdd80"][name] = best
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", default="budget", choices=("budget", "power"))
    a = ap.parse_args()
    (OUT / "q3").mkdir(parents=True, exist_ok=True)
    res = budget() if a.part == "budget" else power_part()
    write_json(OUT / "q3" / f"{a.part}.json", res)
    if a.part == "budget":
        print(json.dumps({k: v for k, v in res["sim"].items() if k != "per_clip"}, indent=1))
        print(json.dumps(res["stop_rule"], indent=1))
        print(json.dumps({k: v for k, v in res["uzh"].items() if k != "per_clip"},
                         indent=1))
    else:
        for name, cells in res["variants"].items():
            print(name, {g: (round(v["power"], 2),
                             None if v["coverage"] is None else round(v["coverage"], 2))
                         for g, v in cells.items()})
        print("mdd80", res["mdd80"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
