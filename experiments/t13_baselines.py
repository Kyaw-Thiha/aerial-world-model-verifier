"""T13 Step 7 item 2: existing Task 5 camera-path scores and MUSIQ on re-tilted flights.

Rule: configs/t13_baselines_rule.yaml. Writes results/t13/baselines/{dev,test}/ and
reports/T13_baselines.md. Refuses to overwrite a results folder or run test without versions.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from experiments.r02_pose_adherence import pose_metrics  # noqa: E402
from experiments.t13_score import (  # noqa: E402
    N_BOOT, RATE_KINDS, SEED, bootstrap_summary, smallest_error,
)
from src.generation.attitude import body_rotation  # noqa: E402
from src.perception.frames import camera_to_body_pitched  # noqa: E402

RULE = ROOT / "configs/t13_baselines_rule.yaml"
DEV_VERSIONS = ROOT / "results/t13/dev/versions.csv"
TEST_VERSIONS = ROOT / "results/t13/test/versions.csv"
DEV_MOTION = ROOT / "data/t13/motion/dev"
TEST_MOTION = ROOT / "data/t13/motion/testA"
DEV_PATHS = ROOT / "results/t12/paths.npz"
TEST_PATHS = ROOT / "results/t13/paths.npz"
QUALITY_ROOT = ROOT / "results/t13/quality_v"
FROZEN_CONFIG = ROOT / "configs/t13_test_frozen.yaml"
OUT_ROOT = ROOT / "results/t13/baselines"
REPORT = ROOT / "reports/T13_baselines.md"
JOB_ROOT = ROOT / "data/t13/jobs"
JOB_FILES = {"dev": JOB_ROOT / "dev_motion.json", "test": JOB_ROOT / "testA_motion.json"}
QUALITY_JOBS = {"dev": JOB_ROOT / "vquality_dev.json",
                "test": JOB_ROOT / "vquality_testA.json"}

R_CB = camera_to_body_pitched(0.0)
SIZES = (0.0, 1.0, 2.0, 3.0, 5.0, 7.5, 10.0)
SCORES = ("rot_error_command", "rot_error_required", "auc30", "auc30_trans",
          "auc30_rot", "musiq")
CAMERA_SCORES = ("rot_error_command", "rot_error_required", "auc30", "auc30_trans",
                 "auc30_rot")
HIGHER_WORSE = {"rot_error_command", "rot_error_required"}
RUN_MODES = ("seed_0", "frozen_runs")
LIMIT_SOURCES = ("dev_calibrated", "test_own")
TABLE_COLS = ["dataset", "score", "run_mode", "limit_source", "limit", "direction",
              "n_zero", "false_reject_n", "false_reject_total", "false_reject_share",
              "size_0", "size_1", "size_2", "size_3", "size_5", "size_7_5", "size_10",
              "smallest_error_80", "smallest_error_lo", "smallest_error_hi"]


def _num(v) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return float("nan")
    return x if np.isfinite(x) else float("nan")


def _bool(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in ("true", "1", "yes")
    return bool(v)


def _clean(obj):
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        x = float(obj)
        return x if np.isfinite(x) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    return obj


# ------------------------------------------------------------------ versions and paths
def load_versions(path: Path, dataset: str) -> list[dict]:
    rows = list(csv.DictReader(open(path)))
    if not rows:
        return []
    fields = set(rows[0])
    out = []
    for r in rows:
        if not _bool(r.get("correct")):
            continue
        if r.get("kind") not in RATE_KINDS:
            continue
        if not np.isfinite(_num(r.get("size"))):
            continue
        if dataset == "test":
            if "part" in fields and r.get("part") != "A":
                continue
            if "arm" in fields and r.get("arm") != "correct":
                continue
        clip = r.get("clip") or r.get("clip_id") or ""
        out.append({
            **r, "clip": clip, "size": float(r["size"]),
            "required_tilt_deg": _num(r.get("required_tilt_deg")),
            "tilt_group": r.get("tilt_group", ""),
        })
    out.sort(key=lambda r: (r["model"], r["tag"], r["path"], r["clip"], r["level"]))
    return out


def _path_key(npz, path: str) -> str:
    for prefix in (f"{path}__", f"solarwm__{path}__"):
        if f"{prefix}pos" in npz.files:
            return prefix
    raise KeyError(f"path {path!r} not found in paths file")


def load_command(paths_npz, path: str) -> dict:
    with np.load(paths_npz) as npz:
        pre = _path_key(npz, path)
        pos = np.asarray(npz[f"{pre}pos"], float)
        yaw = np.asarray(npz[f"{pre}yaw"], float)
        pitch = np.asarray(npz[f"{pre}pitch"], float)
        roll = np.asarray(npz[f"{pre}roll"], float)
    R_cmd = body_rotation(yaw, pitch, roll) @ R_CB[None]
    return {"pos": pos, "R_cmd": R_cmd}


# ------------------------------------------------------------------ DPVO scores
def _load_run(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        with np.load(path, allow_pickle=True) as d:
            c2w = np.asarray(d["c2w"], float)
            n_input = int(np.asarray(d["n_input"]).reshape(-1)[0])
            n_pose = int(np.asarray(d["n_pose"]).reshape(-1)[0])
    except (OSError, ValueError, KeyError, EOFError):
        return None
    if n_pose < 0.9 * n_input or c2w.ndim != 3 or len(c2w) == 0:
        return None
    return {"R": c2w[:, :3, :3], "pos": c2w[:, :3, 3]}


def _run_scores(pose: dict, cmd: dict) -> dict:
    n = min(len(pose["R"]), len(cmd["pos"]), len(cmd["R_cmd"]))
    pm = pose_metrics(pose["pos"][:n], cmd["pos"][:n],
                      pose["R"][:n], cmd["R_cmd"][:n])
    rot = _num(pm.get("rot_med_deg"))
    return {
        "rot_error_command": rot,
        "rot_error_required": rot,
        "auc30": _num(pm.get("auc30")),
        "auc30_trans": _num(pm.get("auc30_trans")),
        "auc30_rot": _num(pm.get("auc30_rot")),
    }


def _run_path(base: Path, run: int) -> Path:
    return base if run == 0 else base.with_name(f"{base.stem}__r{run}.npz")


def _camera_scores(motion_root: Path, row: dict, cmd: dict,
                   camera_runs: int | None) -> dict:
    stem = f"{row['model']}__{row['tag']}__{row['clip']}__{row['level']}"
    base = Path(motion_root) / f"{stem}.npz"
    nan = float("nan")
    out = {f"{s}_{m}": nan for s in CAMERA_SCORES for m in RUN_MODES}
    seed_pose = _load_run(base)
    if seed_pose is not None:
        sc = _run_scores(seed_pose, cmd)
        for s in CAMERA_SCORES:
            out[f"{s}_seed_0"] = sc[s]
    if camera_runs is None:
        return out
    if camera_runs <= 1:
        for s in CAMERA_SCORES:
            out[f"{s}_frozen_runs"] = out[f"{s}_seed_0"]
        return out
    runs = []
    for k in range(camera_runs):
        pose = _load_run(_run_path(base, k))
        if pose is not None:
            runs.append(_run_scores(pose, cmd))
    if len(runs) < 5:
        return out
    for s in CAMERA_SCORES:
        vals = np.array([r[s] for r in runs], float)
        vals = vals[np.isfinite(vals)]
        if len(vals) >= 5:
            out[f"{s}_frozen_runs"] = float(np.median(vals))
    return out


# ------------------------------------------------------------------ MUSIQ readings
def load_musiq(quality_root: Path, job: str, row: dict) -> float:
    stem = f"{row['model']}__{row['tag']}__{row['clip']}__{row['level']}"
    p = Path(quality_root) / job / f"{stem}.json"
    try:
        d = json.loads(p.read_text())
    except (OSError, ValueError, EOFError):
        return float("nan")
    return _num(d.get("musiq_med"))


# ------------------------------------------------------------------ rows
def score_rows(versions_path: Path, dataset: str, motion_root: Path, paths_npz,
               quality_root: Path, quality_job: str,
               camera_runs: int | None) -> list[dict]:
    rows = load_versions(versions_path, dataset)
    cmd_cache = {}
    out = []
    for r in rows:
        if r["path"] not in cmd_cache:
            cmd_cache[r["path"]] = load_command(paths_npz, r["path"])
        sc = _camera_scores(motion_root, r, cmd_cache[r["path"]], camera_runs)
        musiq = load_musiq(quality_root, quality_job, r)
        out.append({
            "dataset": dataset, "model": r["model"], "tag": r["tag"],
            "path": r["path"], "clip": r["clip"], "level": r["level"],
            "size": r["size"], "kind": r["kind"],
            "required_tilt_deg": r["required_tilt_deg"],
            "tilt_group": r["tilt_group"],
            "musiq_med": musiq, **sc,
        })
    return out


def score_value(row: dict, score: str, run_mode: str) -> float:
    if score == "musiq":
        return _num(row.get("musiq_med"))
    return _num(row.get(f"{score}_{run_mode}"))


# ------------------------------------------------------------------ limits and decisions
def fit_limit(zero_rows: list[dict], score: str, run_mode: str) -> dict:
    vals = [score_value(r, score, run_mode) for r in zero_rows]
    n = len(vals)
    allowed = int(np.floor(0.05 * n)) if n else 0
    finite = np.sort(np.array([v for v in vals if np.isfinite(v)], float))
    missing = n - len(finite)
    budget = max(0, allowed - missing)
    if len(finite) == 0:
        return {"limit": float("nan"), "n": n, "allowed": allowed,
                "missing": missing, "limit_kind": ""}
    b = min(budget, len(finite) - 1)
    if score in HIGHER_WORSE:
        limit = float(finite[len(finite) - 1 - b])
    else:
        limit = float(finite[b])
    return {"limit": limit, "n": n, "allowed": allowed,
            "missing": missing, "limit_kind": "upper" if score in HIGHER_WORSE else "lower"}


def is_rejected(row: dict, score: str, run_mode: str, limit: float) -> bool:
    v = score_value(row, score, run_mode)
    if not np.isfinite(v):
        return bool(_num(row.get("size")) == 0.0)
    if not np.isfinite(limit):
        return False
    return bool(v > limit) if score in HIGHER_WORSE else bool(v < limit)


def table_for(rows: list[dict], zero_rows: list[dict], score: str, run_mode: str,
              limit_source: str, limit_info: dict) -> dict:
    limit = limit_info["limit"]
    sizes = tuple(sorted({float(r["size"]) for r in rows
                          if float(r["size"]) in SIZES}))
    dec = np.array([is_rejected(r, score, run_mode, limit) for r in rows], dtype=bool)
    cells = []
    point = {}
    for size in sizes:
        idx = [i for i, r in enumerate(rows) if float(r["size"]) == float(size)]
        k = int(sum(bool(dec[i]) for i in idx))
        share = k / len(idx) if idx else float("nan")
        point[float(size)] = share
    if sizes:
        boot = bootstrap_summary(rows, dec, sizes=sizes, n_boot=N_BOOT, seed=SEED)
    else:
        boot = {"n_paths": 0, "n_boot": N_BOOT, "sizes": {}, "smallest_error": {}}
    for size in sizes:
        idx = [i for i, r in enumerate(rows) if float(r["size"]) == float(size)]
        k = int(sum(bool(dec[i]) for i in idx))
        ci = boot["sizes"].get(float(size), {})
        cells.append({"size": float(size), "n": len(idx), "rejected": k,
                      "share": k / len(idx) if idx else float("nan"),
                      "ci_lo": ci.get("lo", float("nan")),
                      "ci_hi": ci.get("hi", float("nan"))})
    sm = smallest_error(point) if point else None
    se = boot.get("smallest_error", {})
    zero = next((c for c in cells if c["size"] == 0.0), None)
    return {
        "dataset": rows[0]["dataset"] if rows else "", "score": score,
        "run_mode": run_mode, "limit_source": limit_source, "limit": limit,
        "direction": "higher_worse" if score in HIGHER_WORSE else "higher_better",
        "fit_n_zero": limit_info["n"], "fit_allowed": limit_info["allowed"],
        "fit_missing": limit_info["missing"], "limit_kind": limit_info["limit_kind"],
        "n_zero": zero["n"] if zero else 0,
        "false_reject_n": zero["rejected"] if zero else 0,
        "false_reject_total": zero["n"] if zero else 0,
        "false_reject_share": zero["share"] if zero else float("nan"),
        "cells": cells,
        "smallest_error_80": sm,
        "smallest_error_lo": se.get("lo", float("nan")),
        "smallest_error_hi": se.get("hi", float("nan")),
        "n_paths": boot.get("n_paths", 0), "n_boot": N_BOOT, "seed": SEED,
        "n_missing_score": sum(1 for r in rows
                               if not np.isfinite(score_value(r, score, run_mode))),
    }


def tables_for(rows: list[dict], fits: dict[str, list[dict]],
               camera_runs: int | None) -> tuple[list[dict], list[dict]]:
    limits = []
    tables = []
    modes = ["seed_0"] + (["frozen_runs"] if camera_runs is not None else [])
    for limit_source, zero_rows in fits.items():
        for score in SCORES:
            score_modes = ["n/a"] if score == "musiq" else modes
            for run_mode in score_modes:
                info = fit_limit(zero_rows, score, run_mode)
                limits.append({"limit_source": limit_source, "score": score,
                               "run_mode": run_mode, **info})
                tables.append(table_for(rows, zero_rows, score, run_mode,
                                        limit_source, info))
    return limits, tables


# ------------------------------------------------------------------ outputs
def _write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if isinstance(v, float) and not np.isfinite(v) else v)
                        for k, v in r.items() if k in fields})


def _scores_fields(rows: list[dict]) -> list[str]:
    base = ["dataset", "model", "tag", "path", "clip", "level", "size", "kind",
            "required_tilt_deg", "tilt_group"]
    return base + ["musiq_med"] + [f"{s}_{m}" for s in CAMERA_SCORES for m in RUN_MODES]


def _table_csv_row(t: dict) -> dict:
    cells = {float(c["size"]): c for c in t["cells"]}
    row = {
        "dataset": t["dataset"], "score": t["score"], "run_mode": t["run_mode"],
        "limit_source": t["limit_source"], "limit": t["limit"],
        "direction": t["direction"], "n_zero": t["n_zero"],
        "false_reject_n": t["false_reject_n"],
        "false_reject_total": t["false_reject_total"],
        "false_reject_share": t["false_reject_share"],
        "smallest_error_80": t["smallest_error_80"],
        "smallest_error_lo": t["smallest_error_lo"],
        "smallest_error_hi": t["smallest_error_hi"],
    }
    for s in SIZES:
        key = f"size_{str(s).replace('.', '_')}"
        c = cells.get(float(s))
        row[key] = c["share"] if c else ""
    return row


def _summary_for(dataset: str, rows: list[dict], limits: list[dict],
                 tables: list[dict], camera_runs: int | None,
                 camera_runs_note: str) -> dict:
    sizes_present = sorted({float(r["size"]) for r in rows})
    return {
        "dataset": dataset,
        "rule": "configs/t13_baselines_rule.yaml",
        "camera_runs": camera_runs,
        "camera_runs_note": camera_runs_note,
        "run_modes": ["seed_0"] + (["frozen_runs"] if camera_runs is not None else []),
        "sizes_present": sizes_present,
        "n_rate_rows": len(rows),
        "n_clips": len({(r["model"], r["tag"], r["clip"]) for r in rows}),
        "n_paths": len({r["path"] for r in rows}),
        "n_zero_rows": sum(1 for r in rows if float(r["size"]) == 0.0),
        "missing": {
            "musiq": sum(1 for r in rows if not np.isfinite(r["musiq_med"])),
            "camera_seed_0": sum(1 for r in rows
                                 if not np.isfinite(r["rot_error_command_seed_0"])),
            "camera_frozen_runs": (sum(1 for r in rows
                                       if not np.isfinite(r["rot_error_command_frozen_runs"]))
                                   if camera_runs is not None else None),
        },
        "limits": limits, "tables": tables,
    }


def _render_tables(summary: dict, title: str) -> list[str]:
    lines = [f"### {title}", ""]
    for limit_source in sorted({t["limit_source"] for t in summary["tables"]}):
        lines += [f"Limit source: `{limit_source}`", ""]
        miss = summary.get("missing", {})
        lines += [f"Missing readings: MUSIQ {miss.get('musiq')} of {summary['n_rate_rows']}; "
                  f"camera seed 0 {miss.get('camera_seed_0')}; camera frozen runs "
                  f"{miss.get('camera_frozen_runs')}. Missing values count as rejected at "
                  "size 0 and missed at error sizes.", ""]
        sizes = summary["sizes_present"]
        head = ["score", "run mode", "limit"] + [f"{s:g}" for s in sizes] + [
            "smallest error caught in 80% (deg)"]
        lines.append("| " + " | ".join(head) + " |")
        lines.append("| " + " | ".join(["---"] * len(head)) + " |")
        for t in summary["tables"]:
            if t["limit_source"] != limit_source:
                continue
            cells = {float(c["size"]): c for c in t["cells"]}
            vals = []
            for s in sizes:
                c = cells.get(float(s))
                if c is None:
                    vals.append("—")
                else:
                    ci = ""
                    if c["ci_lo"] is not None and c["ci_hi"] is not None:
                        ci = f" [{c['ci_lo'] * 100:.0f}, {c['ci_hi'] * 100:.0f}]"
                    vals.append(f"{c['share'] * 100:.0f}% ({c['rejected']}/{c['n']}){ci}")
            lim = "—" if t["limit"] is None or not np.isfinite(t["limit"]) \
                else f"{t['limit']:.3f}"
            sm = ("over 10" if t["smallest_error_80"] is None
                  else f"{t['smallest_error_80']:.2f}")
            if t["smallest_error_80"] is not None and t["smallest_error_lo"] is not None:
                sm += f" [{t['smallest_error_lo']:.2f}, {t['smallest_error_hi']:.2f}]"
            name = t["score"]
            if t["score"] == "rot_error_command":
                name += " (closest rival)"
            lines.append("| " + " | ".join([name, t["run_mode"], lim] + vals + [sm]) + " |")
        lines.append("")
    lines += ["False rejections at size 0: " + "; ".join(
        f"{t['score']} {t['run_mode']} {t['limit_source']}: "
        f"{t['false_reject_n']}/{t['false_reject_total']}"
        for t in summary["tables"] if t["run_mode"] in ("seed_0", "n/a")) + ".", ""]
    return lines


def _rival_paragraph(summaries: dict) -> list[str]:
    lines = ["### Closest rival: rotation error against the command", ""]
    for dataset, s in summaries.items():
        for lim in ("dev_calibrated", "test_own"):
            ts = [t for t in s["tables"] if t["limit_source"] == lim
                  and t["score"] == "rot_error_command"]
            if not ts:
                continue
            parts = []
            sees = False
            vals = []
            for t in ts:
                sm = t["smallest_error_80"]
                vals.append(f"{t['run_mode']}: "
                            + ("over 10" if sm is None else f"{sm:.2f} deg"))
                if sm is not None and sm <= 10.0:
                    sees = True
            if sees:
                why = ("It reads camera rotation directly, so a re-tilted clip's camera "
                       "attitude error shows up in this score; yaw drift and DPVO run noise "
                       "are the background it must rise above.")
            else:
                why = ("It does not reach 80% caught at any error up to 10 deg within the "
                       "false-rejection budget: its spread over zero-size clips (including "
                       "yaw drift and DPVO run-to-run noise) is larger than the 1-10 deg "
                       "tilt error it would need to detect.")
            parts.append("; ".join(vals))
            lines.append(f"- {dataset}, {lim}: " + "; ".join(parts) + ". " + why)
    lines.append("")
    return lines


def _quality_lines() -> list[str]:
    """Give the MUSIQ version job command and cost estimate from the job lists."""
    lines = ["## MUSIQ on the re-tilted frames", "",
             "`remote/t13_quality.py` scores whole clips only, so `remote/t13_vquality.py`",
             "re-tilts inside the job with the same `src/depicted/retilt.py` frames and",
             "scores MUSIQ on 16 evenly spaced frames per version. It is not launched by",
             "this unit.", ""]
    for ds in ("dev", "test"):
        p = QUALITY_JOBS[ds]
        if not p.exists():
            lines += [f"- {ds}: job list `{p.relative_to(ROOT)}` not written yet."]
            continue
        jobs = json.loads(p.read_text())
        versions = sum(len(j.get("levels") or []) for j in jobs)
        images = versions * 16
        seconds = 15.0 + images * 0.6
        lines += [
            f"- {ds}: `{p.relative_to(ROOT)}` ({len(jobs)} clips, {versions} versions, "
            f"{images} images; ~{seconds / 60:.1f} CPU-min, ~${seconds * 0.000170:.2f}).",
            f"  `set -a; . ./.env; set +a; pixi run modal run --detach "
            f"remote/t13_vquality.py::main --jobs {p.relative_to(ROOT)} --shards 4`",
        ]
    lines += ["", "The volume path is `/r/t13/quality_v/<job>/`; `--shards 4` runs four",
              "containers in parallel (each loads MUSIQ once), so wall time is about one",
              "quarter of the CPU estimate plus startup.", ""]
    return lines


def write_report(report_path: Path, out_root: Path) -> None:
    summaries = {}
    for ds in ("dev", "test"):
        p = Path(out_root) / ds / "summary.json"
        if p.exists():
            summaries[ds] = json.loads(p.read_text())
    lines = [
        "# T13 baselines: existing scores on the re-tilted correct flights", "",
        "Rule: `configs/t13_baselines_rule.yaml` (written before any score was computed).",
        "Code: `experiments/t13_baselines.py`. The table lists what Task 5 camera-path",
        "scores and MUSIQ catch on the correct flights with 0 to 10 degrees of tilt error.",
        "Two limits are used: `dev_calibrated` fitted on the zero-size correct development",
        "flights (at most floor(5%) rejected), and `test_own` fitted on the test's own",
        "zero-size correct flights (most generous to the existing scores, test only).",
        "Rates have 95% path-bootstrap intervals (5000 resamples, seed 1); the smallest error",
        "caught in 80% is read by straight lines between sizes. LPIPS is not in Task 5 and",
        "is not scored.", "",
    ]
    for ds in ("dev", "test"):
        if ds in summaries:
            s = summaries[ds]
            lines += [f"## {ds} results", "",
                      f"Rows: {s['n_rate_rows']} correct versions, {s['n_clips']} clips, "
                      f"{s['n_paths']} paths; zero-size rows {s['n_zero_rows']}. "
                      f"Camera runs: {s['camera_runs_note']}.", ""]
            lines += _render_tables(s, f"{ds.capitalize()} tables")
    if summaries:
        lines += _rival_paragraph(summaries)
    if "test" not in summaries:
        lines += ["The test table is not present until `results/t13/test/versions.csv` and "
                  "the test DPVO runs exist; rerun `--test` after they do.", ""]
    lines += _quality_lines()
    Path(report_path).parent.mkdir(parents=True, exist_ok=True)
    Path(report_path).write_text("\n".join(lines) + "\n")


# ------------------------------------------------------------------ quality jobs
def write_quality_jobs(versions_path: Path, dataset: str, job_file: Path, out: Path) -> Path:
    rows = load_versions(versions_path, dataset)
    jobs = json.loads(Path(job_file).read_text())
    by_clip = defaultdict(list)
    for r in rows:
        by_clip[(r["model"], r["tag"], r["clip"])].append(r["level"])
    out_rows = []
    for j in jobs:
        key = (j["model"], j["tag"], j["clip_id"])
        lv = by_clip.get(key)
        if not lv:
            continue
        out_rows.append({
            "job": dataset, "model": j["model"], "tag": j["tag"],
            "clip_id": j["clip_id"], "f_px": j["f_px"],
            "src": j["src"], "src_volume": j.get("src_volume", "r"),
            "lean_req": j.get("lean_req"), "levels": sorted(set(lv),
            key=lambda x: (x != "zero_0", x)),
        })
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(out_rows, indent=1))
    return out


def _camera_runs(frozen_config: Path) -> tuple[int | None, str]:
    if not Path(frozen_config).exists():
        return None, "frozen config absent; only seed 0 shown"
    try:
        cfg = yaml.safe_load(Path(frozen_config).read_text())
        n = int(cfg["camera_runs"])
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError):
        return None, "frozen config unreadable; only seed 0 shown"
    return n, f"camera_runs = {n} from {Path(frozen_config).name}"


# ------------------------------------------------------------------ run
def run(dataset: str, *, out_root: Path = OUT_ROOT, report: Path = REPORT,
        rule_path: Path = RULE, dev_versions: Path = DEV_VERSIONS,
        test_versions: Path = TEST_VERSIONS, dev_motion: Path = DEV_MOTION,
        test_motion: Path = TEST_MOTION, dev_paths: Path = DEV_PATHS,
        test_paths: Path = TEST_PATHS, quality_root: Path = QUALITY_ROOT,
        frozen_config: Path = FROZEN_CONFIG) -> dict:
    out_dir = Path(out_root) / dataset
    if out_dir.exists():
        raise SystemExit(f"refusing to overwrite {out_dir}")
    versions_path = Path(dev_versions if dataset == "dev" else test_versions)
    if dataset == "test" and not versions_path.exists():
        raise SystemExit(f"refusing --test: missing {versions_path}")
    if dataset == "dev" and not versions_path.exists():
        raise SystemExit(f"missing {versions_path}")
    camera_runs, camera_runs_note = _camera_runs(Path(frozen_config))
    rows = score_rows(versions_path, dataset, Path(dev_motion if dataset == "dev" else test_motion),
                      Path(dev_paths if dataset == "dev" else test_paths),
                      Path(quality_root), "dev" if dataset == "dev" else "testA",
                      camera_runs)
    # the development limit always needs development zero-size correct flights
    dev_rows_cache = rows if dataset == "dev" else score_rows(
        Path(dev_versions), "dev", Path(dev_motion), Path(dev_paths),
        Path(quality_root), "dev", camera_runs)
    dev_zero = [r for r in dev_rows_cache if float(r["size"]) == 0.0]
    zero = [r for r in rows if float(r["size"]) == 0.0]
    fits = {"dev_calibrated": dev_zero}
    if dataset == "test":
        fits["test_own"] = zero
    limits, tables = tables_for(rows, fits, camera_runs)
    summary = _summary_for(dataset, rows, limits, tables, camera_runs, camera_runs_note)
    out_dir.mkdir(parents=True, exist_ok=False)
    _write_csv(out_dir / "scores.csv", rows, _scores_fields(rows))
    _write_csv(out_dir / "tables.csv", [_table_csv_row(t) for t in tables], TABLE_COLS)
    (out_dir / "summary.json").write_text(json.dumps(_clean(summary), indent=1))
    write_report(Path(report), Path(out_root))
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    grp = ap.add_mutually_exclusive_group(required=True)
    grp.add_argument("--dev", action="store_true")
    grp.add_argument("--test", action="store_true")
    grp.add_argument("--write-quality-jobs", choices=("dev", "test"))
    ap.add_argument("--out-root", type=Path, default=OUT_ROOT)
    ap.add_argument("--report", type=Path, default=REPORT)
    ap.add_argument("--dev-versions", type=Path, default=DEV_VERSIONS)
    ap.add_argument("--test-versions", type=Path, default=TEST_VERSIONS)
    ap.add_argument("--dev-motion", type=Path, default=DEV_MOTION)
    ap.add_argument("--test-motion", type=Path, default=TEST_MOTION)
    ap.add_argument("--dev-paths", type=Path, default=DEV_PATHS)
    ap.add_argument("--test-paths", type=Path, default=TEST_PATHS)
    ap.add_argument("--quality-root", type=Path, default=QUALITY_ROOT)
    ap.add_argument("--frozen-config", type=Path, default=FROZEN_CONFIG)
    ap.add_argument("--rule", type=Path, default=RULE)
    args = ap.parse_args(argv)
    if args.write_quality_jobs:
        ds = args.write_quality_jobs
        vp = args.dev_versions if ds == "dev" else args.test_versions
        if ds == "test" and not vp.exists():
            raise SystemExit(f"refusing quality jobs: missing {vp}")
        p = write_quality_jobs(vp, ds, JOB_FILES[ds], QUALITY_JOBS[ds])
        print(f"wrote {p}")
        return 0
    dataset = "dev" if args.dev else "test"
    summary = run(dataset, out_root=args.out_root, report=args.report,
                  rule_path=args.rule, dev_versions=args.dev_versions,
                  test_versions=args.test_versions, dev_motion=args.dev_motion,
                  test_motion=args.test_motion, dev_paths=args.dev_paths,
                  test_paths=args.test_paths, quality_root=args.quality_root,
                  frozen_config=args.frozen_config)
    out_dir = args.out_root / dataset
    print(f"wrote {out_dir} and {args.report}; rows {summary['n_rate_rows']}, "
          f"clips {summary['n_clips']}, sizes {summary['sizes_present']}, "
          f"camera runs: {summary['camera_runs_note']}")
    for t in summary["tables"]:
        sm = t["smallest_error_80"]
        sm_s = "over 10" if sm is None else f"{sm:.2f}"
        print(f"{t['score']:22s} {t['run_mode']:12s} {t['limit_source']:14s} "
              f"false {t['false_reject_n']}/{t['false_reject_total']} "
              f"smallest80 {sm_s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
