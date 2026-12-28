"""T14 extra: descriptive analyses on stored results.

Baseline scores on the new test, share-binned night 3 tables, model-only motion by path
family, and the calibration sample-size plot. Nothing here changes the check.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.t13_baselines import (  # noqa: E402
    _load_run, _run_scores, fit_band, load_command)
from experiments.t13_score import (  # noqa: E402
    RATE_KINDS, camera_lean, decision, reader_leans, version_statistics)
from experiments.t13_test import _boot_weights  # noqa: E402

OUT_DIR = ROOT / "results/t14/extra"
SHARE_EDGES = (0.0, 7.5, 15.0, 22.5, 30.0, 45.0, 60.0, 80.0, 100.0, math.inf)
T13_LIMITS = {
    "reader_input": "whole",
    "S3": {"m": 0.8104684988368249, "w": 0.2600507310152309},
    "S0": {"lo": 0.5, "hi": 1.5},
}
T14_FROZEN = {
    "centres": {"sana": 0.7864413987664952, "solarwm": 0.9344483996202158},
    "width": 0.4599935577909562,
}
HIGHER_WORSE = {"rot_error_command", "rot_error_required"}
EXISTING_SCORES = ("rot_error_command", "auc30", "auc30_trans", "auc30_rot")
FAMILY_ORDER = ("arc", "arc_neg", "s", "slalom", "accel_brake", "climb_turn")
N_BOOT = 5000
SEED = 1


def _num(value) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return x if math.isfinite(x) else float("nan")


def _bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes")
    return bool(value)


def share_of(row: dict) -> float:
    """Size of an error version as a percentage of the clip's required tilt."""
    if row.get("kind") == "zero":
        return 0.0
    size, tilt = _num(row.get("size")), _num(row.get("required_tilt_deg"))
    if not (math.isfinite(size) and math.isfinite(tilt) and tilt > 0):
        return float("nan")
    return 100.0 * size / tilt


def bin_index(share: float, edges=SHARE_EDGES) -> int | None:
    if not math.isfinite(share):
        return None
    for i, (lo, hi) in enumerate(zip(edges, edges[1:])):
        if lo <= share < hi:
            return i
    return None


def share_bin(row: dict, edges=SHARE_EDGES) -> int | None:
    if row.get("kind") == "zero":
        return 0
    return bin_index(share_of(row), edges)


def fit_limit(values, higher_worse: bool) -> dict:
    """One-sided limit rejecting at most 5% of values; missing values use the budget."""
    vals = np.asarray(list(values), dtype=float)
    ok = np.isfinite(vals)
    n = len(vals)
    missing = int((~ok).sum())
    if not ok.any():
        return {"limit": float("nan"), "higher_worse": bool(higher_worse),
                "allowed": 0, "missing": missing}
    allowed = max(0, int(math.floor(0.05 * n)) - missing)
    finite = np.sort(vals[ok])
    allowed = min(allowed, len(finite) - 1)
    limit = float(finite[len(finite) - 1 - allowed] if higher_worse
                  else finite[allowed])
    return {"limit": limit, "higher_worse": bool(higher_worse),
            "allowed": allowed, "missing": missing}


def is_rejected(value: float, kind: str, info: dict, model: str = "") -> bool:
    if not math.isfinite(value):
        return kind == "zero"
    if info["kind"] == "threshold":
        return value > info["limit"] if info["higher_worse"] else value < info["limit"]
    centre = (info["centres"][model] if info["kind"] == "band_per_model"
              else info["centre"])
    return abs(value - centre) > info["width"]


def cross_at_80(points, target: float = 0.8) -> float | None:
    """First x where straight lines between (x, y) points reach the target."""
    pts = sorted((float(x), float(y)) for x, y in points
                 if math.isfinite(x) and math.isfinite(y))
    if not pts:
        return None
    if pts[0][1] >= target:
        return pts[0][0]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if y0 < target <= y1:
            return float(x0 + (target - y0) / (y1 - y0) * (x1 - x0))
    return None


