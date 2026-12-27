"""T13 development comparison of checks S0 to S5 on re-tilted T12 clips.

    pixi run python experiments/t13_dev.py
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

from experiments.t13_score import (
    CHECKS, INPUTS, N_BOOT, RATE_KINDS, bootstrap_summary, camera_lean, decision,
    fit_limits, h04_summary, level_spec, lopo_decisions,
    reader_input_choice, reader_leans, realized_error_deg, rejection_shares,
    smallest_error, tilt_group, version_statistics)

RULE = ROOT / "configs/t13_sensitivity_prereg.yaml"
DATA = ROOT / "data"
RESULTS = ROOT / "results"

SPLITS = (
    ("all", lambda r: True),
    ("model_solarwm", lambda r: r["model"] == "solarwm"),
    ("model_sana", lambda r: r["model"] == "sana"),
    ("medium", lambda r: r["tilt_group"] == "medium"),
    ("steep", lambda r: r["tilt_group"] == "steep"),
)
POPULATIONS = (
    ("correct", lambda r: bool(r["correct"])),
    ("eligible", lambda r: bool(r["eligible"])),
)
EXTRA_KINDS = ("late", "constp", "constr")
CHECK_TEXT = {
    "S0": "centre reader gain within 0.5 to 1.5 (limits fixed)",
    "S1": "camera-motion gain",
    "S2": "reader and camera gain blended by their variance weight",
    "S3": "combined series gain, camera plus smoothed reader difference",
    "S4": "RMS lean difference of the combined series after removing its mean (deg)",
    "S5": "worst of the scaled S3 gain and S4 with one limit",
}
VERSION_COLS = [
    "model", "tag", "path", "clip", "level", "size", "kind", "required_tilt_deg",
    "tilt_group", "realized_error_deg", "frames", "spread_deg", "still",
    "heading_err_deg", "eligible", "correct",
    "reader_gain_center", "reader_gain_whole", "reader_gain_mirror", "camera_gain",
    "s3_gain_center", "s3_gain_whole", "s3_gain_mirror",
    "s4_rms_center", "s4_rms_whole", "s4_rms_mirror",
]
CHECK_COLS = [
    "row_type", "check", "population", "split", "size_deg", "n_rejected", "n_total",
    "share", "share_lo_95", "share_hi_95", "smallest_error_deg", "smallest_error_over10",
    "smallest_error_lo_95", "smallest_error_hi_95", "n_boot_none", "n_paths",
]


def _num(value) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return x if np.isfinite(x) else float("nan")


def _lean_spread_deg(lr: np.ndarray) -> tuple[int, float]:
    ok = np.isfinite(lr).all(1)
    frames = int(ok.sum())
    if frames < 2:
        return frames, float("nan")
    ev = np.linalg.eigvalsh(np.cov(lr[ok].T))[-1]
    return frames, float(np.degrees(np.sqrt(max(ev, 0.0))))


def _h04_token(path: str) -> str:
    # H04 clip paths carry a main_/swap_ prefix and an _F<n> frame suffix not in paths.npz.
    q = path[5:] if path.startswith(("main_", "swap_")) else path
    return re.sub(r"_F\d+$", "", q)


def _write_csv(path: Path, rows: list[dict], cols: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for row in rows:
            row_out = {}
            for k in cols:
                v = row.get(k)
                if v is None or (isinstance(v, (float, np.floating)) and np.isnan(v)):
                    v = ""
                row_out[k] = v
            w.writerow(row_out)


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=float))


def _find_pose(root: Path, model: str, tag: str, clip_id: str) -> Path | None:
    if not root.exists():
        return None
    cands = [p for p in root.rglob(f"{clip_id}.npz")
             if p.parent.name == tag and model in p.parts]
    return sorted(cands)[0] if cands else None


def load_versions(jobs: list[dict], read_root: Path, motion_root: Path,
                  poses_dev: Path, paths_npz, full_rows: list[dict]) -> list[dict]:
    full = {(r["model"], r["tag"], r["path"]): r for r in full_rows}
    rows = []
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
                cam = camera_lean(pose) if pose is not None else None
            else:
                cam = camera_lean(motion_root / f"{model}__{tag}__{clip}__{level}.npz")
            stats = version_statistics(reader, cam, lr, tilt)
            size, kind = level_spec(level)
            rows.append({
                "model": model, "tag": tag, "path": path, "clip": clip, "level": level,
                "size": size, "kind": kind, "required_tilt_deg": peak,
                "tilt_group": tilt_group(peak),
                "realized_error_deg": realized_error_deg(lr, level),
                "frames": frames, "spread_deg": spread, "still": still,
                "heading_err_deg": heading, "eligible": eligible, "correct": correct,
                **stats})
    return rows


def tool_check(rows: list[dict], limit: float = 0.05) -> dict:
    orig = {(r["model"], r["clip"]): r for r in rows if r["kind"] == "orig"}
    zero = {(r["model"], r["clip"]): r for r in rows if r["kind"] == "zero"}
    keys = sorted(set(orig) & set(zero))
    out = {"limit": limit, "n_paired_clips": len(keys)}
    ok_all = True
    for metric, label in (("reader_gain_center", "reader"), ("camera_gain", "camera")):
        pairs = [(orig[k], zero[k]) for k in keys
                 if np.isfinite(_num(orig[k].get(metric)))
                 and np.isfinite(_num(zero[k].get(metric)))]
        o = np.array([_num(a.get(metric)) for a, _ in pairs], float)
        z = np.array([_num(b.get(metric)) for _, b in pairs], float)
        mo = float(np.median(o)) if len(o) else float("nan")
        mz = float(np.median(z)) if len(z) else float("nan")
        shift = mz - mo if np.isfinite(mo) and np.isfinite(mz) else float("nan")
        passed = bool(np.isfinite(shift) and abs(shift) <= limit)
        ok_all = ok_all and passed
        by_model = {}
        for model in sorted({k[0] for k in keys}):
            pm = [(orig[k], zero[k]) for k in keys if k[0] == model
                  and np.isfinite(_num(orig[k].get(metric)))
                  and np.isfinite(_num(zero[k].get(metric)))]
            om = np.array([_num(a.get(metric)) for a, _ in pm], float)
            zm = np.array([_num(b.get(metric)) for _, b in pm], float)
            m_o = float(np.median(om)) if len(om) else float("nan")
            m_z = float(np.median(zm)) if len(zm) else float("nan")
            by_model[model] = {
                "n": len(pm), "median_orig": m_o, "median_zero": m_z,
                "shift": m_z - m_o if np.isfinite(m_o) and np.isfinite(m_z) else float("nan")}
        out[label] = {"n": len(pairs), "median_orig": mo, "median_zero": mz,
                      "shift": shift, "pass": passed, "by_model": by_model}
    out["pass"] = bool(ok_all)
    return out


def build_h04(jobs: list[dict], read_root: Path, motion_root: Path,
              clips_csv: Path, paths_npz_path: Path) -> list[dict]:
    meta = {r["clip"]: r for r in csv.DictReader(open(clips_csv))}
    hp = np.load(paths_npz_path, allow_pickle=True)
    rows = []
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
        levels = job.get("levels", ["zero_0"])
        if len(levels) != 1:
            raise ValueError(f"H04 job {clip}: expected one level, got {levels}")
        level = levels[0]
        size, kind = level_spec(level)
        reader = reader_leans(read_root / f"{model}__{tag}__{clip}__{level}.json")
        cam = camera_lean(motion_root / f"{model}__{tag}__{clip}__{level}.npz")
        stats = version_statistics(reader, cam, lr, tilt)
        rows.append({
            "model": model, "tag": tag, "path": path, "clip": clip, "level": level,
            "size": size, "kind": kind, "arm": info["arm"],
            "draw": int(info["draw"]), "roll_peak_deg": roll_peak,
            "required_tilt_deg": float(np.nanmax(tilt)) if np.isfinite(tilt).any() else float("nan"),
            **stats})
    return rows


def collect_groups(rows: list[dict], dec_by_check: dict[str, np.ndarray],
                   sizes: tuple) -> dict:
    out = {}
    for check in CHECKS:
        for pop_name, pop_fn in POPULATIONS:
            for split_name, split_fn in SPLITS:
                idx = [i for i, r in enumerate(rows)
                       if r["kind"] in RATE_KINDS and pop_fn(r) and split_fn(r)]
                sub_rows = [rows[i] for i in idx]
                sub_dec = dec_by_check[check][idx] if idx else np.array([], dtype=bool)
                shares = rejection_shares(sub_rows, sub_dec, sizes)
                boot = bootstrap_summary(sub_rows, sub_dec, sizes)
                out[(check, pop_name, split_name)] = {
                    "n_clips": len(sub_rows), "shares": shares, "boot": boot,
                    "smallest_error": smallest_error(shares)}
    return out


def checks_rows(groups: dict, sizes: tuple) -> list[dict]:
    rows = []
    for check in CHECKS:
        for pop_name, _ in POPULATIONS:
            for split_name, _ in SPLITS:
                g = groups[(check, pop_name, split_name)]
                shares, boot = g["shares"], g["boot"]
                base = {"check": check, "population": pop_name, "split": split_name,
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


def pick_best(cands: list[dict]) -> dict:
    finite = [c for c in cands if c["smallest_error_deg"] is not None]
    if not finite:
        return min(cands, key=lambda c: c["index"])
    emin = min(c["smallest_error_deg"] for c in finite)
    near = [c for c in finite if c["smallest_error_deg"] <= emin + 0.5 + 1e-9]
    return min(near, key=lambda c: c["index"])


def choose(rows: list[dict], dec_by_check: dict[str, np.ndarray], final_limits: dict,
           h04: dict, reader_input: str, sizes: tuple) -> dict:
    mask = [bool(r["correct"] and r["tilt_group"] in ("medium", "steep")
                 and r["kind"] in RATE_KINDS) for r in rows]
    sub_rows = [r for r, ok in zip(rows, mask) if ok]
    cands = []
    for index, check in enumerate(CHECKS):
        dec = dec_by_check[check][np.asarray(mask, bool)] if sub_rows else np.array([], bool)
        shares = rejection_shares(sub_rows, dec, sizes)
        sm = smallest_error(shares)
        boot = bootstrap_summary(sub_rows, dec, sizes)
        h04c = h04["checks"][check]
        cands.append({
            "check": check, "index": index, "smallest_error_deg": sm,
            "smallest_error_ci": boot["smallest_error"],
            "h04_both_share": h04c["both"]["share"],
            "h04_both_rejected": h04c["both"]["rejected"],
            "h04_both_n": h04c["both"]["n"],
            "h04_pass": bool(h04c["both"]["pass"])})
    best = pick_best(cands)
    passing = [c for c in cands if c["h04_pass"]]
    if best["h04_pass"]:
        winner, how = best, "best check passes H04"
    elif passing:
        winner, how = pick_best(passing), "best check failed H04; next best passing chosen"
    else:
        winner, how = best, "no check passed H04; best check kept and reported"
    all_zero = [r for r in rows if r["correct"] and r["kind"] == "zero"]
    return {
        "winner": winner["check"], "winner_index": winner["index"],
        "winner_smallest_error_deg": winner["smallest_error_deg"],
        "winner_smallest_error_ci": winner["smallest_error_ci"],
        "h04_rule_outcome": how,
        "h04_fallback_used": bool(winner["check"] != best["check"]),
        "tie_within_deg": 0.5,
        "h04_min_share": 0.95,
        "reader_input": reader_input,
        "second_round_needed": bool(winner["smallest_error_deg"] is None
                                    or winner["smallest_error_deg"] > 5.0),
        "candidates": [{k: v for k, v in c.items() if k != "index"} for c in cands],
        "final_limits": final_limits,
        "final_fit_clips": len(all_zero),
        "final_fit_paths": len({r["path"] for r in all_zero}),
    }


# ------------------------------------------------------------------ S0 untouched and crop cause
def s0_untouched(rows: list[dict], limits: dict) -> dict:
    """S0 rejections on untouched clips (level orig, centre crop), fixed limits."""
    orig = [r for r in rows if r.get("kind") == "orig"]
    groups = {
        "all": [r for r in orig if r["correct"]],
        "medium": [r for r in orig if r["correct"] and r["tilt_group"] == "medium"],
        "steep": [r for r in orig if r["correct"] and r["tilt_group"] == "steep"],
        "solarwm": [r for r in orig if r["correct"] and r["model"] == "solarwm"],
        "sana": [r for r in orig if r["correct"] and r["model"] == "sana"],
        "eligible": [r for r in orig if r["eligible"]],
    }
    out = {}
    for name, sub in groups.items():
        k = sum(bool(decision(r, "S0", limits)) for r in sub)
        out[name] = {"n": len(sub), "rejected": k,
                     "share": (k / len(sub)) if sub else float("nan")}
    return out


def load_crop_cause(path: Path, root: Path = ROOT) -> dict | None:
    """Read results/t13/crop_cause.json when present, for quoting in the report."""
    if not path.exists():
        return None
    text = path.read_text()
    try:
        text = json.dumps(json.loads(text), indent=1)
    except ValueError:
        text = text.strip()
    try:
        shown = str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        shown = str(path)
    return {"path": shown, "text": text.strip()}


# ------------------------------------------------------------------ report
def _pct(d: dict) -> str:
    if not d or d.get("n", 0) == 0:
        return "0/0"
    return f'{d["rejected"]}/{d["n"]} ({100.0 * d["share"]:.1f}%)'


def _sm_text(value, ci: dict | None) -> str:
    if value is None:
        return "Over 10"
    text = f"{value:.1f}"
    if ci and np.isfinite(ci.get("lo", np.nan)) and np.isfinite(ci.get("hi", np.nan)):
        text += f" [{ci['lo']:.1f}, {ci['hi']:.1f}]"
    return text


def _table(groups: dict, check: str, population: str, splits: list[tuple[str, str]],
           sizes: tuple) -> list[str]:
    header = ["0 deg (false rejections)"] + [f"{s:g} deg" for s in sizes[1:]]
    lines = ["| Required tilt | " + " | ".join(header)
             + " | Smallest error at 80% (deg) |",
             "|---|" + "---|" * (len(header) + 1)]
    for split_name, label in splits:
        g = groups[(check, population, split_name)]
        cells = [_pct(g["shares"][float(s)]) for s in sizes]
        cells.append(_sm_text(g["smallest_error"], g["boot"]["smallest_error"]))
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return lines


def render_report(rows: list[dict], tool: dict, reader_choice: dict,
                  h04: dict, choice: dict, groups: dict,
                  extras_summary: dict, s0_orig: dict,
                  crop_cause: dict | None, sizes: tuple) -> str:
    n_correct = len({(r["model"], r["clip"]) for r in rows
                     if r["correct"] and r["kind"] == "zero"})
    n_eligible = len({(r["model"], r["clip"]) for r in rows
                      if r["eligible"] and r["kind"] == "zero"})
    n_clips = len({(r["model"], r["clip"]) for r in rows})
    lines = [
        "# T13 sensitivity on development clips", "",
        f"Development comparison of checks S0 to S5 on {n_clips} re-tilted T12 clips "
        f"({n_correct} correct flights, {n_eligible} eligible clips). "
        "Rule: `configs/t13_sensitivity_prereg.yaml`.", "",
        "Correct flights have at least 24 frames, at least 2 degrees of lean spread, "
        "are not still pictures, and follow their heading within 15 degrees. "
        "Eligible clips are the same without the heading check.", "",
        f"Sizes are tilt errors at the peak, in degrees. All rates use left-one-path-out "
        f"decisions; intervals are 95% from {N_BOOT} path resamples (seed 1).", "",
        "## Tool check", "",
        f"Median gain of zero-size versions against untouched clips: "
        f"reader {tool['reader']['median_zero']:.3f} vs {tool['reader']['median_orig']:.3f} "
        f"(shift {tool['reader']['shift']:+.3f}); "
        f"camera {tool['camera']['median_zero']:.3f} vs {tool['camera']['median_orig']:.3f} "
        f"(shift {tool['camera']['shift']:+.3f}). Limit 0.05; pass: {tool['pass']}.", "",
    ]
    if crop_cause is not None:
        lines += [f"Cause test quoted from `{crop_cause['path']}`:", "",
                  "```json", crop_cause["text"], "```", ""]
    option_text = []
    for name in INPUTS:
        std = reader_choice["options"][name]["std"]
        option_text.append(f"{name} {std:.3f}" if np.isfinite(std)
                           else f"{name} missing")
    lines += [
        "## Reader input", "",
        f"Standard deviation of reader gain on zero-size correct flights "
        f"({reader_choice['n_zero_correct_clips']} clips): "
        + ", ".join(option_text)
        + f". Fixed to whole by amendment 1; smallest-standard-deviation choice: "
        f"{reader_choice['chosen']}.", "",
        "## Checks", "",
        "The first table of each check uses correct flights of both models together; "
        "then each model alone and all eligible clips beside it.", "",
    ]
    main_splits = [("medium", "medium"), ("steep", "steep"), ("all", "all")]
    side_splits = [("model_solarwm", "SolarWM, all"), ("model_sana", "SANA-WM, all"),
                   ("all", "All eligible clips, all")]
    for check in CHECKS:
        lines += [f"### {check}: {CHECK_TEXT[check]}", ""]
        if check == "S0" and s0_orig:
            parts = []
            for key, label in (("all", "all"), ("medium", "medium"),
                               ("steep", "steep"), ("solarwm", "SolarWM"),
                               ("sana", "SANA-WM"), ("eligible", "all eligible")):
                d = s0_orig[key]
                parts.append(f"{label} {_pct(d)}")
            lines += ["False rejections on untouched clips (level orig, centre crop, "
                      "fixed S0 limits): " + "; ".join(parts) + ".", ""]
        lines += _table(groups, check, "correct", main_splits, sizes)
        lines += ["", "All eligible clips (without the heading condition):", ""]
        lines += _table(groups, check, "eligible", main_splits, sizes)
        lines += ["", "Each model alone (correct flights, all required tilts):", ""]
        lines += _table(groups, check, "correct",
                        [("model_solarwm", "SolarWM"), ("model_sana", "SANA-WM")], sizes)
        lines.append("")

    lines += ["## Extra error kinds (6 clips, correct flights)", "",
              "| Check | late_4 | constp_5 | constr_5 |", "|---|---|---|---|"]
    for check in CHECKS:
        ex = extras_summary[check]
        lines.append(f"| {check} | {ex['late']} | {ex['constp']} | {ex['constr']} |")
    lines += ["", "## H04 control (90 degree view, draw 0, zero-size readings and motion "
              "in place of untouched frames and stored poses, roll peak at least 5 degrees)",
              "",
              "| Check | B_level | C_mirrored_roll | Both arms | Passes 95% |",
              "|---|---|---|---|---|"]
    for check in CHECKS:
        c = h04["checks"][check]
        lines.append(f"| {check} | {_pct(c['B_level'])} | {_pct(c['C_mirrored_roll'])} | "
                     f"{_pct(c['both'])} | {c['both']['pass']} |")
    lines += ["", "## Choice", "",
              f"Winner: **{choice['winner']}** ({CHECK_TEXT[choice['winner']]}).",
              f"Smallest error caught in 80% of medium and steep clips: "
              f"{_sm_text(choice['winner_smallest_error_deg'], choice['winner_smallest_error_ci'])} "
              f"degrees.",
              f"Rule outcome: {choice['h04_rule_outcome']}.",
              f"Second round needed (winner above 5 degrees): "
              f"{choice['second_round_needed']}.", "",
              "Final limits are refitted once on all paths and written in `choice.json`.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=RESULTS / "t13/dev")
    ap.add_argument("--report", type=Path, default=ROOT / "reports/T13_sensitivity_dev.md")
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
    ap.add_argument("--crop-cause", type=Path, default=RESULTS / "t13/crop_cause.json")
    ap.add_argument("--h04-paths", type=Path, default=RESULTS / "h04/paths/paths.npz")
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
    rows = load_versions(dev_read_jobs, args.read_dev, args.motion_dev,
                         args.poses_dev, paths_npz, full_rows)

    tool = tool_check(rows)
    zero_correct = [r for r in rows if r["correct"] and r["kind"] == "zero"]
    chosen, options = reader_input_choice(zero_correct)
    if chosen != "whole":
        raise AssertionError(
            f"amendment 1 fixes the reader input to whole, but the smallest "
            f"standard deviation over zero-size correct flights chose {chosen!r}: {options}")
    reader_choice = {"chosen": chosen, "n_zero_correct_clips": len(zero_correct),
                     "options": options, "fixed_by": "amendment_1"}
    dec_by_check = lopo_decisions(rows, chosen)
    final_limits = fit_limits(zero_correct, chosen)
    s0_orig = s0_untouched(rows, final_limits)
    crop_cause = load_crop_cause(args.crop_cause)

    groups = collect_groups(rows, dec_by_check, sizes)
    chk_rows = checks_rows(groups, sizes)

    # extras use the same left-out decisions as every other version
    extras_summary = {}
    for check in CHECKS:
        ex = {}
        for kind in EXTRA_KINDS:
            idx = [i for i, r in enumerate(rows)
                   if r["correct"] and r["kind"] == kind]
            if idx:
                k = int(sum(bool(dec_by_check[check][i]) for i in idx))
                ex[kind] = f"{k}/{len(idx)}"
            else:
                ex[kind] = "0/0"
        extras_summary[check] = ex

    h04_rows = build_h04(h04_jobs, args.read_h04, args.motion_h04,
                         args.h04_clips, args.h04_paths)
    h04 = h04_summary(h04_rows, final_limits)
    h04_out = {"n_clips": len(h04_rows),
               "n_paths": len({r["path"] for r in h04_rows}),
               "level": "zero_0",
               "limits_note": "limits refitted on all development paths",
               **h04}
    choice = choose(rows, dec_by_check, final_limits, h04, chosen, sizes)

    args.out.mkdir(parents=True)
    _write_csv(args.out / "versions.csv", rows, VERSION_COLS)
    _write_json(args.out / "tool_check.json", tool)
    _write_json(args.out / "reader_input.json", reader_choice)
    _write_csv(args.out / "checks.csv", chk_rows, CHECK_COLS)
    _write_json(args.out / "h04.json", h04_out)
    _write_json(args.out / "choice.json", choice)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(rows, tool, reader_choice, h04,
                                         choice, groups, extras_summary, s0_orig,
                                         crop_cause, sizes))
    print("wrote", args.out, "and", args.report)
    print("winner", choice["winner"], "smallest error",
          choice["winner_smallest_error_deg"], "tool pass", tool["pass"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
