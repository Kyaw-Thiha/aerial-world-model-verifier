"""Score Task 4: corrected tilt gain before and after generator VAE compression.

    pixi run python experiments/t4_score.py [READINGS_DIR]     # default results/t4/readings

READINGS_DIR holds the pulled JSONL files ``<model>_<before|after>_<clip_id>.jsonl`` from
awmv-t4-results /t4/<tag>/depicted/.  Rebuilds results/t4/clips.csv, gain.csv, per_scene.csv
and summary.json; every number in reports/T4_reader_after_compression.md comes from them.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]

import t4_common as t4  # noqa: E402
from experiments.t3_common import interval, score  # noqa: E402
from src.verdict import depicted_lean_from_gravity  # noqa: E402

OUT = ROOT / "results/t4"
MODELS = ("solarwm", "sana")
PASSES = ("before", "after")
ARMS = ("correct", "tilt_removed", "mirrored_roll")
LIMITS = {"median_gain_correct_after_min": 0.7, "scenes_differ_max": 0.2}


def _median(v):
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    return float(np.median(v)) if len(v) else None


def _boot(v, c):
    v, c = np.asarray(v, float), np.asarray(c)
    ok = np.isfinite(v)
    if not ok.any():
        return {"median": None, "lo": None, "hi": None, "n_clips": 0, "n_scenes": 0}
    med, lo, hi, k = interval(v[ok], c[ok], n=5000, seed=1)
    return {"median": float(med), "lo": float(lo), "hi": float(hi),
            "n_clips": int(ok.sum()), "n_scenes": int(k),
            "descriptive": bool(k < 10)}


def load_pass(readings: Path, model: str, pass_name: str, clip: dict) -> dict:
    """Required and shown lean on the clip's 81-frame window from one reader JSONL."""
    cid = clip["clip_id"]
    p = readings / f"{model}_{pass_name}_{cid}.jsonl"
    if not p.exists():
        raise FileNotFoundError(p)
    fr = {}
    for line in p.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        assert r["clip_id"] == cid and r["model"] == model and r.get("pass") == pass_name, p
        if r.get("frame_std", 1.0) <= 0:
            continue
        up = np.asarray(r["gravity_up_cam"], float)
        if not np.isfinite(up).all():
            continue
        fr[int(Path(r["frame"]).stem)] = up
    if not fr:
        raise RuntimeError(f"no reader rows in {p}")
    n = max(fr) + 1
    y = np.full((n, 2), np.nan)
    ix = sorted(fr)
    R_cb = np.asarray(np.load(ROOT / f"data/n05/gt/{cid}.npz")["R_cb"], float)
    y[ix] = depicted_lean_from_gravity(np.array([fr[i] for i in ix], float), R_cb)
    idx = t4.frame_indices(float(clip["t0_s"]))
    x = t4.required(cid, idx / t4.SRC_FPS)
    tilt = np.degrees(np.arcsin(np.clip(np.linalg.norm(x, axis=1), 0.0, 1.0)))
    return {"x": x, "y": y, "tilt": tilt}