def bootstrap_cells(rows: list[dict], flags, cell_of_row, cells,
                    n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    """Counts, rates and path-bootstrap 95% intervals for ordered cells."""
    rows = list(rows)
    flags = np.asarray(flags, dtype=bool)
    paths = sorted({str(r["path"]) for r in rows})
    path_idx = {p: i for i, p in enumerate(paths)}
    weights = (_boot_weights(len(paths), n_boot, seed) if paths
               else np.zeros((n_boot, 0)))
    out = {}
    for cell in cells:
        cnt = np.zeros(len(paths))
        hit = np.zeros(len(paths))
        for row, flag in zip(rows, flags):
            if cell_of_row(row) != cell:
                continue
            i = path_idx.get(str(row["path"]))
            if i is None:
                continue
            cnt[i] += 1.0
            hit[i] += float(flag)
        n, k = int(cnt.sum()), int(hit.sum())
        lo = hi = float("nan")
        if n and len(paths):
            den = weights @ cnt
            num = weights @ hit
            ok = den > 0
            if ok.any():
                rates = num[ok] / den[ok]
                lo, hi = (float(np.percentile(rates, 2.5)),
                          float(np.percentile(rates, 97.5)))
        out[cell] = {
            "n": n, "caught": k, "rate": (k / n if n else float("nan")),
            "ci_lo": lo, "ci_hi": hi,
            "n_paths": int((cnt > 0).sum()),
        }
    return out


# ------------------------------------------------------------------ task 1
def load_t14_test_rows(versions: Path = ROOT / "results/t14/test/versions.csv",
                       motion_root: Path = ROOT / "data/t14/motion/testA",
                       paths_npz: Path = ROOT / "results/t14/paths.npz") -> list[dict]:
    rows = []
    cmd_cache: dict[str, dict] = {}
    for raw in csv.DictReader(open(versions, newline="")):
        if raw.get("part") != "A" or raw.get("arm") != "correct":
            continue
        if not _bool(raw.get("correct")) or raw.get("kind") not in RATE_KINDS:
            continue
        row = dict(raw)
        row["size"] = _num(raw.get("size"))
        row["required_tilt_deg"] = _num(raw.get("required_tilt_deg"))
        row["s3_gain_whole"] = _num(raw.get("s3_gain_whole"))
        path = str(row["path"])
        if path not in cmd_cache:
            cmd_cache[path] = load_command(paths_npz, path)
        stem = f"{row['model']}__{row['tag']}__{row['clip_id']}__{row['level']}"
        pose = _load_run(Path(motion_root) / f"{stem}.npz")
        if pose is None:
            row.update({s: float("nan") for s in EXISTING_SCORES})
        else:
            row.update(_run_scores(pose, cmd_cache[path]))
        rows.append(row)
    return rows


def _score_value(row: dict, name: str) -> float:
    if name.startswith("s3_"):
        return _num(row.get("s3_gain_whole"))
    return _num(row.get(name))


def analyse_task1(rows: list[dict], n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    zero = [r for r in rows if r["kind"] == "zero"]
    infos = {}
    for name in EXISTING_SCORES:
        high = name in HIGHER_WORSE
        info = fit_limit([_num(r.get(name)) for r in zero], high)
        info["kind"] = "threshold"
        infos[name] = info
    centre, width = fit_band([_num(r.get("s3_gain_whole")) for r in zero],
                             len(zero))
    infos["s3_in_sample"] = {"kind": "band", "centre": centre, "width": width}
    infos["s3_frozen"] = {"kind": "band_per_model", **T14_FROZEN}

    sizes = sorted({float(r["size"]) for r in rows})
    bins = list(range(len(SHARE_EDGES) - 1))
    out = {"infos": infos, "degrees": {}, "shares": {}}
    for name, info in infos.items():
        for population in ("all", "solarwm", "sana"):
            sub = [r for r in rows if population == "all" or r["model"] == population]
            flags = [is_rejected(_score_value(r, name), r["kind"], info,
                                 str(r.get("model", ""))) for r in sub]
            deg_cells = bootstrap_cells(
                sub, flags, lambda r: float(r["size"]), sizes, n_boot, seed)
            degree_pts = [(s, deg_cells[s]["rate"]) for s in sizes
                          if math.isfinite(deg_cells[s]["rate"])]
            share_cells = bootstrap_cells(
                sub, flags, lambda r: share_bin(r), bins, n_boot, seed)
            share_pts = []
            for i in bins:
                cell_rows = [r for r in sub if share_bin(r) == i]
                if cell_rows:
                    xs = [share_of(r) for r in cell_rows]
                    share_pts.append((float(np.mean(xs)), share_cells[i]["rate"]))
            zero_cell = deg_cells.get(0.0, {})
            out["degrees"][(name, population)] = {
                "limit": info.get("limit"),
                "centre": info.get("centre"),
                "width": info.get("width"),
                "cells": deg_cells,
                "false_rejections": {
                    "n": zero_cell.get("n", 0),
                    "caught": zero_cell.get("caught", 0),
                    "rate": zero_cell.get("rate", float("nan")),
                },
                "smallest_error_80": cross_at_80(degree_pts),
                "n_paths": len({str(r["path"]) for r in sub}),
            }
            out["shares"][(name, population)] = {
                "cells": share_cells,
                "smallest_share_80": cross_at_80(share_pts),
            }
    return out


def write_task1(analysis: dict, out_dir: Path) -> None:
    sum_rows, deg_rows, share_rows = [], [], []
    for name, info in analysis["infos"].items():
        for population in ("all", "solarwm", "sana"):
            d = analysis["degrees"][(name, population)]
            s = analysis["shares"][(name, population)]
            limit = info.get("limit")
            if info["kind"] == "band":
                limit = info["centre"]
            elif info["kind"] == "band_per_model":
                limit = info["centres"][population] if population in info["centres"] else ""
            sum_rows.append({
                "score": name, "population": population, "kind": info["kind"],
                "limit": limit, "width": info.get("width", ""),
                "n_zero": d["false_rejections"]["n"],
                "wrong_rejections": d["false_rejections"]["caught"],
                "wrong_rejection_rate": d["false_rejections"]["rate"],
                "smallest_error_80_deg": d["smallest_error_80"],
                "smallest_share_80": s["smallest_share_80"],
                "n_paths": d["n_paths"],
            })
            for size, cell in d["cells"].items():
                deg_rows.append({"score": name, "population": population,
                                 **cell, "size": size})
            for i, cell in s["cells"].items():
                share_rows.append({
                    "score": name, "population": population, "bin": i,
                    "bin_lo": SHARE_EDGES[i], "bin_hi": SHARE_EDGES[i + 1],
                    **cell})
    _write_csv(out_dir / "task1_summary.csv", sum_rows)
    _write_csv(out_dir / "task1_degrees.csv", deg_rows)
    _write_csv(out_dir / "task1_shares.csv", share_rows)
    _write_json(out_dir / "task1.json", _clean(analysis))


# ------------------------------------------------------------------ task 2
def load_t13_test_share_rows() -> list[dict]:
    rows = []
    path = ROOT / "results/t13/test/versions.csv"
    for raw in csv.DictReader(open(path, newline="")):
        if raw.get("part") != "A" or not _bool(raw.get("correct")):
            continue
        if raw.get("kind") not in RATE_KINDS:
            continue
        row = dict(raw)
        row["size"] = _num(raw.get("size"))
        row["required_tilt_deg"] = _num(raw.get("required_tilt_deg"))
        row["frozen_rejected"] = bool(decision(row, "S3", T13_LIMITS))
        rows.append(row)
    return rows


def load_t13_real_share_rows() -> list[dict]:
    rows = []
    path = ROOT / "results/t13/real_complete/versions.csv"
    for raw in csv.DictReader(open(path, newline="")):
        row = dict(raw)
        row["size"] = _num(raw.get("size"))
        row["required_tilt_deg"] = _num(raw.get("required_tilt_deg"))
        row["frozen_rejected"] = bool(decision(row, "S3", T13_LIMITS))
        rows.append(row)
    return rows


def share_analysis(rows: list[dict], n_boot: int = N_BOOT,
                   seed: int = SEED) -> dict:
    bins = list(range(len(SHARE_EDGES) - 1))
    out = {}
    for group in ("gentle", "medium", "steep", "all"):
        sub = [r for r in rows if group == "all" or r.get("tilt_group") == group]
        flags = [_bool(r.get("frozen_rejected")) for r in sub]
        zero_flags = [f for r, f in zip(sub, flags) if r["kind"] == "zero"]
        cells = bootstrap_cells(sub, flags, lambda r: share_bin(r), bins,
                                n_boot, seed)
        pts = []
        for i in bins:
            cell_rows = [r for r in sub if share_bin(r) == i]
            if cell_rows:
                xs = [share_of(r) for r in cell_rows]
                pts.append((float(np.mean(xs)), cells[i]["rate"]))
        out[group] = {
            "cells": cells,
            "zero": {"n": len(zero_flags),
                     "caught": int(sum(zero_flags)),
                     "rate": (sum(zero_flags) / len(zero_flags)
                              if zero_flags else float("nan"))},
            "smallest_share_80": cross_at_80(pts),
            "n_rows": len(sub),
            "n_paths": len({str(r["path"]) for r in sub}),
        }
    return out


def write_task2(test: dict, real: dict, out_dir: Path) -> None:
    rows = []
    summary = []
    for dataset, analysis in (("t13_test", test), ("t13_real", real)):
        for group, res in analysis.items():
            summary.append({
                "dataset": dataset, "group": group, "n_rows": res["n_rows"],
                "n_paths": res["n_paths"],
                "zero_n": res["zero"]["n"], "zero_caught": res["zero"]["caught"],
                "zero_rate": res["zero"]["rate"],
                "smallest_share_80": res["smallest_share_80"],
            })
            for i, cell in res["cells"].items():
                rows.append({
                    "dataset": dataset, "group": group, "bin": i,
                    "bin_lo": SHARE_EDGES[i], "bin_hi": SHARE_EDGES[i + 1],
                    **cell,
                })
    _write_csv(out_dir / "task2_shares.csv", rows)
    _write_csv(out_dir / "task2_summary.csv", summary)
    _write_json(out_dir / "task2.json", _clean({"test": test, "real": real}))


# ------------------------------------------------------------------ task 3
def load_model_clips() -> list[dict]:
    families = {}
    for path in (ROOT / "results/t13/paths_summary.json",
                 ROOT / "results/t14/paths_summary.json"):
        for rec in json.loads(path.read_text()):
            families[rec["path"]] = rec["family"]
    mad_map = {}
    still_path = ROOT / "results/t14/check_v2/still_mad.csv"
    for raw in csv.DictReader(open(still_path, newline="")):
        mad_map[(raw["job"], raw["model"], raw["tag"], raw["clip_id"])] = \
            _num(raw.get("mad_median"))
    for raw in csv.DictReader(open(ROOT / "results/t14/own_path/clips.csv",
                                   newline="")):
        if raw.get("job") == "t14_seed44":
            mad_map[("seed44", raw["model"], raw["tag"], raw["clip_id"])] = \
                _num(raw.get("mad_median"))

    clips = []

    def add(clip):
        clip["family"] = families[clip["path"]]
        if not math.isfinite(clip.get("mad", float("nan"))):
            clip["mad"] = mad_map.get(
                (clip["job"], clip["model"], clip["tag"], clip["clip_id"]),
                float("nan"))
        clips.append(clip)

    for path, job in ((ROOT / "results/t13/test/versions.csv", "testA"),
                      (ROOT / "results/t13/test_seed43/versions.csv", "testA43")):
        for raw in csv.DictReader(open(path, newline="")):
            if raw.get("level") != "zero_0":
                continue
            if job == "testA" and raw.get("part") != "A":
                continue
            add({"night": "night3", "job": job, "model": raw["model"],
                 "tag": raw["tag"], "path": raw["path"],
                 "clip_id": raw["clip_id"],
                 "mad": float("nan"),
                 "s3_gain_whole": _num(raw.get("s3_gain_whole")),
                 "reader_gain_whole": _num(raw.get("reader_gain_whole")),
                 "camera_gain": _num(raw.get("camera_gain"))})
    for raw in csv.DictReader(open(ROOT / "results/t14/test/versions.csv",
                                   newline="")):
        if raw.get("level") != "zero_0" or raw.get("arm") != "correct":
            continue
        job = "t14A" if raw.get("part") == "A" else "t14A43"
        add({"night": "tonight", "job": job, "model": raw["model"],
             "tag": raw["tag"], "path": raw["path"], "clip_id": raw["clip_id"],
             "mad": _num(raw.get("mad_median")),
             "s3_gain_whole": _num(raw.get("s3_gain_whole")),
             "reader_gain_whole": _num(raw.get("reader_gain_whole")),
             "camera_gain": _num(raw.get("camera_gain"))})
    with np.load(ROOT / "results/t13/paths.npz") as paths:
        for f in sorted((ROOT / "results/t14/read/seed44").glob("*__zero_0.json")):
            meta = json.loads(f.read_text())["meta"]
            clip_id = meta["clip_id"]
            path = clip_id.split("__")[0]
            reader = reader_leans(f)
            cam_file = ROOT / "data/t14/motion/seed44" / f"{f.stem}.npz"
            cam = camera_lean(cam_file)
            stats = version_statistics(reader, cam, paths[f"{path}__lean_req"],
                                       paths[f"{path}__tilt_req"])
            add({"night": "night3", "job": "seed44", "model": meta["model"],
                 "tag": meta["tag"], "path": path, "clip_id": clip_id,
                 "mad": float("nan"),
                 "s3_gain_whole": stats["s3_gain_whole"],
                 "reader_gain_whole": stats["reader_gain_whole"],
                 "camera_gain": stats["camera_gain"]})
    return clips


def still_by_family(clips: list[dict]) -> list[dict]:
    out = []
    for family in FAMILY_ORDER:
        for model in ("all", "solarwm", "sana"):
            sub = [c for c in clips if c["family"] == family
                   and (model == "all" or c["model"] == model)]
            if not sub:
                continue
            still = [c for c in sub if math.isfinite(c["mad"]) and c["mad"] < 1.0]
            paths = {c["path"] for c in sub}
            still_paths = {c["path"] for c in still}
            out.append({
                "family": family, "model": model,
                "clips_total": len(sub), "clips_still": len(still),
                "clips_still_rate": len(still) / len(sub),
                "paths_total": len(paths), "paths_still": len(still_paths),
                "paths_still_rate": len(still_paths) / len(paths),
            })
    return out


def cluster_bootstrap_median(values, paths, n_boot: int = N_BOOT,
                             seed: int = SEED) -> tuple[float, float, float]:
    vals = np.asarray(values, dtype=float)
    p = np.asarray(list(paths), dtype=object)
    ok = np.isfinite(vals)
    vals, p = vals[ok], p[ok]
    if len(vals) == 0:
        return float("nan"), float("nan"), float("nan")
    uniq = sorted(set(p))
    groups = [vals[p == u] for u in uniq]
    med = float(np.median(vals))
    rng = np.random.default_rng(seed)
    draws = np.empty(n_boot)
    for i in range(n_boot):
        pick = rng.integers(0, len(uniq), len(uniq))
        draws[i] = np.median(np.concatenate([groups[j] for j in pick]))
    return med, float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))


