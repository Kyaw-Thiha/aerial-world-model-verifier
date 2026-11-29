"""Track Q, Part D: why ANWM's cross-path null is 1.53, and a pre-registered estimator rule.

Reads the existing X01 artefacts only (results/x01/depicted, results/x01/paths.npz); no new
generation and no re-scoring of images.

    PYTHONPATH=. pixi run python experiments/q4_anwm_null.py
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.q_common import (OUT, boot_median, gain_stats, spread_deg,  # noqa: E402
                                  write_json)
from experiments.x01_score import (MIN_REQ_DEG, RATIO_BAND, clip_id_to_path,  # noqa: E402
                                   fitted_gain, load_rows)
from src.perception.frames import camera_to_body_pitched  # noqa: E402
from src.physics.flatness import G0  # noqa: E402
from src.verdict.lean import depicted_lean_from_gravity, world_to_yaw_frame  # noqa: E402

MIN_FRAMES = {"anwm": 10}


def build_clips() -> dict[str, list[dict]]:
    """Per generator: the X01 clip rows plus the per-axis slope SE and lean spreads."""
    d = np.load(ROOT / "results/x01/paths.npz")
    summary = json.loads((ROOT / "results/x01/paths_summary.json").read_text())
    by_model_path = {(s["model"], s["path"]): s for s in summary}
    R_cb = camera_to_body_pitched(0.0)
    groups = load_rows(ROOT / "results/x01/depicted")
    out: dict[str, list[dict]] = defaultdict(list)
    for (model_raw, tag), rows in sorted(groups.items()):
        if not rows:
            continue
        model = model_raw if tag in ("d42", "full", "x01", "C") else f"{model_raw}_{tag}"
        for sid, frames in sorted(rows.items()):
            path = clip_id_to_path(sid)
            if path is None or (model, path) not in by_model_path:
                continue
            key = f"{model}__{path}"
            if f"{key}__lean_req" not in d:
                continue
            idx = sorted(frames)
            up = np.array([frames[i]["gravity_up_cam"] for i in idx], float)
            lean_dep = depicted_lean_from_gravity(up, R_cb)
            lean_req = d[f"{key}__lean_req"][:len(idx)]
            tilt_req = d[f"{key}__tilt_req"][:len(idx)]
            pos = d[f"{key}__pos"][:len(idx)]
            yaw = d[f"{key}__yaw"][:len(idx)]
            vel = d[f"{key}__vel"][:len(idx)]
            if model == "anwm":
                lean_req = d[f"{key}__lean_req"][1:1 + len(idx)]
                tilt_req = d[f"{key}__tilt_req"][1:1 + len(idx)]
                pos, yaw, vel = (d[f"{key}__pos"][1:1 + len(idx)],
                                 d[f"{key}__yaw"][1:1 + len(idx)],
                                 d[f"{key}__vel"][1:1 + len(idx)])
            n = min(len(lean_req), len(lean_dep), len(pos))
            lean_req, tilt_req = lean_req[:n], tilt_req[:n]
            lean_dep = lean_dep[:n]
            vel_req = world_to_yaw_frame(vel[:n, :2] / G0, yaw[:n])
            conf = np.array([frames[i].get("latitude_confidence_mean", np.nan) for i in idx])
            conf = np.where(np.isfinite(conf), conf, 1.0)[:n]
            min_frames = MIN_FRAMES.get(model, 24)
            fit = fitted_gain(np.arange(n) / 16.0, pos, yaw, lean_dep, conf, lean_req,
                              vel_req, tilt_req, min_frames=min_frames,
                              min_signal=4 if model == "anwm" else 12)
            ok = np.isfinite(lean_dep).all(1) & np.isfinite(lean_req).all(1)
            ok &= np.linalg.norm(lean_req, axis=1) >= MIN_REQ_DEG / 57.3
            gstat = gain_stats(lean_req[ok], lean_dep[ok]) if ok.sum() >= 3 else {
                "gain": float("nan"), "se_gain": float("nan")}
            meta = by_model_path[(model, path)]
            out[model].append({
                "clip_id": sid, "path": path, "family": meta["family"],
                "in_envelope": meta["in_envelope"], "testable": fit["testable"],
                "abstain": fit["abstain"], "gain": fit["gain"], "gx": fit["gx"],
                "gy": fit["gy"], "r2": fit["r2"],
                "excitation_deg": fit["excitation_deg"],
                "se_gain": gstat["se_gain"],
                "req_spread_deg": spread_deg(lean_req[ok]) if ok.sum() >= 3 else float("nan"),
                "dep_spread_deg": spread_deg(lean_dep[ok]) if ok.sum() >= 3 else float("nan"),
                "dep_median_norm_deg": float(np.degrees(np.arcsin(np.clip(
                    np.median(np.linalg.norm(lean_dep[ok], axis=1)), 0, 1))))
                if ok.sum() else float("nan"),
                "n_ok": int(ok.sum()),
                "n_frames": n})
    return out


def synthetic_control(model_clips: list[dict], g: float, draws: int = 5) -> list[dict]:
    """Depicted = g x required + ANWM's own residual (block-resampled), on ANWM's paths."""
    d = np.load(ROOT / "results/x01/paths.npz")
    R_cb = camera_to_body_pitched(0.0)
    groups = load_rows(ROOT / "results/x01/depicted")
    anwm_rows = {c["clip_id"]: c for c in model_clips}
    rng = np.random.default_rng(1)
    out = []
    for (model_raw, tag), rows in groups.items():
        if model_raw != "anwm":
            continue
        for sid, frames in sorted(rows.items()):
            path = clip_id_to_path(sid)
            if path is None:
                continue
            key = f"anwm__{path}"
            if f"{key}__lean_req" not in d:
                continue
            idx = sorted(frames)
            up = np.array([frames[i]["gravity_up_cam"] for i in idx], float)
            lean_dep = depicted_lean_from_gravity(up, R_cb)
            lr = d[f"{key}__lean_req"][1:1 + len(idx)]
            n = min(len(lr), len(lean_dep))
            lr, lean_dep = lr[:n], lean_dep[:n]
            ok = np.isfinite(lr).all(1) & np.isfinite(lean_dep).all(1)
            # ANWM's own residual against a fitted line = its noise at its own gain
            A = np.column_stack([lr[ok][:, 0], np.ones(ok.sum())])
            b1, *_ = np.linalg.lstsq(A, lean_dep[ok][:, 0], rcond=None)
            A2 = np.column_stack([lr[ok][:, 1], np.ones(ok.sum())])
            b2, *_ = np.linalg.lstsq(A2, lean_dep[ok][:, 1], rcond=None)
            pred = np.column_stack([A @ b1, A2 @ b2])
            resid = lean_dep[ok] - pred
            m = len(resid)
            for k in range(draws):
                blocks = []
                need = m
                while sum(len(x) for x in blocks) < need:
                    s = rng.integers(0, m)
                    L = min(4, m)
                    blocks.append(resid[(np.arange(s, s + L) % m)])
                noise = np.concatenate(blocks)[:m]
                y = g * lr[ok] + noise
                st = gain_stats(lr[ok], y)
                out.append({"clip_id": sid, "path": path, "draw": k, "g": g,
                            "gain": st["gain"], "se_gain": st["se_gain"],
                            "req_spread_deg": spread_deg(lr[ok]),
                            "dep_spread_deg": spread_deg(y)})
    return out


def main() -> int:
    clips = build_clips()
    rng = np.random.default_rng(1)
    out: dict = {"clips": {m: c for m, c in clips.items()}, "diagnosis": {}, "rule": {},
                 "controls": {}}

    for model, cs in clips.items():
        testable = [c for c in cs if c["testable"] and np.isfinite(c["gain"])]
        in_env = [c for c in testable if c["in_envelope"]]
        vals = np.array([c["gain"] for c in in_env])
        clus = np.array([c["path"] for c in in_env])
        boot = boot_median(vals, clus, rng)
        req = np.array([c["req_spread_deg"] for c in in_env])
        se = np.array([c["se_gain"] for c in in_env])
        dep = np.array([c["dep_spread_deg"] for c in in_env])
        depn = np.array([c["dep_median_norm_deg"] for c in in_env])
        # slope SE against the regressor range, across paths
        corr = (float(np.corrcoef(req, se)[0, 1]) if len(req) > 2 else None)
        out["diagnosis"][model] = {
            "clips_produced": len(cs), "testable": len(testable),
            "in_envelope": len(in_env),
            "median_gain": boot["median"], "ci": [boot["lo"], boot["hi"]],
            "n_paths": boot["n_clusters"],
            "median_req_spread_deg": float(np.median(req)) if len(req) else None,
            "median_dep_spread_deg": float(np.median(dep)) if len(dep) else None,
            "median_dep_norm_deg": float(np.median(depn)) if len(depn) else None,
            "median_se_gain": float(np.median(se)) if len(se) else None,
            "median_r2": float(np.median([c["r2"] for c in in_env])) if in_env else None,
            "corr_req_spread_vs_se": corr,
            "frac_paths_req_spread_ge_3deg": (float(np.mean(req >= 3.0))
                                              if len(req) else None),
            "gain_in_band": int(np.sum((vals >= RATIO_BAND[0]) & (vals <= RATIO_BAND[1]))),
            "abstain_reasons": {k: int(sum(k in c["abstain"] for c in cs))
                                for k in ("min_frames", "excitation", "signal_frames")},
        }

    # ---- the pre-registered range rule
    def rule_eval(model: str, cl: list[dict]) -> dict:
        in_env = [c for c in cl if c["testable"] and c["in_envelope"]
                  and np.isfinite(c["gain"])]
        req = np.array([c["req_spread_deg"] for c in in_env])
        dep = np.array([c["dep_spread_deg"] for c in in_env])
        cond1 = int(np.sum(req >= 3.0)) >= 3
        cond2 = bool(np.median(dep) >= 1.0) if len(dep) else False
        return {"n_paths_req_ge_3deg": int(np.sum(req >= 3.0)),
                "median_dep_spread_deg": float(np.median(dep)) if len(dep) else None,
                "condition_req_range": cond1, "condition_dep_spread": cond2,
                "measurement": bool(cond1 and cond2)}

    for model, cs in clips.items():
        out["rule"][model] = rule_eval(model, cs)

    # ---- controls on ANWM's own paths
    anwm = clips["anwm"]
    for g in (1.0, 0.0):
        rows = synthetic_control(anwm, g, draws=5)
        by_draw = defaultdict(list)
        for r in rows:
            if np.isfinite(r["gain"]):
                by_draw[r["draw"]].append(r)
        cell = {}
        for d_, sub in sorted(by_draw.items()):
            vals = np.array([r["gain"] for r in sub])
            clus = np.array([r["path"] for r in sub])
            b = boot_median(vals, clus, rng, n_boot=2000)
            cell[f"draw{d_}"] = {"n": len(sub), "n_paths": b["n_clusters"],
                                 **b, "covers_true": bool(b["lo"] is not None
                                                          and b["lo"] <= g <= b["hi"])}
        out["controls"][f"gain{g:g}"] = cell

    # ---- the null recomputed with the SAME estimator as the gain (per-axis slope with an
    # intercept): X1's published null used a through-origin gain (clip_stats), which on a
    # nearly constant depicted series divides by the required lean's mean and is not the null
    # of the reported statistic.
    d = np.load(ROOT / "results/x01/paths.npz")
    R_cb = camera_to_body_pitched(0.0)
    groups = load_rows(ROOT / "results/x01/depicted")
    for model in sorted(clips):
        in_env = [c for c in clips[model] if c["testable"] and c["in_envelope"]
                  and np.isfinite(c["gain"])]
        null_vals, null_clus = [], []
        for i, c in enumerate(in_env):
            other = in_env[(i + 7) % len(in_env)]
            key = f"{model}__{other['path']}"
            if f"{key}__lean_req" not in d:
                continue
            rows_self = None
            for (mr, tag), rr in groups.items():
                if mr == model and c["clip_id"] in rr:
                    rows_self = rr[c["clip_id"]]
                    break
            if not rows_self:
                continue
            idx = sorted(rows_self)
            up = np.array([rows_self[i2]["gravity_up_cam"] for i2 in idx], float)
            ld = depicted_lean_from_gravity(up, R_cb)
            lr = d[f"{key}__lean_req"][:len(ld)]
            if model == "anwm":
                lr = d[f"{key}__lean_req"][1:1 + len(ld)]
            n = min(len(lr), len(ld))
            ok = np.isfinite(lr[:n]).all(1) & np.isfinite(ld[:n]).all(1)
            if ok.sum() < 10:
                continue
            st = gain_stats(lr[:n][ok], ld[:n][ok])
            if np.isfinite(st["gain"]):
                null_vals.append(st["gain"])
                null_clus.append(c["path"])
        out.setdefault("corrected_null", {})[model] = {
            "median": float(np.median(null_vals)) if null_vals else None,
            "n": len(null_vals),
            **({"boot": boot_median(np.array(null_vals), np.array(null_clus), rng,
                                    n_boot=2000)} if len(null_vals) > 2 else {})}

    # ---- the corrected table
    rows = []
    for model in sorted(clips):
        r = out["rule"][model]
        diag = out["diagnosis"][model]
        ci = ("descriptive" if diag["ci"][0] is None
              else f"{diag['ci'][0]:+.2f} to {diag['ci'][1]:+.2f}")
        rows.append({"model": model, "measurement": r["measurement"],
                     "median_gain": diag["median_gain"], "ci": ci,
                     "n_paths": diag["n_paths"], "testable": diag["testable"],
                     "in_envelope": diag["in_envelope"],
                     "paths_req_ge_3deg": r["n_paths_req_ge_3deg"],
                     "dep_spread_deg": r["median_dep_spread_deg"]})
    out["table"] = rows
    write_json(OUT / "q4/anwm_null.json", out)
    print(json.dumps(out["diagnosis"], indent=1))
    print(json.dumps(out["rule"], indent=1))
    for k, v in out["controls"].items():
        print(k, {d: (round(c["median"], 2), round(c["lo"], 2) if c["lo"] is not None else None,
                     round(c["hi"], 2) if c["hi"] is not None else None, c["covers_true"])
                  for d, c in v.items()})
    print(json.dumps(out["table"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
