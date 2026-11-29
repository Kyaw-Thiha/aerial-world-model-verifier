"""Track Q, Part B: start-error sensitivity of the frozen Check A tiers (sim + real flights).

Pre-registration ``configs/q_start_power_prereg.yaml`` (part_B).  Cached rotations only.
The tau = 0 level arm reproduces N05's propagated arm bit-for-bit (checked against
``results/n05/per_clip.csv``: 200/200 on C2 and R).

    PYTHONPATH=. pixi run python experiments/q2_start_sensitivity.py --part sim
    PYTHONPATH=. pixi run python experiments/q2_start_sensitivity.py --part uzh
    PYTHONPATH=. pixi run python experiments/q2_start_sensitivity.py --part hover
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation
from scipy.signal import savgol_filter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.depicted.uzh import published_mount  # noqa: E402
from src.perception.frames import camera_to_body_pitched  # noqa: E402
from src.verdict.lean import (depicted_lean_from_gravity, required_lean,  # noqa: E402
                              world_to_yaw_frame)

from experiments.q_common import (G0, KD_FIXED, OUT, TAU_CORR, all_tiers,  # noqa: E402
                                  body_up_with_error, coherence_parts, flag_counts,
                                  losso_thresholds, matched_threshold, propagate,
                                  sim_clip, sim_rows, write_json)

LEVELS = (0.0, 2.0, 5.0, 10.0)
DRAWS = 5
BLOCK = 60          # UZH frames per block (4 s at 15.07 Hz)


def azimuths(clips: list[str]) -> dict:
    """The pre-registered draw: for clip in sorted order, tau in [2,5,10], 5 azimuths."""
    rng = np.random.default_rng(1)
    out = {}
    for cid in sorted(clips):
        for tau in (2.0, 5.0, 10.0):
            out[(cid, tau)] = [float(rng.uniform(0.0, 2 * np.pi)) for _ in range(DRAWS)]
    return out


def arms_for(clip_id: str, az: dict) -> list[tuple[float, float]]:
    out = [(0.0, 0.0)]
    for tau in (2.0, 5.0, 10.0):
        out += [(tau, phi) for phi in az[(clip_id, tau)]]
    return out


# ------------------------------------------------------------------ sim
def sim_part() -> dict:
    rows = sim_rows()
    az = azimuths([r["clip_id"] for r in rows])
    with open(OUT / "q2/azimuths.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["clip_id", "tau_deg", "draw", "azimuth_rad"])
        for (cid, tau) in sorted(az):
            for d, phi in enumerate(az[(cid, tau)], 1):
                w.writerow([cid, tau, d, phi])

    recs = []
    for i, row in enumerate(rows):
        c = sim_clip(row)
        # the truth world-up in the camera at the reader's frames (scores' up_gt)
        sc = np.load(ROOT / f"data/n05/scores/{row['clip_id']}.npz")
        up_gt = np.asarray(sc["up_gt"], float)
        for arm_id, (tau, phi) in enumerate(arms_for(row["clip_id"], az)):
            lp = propagate(c["R_cb"].T @ body_up_with_error(tau, phi), c["R"][c["ok_idx"]])
            ld = depicted_lean_from_gravity(lp, c["R_cb"])
            t = all_tiers(ld, c["lr"], c["vreg"], c["mask"])
            rec = {"clip_id": row["clip_id"], "condition": row["condition"],
                   "family": row["family"], "mount": row["mount"],
                   "scene_seed": row["scene_seed"], "cluster": row["cluster"],
                   "maneuver": row["maneuver"], "arm": arm_id, "tau": tau,
                   "draw": 0 if tau == 0 else (arm_id - 1) % DRAWS + 1,
                   "arm_kind": "level_dpvo", **t}
            recs.append(rec)
            # truth start (the true world up at the first reader frame) + DPVO rotations:
            # the oracle-start reference.  A body-frame error is applied on top of it.
            from experiments.q_common import rot_axis
            u0o = up_gt[0]
            if tau > 0:
                u_b_true = c["R_cb"] @ u0o
                u_b_err = rot_axis(np.array([np.cos(phi), np.sin(phi), 0.0]),
                                   np.deg2rad(tau)) @ u_b_true
                u0o = c["R_cb"].T @ u_b_err
            ld_o = depicted_lean_from_gravity(propagate(u0o, c["R"][c["ok_idx"]]), c["R_cb"])
            to = all_tiers(ld_o, c["lr"], c["vreg"], c["mask"])
            recs.append({**rec, "arm_kind": "oracle_dpvo", **to})
        if i % 20 == 0:
            print("sim", i, flush=True)

    # reader reference (no start at all): the same tiers on the stored reader lean
    for row in rows:
        c = sim_clip(row)
        tt = all_tiers(c["lean_reader"], c["lr"], c["vreg"], c["mask"])
        recs.append({"clip_id": row["clip_id"], "condition": row["condition"],
                     "family": row["family"], "mount": row["mount"],
                     "scene_seed": row["scene_seed"], "cluster": row["cluster"],
                     "maneuver": row["maneuver"], "arm": -1, "tau": np.nan, "draw": 0,
                     "arm_kind": "reader", **tt})

    with open(OUT / "q2/per_clip_sim.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(recs[0].keys()))
        w.writeheader()
        w.writerows(recs)
    return analyse_sim(recs)


def analyse_sim(recs: list[dict]) -> dict:
    out = {"cells": {}, "tolerance": {}, "strata": {}}
    groups: dict[tuple, list[dict]] = {}
    for r in recs:
        groups.setdefault((r["arm_kind"], r["tau"] if np.isfinite(r["tau"]) else -1.0,
                           r["draw"]), []).append(r)
    for (kind, tau, draw), sub in sorted(groups.items(), key=lambda kv: (kv[0][0],
                                                                       kv[0][1], kv[0][2])):
        cell = {"tiers": {}}
        k_nat = {}
        for tier in ("F0", "C2", "R", "Rsign"):
            nat = losso_thresholds(sub, tier, "scene_seed")
            nat_counts = flag_counts(sub, nat, tier)
            feas = sub[0]
            k = int(nat_counts.get("feasible", "0/0").split("/")[0])
            k_nat[tier] = k
            thr_m = matched_threshold(sub, tier, k)
            matched = flag_counts(sub, thr_m, tier)
            frozen = None
            if tier in ("R", "Rsign"):
                tau_f = TAU_CORR if tier == "R" else 0.2921099290780138
                frozen = flag_counts(sub, tau_f, tier)
            cell["tiers"][tier] = {"k_natural": k, "natural": nat_counts,
                                   "matched_threshold": thr_m, "matched": matched,
                                   "frozen_threshold": frozen}
        # strata under the matched threshold (same threshold as the pooled cell)
        cell["strata"] = {}
        for tier in ("F0", "C2", "R"):
            thr_m = cell["tiers"][tier]["matched_threshold"]
            for name, pred in (("forest", lambda r: r["family"] == "forest_ridge"),
                               ("mount_30_45", lambda r: float(r["mount"]) >= 30.0),
                               ("mount_0_15", lambda r: float(r["mount"]) < 30.0)):
                s = [r for r in sub if pred(r)]
                cell["strata"][f"{tier}|{name}"] = flag_counts(s, thr_m, tier)
        cell["median"] = {tier: float(np.nanmedian([r[tier] for r in sub]))
                          for tier in ("F0", "C2", "R")}
        out["cells"][f"{kind}|tau{tau:g}|d{draw}"] = cell
        print(kind, tau, draw, {t: cell["tiers"][t]["matched"] for t in ("F0", "C2", "R")},
              flush=True)

    # ---- fixed calibration: thresholds frozen at the tau = 0 level arm, applied to every
    # tau.  This is the deployment question (calibrate once, use at any start error) and is
    # reported EXPLORATORY: the pre-registered "matched" mode re-derives the threshold at each
    # tau, which holds the count by construction and cannot show a doubling.
    out["fixed"] = {}
    for tier in ("F0", "C2", "R"):
        for kind in sorted({r["arm_kind"] for r in recs}):
            base_rows = [r for r in recs if r["arm_kind"] == kind and r["tau"] == 0.0]
            if not base_rows:
                continue
            thr = losso_thresholds(base_rows, tier, "scene_seed")
            for (k2, tau, draw), sub in sorted(groups.items(), key=lambda kv: (kv[0][0],
                                                                             kv[0][1],
                                                                             kv[0][2])):
                if k2 != kind:
                    continue
                out["fixed"].setdefault(kind, {}).setdefault(f"tau{tau:g}|d{draw}", {})[
                    tier] = flag_counts(sub, thr, tier)

    # ---- tolerance: median across draws of the matched feasible false-reject count
    def fr_count(kind, tau, tier):
        vals = []
        draws = (0,) if tau == 0.0 else tuple(range(1, DRAWS + 1))
        for d in draws:
            key = f"{kind}|tau{tau:g}|d{d}"
            if key not in out["cells"]:
                continue
            v = out["cells"][key]["tiers"][tier]["matched"].get("feasible", "0/0")
            vals.append(int(v.split("/")[0]))
        return vals

    for kind in ("level_dpvo", "level_true_rot"):
        for tier in ("F0", "C2", "R"):
            base = np.median(fr_count(kind, 0.0, tier)) if fr_count(kind, 0.0, tier) else np.nan
            series = {}
            for tau in LEVELS:
                v = fr_count(kind, tau, tier)
                series[tau] = {"median": float(np.median(v)) if v else None,
                               "draws": v}
            # interpolate the doubling point between grid levels
            theta_double = None
            for a, b in zip(LEVELS[:-1], LEVELS[1:]):
                va, vb = series[a]["median"], series[b]["median"]
                if va is None or vb is None:
                    continue
                if va <= 2 * base < vb:
                    frac = (2 * base - va) / (vb - va) if vb > va else 0.0
                    theta_double = float(a + frac * (b - a))
                    break
                if a == LEVELS[0] and va > 2 * base:
                    break
            if theta_double is None and series[LEVELS[-1]]["median"] is not None \
                    and series[LEVELS[-1]]["median"] <= 2 * base:
                theta_double = ">10 deg"
            out["tolerance"][f"{kind}|{tier}"] = {"base_count": float(base),
                                                  "series": series,
                                                  "theta_double_deg": theta_double,
                                                  "mode": "recalibrated_per_cell"}
    # fixed-calibration tolerance (exploratory)
    out["tolerance_fixed"] = {}
    for kind, cells in out["fixed"].items():
        if not all(f"tau{t:g}|d1" in cells for t in (2.0, 5.0, 10.0)):
            continue
        for tier in ("F0", "C2", "R"):
            def cnt(tau):
                draws = (0,) if tau == 0.0 else tuple(range(1, DRAWS + 1))
                return [int(cells[f"tau{tau:g}|d{d}"][tier].get("feasible", "0/0").split("/")[0])
                        for d in draws if f"tau{tau:g}|d{d}" in cells]
            b = cnt(0.0)
            base = float(np.median(b)) if b else np.nan
            series, theta_double = {}, None
            for tau in LEVELS:
                v = cnt(tau)
                series[tau] = {"median": float(np.median(v)) if v else None, "draws": v}
            prev = series[0.0]["median"]
            for a, b_ in zip(LEVELS[:-1], LEVELS[1:]):
                va, vb = series[a]["median"], series[b_]["median"]
                if va is None or vb is None:
                    continue
                if va <= 2 * base < vb:
                    frac = (2 * base - va) / (vb - va) if vb > va else 0.0
                    theta_double = float(a + frac * (b_ - a))
                    break
            if theta_double is None and series[LEVELS[-1]]["median"] is not None \
                    and series[LEVELS[-1]]["median"] <= 2 * base:
                theta_double = ">10 deg"
            out["tolerance_fixed"][f"{kind}|{tier}"] = {
                "base_count": base, "series": series, "theta_double_deg": theta_double,
                "mode": "fixed_tau0_losso"}
    return out


# ------------------------------------------------------------------ UZH
def uzh_sequence(seq: str) -> dict:
    meta = json.loads((ROOT / f"data/uzh/{seq}/meta.json").read_text())
    z = np.load(ROOT / f"data/uzh/{seq}/truth.npz")
    gt = np.asarray(z["gt"], float)
    t500 = gt[:, 0] - float(z["gt_t0"])
    pos = gt[:, 1:4]
    yaw = Rotation.from_quat(gt[:, 4:8]).as_euler("ZYX")[:, 0]
    R_cb, _ = published_mount(meta)
    frame_rel = np.asarray(z["t_unix"], float) - float(z["gt_t0"])
    rl = required_lean(pos, yaw, t500, window_s=0.37)
    q = rl.acc + G0 * np.array([0.0, 0.0, 1.0]) + KD_FIXED * rl.vel
    n = np.linalg.norm(q, axis=1)
    u = q / np.maximum(n, 1e-9)[:, None]
    lean = world_to_yaw_frame(u[:, :2], yaw)
    vreg = rl.velocity_reg
    mask = rl.mask & np.isfinite(lean).all(1)
    lean_f = np.column_stack([np.interp(frame_rel, t500, lean[:, k]) for k in range(2)])
    vreg_f = np.column_stack([np.interp(frame_rel, t500, vreg[:, k]) for k in range(2)])
    idx = np.clip(np.searchsorted(t500, frame_rel), 0, len(t500) - 1)
    d = np.load(ROOT / f"data/n01/poses/uzh/{seq}.npz")
    R = np.asarray(d["c2w"], float)[:, :3, :3]
    n_f = min(len(R), len(frame_rel))
    R_bw = np.asarray(gt[:, 4:8], float)
    return {"seq": seq, "R_cb": R_cb, "lean": lean_f[:n_f], "vreg": vreg_f[:n_f],
            "mask": mask[idx][:n_f], "R": R[:n_f],
            "R_true": np.einsum("nij,jk->nik",
                                Rotation.from_quat(R_bw[idx[:n_f]]).as_matrix(),
                                R_cb),
            "t": frame_rel[:n_f]}


def uzh_part() -> dict:
    seqs = [s for s in ("outdoor_forward_1", "outdoor_forward_3", "outdoor_forward_5",
                        "outdoor_45_1")]
    cache = {s: uzh_sequence(s) for s in seqs}
    # azimuths keyed by block id
    blocks = []
    for s in seqs:
        n = len(cache[s]["t"])
        for b in range(n // BLOCK):
            blocks.append((s, b * BLOCK, min((b + 1) * BLOCK, n)))
    az = azimuths([f"{s}_{a}" for s, a, _ in blocks])
    recs = []
    for (s, a, b) in blocks:
        c = cache[s]
        n = b - a
        lr, vr = c["lean"][a:b], c["vreg"][a:b]
        mask = c["mask"][a:b]
        R = c["R"][a:b]
        Rt = c["R_true"][a:b]
        # camera-frame world up at the block's first frame (truth start, exact)
        u_true = c["R_true"][a].T @ np.array([0.0, 0.0, 1.0])
        for kind, u0 in (("truth_start", u_true),
                         ("level_start", c["R_cb"].T @ np.array([0.0, 0.0, 1.0]))):
            arms = [(0.0, 0.0)] + [(t, p) for t in (2.0, 5.0, 10.0)
                                   for p in az[(f"{s}_{a}", t)]]
            from experiments.q_common import rot_axis
            for arm_id, (tau, phi) in enumerate(arms):
                # a body-frame start error is applied on top of the chosen start attitude
                u_b = c["R_cb"] @ u0
                if tau > 0:
                    u_b = rot_axis(np.array([np.cos(phi), np.sin(phi), 0.0]),
                                   np.deg2rad(tau)) @ u_b
                u_cam0 = c["R_cb"].T @ u_b
                lut = propagate(u_cam0, R)
                ld = depicted_lean_from_gravity(lut, c["R_cb"])
                t = all_tiers(ld, lr, vr, mask)
                recs.append({"clip_id": f"{s}_{a}", "seq": s, "condition": "real",
                             "cluster": s, "arm_kind": kind, "tau": tau,
                             "draw": 0 if tau == 0 else arm_id,
                             "start": f"{s}:{a}", **t})
    with open(OUT / "q2/per_clip_uzh.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(recs[0].keys()))
        w.writeheader(); w.writerows(recs)

    out = {}
    # fixed calibration: LOSSO thresholds from the tau = 0 arm, applied unchanged (the
    # deployment reading; the per-level table below re-derives the threshold at each tau)
    for kind in ("truth_start", "level_start"):
        base = [r for r in recs if r["arm_kind"] == kind and r["tau"] == 0]
        for tier in ("F0", "C2", "R"):
            thr = {s: float(np.quantile([r[tier] for r in base if r["seq"] != s], 0.95))
                   for s in seqs}
            for tau in LEVELS:
                sub = [r for r in recs if r["arm_kind"] == kind and r["tau"] == tau]
                flags = sum(int(np.isfinite(r[tier]) and r[tier] > thr[r["seq"]])
                            for r in sub)
                out.setdefault(f"fixed|{kind}|tau{tau:g}", {}).setdefault(tier, {})[
                    "losso_flags"] = f"{flags}/{len(sub)}"
    for kind in ("truth_start", "level_start"):
        for tau in LEVELS:
            sub = [r for r in recs if r["arm_kind"] == kind and r["tau"] == tau]
            cell = {}
            for tier in ("F0", "C2", "R"):
                vals = np.array([r[tier] for r in sub], float)
                thr = {s: float(np.quantile([r[tier] for r in sub if r["seq"] != s], 0.95))
                       for s in seqs}
                flags = sum(int(np.isfinite(r[tier]) and r[tier] > thr[r["seq"]])
                            for r in sub)
                cell[tier] = {"median": float(np.nanmedian(vals)),
                              "p90": float(np.nanpercentile(vals, 90)),
                              "losso_flags": f"{flags}/{len(sub)}",
                              "n": len(sub)}
            out[f"{kind}|tau{tau:g}"] = cell
            print(kind, tau, {k: (round(v["median"], 2), v["losso_flags"])
                              for k, v in cell.items()}, flush=True)
    return out


# ------------------------------------------------------------------ hover reality
def hover_episodes(t, pos, tilt_deg=None) -> dict:
    """True lean at the start of every hover episode (>= 0.5 s at |v|,|a| <= 0.3)."""
    fs = 1.0 / float(np.median(np.diff(t)))
    w = int(round(0.21 * fs)) | 1
    w = max(5, min(w, (len(pos) - 1) if (len(pos) - 1) % 2 else len(pos) - 2))
    vel = savgol_filter(pos, w, 3, deriv=1, delta=1.0 / fs, axis=0, mode="interp")
    acc = savgol_filter(pos, w, 3, deriv=2, delta=1.0 / fs, axis=0, mode="interp")
    still = (np.linalg.norm(vel[:, :2], axis=1) <= 0.3) & \
            (np.linalg.norm(acc[:, :2], axis=1) <= 0.3)
    need = int(round(0.5 * fs))
    starts = []
    i = 0
    while i < len(still):
        if still[i]:
            j = i
            while j < len(still) and still[j]:
                j += 1
            if j - i >= need:
                starts.append(i)
            i = j
        else:
            i += 1
    leans = []
    if tilt_deg is not None:
        for i in starts:
            leans.append(float(tilt_deg[i]))
    return {"n_episodes": len(starts), "hover_fraction": float(still.mean()),
            "lean_at_start_deg": leans}


def hover_part() -> dict:
    out = {"uzh": {}, "tii": {}, "sim": {}}
    for seq in ("outdoor_forward_1", "outdoor_forward_3", "outdoor_forward_5",
                "outdoor_45_1"):
        z = np.load(ROOT / f"data/uzh/{seq}/truth.npz")
        gt = np.asarray(z["gt"], float)
        t = gt[:, 0] - float(z["gt_t0"])
        pos = gt[:, 1:4]
        R_bw = Rotation.from_quat(np.asarray(gt[:, 4:8], float)).as_matrix()
        tilt = np.degrees(np.arccos(np.clip(R_bw[:, 2, 2], -1.0, 1.0)))
        out["uzh"][seq] = hover_episodes(t, pos, tilt)
        out["uzh"][seq]["tilt_at_0_deg"] = float(tilt[0])
    from src.datasets.tii import load_tii
    for f in ("flight-01a-ellipse", "flight-04a-ellipse", "flight-13a-trackRATM",
              "flight-01p-ellipse", "flight-07p-lemniscate", "flight-16p-trackRATM"):
        cands = list((ROOT / "data/raw/tii").rglob(f"mocap_{f}.csv"))
        if not cands:
            continue
        clip = load_tii(cands[0])
        R_bw = Rotation.from_quat(np.asarray(clip.quat, float)).as_matrix()
        tilt = np.degrees(np.arccos(np.clip(R_bw[:, 2, 2], -1.0, 1.0)))
        out["tii"][f] = hover_episodes(np.asarray(clip.t, float),
                                       np.asarray(clip.pos, float), tilt)
        out["tii"][f]["tilt_at_0_deg"] = float(tilt[0])
    rows = sim_rows()
    for row in rows:
        gt = np.load(ROOT / f"data/n05/gt/{row['clip_id']}.npz")
        t = np.asarray(gt["t"], float)
        pos = np.asarray(gt["pos"], float)
        R_bw = np.asarray(gt["R_bw"], float)
        tilt = np.degrees(np.arccos(np.clip(R_bw[:, 2, 2], -1.0, 1.0)))
        e = hover_episodes(t, pos, tilt)
        if e["n_episodes"]:
            out["sim"][row["clip_id"]] = {"condition": row["condition"],
                                          "family": row["family"],
                                          "mount": row["mount"], **e}
    # summaries
    def dist(vals):
        v = np.asarray([x for x in vals if np.isfinite(x)], float)
        if not len(v):
            return None
        return {"n": int(len(v)), "median": float(np.median(v)),
                "p90": float(np.percentile(v, 90)), "max": float(v.max())}
    for k in ("uzh", "tii"):
        out[f"{k}_summary"] = dist([x for seq in out[k].values()
                                    for x in seq["lean_at_start_deg"]])
    out["sim_summary"] = dist([x for r in out["sim"].values()
                               for x in r["lean_at_start_deg"]])
    out["sim_summary_by_mount"] = {}
    for mount in ("0.0", "15.0", "30.0", "45.0"):
        out["sim_summary_by_mount"][mount] = dist(
            [x for r in out["sim"].values() if r["mount"] == mount
             for x in r["lean_at_start_deg"]])
    out["sim_episodes"] = {
        "clips_with_episode": f"{len(out['sim'])}/200",
        "clips": {k: {"n": v["n_episodes"], "hover_fraction": v["hover_fraction"],
                      "lean_at_start_deg": v["lean_at_start_deg"]}
                  for k, v in list(out["sim"].items())[:200]}}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", default="sim", choices=("sim", "uzh", "hover"))
    a = ap.parse_args()
    (OUT / "q2").mkdir(parents=True, exist_ok=True)
    path = OUT / "q2" / f"{a.part}.json"
    if a.part == "sim":
        res = sim_part()
    elif a.part == "uzh":
        res = uzh_part()
    else:
        res = hover_part()
    write_json(path, res)
    print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