def gain_stats(clips: list[dict], n_boot: int = N_BOOT,
               seed: int = SEED) -> list[dict]:
    out = []
    for family in FAMILY_ORDER:
        for model in ("solarwm", "sana"):
            sub = [c for c in clips if c["family"] == family
                   and c["model"] == model]
            if not sub:
                continue
            for gain in ("s3_gain_whole", "reader_gain_whole", "camera_gain"):
                vals = [_num(c[gain]) for c in sub]
                paths = [c["path"] for c in sub]
                ok = [math.isfinite(v) for v in vals]
                med, lo, hi = cluster_bootstrap_median(
                    vals, paths, n_boot=n_boot, seed=seed)
                finite = np.asarray([v for v, good in zip(vals, ok) if good])
                q10, q90 = ((float(np.percentile(finite, 10)),
                             float(np.percentile(finite, 90)))
                            if len(finite) else (float("nan"), float("nan")))
                out.append({
                    "family": family, "model": model, "gain": gain,
                    "n_clips": int(sum(ok)),
                    "n_paths": len({p for p, good in zip(paths, ok) if good}),
                    "median": med, "q10": q10, "q90": q90,
                    "ci_lo": lo, "ci_hi": hi,
                })
    return out


def pooled_arc_stats(clips: list[dict], n_boot: int = N_BOOT,
                     seed: int = SEED) -> list[dict]:
    out = []
    for model in ("solarwm", "sana"):
        sub = [c for c in clips if c["family"] in ("arc", "arc_neg")
               and c["model"] == model]
        for gain in ("s3_gain_whole", "reader_gain_whole", "camera_gain"):
            vals = [_num(c[gain]) for c in sub]
            paths = [c["path"] for c in sub]
            med, lo, hi = cluster_bootstrap_median(
                vals, paths, n_boot=n_boot, seed=seed)
            finite = [v for v in vals if math.isfinite(v)]
            out.append({
                "model": model, "gain": gain, "n_clips": len(finite),
                "n_paths": len({p for p, v in zip(paths, vals)
                                if math.isfinite(v)}),
                "median": med,
                "q10": float(np.percentile(finite, 10)),
                "q90": float(np.percentile(finite, 90)),
                "ci_lo": lo, "ci_hi": hi,
            })
    return out


