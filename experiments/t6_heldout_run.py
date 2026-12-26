"""T6 held-out clip rule run: the single pre-registered pass over the 100 held-out clips.

Pre-registration: configs/t6_heldout_prereg.yaml (amendment_1).  ``--rehearse DIR --out DIR``
runs the same code path on development JSON files in the g07 layout (split "dev").
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]

from experiments.g3_data import load_clip  # noqa: E402
from experiments.t3_common import score  # noqa: E402

SPLIT_FILE = ROOT / "configs/sim_splits_frozen.json"
HELDOUT_SCORES = ROOT / "results/g07/scores"
OUT = ROOT / "results/t6"
REPORT = ROOT / "reports/T6_heldout_final.md"
LO, HI = 0.5, 1.5
PRIMARY = ("feasible", "tilt_removed", "mirrored_roll")
OTHER = ("tilt_scaled", "partial", "thrust_limit")
CONDITIONS = PRIMARY + OTHER
N_BOOT = 5000
SEED = 1
ROLL_STD_MIN_DEG = 2.0
ROW_FIELDS = ("frame", "lean_est_x", "lean_est_y", "lean_req_x", "lean_req_y")
OUTPUT_NAMES = ("heldout_clip_scores.csv", "heldout_rule_summary.csv",
                "heldout_by_scene.csv", "heldout_rule_choice.json")


def _shown(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def load_split(path: Path) -> dict[str, dict]:
    """The frozen split records by clip_id, checked for shape."""
    try:
        clips = json.loads(Path(path).read_text())["clips"]
    except Exception as exc:
        raise ValueError(f"{path}: cannot read split file: {exc}") from exc
    out = {}
    for rec in clips:
        for key in ("clip_id", "split", "family", "scene_seed", "defect_family"):
            if key not in rec:
                raise ValueError(f"{path}: clip record missing {key}: {rec!r}")
        if rec["defect_family"] not in CONDITIONS:
            raise ValueError(f"{path}: unknown condition {rec['defect_family']!r}")
        cid = rec["clip_id"]
        if cid in out:
            raise ValueError(f"{path}: duplicate clip_id {cid}")
        out[cid] = rec
    return out


def _score_file(path: Path, cid: str) -> dict:
    """One g07 score JSON, validated and scored with the pre-registered rule."""
    try:
        d = json.loads(path.read_text())
    except Exception as exc:
        raise ValueError(f"{path}: invalid JSON: {exc}") from exc
    if not isinstance(d, dict):
        raise ValueError(f"{path}: top level is not an object")
    if d.get("clip_id") != cid:
        raise ValueError(f"{path}: clip_id {d.get('clip_id')!r} != filename {cid!r}")
    rows = d.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{path}: rows missing or empty")
    if "n_frames" in d and d["n_frames"] != len(rows):
        raise ValueError(f"{path}: n_frames {d['n_frames']} != {len(rows)} rows")
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"{path}: row {i} is not an object")
        for key in ROW_FIELDS:
            v = row.get(key)
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise ValueError(f"{path}: row {i} field {key} is not a number: {v!r}")
        if float(row["frame"]) != int(row["frame"]):
            raise ValueError(f"{path}: row {i} frame is not an integer: {row['frame']!r}")

    clip = load_clip(cid, path.parent, {})
    x, y = clip.lean_req, clip.lean_dep
    with np.errstate(divide="ignore", invalid="ignore"):
        s = score(x, y, clip.tilt_req_deg)
    ok = np.isfinite(x).all(1) & np.isfinite(y).all(1)
    roll_std = float(np.degrees(np.std(x[ok, 1]))) if ok.any() else float("nan")
    return {"eligible": bool(s["eligible"]), "gain": float(s["gain"]),
            "pitch_gain": float(s["pitch_gain"]), "roll_gain": float(s["roll_gain"]),
            "roll_std_deg": roll_std}


def _cluster_boot(rows: list[dict], scenes: list[int]) -> dict:
    """Scene-cluster bootstrap of accepted counts and rates over the scene seeds."""
    elig = {s: [r["rule_A_accept"] for r in rows
                if int(r["scene_seed"]) == s and r["eligible"]] for s in scenes}
    arr = np.asarray(scenes)
    rng = np.random.default_rng(SEED)
    counts, rates = [], []
    for _ in range(N_BOOT):
        pick = rng.choice(arr, len(arr), replace=True)
        sub = [b for s in pick for b in elig[int(s)]]
        if not sub:
            continue
        k = sum(sub)
        counts.append(k)
        rates.append(k / len(sub))
    return {"accepted_count_lo": float(np.percentile(counts, 2.5)) if counts else float("nan"),
            "accepted_count_hi": float(np.percentile(counts, 97.5)) if counts else float("nan"),
            "accepted_rate_lo": float(np.percentile(rates, 2.5)) if rates else float("nan"),
            "accepted_rate_hi": float(np.percentile(rates, 97.5)) if rates else float("nan")}


def _balanced_boot(rows: list[dict], scenes: list[int], mirrored_primary: bool):
    """Scene-cluster bootstrap of the three-rate balanced accuracy."""
    stat = {}
    for cond in PRIMARY:
        pool = [r for r in rows if r["condition"] == cond and r["eligible"]]
        if cond == "mirrored_roll" and mirrored_primary:
            pool = [r for r in pool if not r["mirrored_left_out"]]
        for s in scenes:
            sr = [r for r in pool if int(r["scene_seed"]) == s]
            stat[(cond, s)] = (sum(bool(r["rule_A_accept"]) for r in sr), len(sr))
    arr = np.asarray(scenes)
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


def _balanced_point(rows: list[dict], mirrored_primary: bool) -> float:
    terms = []
    for cond in PRIMARY:
        pool = [r for r in rows if r["condition"] == cond and r["eligible"]]
        if cond == "mirrored_roll" and mirrored_primary:
            pool = [r for r in pool if not r["mirrored_left_out"]]
        if not pool:
            continue
        k = sum(bool(r["rule_A_accept"]) for r in pool)
        terms.append((k / len(pool)) if cond == "feasible" else (len(pool) - k) / len(pool))
    return float(np.mean(terms)) if terms else float("nan")


def _rate_block(summary_row: dict, caught: bool) -> dict:
    n, acc = summary_row["n_eligible"], summary_row["n_accepted"]
    hit = (n - acc) if caught else acc
    rate = (hit / n) if n else float("nan")
    alo, ahi = summary_row["accepted_rate_lo"], summary_row["accepted_rate_hi"]
    if caught:
        lo = 1.0 - ahi if np.isfinite(ahi) else float("nan")
        hi = 1.0 - alo if np.isfinite(alo) else float("nan")
    else:
        lo, hi = alo, ahi
    return {"n_eligible": n, "n_hit": hit, "rate": rate, "rate_lo": lo, "rate_hi": hi}


def reading_of(n: int, rate: float) -> str:
    """The reading table's verdict for one primary rate over eligible clips."""
    if n < 5:
        return "too few to say"
    if rate >= 0.80:
        return "holds"
    if rate >= 0.60:
        return "holds in part"
    return "fails"


