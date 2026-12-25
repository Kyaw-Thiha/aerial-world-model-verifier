"""T6 dev rule choice: compare two clip-level rules on the 200 simulated development clips.

Pre-registration: configs/t6_heldout_prereg.yaml (selection section, written before any gain
was computed). Development split only: every clip id is asserted split == "dev" in
configs/sim_splits_frozen.json, and this file contains no held-out inputs or runner.

    OMP_NUM_THREADS=4 PYTHONPATH=. pixi run python experiments/t6_clip_rule_dev.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]

from experiments.t3_common import score  # noqa: E402

OUT = ROOT / "results/t6"
SPLIT_FILE = ROOT / "configs/sim_splits_frozen.json"
CLIPS = ROOT / "results/n05/clips.csv"
SCORES = ROOT / "data/n05/scores"
GT = ROOT / "data/n05/gt"
FPS = 30.0
LO, HI = 0.5, 1.5
PRIMARY = ("feasible", "tilt_removed", "mirrored_roll")
OTHER = ("tilt_scaled", "partial", "thrust_limit")
CONDITIONS = PRIMARY + OTHER
SCENES = (101, 102, 103, 104, 105, 106)
N_BOOT = 5000
SEED = 1


def frozen() -> dict[str, dict]:
    """Frozen split record per clip id."""
    doc = json.loads(SPLIT_FILE.read_text())
    return {c["clip_id"]: c for c in doc["clips"]}


def dev_rows() -> list[dict]:
    """The 200 development clip rows, each checked split == 'dev'."""
    fr = frozen()
    rows = list(csv.DictReader(open(CLIPS)))
    assert len(rows) == 200 and len({r["clip_id"] for r in rows}) == 200
    out = []
    for row in rows:
        cid = row["clip_id"]
        assert fr[cid]["split"] == "dev", f"non-dev clip in clips.csv: {cid}"
        assert fr[cid]["defect_family"] == row["condition"], cid
        r = dict(row)
        r["scene_seed"] = int(r["scene_seed"])
        r["n_frames"] = int(r["n_frames"])
        r["maneuver"] = fr[cid].get("maneuver", "")
        out.append(r)
    assert sorted({r["scene_seed"] for r in out}) == list(SCENES)
    return sorted(out, key=lambda r: r["clip_id"])


def score_clip(r: dict) -> dict:
    """Whole-clip tilt gain, T01 eligibility and both rule decisions for one dev clip."""
    cid = r["clip_id"]
    gt = np.load(GT / f"{cid}.npz")
    sc = np.load(SCORES / f"{cid}.npz")
    fidx = np.asarray(sc["frame"], int)
    t = fidx / FPS
    assert np.allclose(t, np.asarray(sc["t"], float), atol=1e-9)
    tgt = np.asarray(gt["t"], float)
    x = np.column_stack([np.interp(t, tgt, gt["lean_req"][:, k]) for k in (0, 1)])
    tilt = np.interp(t, tgt, gt["tilt_req"])
    y = np.asarray(sc["lean_est"], float)
    assert len(y) == len(tilt) == len(fidx)
    s = score(x, y, tilt)
    axes = (s["pitch_gain"], s["roll_gain"])
    n_ax = sum(bool(np.isfinite(g)) for g in axes)
    ok_a = bool(s["eligible"] and np.isfinite(s["gain"]) and LO <= s["gain"] <= HI)
    if not s["eligible"]:
        ok_b = False
    elif n_ax:
        ok_b = all(LO <= g <= HI for g in axes if np.isfinite(g))
    else:
        ok_b = ok_a  # no axis reaches 2 deg: rule B falls back to the combined gain
    return {
        "clip_id": cid, "family": r["family"], "scene_seed": r["scene_seed"],
        "condition": r["condition"], "mount": float(r["mount"]), "maneuver": r["maneuver"],
        "n_frames": r["n_frames"], "n_reader_rows": int(len(fidx)),
        "frames": int(s["frames"]), "eligible": bool(s["eligible"]),
        "gain": float(s["gain"]), "pitch_gain": float(s["pitch_gain"]),
        "roll_gain": float(s["roll_gain"]), "n_axes": int(n_ax),
        "rule_A_accept": ok_a, "rule_B_accept": ok_b,
    }


def clean(v):
    """Round floats and map non-finite values to None for CSV/JSON output."""
    if isinstance(v, float):
        return None if not np.isfinite(v) else round(v, 6)
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    return v


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            cells = {k: clean(r.get(k)) for k in fields}
            w.writerow({k: "" if v is None else v for k, v in cells.items()})


def cluster_boot(rows: list[dict], flag: str) -> dict:
    """Scene-cluster bootstrap of accepted counts and rates over the 6 scene seeds."""
    eleg = {s: [r for r in rows if r["scene_seed"] == s and r["eligible"]] for s in SCENES}
    arr = np.asarray(SCENES)
    rng = np.random.default_rng(SEED)
    counts, rates = [], []
    for _ in range(N_BOOT):
        pick = rng.choice(arr, len(arr), replace=True)
        sub = [r for s in pick for r in eleg[int(s)]]
        if not sub:
            continue
        k = sum(bool(r[flag]) for r in sub)
        counts.append(k)
        rates.append(k / len(sub))
    return {"accepted_count_lo": float(np.percentile(counts, 2.5)) if counts else float("nan"),
            "accepted_count_hi": float(np.percentile(counts, 97.5)) if counts else float("nan"),
            "accepted_rate_lo": float(np.percentile(rates, 2.5)) if rates else float("nan"),
            "accepted_rate_hi": float(np.percentile(rates, 97.5)) if rates else float("nan")}


def balanced_boot(rows: list[dict], flag: str) -> tuple[float, float]:
    """Scene-cluster bootstrap interval of the three-condition balanced accuracy."""
    stat = {}
    for cond in PRIMARY:
        for s in SCENES:
            sub = [r for r in rows if r["condition"] == cond and r["scene_seed"] == s
                   and r["eligible"]]
            stat[(cond, int(s))] = (sum(bool(r[flag]) for r in sub), len(sub))
    arr = np.asarray(SCENES)
    rng = np.random.default_rng(SEED)
    vals = []
    for _ in range(N_BOOT):
        pick = rng.choice(arr, len(arr), replace=True)
        terms = []
        for cond in PRIMARY:
            n = sum(stat[(cond, int(s))][1] for s in pick)
            if not n:
                continue
            k = sum(stat[(cond, int(s))][0] for s in pick)
            terms.append((k if cond == "feasible" else n - k) / n)
        if terms:
            vals.append(float(np.mean(terms)))
    if not vals:
        return float("nan"), float("nan")
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def main() -> int:
    rows = [score_clip(r) for r in dev_rows()]
    OUT.mkdir(parents=True, exist_ok=True)

    clip_fields = ["clip_id", "family", "scene_seed", "condition", "mount", "maneuver",
                   "n_frames", "n_reader_rows", "frames", "eligible", "gain", "pitch_gain",
                   "roll_gain", "n_axes", "rule_A_accept", "rule_B_accept"]
    write_csv(OUT / "clip_scores.csv", rows, clip_fields)

    flags = {"A": "rule_A_accept", "B": "rule_B_accept"}
    summary = []
    by_scene = []
    for rule, flag in flags.items():
        for cond in CONDITIONS:
            allc = [r for r in rows if r["condition"] == cond]
            elig = [r for r in allc if r["eligible"]]
            n, k = len(elig), sum(bool(r[flag]) for r in elig)
            summary.append({
                "rule": rule, "primary": cond in PRIMARY, "condition": cond,
                "n_total": len(allc), "n_eligible": n, "n_accepted": k,
                "n_rejected": n - k, "n_no_axis": sum(r["n_axes"] == 0 for r in elig),
                "accepted_rate": (k / n) if n else float("nan"),
                **cluster_boot(allc, flag),
            })
            for s in SCENES:
                sub = [r for r in allc if r["scene_seed"] == s]
                se = [r for r in sub if r["eligible"]]
                sk = sum(bool(r[flag]) for r in se)
                by_scene.append({
                    "rule": rule, "condition": cond, "scene_seed": s,
                    "n_total": len(sub), "n_eligible": len(se), "n_accepted": sk,
                    "n_rejected": len(se) - sk,
                    "accepted_rate": (sk / len(se)) if se else float("nan"),
                })

    summary_fields = ["rule", "primary", "condition", "n_total", "n_eligible", "n_accepted",
                      "n_rejected", "n_no_axis", "accepted_rate", "accepted_count_lo",
                      "accepted_count_hi", "accepted_rate_lo", "accepted_rate_hi"]
    write_csv(OUT / "rule_summary.csv", summary, summary_fields)
    scene_fields = ["rule", "condition", "scene_seed", "n_total", "n_eligible", "n_accepted",
                    "n_rejected", "accepted_rate"]
    write_csv(OUT / "by_scene.csv", by_scene, scene_fields)

    rules = {}
    for rule, flag in flags.items():
        counts, good = {}, []
        for cond in CONDITIONS:
            elig = [r for r in rows if r["condition"] == cond and r["eligible"]]
            n, k = len(elig), sum(bool(r[flag]) for r in elig)
            item = {"n_eligible": n, "n_accepted": k, "n_rejected": n - k,
                    "n_no_axis": sum(r["n_axes"] == 0 for r in elig)}
            if cond == "feasible":
                item["wrongly_rejected"] = n - k
            else:
                item["missed"] = k
            counts[cond] = item
            if cond in PRIMARY and n:
                good.append((k / n) if cond == "feasible" else ((n - k) / n))
        ba = float(np.mean(good)) if good else float("nan")
        lo, hi = balanced_boot(rows, flag)
        rules[rule] = {"balanced_accuracy": ba, "balanced_accuracy_lo": lo,
                       "balanced_accuracy_hi": hi, "counts": counts}

    ba_a, ba_b = rules["A"]["balanced_accuracy"], rules["B"]["balanced_accuracy"]
    if np.isfinite(ba_b) and (not np.isfinite(ba_a) or ba_b > ba_a):
        chosen = "B"
    else:
        chosen = "A"
    elig_counts = {cond: {"n_total": sum(r["condition"] == cond for r in rows),
                          "n_eligible": sum(r["condition"] == cond and r["eligible"] for r in rows)}
                   for cond in CONDITIONS}
    choice = {
        "criterion": {
            "primary_conditions": list(PRIMARY), "descriptive_conditions": list(OTHER),
            "balanced_accuracy": "mean of feasible accepted, tilt_removed rejected, mirrored_roll rejected rates",
            "tie": "A", "bounds_inclusive": [LO, HI],
            "rule_B_no_axis": "falls back to rule A combined gain",
            "bootstrap": {"n": N_BOOT, "seed": SEED, "cluster": "scene_seed",
                          "scenes": list(SCENES)},
        },
        "n_clips": len(rows),
        "eligibility": elig_counts,
        "rules": rules,
        "chosen": chosen,
    }
    (OUT / "rule_choice.json").write_text(
        json.dumps(clean(choice), indent=1, allow_nan=False) + "\n")

    for rule in ("A", "B"):
        print(f"rule {rule}: BA {rules[rule]['balanced_accuracy']:.4f} "
              f"[{rules[rule]['balanced_accuracy_lo']:.4f}, {rules[rule]['balanced_accuracy_hi']:.4f}]")
        for cond in CONDITIONS:
            c = rules[rule]["counts"][cond]
            print(f"  {cond:13s} accepted {c['n_accepted']}/{c['n_eligible']} eligible "
                  f"(total {elig_counts[cond]['n_total']})")
    print("chosen:", chosen)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