def write_task3(clips: list[dict], stills: list[dict], gains: list[dict],
                arcs: list[dict], out_dir: Path) -> None:
    _write_csv(out_dir / "task3_stills.csv", stills)
    _write_csv(out_dir / "task3_gains.csv", gains)
    _write_json(out_dir / "task3.json", _clean({
        "n_clips": len(clips),
        "n_paths": len({c["path"] for c in clips}),
        "by_night": {night: sum(1 for c in clips if c["night"] == night)
                     for night in ("night3", "tonight")},
        "stills": stills, "gains": gains, "arcs_pooled": arcs,
    }))


# ------------------------------------------------------------------ task 4
def calibration_plot(out_path: Path,
                     summary_csv: Path = ROOT / "results/t14/check_v2/new_model_clips.csv",
                     cells_csv: Path = ROOT / "results/t14/check_v2/new_model_clips_cells.csv") -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    wrong = defaultdict(list)
    for row in csv.DictReader(open(summary_csv, newline="")):
        if not row["mean_wrong_rejection"]:
            continue
        wrong[(row["model"], row["variant"])].append((
            int(row["n_calibration_paths"]),
            float(row["mean_wrong_rejection"]),
            float(row["ci_lo"] or 0.0),
            float(row["ci_hi"] or 0.0),
        ))
    caught_num = defaultdict(lambda: [0.0, 0.0])
    for row in csv.DictReader(open(cells_csv, newline="")):
        if row["measure"] != "size":
            continue
        key = (row["model"], row["variant"],
               int(row["n_calibration_paths"]))
        n = float(row["n"])
        caught_num[key][0] += float(row["mean_caught"]) * n
        caught_num[key][1] += n
    caught = defaultdict(list)
    for (model, variant, n_cal), (num, den) in sorted(caught_num.items()):
        caught[(model, variant)].append((n_cal, num / den))

    colors = {"solarwm": "#1f77b4", "sana": "#d62728"}
    styles = {"b": "--", "c": "-"}
    markers = {"b": "s", "c": "o"}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    for (model, variant), vals in sorted(wrong.items()):
        vals.sort()
        xs = [v[0] for v in vals]
        ys = [v[1] for v in vals]
        lo = [max(0.0, v[1] - v[2]) for v in vals]
        hi = [max(0.0, v[3] - v[1]) for v in vals]
        colors_ = colors.get(model, "black")
        axes[0].errorbar(
            xs, ys, yerr=[lo, hi], linestyle=styles.get(variant, "-"),
            marker=markers.get(variant, "o"), color=colors_, capsize=3,
            label=f"{model}, variant {variant}")
        vals_c = sorted(caught[(model, variant)])
        axes[1].plot([v[0] for v in vals_c], [v[1] for v in vals_c],
                     linestyle=styles.get(variant, "-"),
                     marker=markers.get(variant, "o"), color=colors_,
                     label=f"{model}, variant {variant}")
    axes[0].set_xlabel("Calibration clips (number of paths)")
    axes[0].set_ylabel("Wrongly rejected correct flights (share)")
    axes[0].set_title("Wrong rejections")
    axes[1].set_xlabel("Calibration clips (number of paths)")
    axes[1].set_ylabel("Caught error versions (share, all sizes)")
    axes[1].set_title("Errors caught")
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.set_xticks(sorted({int(r["n_calibration_paths"])
                              for r in csv.DictReader(open(summary_csv))}))
        ax.set_ylim(bottom=0.0)
    axes[1].legend(fontsize=8, loc="best")
    fig.suptitle("Development paths: wrong rejections and caught errors", y=1.02)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ outputs
def _clean(obj):
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        return float(obj) if math.isfinite(float(obj)) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    return obj


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("")
        return
    keys = list(rows[0])
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: ("" if isinstance(v, float) and not math.isfinite(v)
                                 else v) for k, v in row.items()})


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1))


def run(out_dir: Path = OUT_DIR) -> dict:
    out_dir = Path(out_dir)
    rows = load_t14_test_rows()
    t1 = analyse_task1(rows)
    write_task1(t1, out_dir)

    t2_test = share_analysis(load_t13_test_share_rows())
    t2_real = share_analysis(load_t13_real_share_rows())
    write_task2(t2_test, t2_real, out_dir)

    clips = load_model_clips()
    stills = still_by_family(clips)
    gains = gain_stats(clips)
    arcs = pooled_arc_stats(clips)
    write_task3(clips, stills, gains, arcs, out_dir)

    calibration_plot(out_dir / "calibration.png")
    print(f"task1 rows {len(rows)}; task3 clips {len(clips)}; wrote {out_dir}")
    return {"task1": t1, "task2_test": t2_test, "task2_real": t2_real,
            "clips": clips, "stills": stills, "gains": gains, "arcs": arcs}


if __name__ == "__main__":
    run()