def _overall_reading(outcomes: list[str]) -> str:
    for key in ("fails", "too few to say", "holds in part"):
        if key in outcomes:
            return key
    return "holds"


def clean(v):
    """Round floats and map non-finite values to None for CSV/JSON output."""
    if isinstance(v, float):
        return None if not np.isfinite(v) else round(v, 6)
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    return v


def _write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("x", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            cells = {k: clean(r.get(k)) for k in fields}
            w.writerow({k: "" if v is None else v for k, v in cells.items()})


def _fmt(x, digits=4) -> str:
    if x is None or not np.isfinite(x):
        return "n/a"
    return f"{x:.{digits}f}"


def _report(rows, summary, by_scene, choice, split_name) -> str:
    lines = []
    if split_name == "heldout":
        lines += ["# T6 held-out final: the clip rule on the held-out simulated clips", ""]
    else:
        lines += ["# T6 rehearsal: the clip rule on the development clips (g07 JSON layout)", ""]
    lines += [
        f"Generated on {date.today().isoformat()} by `experiments/t6_heldout_run.py` from the "
        "computed numbers in this run; pre-registration: `configs/t6_heldout_prereg.yaml` "
        "(amendment_1).",
        "",
        "## Inputs",
        "",
        f"- Split file: `{choice['inputs']['split_file']}` (all {len(rows)} clips split "
        f"`{split_name}`).",
        f"- Scores: `{choice['inputs']['scores_dir']}`.",
        f"- Rule A: {choice['rule_A']}.",
    ]
    if split_name == "heldout":
        lines.append("- Disclosure: these 100 held-out clips were scored once before, on "
                     "23 November, in report G07, with an earlier evaluation.")
    lines += ["", "## Primary rates over eligible clips", "",
              "Rates: correct accepted (feasible accepted), tilt removed caught (rejected), "
              "mirrored caught (rejected). Intervals are descriptive scene-cluster bootstrap "
              f"95% intervals ({choice['bootstrap']['n']} resamples, seed "
              f"{choice['bootstrap']['seed']}, {len(choice['bootstrap']['scenes'])} scenes).", ""]
    rates = choice["rates"]
    lines += ["| Group | Eligible | Count | Rate | 95% interval | Reading table |",
              "|---|---|---|---|---|---|"]
    labels = [
        ("Feasible correct accepted", "feasible_correct_accepted"),
        ("Tilt removed caught", "tilt_removed_caught"),
        ("Mirrored caught (primary, no-roll left out)", "mirrored_caught_primary"),
        ("Mirrored caught (with left-out included)", "mirrored_caught_with_left_out"),
    ]
    for label, key in labels:
        b = rates[key]
        outcome = reading_of(b["n_eligible"], b["rate"])
        lines.append(f"| {label} | {b['n_eligible']} | {b['n_hit']} | {_fmt(b['rate'])} | "
                     f"[{_fmt(b['rate_lo'])}, {_fmt(b['rate_hi'])}] | {outcome} |")
    ml = choice["mirrored_left_out"]
    lines += ["", f"Mirrored clips left out of the primary set (required roll std under "
              f"{ROLL_STD_MIN_DEG:g} deg, decided from required lean only): "
              f"{ml['n_eligible_left_out']} of {ml['n_eligible_total']} eligible mirrored "
              "clips."]

    outcomes = [reading_of(rates[key]["n_eligible"], rates[key]["rate"])
                for _, key in labels[:3]]
    overall = _overall_reading(outcomes)
    meaning = {
        "holds": "The rule holds (all three at least 80%, each with 5 or more clips); "
                 "a main result in the draft.",
        "holds in part": "Holds in part; report all three, and name the weak one in the "
                         "abstract and limits.",
        "fails": "The rule fails there; report it as a failure. The paper offers the gain "
                 "as a score, and drops the accept or reject rule.",
        "too few to say": "Too few to say; report counts only for that group.",
    }
    lines += ["", f"Reading (three primary rates on the mirrored primary set): **{overall}** - "
              f"{meaning[overall]}", ""]

    lines += [
        "## Other conditions (descriptive)",
        "",
        "All eligible clips of the other conditions are reported; nothing here enters the "
        "three primary rates.",
        "",
        "| Condition | Total | Eligible | Accepted | Accepted rate | 95% interval |",
        "|---|---|---|---|---|---|",
    ]
    for s in summary:
        if s["population"] != "all_eligible" or s["condition"] in PRIMARY:
            continue
        lines.append(f"| {s['condition']} | {s['n_total']} | {s['n_eligible']} | "
                     f"{s['n_accepted']} | {_fmt(s['accepted_rate'])} | "
                     f"[{_fmt(s['accepted_rate_lo'])}, {_fmt(s['accepted_rate_hi'])}] |")

    lines += ["", "## Eligibility by condition", "",
              "| Condition | Total | Eligible | Ineligible |", "|---|---|---|---|"]
    for cond, c in choice["eligibility"].items():
        lines.append(f"| {cond} | {c['n_total']} | {c['n_eligible']} | "
                     f"{c['n_ineligible']} |")

    lines += ["", "## Balanced accuracy", "",
              f"- Primary (mirrored no-roll clips left out): "
              f"{_fmt(choice['balanced_accuracy_primary']['value'])} "
              f"[{_fmt(choice['balanced_accuracy_primary']['lo'])}, "
              f"{_fmt(choice['balanced_accuracy_primary']['hi'])}].",
              f"- With left-out mirrored clips included: "
              f"{_fmt(choice['balanced_accuracy_with_left_out']['value'])} "
              f"[{_fmt(choice['balanced_accuracy_with_left_out']['lo'])}, "
              f"{_fmt(choice['balanced_accuracy_with_left_out']['hi'])}]."]

    lines += ["", "## By scene", "",
              "Counts out of eligible per condition, population and scene seed.", "",
              "| Condition | Population | Scene | Total | Eligible | Accepted | Rejected | "
              "Accepted rate |",
              "|---|---|---|---|---|---|---|---|"]
    for r in by_scene:
        lines.append(f"| {r['condition']} | {r['population']} | {r['scene_seed']} | "
                     f"{r['n_total']} | {r['n_eligible']} | {r['n_accepted']} | "
                     f"{r['n_rejected']} | {_fmt(r['accepted_rate'])} |")

    lines += ["", "## Outputs written", ""]
    for name in OUTPUT_NAMES + ("report",):
        lines.append(f"- `{choice['outputs'][name]}`")
    return "\n".join(lines) + "\n"


def run(scores_dir, split_file, out_dir, report_path, split_name: str,
        expected_n: int | None = None, refuse_glob: str | None = None) -> dict:
    """Score every clip of one split from g07-layout JSON files and write all outputs."""
    scores_dir, split_file = Path(scores_dir), Path(split_file)
    out_dir, report_path = Path(out_dir), Path(report_path)
    targets = [out_dir / name for name in OUTPUT_NAMES] + [report_path]
    existing = [p for p in targets if p.exists()]
    if refuse_glob is not None and out_dir.is_dir():
        existing += [p for p in sorted(out_dir.glob(refuse_glob)) if p not in existing]
    if existing:
        raise FileExistsError("refusing to overwrite existing output(s): "
                              + ", ".join(str(p) for p in existing))

    split = load_split(split_file)
    expected = {cid for cid, rec in split.items() if rec["split"] == split_name}
    if not expected:
        raise ValueError(f"{split_file}: no clips with split {split_name!r}")
    if expected_n is not None and len(expected) != expected_n:
        raise ValueError(f"{split_file}: {len(expected)} clips with split {split_name!r}, "
                         f"expected {expected_n}")
    if not scores_dir.is_dir():
        raise FileNotFoundError(f"{scores_dir}: scores directory missing")
    files = {p.name[:-len("_score.json")]: p
             for p in sorted(scores_dir.glob("*_score.json"))}
    if not files:
        raise FileNotFoundError(f"{scores_dir}: no *_score.json files")
    for cid in files:
        rec = split.get(cid)
        if rec is None:
            raise ValueError(f"{cid}: not in {split_file}")
        if rec["split"] != split_name:
            raise ValueError(f"{cid}: split {rec['split']!r}, expected {split_name!r}")
    missing = sorted(expected - set(files))
    if missing:
        raise FileNotFoundError(f"{scores_dir}: missing {len(missing)} clip file(s): "
                                + ", ".join(missing[:5]))

    rows = []
    for cid in sorted(files):
        rec = split[cid]
        st = _score_file(files[cid], cid)
        cond = rec["defect_family"]
        left_out = bool(st["eligible"] and cond == "mirrored_roll"
                        and np.isfinite(st["roll_std_deg"])
                        and st["roll_std_deg"] < ROLL_STD_MIN_DEG)
        accepted = bool(st["eligible"] and np.isfinite(st["gain"])
                        and LO <= st["gain"] <= HI)
        rows.append({
            "clip_id": cid, "family": rec["family"], "scene_seed": int(rec["scene_seed"]),
            "condition": cond, "eligible": st["eligible"], "gain": st["gain"],
            "pitch_gain": st["pitch_gain"], "roll_gain": st["roll_gain"],
            "rule_A_accept": accepted, "roll_std_deg": st["roll_std_deg"],
            "mirrored_left_out": left_out,
        })

    scenes = sorted({int(r["scene_seed"]) for r in rows})
    present = [c for c in CONDITIONS if any(r["condition"] == c for r in rows)]
    summary, by_scene = [], []
    for cond in present:
        allc = [r for r in rows if r["condition"] == cond]
        left_total = (sum(r["eligible"] and r["mirrored_left_out"] for r in allc)
                      if cond == "mirrored_roll" else 0)
        pops = [("all_eligible", allc)]
        if cond == "mirrored_roll":
            pops = [("primary_no_roll",
                     [r for r in allc if not r["mirrored_left_out"]]),
                    ("with_left_out", allc)]
        ineligible_total = len(allc) - sum(bool(r["eligible"]) for r in allc)
        for pop, sub in pops:
            elig = [r for r in sub if r["eligible"]]
            k = sum(bool(r["rule_A_accept"]) for r in elig)
            summary.append({
                "condition": cond, "population": pop, "n_total": len(allc),
                "n_eligible": len(elig), "n_ineligible": ineligible_total,
                "n_accepted": k, "n_rejected": len(elig) - k,
                "accepted_rate": (k / len(elig)) if elig else float("nan"),
                "n_left_out": left_total, **_cluster_boot(sub, scenes),
            })
            for s in scenes:
                ssub = [r for r in sub if int(r["scene_seed"]) == s]
                se = [r for r in ssub if r["eligible"]]
                sk = sum(bool(r["rule_A_accept"]) for r in se)
                by_scene.append({
                    "condition": cond, "population": pop, "scene_seed": s,
                    "n_total": len(ssub), "n_eligible": len(se), "n_accepted": sk,
                    "n_rejected": len(se) - sk,
                    "accepted_rate": (sk / len(se)) if se else float("nan"),
                    "n_left_out": (sum(r["eligible"] and r["mirrored_left_out"] for r in ssub)
                                   if cond == "mirrored_roll" else 0),
                })

    by_key = {(s["condition"], s["population"]): s for s in summary}
    feas = by_key.get(("feasible", "all_eligible"))
    tilt = by_key.get(("tilt_removed", "all_eligible"))
    mir_pri = by_key.get(("mirrored_roll", "primary_no_roll"))
    mir_all = by_key.get(("mirrored_roll", "with_left_out"))
    empty = {"n_eligible": 0, "n_accepted": 0, "accepted_rate_lo": float("nan"),
             "accepted_rate_hi": float("nan")}
    rates = {
        "feasible_correct_accepted": _rate_block(feas or empty, caught=False),
        "tilt_removed_caught": _rate_block(tilt or empty, caught=True),
        "mirrored_caught_primary": _rate_block(mir_pri or empty, caught=True),
        "mirrored_caught_with_left_out": _rate_block(mir_all or empty, caught=True),
    }
    ba1_lo, ba1_hi = _balanced_boot(rows, scenes, mirrored_primary=True)
    ba2_lo, ba2_hi = _balanced_boot(rows, scenes, mirrored_primary=False)
    outcomes = [reading_of(rates[k]["n_eligible"], rates[k]["rate"]) for k in
                ("feasible_correct_accepted", "tilt_removed_caught",
                 "mirrored_caught_primary")]
    counts = {}
    for s in summary:
        counts.setdefault(s["condition"], {})[s["population"]] = {
            "n_total": s["n_total"], "n_eligible": s["n_eligible"],
            "n_accepted": s["n_accepted"], "n_rejected": s["n_rejected"],
            "n_left_out": s["n_left_out"], "accepted_rate": s["accepted_rate"]}
    elig_counts = {}
    for cond in present:
        n_total = sum(r["condition"] == cond for r in rows)
        n_elig = sum(r["condition"] == cond and r["eligible"] for r in rows)
        elig_counts[cond] = {"n_total": n_total, "n_eligible": n_elig,
                             "n_ineligible": n_total - n_elig}
    left_ids = sorted(r["clip_id"] for r in rows
                      if r["eligible"] and r["mirrored_left_out"])
    mir_elig_total = sum(r["condition"] == "mirrored_roll" and r["eligible"] for r in rows)
    choice = {
        "chosen_rule": "A",
        "rule_A": "eligible and combined gain within [0.5, 1.5] inclusive",
        "bounds_inclusive": [LO, HI],
        "split": split_name,
        "inputs": {"split_file": _shown(split_file), "scores_dir": _shown(scores_dir),
                   "n_clips": len(rows)},
        "eligibility": elig_counts,
        "mirrored_left_out": {
            "criterion": "eligible mirrored_roll clip with degrees(std(required lean axis 1)) "
                         "under 2 deg over the finite rows score uses (numpy std, ddof=0)",
            "n_eligible_left_out": len(left_ids),
            "n_eligible_total": int(mir_elig_total),
            "clip_ids": left_ids,
        },
        "counts": counts,
        "rates": rates,
        "balanced_accuracy_primary": {
            "value": _balanced_point(rows, mirrored_primary=True),
            "lo": ba1_lo, "hi": ba1_hi},
        "balanced_accuracy_with_left_out": {
            "value": _balanced_point(rows, mirrored_primary=False),
            "lo": ba2_lo, "hi": ba2_hi},
        "reading": {
            "primary_outcomes": dict(zip(
                ("feasible_correct_accepted", "tilt_removed_caught",
                 "mirrored_caught_primary"), outcomes)),
            "overall": _overall_reading(outcomes)},
        "bootstrap": {"n": N_BOOT, "seed": SEED, "cluster": "scene_seed", "scenes": scenes},
        "outputs": {name: _shown(out_dir / name) for name in OUTPUT_NAMES},
    }
    choice["outputs"]["report"] = _shown(report_path)
    report_text = _report(rows, summary, by_scene, choice, split_name)

    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "heldout_clip_scores.csv", rows,
               ["clip_id", "family", "scene_seed", "condition", "eligible", "gain",
                "pitch_gain", "roll_gain", "rule_A_accept", "roll_std_deg",
                "mirrored_left_out"])
    _write_csv(out_dir / "heldout_rule_summary.csv", summary,
               ["condition", "population", "n_total", "n_eligible", "n_ineligible",
                "n_accepted", "n_rejected", "accepted_rate", "accepted_count_lo",
                "accepted_count_hi", "accepted_rate_lo", "accepted_rate_hi", "n_left_out"])
    _write_csv(out_dir / "heldout_by_scene.csv", by_scene,
               ["condition", "population", "scene_seed", "n_total", "n_eligible",
                "n_accepted", "n_rejected", "accepted_rate", "n_left_out"])
    with (out_dir / "heldout_rule_choice.json").open("x") as fh:
        fh.write(json.dumps(clean(choice), indent=1, allow_nan=False) + "\n")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("x") as fh:
        fh.write(report_text)
    return {"rows": rows, "choice": choice, "summary": summary, "by_scene": by_scene}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--rehearse", metavar="DIR", type=Path)
    g.add_argument("--heldout", action="store_true")
    ap.add_argument("--out", metavar="DIR", type=Path,
                    help="output directory (required with --rehearse, invalid with --heldout)")
    args = ap.parse_args(argv)

    if args.rehearse is not None:
        if args.out is None:
            ap.error("--rehearse requires --out DIR")
        result = run(args.rehearse, SPLIT_FILE, args.out,
                     args.out / "T6_heldout_final.md", "dev")
        label = "rehearsal (dev)"
        shown_out = args.out
    else:
        if args.out is not None:
            ap.error("--out is only valid with --rehearse")
        result = run(HELDOUT_SCORES, SPLIT_FILE, OUT, REPORT, "heldout",
                     expected_n=100, refuse_glob="heldout_*")
        label = "held-out"
        shown_out = OUT

    choice = result["choice"]
    print(f"t6 {label}: {len(result['rows'])} clips written to {_shown(shown_out)}")
    for key, b in choice["rates"].items():
        print(f"  {key}: {b['n_hit']}/{b['n_eligible']} rate {_fmt(b['rate'])}")
    print(f"  mirrored left out: {choice['mirrored_left_out']['n_eligible_left_out']} / "
          f"{choice['mirrored_left_out']['n_eligible_total']} eligible")
    print(f"  balanced accuracy primary {_fmt(choice['balanced_accuracy_primary']['value'])}; "
          f"overall reading: {choice['reading']['overall']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
