"""T13 development round 2: S3m (S3 with the median of nine camera runs) against S3.

Reads the development jobs and writes results/t13/dev2/ plus the round-two report.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.t13_dev import (  # noqa: E402
    CHECK_COLS, EXTRA_KINDS, POPULATIONS, SPLITS, _find_pose, _h04_token,
    _lean_spread_deg, _sm_text, _table, _write_csv, _write_json)
from experiments.t13_score import (  # noqa: E402
    RATE_KINDS, bootstrap_summary, camera_lean, camera_lean_median,
    fit_limits, h04_summary, level_spec, lopo_decisions, reader_input_choice,
    reader_leans, realized_error_deg, rejection_shares, smallest_error, tilt_group,
    version_statistics)

RULE = ROOT / "configs/t13_sensitivity_prereg.yaml"
DATA = ROOT / "data"
RESULTS = ROOT / "results"
LABELS = ("S3", "S3m", "S0", "S1", "S2", "S4", "S5")
INFO_LABELS = ("S0", "S1", "S2", "S4", "S5")
CHECK_TEXT = {
    "S0": "today's rule: centre reader gain within 0.5 to 1.5, fixed limits",
    "S1": "camera-motion gain with the median camera series",
    "S2": "reader gain and median camera gain, blended by their variance weight",
    "S3": "combined series gain, seed-0 camera series",
    "S3m": "combined series gain, median camera series over 9 runs",
    "S4": "combined series RMS lean difference, median camera series (deg)",
    "S5": "combined series worst scaled gain/RMS, median camera series",
}
VERSION_COLS = [
    "model", "tag", "path", "clip", "level", "size", "kind", "required_tilt_deg",
    "tilt_group", "realized_error_deg", "frames", "spread_deg", "still",
    "heading_err_deg", "eligible", "correct",
    "reader_gain_center", "reader_gain_whole", "reader_gain_mirror",
    "camera_gain", "s3_gain_center", "s3_gain_whole", "s3_gain_mirror",
    "s4_rms_center", "s4_rms_whole", "s4_rms_mirror",
    "camera_gain_median", "s3_gain_center_median", "s3_gain_whole_median",
    "s3_gain_mirror_median", "s4_rms_center_median", "s4_rms_whole_median",
    "s4_rms_mirror_median",
    "lopo_S3_rejected", "lopo_S3m_rejected", "lopo_S0_rejected", "lopo_S1_rejected",
    "lopo_S2_rejected", "lopo_S4_rejected", "lopo_S5_rejected",
]


def _num(value) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return x if np.isfinite(x) else float("nan")


def _run_paths(base: Path, runs: int) -> list[Path]:
    stem = base.with_suffix("")
    return [base] + [Path(f"{stem}__r{k}.npz") for k in range(1, runs)]


def _median_stats(reader: dict, base: Path, runs: int,
                  lean_req: np.ndarray, tilt_req: np.ndarray) -> tuple[dict, dict]:
    cam0 = camera_lean(base)
    cam_med = camera_lean_median(_run_paths(base, runs))
    return (version_statistics(reader, cam0, lean_req, tilt_req),
            version_statistics(reader, cam_med, lean_req, tilt_req))


def load_dev_rows(jobs: list[dict], read_root: Path, motion_root: Path,
                  poses_dev: Path, paths_npz, full_rows: list[dict],
                  runs: int = 9) -> tuple[list[dict], list[dict]]:
    """Rows with the seed-0 camera (S3) and with the median camera (S3m)."""
    full = {(r["model"], r["tag"], r["path"]): r for r in full_rows}
    rows0, rows_med = [], []
    for job in jobs:
        model, tag, clip = job["model"], job["tag"], job["clip_id"]
        path = re.sub(r"__S\d+$", "", clip)
        lr = np.asarray(paths_npz[f"solarwm__{path}__lean_req"], dtype=float)
        tilt = np.asarray(paths_npz[f"solarwm__{path}__tilt_req"], dtype=float)
        frames, spread = _lean_spread_deg(lr)
        fc = full.get((model, tag, path), {})
        still = str(fc.get("still", "")).strip().lower() == "true"
        heading = _num(fc.get("heading_err_deg"))
        eligible = bool(frames >= 24 and np.isfinite(spread) and spread >= 2.0 and not still)
        correct = bool(eligible and np.isfinite(heading) and heading <= 15.0)
        peak = float(np.nanmax(tilt)) if np.isfinite(tilt).any() else float("nan")
        pose = _find_pose(poses_dev, model, tag, clip)
        for level in job["levels"]:
            reader = reader_leans(read_root / f"{model}__{tag}__{clip}__{level}.json")
            if level == "orig":
                cam0 = camera_lean(pose) if pose is not None else None
                stats0 = version_statistics(reader, cam0, lr, tilt)
                stats_med = stats0
            else:
                base = motion_root / f"{model}__{tag}__{clip}__{level}.npz"
                stats0, stats_med = _median_stats(reader, base, runs, lr, tilt)
            size, kind = level_spec(level)
            meta = {
                "model": model, "tag": tag, "path": path, "clip": clip, "level": level,
                "size": size, "kind": kind, "required_tilt_deg": peak,
                "tilt_group": tilt_group(peak),
                "realized_error_deg": realized_error_deg(lr, level),
                "frames": frames, "spread_deg": spread, "still": still,
                "heading_err_deg": heading, "eligible": eligible, "correct": correct,
            }
            rows0.append({**meta, **stats0})
            rows_med.append({**meta, **stats_med})
    return rows0, rows_med


def load_h04_rows(jobs: list[dict], read_root: Path, motion_root: Path,
                  clips_csv: Path, paths_npz_path: Path,
                  runs: int = 9) -> tuple[list[dict], list[dict]]:
    meta = {r["clip"]: r for r in csv.DictReader(open(clips_csv))}
    hp = np.load(paths_npz_path, allow_pickle=True)
    rows0, rows_med = [], []
    for job in jobs:
        model, tag, clip = job["model"], job["tag"], job["clip_id"]
        info = meta.get(clip)
        if info is None:
            raise ValueError(f"H04 clip not in {clips_csv}: {clip}")
        path = _h04_token(info["path"])
        lr = np.asarray(hp[f"{path}__lean_req_w037"], dtype=float)
        tilt = np.asarray(hp[f"{path}__tilt_req_w037"], dtype=float)
        roll = np.asarray(hp[f"{path}__roll"], dtype=float)
        roll_peak = float(np.degrees(np.max(np.abs(roll)))) if len(roll) else float("nan")
        level = (job.get("levels") or ["zero_0"])[0]
        size, kind = level_spec(level)
        reader = reader_leans(read_root / f"{model}__{tag}__{clip}__{level}.json")
        base = motion_root / f"{model}__{tag}__{clip}__{level}.npz"
        stats0, stats_med = _median_stats(reader, base, runs, lr, tilt)
        row_meta = {
            "model": model, "tag": tag, "path": path, "clip": clip, "level": level,
            "size": size, "kind": kind, "arm": info["arm"], "draw": int(info["draw"]),
            "roll_peak_deg": roll_peak,
            "required_tilt_deg": float(np.nanmax(tilt)) if np.isfinite(tilt).any() else float("nan"),
        }
        rows0.append({**row_meta, **stats0})
        rows_med.append({**row_meta, **stats_med})
    return rows0, rows_med


def collect_groups(rows: list[dict], dec_by_label: dict[str, np.ndarray],
                   labels: tuple, sizes: tuple) -> dict:
    out = {}
    for label in labels:
        dec = dec_by_label[label]
        for pop_name, pop_fn in POPULATIONS:
            for split_name, split_fn in SPLITS:
                idx = [i for i, r in enumerate(rows)
                       if r["kind"] in RATE_KINDS and pop_fn(r) and split_fn(r)]
                sub = [rows[i] for i in idx]
                d = dec[idx] if idx else np.array([], dtype=bool)
                shares = rejection_shares(sub, d, sizes)
                boot = bootstrap_summary(sub, d, sizes)
                out[(label, pop_name, split_name)] = {
                    "n_clips": len(sub), "shares": shares, "boot": boot,
                    "smallest_error": smallest_error(shares),
                }
    return out


def checks_rows(groups: dict, labels: tuple, sizes: tuple) -> list[dict]:
    rows = []
    for label in labels:
        for pop_name, _ in POPULATIONS:
            for split_name, _ in SPLITS:
                g = groups[(label, pop_name, split_name)]
                shares, boot = g["shares"], g["boot"]
                base = {"check": label, "population": pop_name, "split": split_name,
                        "n_paths": boot.get("n_paths", 0)}
                for size in sizes:
                    sh = shares[float(size)]
                    ci = boot["sizes"].get(float(size), {})
                    rows.append({**base, "row_type": "rate", "size_deg": float(size),
                                 "n_rejected": sh["rejected"], "n_total": sh["n"],
                                 "share": sh["share"],
                                 "share_lo_95": ci.get("lo"), "share_hi_95": ci.get("hi")})
                sh0 = shares[float(sizes[0])]
                ci0 = boot["sizes"].get(float(sizes[0]), {})
                rows.append({**base, "row_type": "false_rejection",
                             "size_deg": float(sizes[0]),
                             "n_rejected": sh0["rejected"], "n_total": sh0["n"],
                             "share": sh0["share"],
                             "share_lo_95": ci0.get("lo"), "share_hi_95": ci0.get("hi")})
                sm = g["smallest_error"]
                ci = boot["smallest_error"]
                rows.append({**base, "row_type": "smallest_error",
                             "size_deg": "",
                             "smallest_error_deg": np.nan if sm is None else float(sm),
                             "smallest_error_over10": bool(sm is None),
                             "smallest_error_lo_95": ci.get("lo"),
                             "smallest_error_hi_95": ci.get("hi"),
                             "n_boot_none": ci.get("n_none")})
    return rows


def choose_round2(shares_by_label: dict, smallest_by_label: dict) -> dict:
    """S3m against S3: smaller 80% error; if both miss, higher share at 10 degrees."""
    def at10(label):
        sh = shares_by_label[label].get(10.0) or shares_by_label[label].get(10) or {}
        return sh.get("share", float("nan"))

    s3_sm = smallest_by_label.get("S3")
    s3m_sm = smallest_by_label.get("S3m")
    if s3_sm is not None and s3m_sm is not None:
        if abs(s3_sm - s3m_sm) <= 0.5 + 1e-9:
            winner = "S3"
            reason = "same smallest error within 0.5 degrees; simpler S3 wins"
        else:
            winner = "S3m" if s3m_sm < s3_sm else "S3"
            reason = "smaller smallest error at 80%"
    elif s3_sm is not None or s3m_sm is not None:
        winner = "S3" if s3_sm is not None else "S3m"
        reason = "only one reaches 80% at 10 degrees"
    else:
        a, b = at10("S3"), at10("S3m")
        winner = "S3m" if b > a else "S3"
        reason = "neither reaches 80% at 10 degrees; higher share caught at 10 degrees"
    return {"winner": winner, "reason": reason, "share_at_10_S3": at10("S3"),
            "share_at_10_S3m": at10("S3m")}


def camera_gain_spread(rows0: list[dict], rows_med: list[dict]) -> dict:
    out = {"all": {}, "per_model": {}}
    idx = [i for i, r in enumerate(rows0)
           if r["correct"] and r["kind"] == "zero"]
    groups = [("all", idx)] + [(m, [i for i in idx if rows0[i]["model"] == m])
                               for m in ("solarwm", "sana")]
    for name, ix in groups:
        if not ix:
            rec = {"n": 0, "std_one_run": None, "std_median_9": None,
                   "ratio": None, "median_one_run": None, "median_median_9": None}
        else:
            one = np.array([_num(rows0[i]["camera_gain"]) for i in ix], float)
            med = np.array([_num(rows_med[i]["camera_gain"]) for i in ix], float)
            s1, s9 = float(np.std(one)), float(np.std(med))
            rec = {"n": len(ix), "std_one_run": s1, "std_median_9": s9,
                   "ratio": (s9 / s1) if s1 > 0 else None,
                   "median_one_run": float(np.median(one)),
                   "median_median_9": float(np.median(med))}
        if name == "all":
            out["all"] = rec
        else:
            out["per_model"][name] = rec
    return out


def extras_summary(rows: list[dict], dec_by_label: dict[str, np.ndarray],
                   labels: tuple) -> dict:
    out = {}
    for label in labels:
        ex = {}
        for kind in EXTRA_KINDS:
            idx = [i for i, r in enumerate(rows) if r["correct"] and r["kind"] == kind]
            if idx:
                k = int(sum(bool(dec_by_label[label][i]) for i in idx))
                ex[kind] = f"{k}/{len(idx)}"
            else:
                ex[kind] = "0/0"
        out[label] = ex
    return out


def render_report(rows_meta: list[dict], groups: dict, labels: tuple, sizes: tuple,
                  spread: dict, extras: dict, h04: dict, choice: dict,
                  reader_choice: dict) -> str:
    n_clips = len({(r["model"], r["clip"]) for r in rows_meta})
    n_correct = len({(r["model"], r["clip"]) for r in rows_meta
                     if r["correct"] and r["kind"] == "zero"})
    n_eligible = len({(r["model"], r["clip"]) for r in rows_meta
                      if r["eligible"] and r["kind"] == "zero"})
    lines = [
        "# T13 development round 2: S3m against S3", "",
        f"Development comparison on {n_clips} re-tilted T12 clips "
        f"({n_correct} correct flights, {n_eligible} eligible clips). "
        "Rule: `configs/t13_sensitivity_prereg.yaml` with amendment 2.", "",
        "S3m is S3 with the camera series replaced by the per-frame median over 9 runs "
        "(seed 0 plus r1 to r8); a run needs at least 90% of the frames and at least 5 "
        "usable runs are needed. Limits are fitted on all paths but one for the rates "
        "and refitted once on all paths for the frozen limits. Intervals are 95% from "
        "5000 resamples of paths (seed 1).", "",
        "## S3 and S3m", "",
    ]
    main_splits = [("medium", "medium"), ("steep", "steep"), ("all", "all")]
    for check in ("S3", "S3m"):
        lines += [f"### {check}: {CHECK_TEXT[check]}", ""]
        lines += _table(groups, check, "correct", main_splits, sizes)
        lines += ["", "All eligible clips:", ""]
        lines += _table(groups, check, "eligible", main_splits, sizes)
        lines += ["", "Each model alone (correct flights, all required tilts):", ""]
        lines += _table(groups, check, "correct",
                        [("model_solarwm", "SolarWM"), ("model_sana", "SANA-WM")], sizes)
        lines.append("")
    lines += ["## Other checks with the median camera series (information only)", "",
              "These checks cannot be chosen in round 2.", ""]
    for check in INFO_LABELS:
        lines += [f"### {check}: {CHECK_TEXT[check]}", ""]
        lines += _table(groups, check, "correct", main_splits, sizes)
        lines += ["", "All eligible clips:", ""]
        lines += _table(groups, check, "eligible", main_splits, sizes)
        lines.append("")
    lines += ["## Zero-size camera gain spread: one run against the median of 9", "",
              "| Model | n | std, one run | std, median 9 | ratio | median one run | "
              "median 9 |",
              "|---|---|---|---|---|---|---|"]
    for key, rec in [("all", spread["all"])] + list(spread["per_model"].items()):
        def fmt(x):
            return "—" if x is None or not np.isfinite(x) else f"{x:.3f}"
        lines.append(f"| {key} | {rec['n']} | {fmt(rec['std_one_run'])} | "
                     f"{fmt(rec['std_median_9'])} | {fmt(rec['ratio'])} | "
                     f"{fmt(rec['median_one_run'])} | {fmt(rec['median_median_9'])} |")
    lines += ["", "## Late and constant errors (6 clips, correct flights)", "",
              "| Check | late_4 | constp_5 | constr_5 |", "|---|---|---|---|"]
    for label in labels:
        ex = extras[label]
        lines.append(f"| {label} | {ex['late']} | {ex['constp']} | {ex['constr']} |")
    lines += ["", "## H04 control (90 degree view, draw 0, 9 camera runs, roll peak at "
              "least 5 degrees)", "",
              "| Check | B_level | C_mirrored_roll | Both arms | Passes 95% |",
              "|---|---|---|---|---|"]
    for label in labels:
        c = h04["checks"][label]
        lines.append(f"| {label} | {_pct(c['B_level'])} | {_pct(c['C_mirrored_roll'])} | "
                     f"{_pct(c['both'])} | {c['both']['pass']} |")
    lines += ["", "S3m H04 condition: "
              f"{'PASS' if h04['checks']['S3m']['both']['pass'] else 'FAIL'}; "
              "the amendment says the check is still frozen if this fails.", ""]
    lines += ["## Choice", "",
              f"Winner: **{choice['winner']}** ({CHECK_TEXT[choice['winner']]}).",
              f"Reason: {choice['reason']}.",
              f"S3 smallest error at 80%: "
              f"{_sm_text(choice['candidates']['S3']['smallest_error_deg'], choice['candidates']['S3']['smallest_error_ci'])}"
              f" degrees; share at 10 degrees {100.0 * choice['share_at_10_S3']:.1f}%.",
              f"S3m smallest error at 80%: "
              f"{_sm_text(choice['candidates']['S3m']['smallest_error_deg'], choice['candidates']['S3m']['smallest_error_ci'])}"
              f" degrees; share at 10 degrees {100.0 * choice['share_at_10_S3m']:.1f}%.",
              "", "Frozen limits (fit on all paths) are in `choice.json`.", ""]
    return "\n".join(lines)


def _pct(d: dict) -> str:
    if not d or d.get("n", 0) == 0:
        return "0/0"
    return f'{d["rejected"]}/{d["n"]} ({100.0 * d["share"]:.1f}%)'


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=RESULTS / "t13/dev2")
    ap.add_argument("--report", type=Path,
                    default=ROOT / "reports/T13_sensitivity_dev_round2.md")
    ap.add_argument("--rule", type=Path, default=RULE)
    ap.add_argument("--jobs-dir", type=Path, default=DATA / "t13/jobs")
    ap.add_argument("--paths", type=Path, default=RESULTS / "t12/paths.npz")
    ap.add_argument("--full-clips", type=Path, default=RESULTS / "t12/full_clips.csv")
    ap.add_argument("--read-dev", type=Path, default=RESULTS / "t13/read/dev")
    ap.add_argument("--motion-dev", type=Path, default=DATA / "t13/motion/dev")
    ap.add_argument("--poses-dev", type=Path, default=DATA / "t12/poses")
    ap.add_argument("--read-h04", type=Path, default=RESULTS / "t13/read/h04")
    ap.add_argument("--motion-h04", type=Path, default=DATA / "t13/motion/h04")
    ap.add_argument("--h04-clips", type=Path, default=RESULTS / "n04/clips.csv")
    ap.add_argument("--h04-paths", type=Path, default=RESULTS / "h04/paths/paths.npz")
    ap.add_argument("--camera-runs", type=int, default=9)
    args = ap.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite existing output folder {args.out}")
    if args.report.exists():
        raise SystemExit(f"refusing to overwrite existing report {args.report}")

    rule = yaml.safe_load(args.rule.read_text())
    sizes = tuple(float(s) for s in rule["errors"]["sizes_deg"])
    dev_read_jobs = json.loads((args.jobs_dir / "dev_read.json").read_text())
    h04_jobs = json.loads((args.jobs_dir / "h04_zero.json").read_text())
    paths_npz = np.load(args.paths)
    full_rows = [r for r in csv.DictReader(open(args.full_clips))
                 if r["model"] in ("solarwm", "sana")]
    rows0, rows_med = load_dev_rows(dev_read_jobs, args.read_dev, args.motion_dev,
                                    args.poses_dev, paths_npz, full_rows,
                                    runs=args.camera_runs)

    zero0 = [r for r in rows0 if r["correct"] and r["kind"] == "zero"]
    chosen, options = reader_input_choice(zero0)
    if chosen != "whole":
        raise AssertionError(
            f"amendment 1 fixes the reader input to whole, got {chosen!r}: {options}")
    reader_choice = {"chosen": chosen, "n_zero_correct_clips": len(zero0),
                     "options": options, "fixed_by": "amendment_1"}

    lopo_orig = lopo_decisions(rows0, chosen, checks=("S3",))
    lopo_med = lopo_decisions(rows_med, chosen,
                              checks=("S0", "S1", "S2", "S3", "S4", "S5"))
    dec_by_label = {
        "S3": lopo_orig["S3"], "S3m": lopo_med["S3"],
        "S0": lopo_med["S0"], "S1": lopo_med["S1"], "S2": lopo_med["S2"],
        "S4": lopo_med["S4"], "S5": lopo_med["S5"],
    }
    groups = collect_groups(rows0, dec_by_label, LABELS, sizes)

    mask = [bool(r["correct"] and r["tilt_group"] in ("medium", "steep")
                 and r["kind"] in RATE_KINDS) for r in rows0]
    sub_mask = np.asarray(mask, dtype=bool)
    sub_rows = [r for r, ok in zip(rows0, mask) if ok]
    shares_by_label, smallest_by_label, candidates = {}, {}, {}
    for label in ("S3", "S3m"):
        dec = dec_by_label[label][sub_mask] if sub_rows else np.array([], dtype=bool)
        shares = rejection_shares(sub_rows, dec, sizes)
        sm = smallest_error(shares)
        boot = bootstrap_summary(sub_rows, dec, sizes)
        shares_by_label[label] = shares
        smallest_by_label[label] = sm
        candidates[label] = {
            "smallest_error_deg": sm,
            "smallest_error_ci": boot["smallest_error"],
            "share_at_10_deg": (shares.get(float(max(sizes))) or {}).get("share"),
            "shares": {str(k): v for k, v in shares.items()},
            "n_boot": boot.get("n_boot"),
        }
    pick = choose_round2(shares_by_label, smallest_by_label)

    zero_med = [r for r in rows_med if r["correct"] and r["kind"] == "zero"]
    final_orig = fit_limits(zero0, chosen)
    final_med = fit_limits(zero_med, chosen)
    final_limits = {
        "reader_input": chosen,
        "S0": final_med["S0"],
        "S1": final_med["S1"],
        "S2": final_med["S2"],
        "S3": final_orig["S3"],
        "S3m": final_med["S3"],
        "S4": final_med["S4"],
        "S5": final_med["S5"],
    }

    h04_orig, h04_med = load_h04_rows(h04_jobs, args.read_h04, args.motion_h04,
                                      args.h04_clips, args.h04_paths,
                                      runs=args.camera_runs)
    h04_orig_sum = h04_summary(h04_orig, final_orig, checks=("S3",))
    h04_med_sum = h04_summary(h04_med, final_med,
                              checks=("S0", "S1", "S2", "S3", "S4", "S5"))
    h04_checks = {
        "S3": h04_orig_sum["checks"]["S3"],
        "S3m": h04_med_sum["checks"]["S3"],
    }
    for c in ("S0", "S1", "S2", "S4", "S5"):
        h04_checks[c] = h04_med_sum["checks"][c]
    h04 = {"n_clips": len(h04_orig), "n_paths": len({r["path"] for r in h04_orig}),
           "level": "zero_0", "checks": h04_checks}

    spread = camera_gain_spread(rows0, rows_med)
    extras = extras_summary(rows0, dec_by_label, LABELS)

    choice = {
        "winner": pick["winner"], "reason": pick["reason"],
        "winner_check": pick["winner"],
        "winner_smallest_error_deg": smallest_by_label[pick["winner"]],
        "winner_smallest_error_ci": candidates[pick["winner"]]["smallest_error_ci"],
        "winner_limit": final_limits[pick["winner"]],
        "share_at_10_S3": pick["share_at_10_S3"],
        "share_at_10_S3m": pick["share_at_10_S3m"],
        "candidates": candidates,
        "h04_s3m_both_share": h04_checks["S3m"]["both"]["share"],
        "h04_s3m_pass": bool(h04_checks["S3m"]["both"]["pass"]),
        "h04_condition_note": "reported; S3m is still frozen if it fails",
        "final_limits": final_limits,
        "final_fit_clips": len(zero0),
        "final_fit_paths": len({r["path"] for r in zero0}),
        "reader_input": chosen,
        "camera_runs": args.camera_runs,
    }

    # combined versions.csv: seed-0 statistics and median-camera statistics
    versions = []
    stats_med_keys = ("camera_gain", "s3_gain_center", "s3_gain_whole", "s3_gain_mirror",
                      "s4_rms_center", "s4_rms_whole", "s4_rms_mirror")
    for i, (r0, rm) in enumerate(zip(rows0, rows_med)):
        v = dict(r0)
        for k in stats_med_keys:
            v[k + "_median"] = rm.get(k)
        for label in LABELS:
            v[f"lopo_{label}_rejected"] = bool(dec_by_label[label][i])
        versions.append(v)

    args.out.mkdir(parents=True)
    _write_csv(args.out / "versions.csv", versions, VERSION_COLS)
    _write_csv(args.out / "checks.csv",
               checks_rows(groups, LABELS, sizes), CHECK_COLS)
    _write_json(args.out / "h04.json", h04)
    _write_json(args.out / "spread.json", spread)
    _write_json(args.out / "extras.json", extras)
    _write_json(args.out / "reader_input.json", reader_choice)
    _write_json(args.out / "choice.json", choice)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(rows0, groups, LABELS, sizes, spread,
                                         extras, h04, choice, reader_choice))
    print("wrote", args.out, "and", args.report)
    print("winner", choice["winner"], "reason", choice["reason"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