def main(readings: Path, out: Path = OUT) -> int:
    rows = t4.select()
    if (out / "clips.csv").exists():
        old = list(csv.DictReader(open(out / "clips.csv")))
        assert [r["clip_id"] for r in old] == [r["clip_id"] for r in rows], "selection changed"
    t4.verify(rows)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "clips.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    by_id = {r["clip_id"]: r for r in rows}

    gain_rows = []
    for model in MODELS:
        for cid, clip in by_id.items():
            for pass_name in PASSES:
                d = load_pass(readings, model, pass_name, clip)
                s = score(d["x"], d["y"], d["tilt"])
                gain_rows.append({"model": model, "pass": pass_name, "clip_id": cid,
                                  "arm": clip["arm"], "condition": clip["condition"],
                                  "scene_seed": clip["scene_seed"], "family": clip["family"],
                                  "maneuver": clip["maneuver"],
                                  "eligible_req": clip["eligible"],
                                  **{k: (None if isinstance(v, float) and np.isnan(v) else v)
                                     for k, v in s.items()}})
    with (out / "gain.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(gain_rows[0]))
        w.writeheader()
        w.writerows(gain_rows)

    def cell(model, pass_name, arm):
        # Pre-registered eligibility is on the required lean of the 81-frame window (clips.csv);
        # the reader-side finite-frame eligibility is recorded separately.
        return [r for r in gain_rows if r["model"] == model and r["pass"] == pass_name
                and r["arm"] == arm and r["eligible_req"]]

    summary = {"limits": LIMITS, "n_selected": len(rows),
               "n_eligible_selected": int(sum(bool(r["eligible"]) for r in rows)),
               "medians": {}, "per_scene": {}, "verdict": {}, "before_after": {},
               "eligibility": {}}
    per_scene_rows = []
    for model in MODELS:
        summary["medians"][model], summary["per_scene"][model] = {}, {}
        summary["eligibility"][model], summary["before_after"][model] = {}, {}
        for pass_name in PASSES:
            summary["medians"][model][pass_name], summary["per_scene"][model][pass_name] = {}, {}
            for arm in ARMS:
                sub = cell(model, pass_name, arm)
                b = _boot([r["gain"] for r in sub], [r["scene_seed"] for r in sub])
                b["pitch_median"] = _median([r["pitch_gain"] for r in sub])
                b["roll_median"] = _median([r["roll_gain"] for r in sub])
                b["frames_max"] = max((r["frames"] for r in sub), default=None)
                summary["medians"][model][pass_name][arm] = b
                allarm = [r for r in gain_rows if r["model"] == model
                          and r["pass"] == pass_name and r["arm"] == arm]
                summary["eligibility"][model][f"{pass_name}_{arm}"] = {
                    "eligible_req": len(sub),
                    "reader_eligible": sum(1 for r in allarm if r["eligible"]),
                    "of_selected": len(allarm),
                    "min_frames": min((r["frames"] for r in allarm), default=None),
                }
                scenes = sorted({r["scene_seed"] for r in sub})
                summary["per_scene"][model][pass_name][arm] = {}
                for sc in scenes:
                    ss = [r for r in sub if r["scene_seed"] == sc]
                    entry = {"n": len(ss), "median_gain": _median([r["gain"] for r in ss]),
                             "median_pitch": _median([r["pitch_gain"] for r in ss]),
                             "median_roll": _median([r["roll_gain"] for r in ss])}
                    summary["per_scene"][model][pass_name][arm][str(sc)] = entry
                    per_scene_rows.append({"model": model, "pass": pass_name, "arm": arm,
                                           "scene_seed": sc, **entry})
        for arm in ARMS:
            before = {r["clip_id"]: r for r in cell(model, "before", arm)}
            after = {r["clip_id"]: r for r in cell(model, "after", arm)}
            common = sorted(set(before) & set(after))
            diff = [after[c]["gain"] - before[c]["gain"] for c in common]
            summary["before_after"][model][arm] = {
                "n_paired": len(common), "median_after_minus_before": _median(diff),
                "clusters": [by_id[c]["scene_seed"] for c in common],
                **_boot(diff, [by_id[c]["scene_seed"] for c in common])}

    for model in MODELS:
        sub = cell(model, "after", "correct")
        scene_med = {}
        for sc in sorted({r["scene_seed"] for r in sub}):
            scene_med[str(sc)] = _median([r["gain"] for r in sub if r["scene_seed"] == sc])
        diff = max(scene_med.values()) - min(scene_med.values())
        med = summary["medians"][model]["after"]["correct"]
        summary["verdict"][model] = {
            "median_gain_correct_after": med["median"],
            "median_gain_correct_after_lo": med["lo"],
            "median_gain_correct_after_hi": med["hi"],
            "median_gain_correct_before": summary["medians"][model]["before"]["correct"]["median"],
            "scenes_differ": float(diff),
            "scene_medians": scene_med,
            "pass_median_gain": bool(med["median"] is not None
                                     and med["median"] >= LIMITS["median_gain_correct_after_min"]),
            "pass_scenes_differ": bool(diff <= LIMITS["scenes_differ_max"]),
        }
        summary["verdict"][model]["pass"] = bool(
            summary["verdict"][model]["pass_median_gain"]
            and summary["verdict"][model]["pass_scenes_differ"])

    with (out / "per_scene.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(per_scene_rows[0]))
        w.writeheader()
        w.writerows(per_scene_rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    for model in MODELS:
        v = summary["verdict"][model]
        print(model, "before", round(v["median_gain_correct_before"], 3), "after",
              round(v["median_gain_correct_after"], 3),
              f"[{v['median_gain_correct_after_lo']:.3f}, {v['median_gain_correct_after_hi']:.3f}]",
              "scenes_differ", round(v["scenes_differ"], 3), "PASS" if v["pass"] else "FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT / "readings",
                          Path(sys.argv[2]) if len(sys.argv) > 2 else OUT))
