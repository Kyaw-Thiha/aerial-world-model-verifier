"""T13 Step 7 item 2: existing Task 5 camera-path scores and MUSIQ on re-tilted flights.

Rule: configs/t13_baselines_rule.yaml (including amendment_2). Writes
results/t13/baselines/{dev_full,test}/ and reports/T13_baselines.md. Refuses to overwrite
a results folder or run test without versions.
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
# Raw camera scores kept in scores.csv; rot_error_required is kept as raw data but dropped
# from the tables because it equals rot_error_command on correct flights (amendment_2).
CAMERA_SCORES = ("rot_error_command", "rot_error_required", "auc30", "auc30_trans",
                 "auc30_rot")
# Tables have one frozen-check row (descriptive) plus the Task 5 scores and MUSIQ.
TABLE_SCORES = ("frozen_check", "rot_error_command", "auc30", "auc30_trans",
                "auc30_rot", "musiq")
POPULATIONS = ("all", "medium_steep", "solarwm", "sana")
HIGHER_WORSE = {"rot_error_command", "rot_error_required"}
RUN_MODES = ("seed_0", "frozen_runs")
LIMIT_SOURCES = ("dev_calibrated", "test_own")
TABLE_COLS = ["dataset", "population", "score", "run_mode", "limit_source", "limit",
              "limit_center", "limit_width", "direction", "n_zero", "false_reject_n",
              "false_reject_total", "false_reject_share", "size_0", "size_1", "size_2",
              "size_3", "size_5", "size_7_5", "size_10", "smallest_error_80",
              "smallest_error_lo", "smallest_error_hi"]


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
            "tilt_group": str(r.get("tilt_group") or "").lower(),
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


# ------------------------------------------------------------------ frozen config
def _frozen_cfg(path: Path) -> dict:
    out = {"camera_runs": None, "note": "frozen config absent; only seed 0 shown",
           "m": float("nan"), "w": float("nan"), "has_band": False, "path": str(path)}
    if not Path(path).exists():
        return out
    try:
        cfg = yaml.safe_load(Path(path).read_text())
        out["camera_runs"] = int(cfg["camera_runs"])
        out["note"] = f"camera_runs = {out['camera_runs']} from {Path(path).name}"
        s3 = cfg.get("limits", {}).get("S3")
        if isinstance(s3, dict) and np.isfinite(_num(s3.get("m"))) \
                and np.isfinite(_num(s3.get("w"))):
            out["m"] = _num(s3["m"])
            out["w"] = _num(s3["w"])
            out["has_band"] = True
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError):
        out["note"] = "frozen config unreadable; only seed 0 shown"
    return out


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
            "musiq_med": musiq,
            "s3_gain_whole": _num(r.get("s3_gain_whole")),
            **sc,
        })
    return out


def score_value(row: dict, score: str, run_mode: str) -> float:
    if score == "frozen_check":
        return _num(row.get("s3_gain_whole"))
    if score == "musiq":
        return _num(row.get("musiq_med"))
    return _num(row.get(f"{score}_{run_mode}"))


def population_rows(rows: list[dict], population: str) -> list[dict]:
    if population == "all":
        return list(rows)
    if population == "medium_steep":
        return [r for r in rows if r.get("tilt_group") in ("medium", "steep")]
    if population in ("solarwm", "sana"):
        return [r for r in rows if r.get("model") == population]
    raise ValueError(f"unknown population {population!r}")


# ------------------------------------------------------------------ limits and decisions
def fit_band(vals, n_total: int) -> tuple[float, float]:
    """Median and smallest symmetric width rejecting at most floor(0.05 n_total).

    Same procedure as experiments/t13_score.py::_band; missing values consume budget.
    """
    v = np.asarray(list(vals), dtype=float)
    ok = np.isfinite(v)
    if not ok.any():
        return float("nan"), float("nan")
    m = float(np.median(v[ok]))
    allowed = max(0, int(np.floor(0.05 * n_total)) - int((~ok).sum()))
    d = np.sort(np.abs(v[ok] - m))
    allowed = min(allowed, len(d) - 1)
    return m, float(d[len(d) - 1 - allowed])


def fit_limit(zero_rows: list[dict], score: str, run_mode: str,
              limit_source: str = "dev_calibrated",
              frozen_band: tuple[float, float] | None = None) -> dict:
    vals = [score_value(r, score, run_mode) for r in zero_rows]
    n = len(vals)
    allowed = int(np.floor(0.05 * n)) if n else 0
    finite = np.sort(np.array([v for v in vals if np.isfinite(v)], float))
    missing = n - len(finite)
    budget = max(0, allowed - missing)
    if score == "frozen_check":
        center, width, kind = float("nan"), float("nan"), "band"
        if limit_source == "dev_calibrated":
            if frozen_band is not None and np.isfinite(frozen_band[0]) \
                    and np.isfinite(frozen_band[1]):
                center, width = float(frozen_band[0]), float(frozen_band[1])
        else:
            center, width = fit_band(vals, n)
        return {"limit": float("nan"), "center": center, "width": width,
                "n": n, "allowed": allowed, "missing": missing,
                "limit_kind": kind}
    if len(finite) == 0:
        return {"limit": float("nan"), "center": float("nan"), "width": float("nan"),
                "n": n, "allowed": allowed, "missing": missing, "limit_kind": ""}
    b = min(budget, len(finite) - 1)
    if score in HIGHER_WORSE:
        limit = float(finite[len(finite) - 1 - b])
        kind = "upper"
    else:
        limit = float(finite[b])
        kind = "lower"
    return {"limit": limit, "center": float("nan"), "width": float("nan"),
            "n": n, "allowed": allowed, "missing": missing, "limit_kind": kind}


def is_rejected(row: dict, score: str, run_mode: str, limit_info: dict) -> bool:
    v = score_value(row, score, run_mode)
    if not np.isfinite(v):
        return bool(_num(row.get("size")) == 0.0)
    if score == "frozen_check":
        center, width = _num(limit_info.get("center")), _num(limit_info.get("width"))
        if not (np.isfinite(center) and np.isfinite(width)):
            return False
        return bool(abs(v - center) > width)
    limit = _num(limit_info.get("limit"))
    if not np.isfinite(limit):
        return False
    return bool(v > limit) if score in HIGHER_WORSE else bool(v < limit)


def table_for(rows: list[dict], score: str, run_mode: str,
              limit_source: str, limit_info: dict, sizes: tuple[float, ...],
              population: str = "all") -> dict:
    sizes = tuple(sorted({float(s) for s in sizes}))
    dec = np.array([is_rejected(r, score, run_mode, limit_info) for r in rows], dtype=bool)
    point = {}
    for size in sizes:
        idx = [i for i, r in enumerate(rows) if float(r["size"]) == float(size)]
        if idx:
            point[float(size)] = float(sum(bool(dec[i]) for i in idx)) / len(idx)
        else:
            point[float(size)] = float("nan")
    if rows and any(idx for idx in [[i for i, r in enumerate(rows)
                                     if float(r["size"]) == float(s)] for s in sizes]):
        boot = bootstrap_summary(rows, dec, sizes=sizes, n_boot=N_BOOT, seed=SEED)
    else:
        boot = {"n_paths": 0, "n_boot": N_BOOT, "sizes": {}, "smallest_error": {}}
    cells = []
    for size in sizes:
        idx = [i for i, r in enumerate(rows) if float(r["size"]) == float(size)]
        k = int(sum(bool(dec[i]) for i in idx)) if idx else 0
        ci = boot["sizes"].get(float(size), {})
        cells.append({"size": float(size), "n": len(idx), "rejected": k,
                      "share": (k / len(idx)) if idx else float("nan"),
                      "ci_lo": ci.get("lo", float("nan")),
                      "ci_hi": ci.get("hi", float("nan"))})
    sm = smallest_error(point) if any(np.isfinite(v) for v in point.values()) else None
    se = boot.get("smallest_error", {})
    zero = next((c for c in cells if c["size"] == 0.0), None)
    return {
        "dataset": rows[0].get("dataset", "") if rows else "",
        "population": population, "score": score, "run_mode": run_mode,
        "limit_source": limit_source, "limit": _num(limit_info.get("limit")),
        "limit_center": _num(limit_info.get("center")),
        "limit_width": _num(limit_info.get("width")),
        "direction": ("two_sided_band" if score == "frozen_check"
                      else "higher_worse" if score in HIGHER_WORSE
                      else "higher_better"),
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


def _run_modes(camera_runs: int | None) -> list[str]:
    # Amendment 2: camera_runs = 1 means seed_0 and frozen_runs are identical; one row.
    if camera_runs is not None and camera_runs > 1:
        return ["seed_0", "frozen_runs"]
    return ["seed_0"]


def tables_for(rows: list[dict], fits: dict[str, list[dict]],
               camera_runs: int | None,
               frozen_band: tuple[float, float] | None = None) -> tuple[list[dict], list[dict]]:
    limits = []
    tables = []
    modes = _run_modes(camera_runs)
    sizes = tuple(SIZES)
    for limit_source, zero_rows in fits.items():
        for score in TABLE_SCORES:
            if score == "musiq":
                score_modes = ["n/a"]
            elif score == "frozen_check":
                score_modes = ["seed_0"]
            else:
                score_modes = modes
            for run_mode in score_modes:
                info = fit_limit(zero_rows, score, run_mode, limit_source, frozen_band)
                limits.append({"limit_source": limit_source, "score": score,
                               "run_mode": run_mode, **info})
                for population in POPULATIONS:
                    sub = population_rows(rows, population)
                    tables.append(table_for(sub, score, run_mode, limit_source, info,
                                            sizes, population))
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
            "required_tilt_deg", "tilt_group", "s3_gain_whole"]
    return base + ["musiq_med"] + [f"{s}_{m}" for s in CAMERA_SCORES for m in RUN_MODES]


def _table_csv_row(t: dict) -> dict:
    cells = {float(c["size"]): c for c in t["cells"]}
    row = {
        "dataset": t["dataset"], "population": t["population"], "score": t["score"],
        "run_mode": t["run_mode"], "limit_source": t["limit_source"],
        "limit": t["limit"], "limit_center": t["limit_center"],
        "limit_width": t["limit_width"], "direction": t["direction"],
        "n_zero": t["n_zero"], "false_reject_n": t["false_reject_n"],
        "false_reject_total": t["false_reject_total"],
        "false_reject_share": t["false_reject_share"],
        "smallest_error_80": t["smallest_error_80"],
        "smallest_error_lo": t["smallest_error_lo"],
        "smallest_error_hi": t["smallest_error_hi"],
    }
    for s in SIZES:
        key = (f"size_{int(s)}" if float(s).is_integer()
               else f"size_{str(s).replace('.', '_')}")
        c = cells.get(float(s))
        row[key] = c["share"] if c and c["n"] else ""
    return row


def _summary_for(dataset: str, rows: list[dict], limits: list[dict],
                 tables: list[dict], camera_runs: int | None,
                 camera_runs_note: str) -> dict:
    sizes_present = sorted({float(r["size"]) for r in rows})
    return {
        "dataset": dataset,
        "rule": "configs/t13_baselines_rule.yaml",
        "amendments": ["amendment_2"],
        "camera_runs": camera_runs,
        "camera_runs_note": camera_runs_note,
        "run_modes": _run_modes(camera_runs),
        "sizes_present": sizes_present,
        "populations": list(POPULATIONS),
        "table_scores": list(TABLE_SCORES),
        "dropped_scores": {"rot_error_required": "identical to rot_error_command on correct flights"},
        "n_rate_rows": len(rows),
        "n_clips": len({(r["model"], r["tag"], r["clip"]) for r in rows}),
        "n_paths": len({r["path"] for r in rows}),
        "n_zero_rows": sum(1 for r in rows if float(r["size"]) == 0.0),
        "population_counts": {p: len(population_rows(rows, p)) for p in POPULATIONS},
        "missing": {
            "musiq": sum(1 for r in rows if not np.isfinite(r["musiq_med"])),
            "camera_seed_0": sum(1 for r in rows
                                 if not np.isfinite(r["rot_error_command_seed_0"])),
            "camera_frozen_runs": (sum(1 for r in rows
                                       if not np.isfinite(r["rot_error_command_frozen_runs"]))
                                   if camera_runs is not None else None),
            "frozen_check": sum(1 for r in rows if not np.isfinite(r["s3_gain_whole"])),
        },
        "limits": limits, "tables": tables,
    }


def _limit_text(t: dict) -> str:
    if t["score"] == "frozen_check" and np.isfinite(t["limit_center"]):
        return f"{t['limit_center']:.4f} +/- {t['limit_width']:.4f}"
    lim = t["limit"]
    if lim is None or not np.isfinite(lim):
        return "—"
    return f"{lim:.3f}"


def _render_tables(summary: dict, title: str, run_line: str = "") -> list[str]:
    lines = [f"## {title}", ""]
    if run_line:
        lines += [run_line, ""]
    sizes = summary["sizes_present"]
    for limit_source in sorted({t["limit_source"] for t in summary["tables"]}):
        for population in POPULATIONS:
            sub_tables = [t for t in summary["tables"]
                          if t["limit_source"] == limit_source
                          and t["population"] == population]
            if not sub_tables:
                continue
            lines += [f"**Limit source: `{limit_source}`; population: `{population}`**", ""]
            if population == "all":
                miss = summary.get("missing", {})
                lines += [f"Missing readings: frozen check {miss.get('frozen_check')}; "
                          f"MUSIQ {miss.get('musiq')} of {summary['n_rate_rows']}; "
                          f"camera seed 0 {miss.get('camera_seed_0')}. Missing values "
                          "count as rejected at size 0 and missed at error sizes.", ""]
            head = ["score", "run mode", "limit"] + [f"{s:g}" for s in sizes] + [
                "smallest error caught in 80% (deg)"]
            lines.append("| " + " | ".join(head) + " |")
            lines.append("| " + " | ".join(["---"] * len(head)) + " |")
            for t in sub_tables:
                cells = {float(c["size"]): c for c in t["cells"]}
                vals = []
                for s in sizes:
                    c = cells.get(float(s))
                    if c is None or not c["n"]:
                        vals.append("—")
                    else:
                        vals.append(f"{c['share'] * 100:.0f}% ({c['rejected']}/{c['n']})")
                sm = ("over 10" if t["smallest_error_80"] is None
                      else f"{t['smallest_error_80']:.2f}")
                name = t["score"]
                if t["score"] == "frozen_check":
                    name = "frozen_check (descriptive, not the frozen result)"
                elif t["score"] == "rot_error_command":
                    name += " (closest rival)"
                lines.append("| " + " | ".join(
                    [name, t["run_mode"], _limit_text(t)] + vals + [sm]) + " |")
            lines.append("")
    lines += ["The size 0 cell is the false-rejection rate for that population; the limits "
              "themselves are fitted on all zero-size correct flights of the fit set, as "
              "defined in the rule.", ""]
    return lines


def _rival_paragraph(summaries: dict) -> list[str]:
    lines = ["## Closest rival: rotation error against the command", ""]
    for dataset, s in summaries.items():
        for lim in ("dev_calibrated", "test_own"):
            ts = [t for t in s["tables"] if t["limit_source"] == lim
                  and t["population"] == "all" and t["score"] == "rot_error_command"]
            if not ts:
                continue
            parts = []
            sees = False
            for t in ts:
                sm = t["smallest_error_80"]
                parts.append(f"{t['run_mode']}: "
                             + ("over 10" if sm is None else f"{sm:.2f} deg"))
                if sm is not None and sm <= 10.0:
                    sees = True
            why = ("It reads camera rotation directly, so a re-tilted clip's camera "
                   "attitude error shows up in this score; yaw drift and DPVO run noise "
                   "are the background it must rise above." if sees else
                   "It does not reach 80% caught at any error up to 10 deg within the "
                   "false-rejection budget: its spread over zero-size clips (including "
                   "yaw drift and DPVO run-to-run noise) is larger than the 1-10 deg "
                   "tilt error it would need to detect.")
            lines.append(f"- {dataset}, {lim}: " + "; ".join(parts) + ". " + why)
    lines.append("")
    return lines


def _quality_lines() -> list[str]:
    lines = ["## MUSIQ on the re-tilted frames", "",
             "`remote/t13_quality.py` scores whole clips only, so `remote/t13_vquality.py`",
             "re-tilts inside the job with the same `src/depicted/retilt.py` frames and",
             "scores MUSIQ on 16 evenly spaced frames per version. The readings used here",
             "were pulled from `/r/t13/quality_v/<job>/` to `results/t13/quality_v/<job>/`.",
             ""]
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
    for key, folder in (("dev_full", "dev_full"), ("test", "test"), ("dev", "dev")):
        if key == "dev" and "dev_full" in summaries:
            continue  # the complete dev run in dev_full is used instead of the old dev folder
        p = Path(out_root) / folder / "summary.json"
        if p.exists():
            summaries[key] = json.loads(p.read_text())
    lines = [
        "# T13 baselines: existing scores on the re-tilted correct flights", "",
        "Rule: `configs/t13_baselines_rule.yaml` (including `amendment_2`, written after",
        "the frozen test's own result was seen and before any baseline score was computed",
        "on the test). Code: `experiments/t13_baselines.py`.", "",
        "The `frozen_check` rows are descriptive and are not the frozen result; they show",
        "our S3 check on the same clips, with the frozen two-sided band m +/- w under",
        "`dev_calibrated` and the test-own median +/- smallest-width band under `test_own`.",
        "`rotation_error_required` is dropped from the tables because it equals",
        "`rot_error_command` on these correct flights.", "",
        "`camera_runs` is 1, so seed 0 and the frozen-check camera runs are identical; each",
        "score has one row (run mode `seed_0`; MUSIQ `n/a`). Tables are shown for all correct",
        "versions, medium+steep together, and each model alone. Missing readings count as",
        "rejected at size 0 and missed at error sizes. Rates have 95% path-bootstrap",
        "intervals in `summary.json` (5000 resamples, seed 1).", "",
    ]
    for key, title in (("dev_full", "Development (complete run, dev_full) tables"),
                       ("dev", "Development tables"), ("test", "Test tables")):
        if key in summaries:
            s = summaries[key]
            run_line = (f"Run: {s['n_rate_rows']} correct versions, {s['n_clips']} clips, "
                        f"{s['n_paths']} paths; zero-size rows {s['n_zero_rows']}; sizes "
                        f"{s['sizes_present']}. Camera runs: {s['camera_runs_note']}.")
            lines += _render_tables(s, title, run_line)
    if summaries:
        lines += _rival_paragraph(summaries)
    if "test" not in summaries:
        lines += ["The test table is not present yet.", ""]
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


# ------------------------------------------------------------------ run
def run(dataset: str, *, folder: str | None = None, out_root: Path = OUT_ROOT,
        report: Path = REPORT, rule_path: Path = RULE,
        dev_versions: Path = DEV_VERSIONS, test_versions: Path = TEST_VERSIONS,
        dev_motion: Path = DEV_MOTION, test_motion: Path = TEST_MOTION,
        dev_paths: Path = DEV_PATHS, test_paths: Path = TEST_PATHS,
        quality_root: Path = QUALITY_ROOT, frozen_config: Path = FROZEN_CONFIG) -> dict:
    folder = folder or dataset
    out_dir = Path(out_root) / folder
    if out_dir.exists():
        raise SystemExit(f"refusing to overwrite {out_dir}")
    versions_path = Path(dev_versions if dataset == "dev" else test_versions)
    if dataset == "test" and not versions_path.exists():
        raise SystemExit(f"refusing --test: missing {versions_path}")
    if dataset == "dev" and not versions_path.exists():
        raise SystemExit(f"missing {versions_path}")
    fcfg = _frozen_cfg(Path(frozen_config))
    camera_runs, camera_runs_note = fcfg["camera_runs"], fcfg["note"]
    frozen_band = (fcfg["m"], fcfg["w"]) if fcfg["has_band"] else None
    rows = score_rows(versions_path, dataset,
                      Path(dev_motion if dataset == "dev" else test_motion),
                      Path(dev_paths if dataset == "dev" else test_paths),
                      Path(quality_root), "dev" if dataset == "dev" else "testA",
                      camera_runs)
    dev_rows_cache = rows if dataset == "dev" else score_rows(
        Path(dev_versions), "dev", Path(dev_motion), Path(dev_paths),
        Path(quality_root), "dev", camera_runs)
    dev_zero = [r for r in dev_rows_cache if float(r["size"]) == 0.0]
    zero = [r for r in rows if float(r["size"]) == 0.0]
    fits = {"dev_calibrated": dev_zero}
    if dataset == "test":
        fits["test_own"] = zero
    limits, tables = tables_for(rows, fits, camera_runs, frozen_band)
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
    grp.add_argument("--dev-full", action="store_true")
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
    dataset = "test" if args.test else "dev"
    folder = "dev_full" if args.dev_full else dataset
    summary = run(dataset, folder=folder, out_root=args.out_root, report=args.report,
                  rule_path=args.rule, dev_versions=args.dev_versions,
                  test_versions=args.test_versions, dev_motion=args.dev_motion,
                  test_motion=args.test_motion, dev_paths=args.dev_paths,
                  test_paths=args.test_paths, quality_root=args.quality_root,
                  frozen_config=args.frozen_config)
    out_dir = args.out_root / folder
    print(f"wrote {out_dir} and {args.report}; rows {summary['n_rate_rows']}, "
          f"clips {summary['n_clips']}, sizes {summary['sizes_present']}, "
          f"camera runs: {summary['camera_runs_note']}")
    for t in summary["tables"]:
        if t["population"] != "all":
            continue
        sm = t["smallest_error_80"]
        sm_s = "over 10" if sm is None else f"{sm:.2f}"
        lim = _limit_text(t)
        print(f"{t['score']:22s} {t['population']:13s} {t['run_mode']:8s} "
              f"{t['limit_source']:14s} limit {lim} "
              f"false {t['false_reject_n']}/{t['false_reject_total']} "
              f"smallest80 {sm_s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
