"""T13 Step 6 part C: real UZH-FPV forward windows with measured tilt.

--prepare cuts the eligible 81-frame windows, writes one mp4 per window and the Modal job lists.
--score reads the reader and camera-motion results and writes results/t13/real and the report.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.q_common import G0, KD_FIXED  # noqa: E402
from experiments.t13_score import (  # noqa: E402
    CHECKS, INPUTS, bootstrap_rejection_shares, bootstrap_smallest_error, decision,
    level_spec, rejection_shares, smallest_error, statistic, tilt_group,
    version_statistics)
from experiments.t3_common import score  # noqa: E402
from src.depicted.retilt import retilt_maps  # noqa: E402
from src.depicted.uzh import all_sequences, is_forward, published_mount  # noqa: E402
from src.verdict.lean import depicted_lean_from_gravity, required_lean, world_to_yaw_frame  # noqa: E402

FRAMES = ROOT / "data/n01/uzh_frames"
TRUTH = ROOT / "data/uzh"
WINDOW_FRAMES = 81
SIZES = (0.0, 2.0, 5.0, 10.0)
MIN_PEAK_DEG, MAX_PEAK_DEG, MIN_SPREAD_DEG = 5.0, 30.0, 2.0
MAX_PER_FLIGHT = 2
MODEL, TAG, JOB = "uzh", "forward", "real"
CLIPS_DIR = ROOT / "data/t13/real/clips"
WINDOWS_NPZ = ROOT / "data/t13/real/windows.npz"
WINDOWS_JSON = ROOT / "data/t13/real/windows.json"
READ_JOBS = ROOT / "data/t13/jobs/real_read.json"
MOTION_JOBS = ROOT / "data/t13/jobs/real_motion.json"
DEFAULT_CONFIG = ROOT / "configs/t13_test_frozen.yaml"
DEFAULT_RULE = ROOT / "configs/t13_real_rule.yaml"
DEFAULT_READ = ROOT / "results/t13/read/real"
DEFAULT_MOTION = ROOT / "data/t13/motion/real"
DEFAULT_OUT = ROOT / "results/t13/real"
DEFAULT_REPORT = ROOT / "reports/T13_real.md"
E3 = np.array([0.0, 0.0, 1.0])
TABLE_TITLE_NOTE = "start attitude given"


# ------------------------------------------------------------------ prepare
def tilt_from_lean(lean: np.ndarray) -> np.ndarray:
    """Tilt angle in degrees from a lean series."""
    return np.degrees(np.arcsin(np.clip(np.hypot(lean[:, 0], lean[:, 1]), 0.0, 1.0)))


def window_stats(lean: np.ndarray) -> tuple[float, float]:
    """Peak required tilt and principal spread in degrees; NaN when a lean is missing.

    Spread is the largest eigenvalue of ``np.cov(lean.T)``, exactly as in
    ``experiments/t13_test.py::_lean_spread_deg``.
    """
    if not np.isfinite(lean).all():
        return float("nan"), float("nan")
    tilt = tilt_from_lean(lean)
    ev = np.linalg.eigvalsh(np.cov(lean.T))[-1]
    return float(tilt.max()), float(np.degrees(np.sqrt(max(ev, 0.0))))


def flight_leans(seq: str) -> dict:
    """Required lean, tilt and measured-attitude lean per frame for one forward flight."""
    meta = json.loads((TRUTH / seq / "meta.json").read_text())
    z = np.load(TRUTH / seq / "truth.npz")
    gt = np.asarray(z["gt"], float)
    t0 = float(z["gt_t0"])
    t500 = gt[:, 0] - t0
    quat = gt[:, 4:8]
    quat = quat / np.linalg.norm(quat, axis=1, keepdims=True)
    yaw = Rotation.from_quat(quat).as_euler("ZYX")[:, 0]
    rl = required_lean(gt[:, 1:4], yaw, t500, window_s=0.37)
    q = rl.acc + G0 * E3 + KD_FIXED * rl.vel
    u = q / np.maximum(np.linalg.norm(q, axis=1), 1e-9)[:, None]
    lean500 = world_to_yaw_frame(u[:, :2], yaw)
    frame_rel = np.asarray(z["t_unix"], float) - t0
    lean = np.column_stack([np.interp(frame_rel, t500, lean500[:, k]) for k in range(2)])
    idx = np.clip(np.searchsorted(t500, frame_rel), 0, len(t500) - 1)

    qf = np.asarray(z["quat"], float)
    qf = qf / np.linalg.norm(qf, axis=1, keepdims=True)
    R_bw = Rotation.from_quat(qf).as_matrix()
    R_cb, _ = published_mount(meta)
    up_body = np.einsum("nji,j->ni", R_bw, E3)
    up_cam = up_body @ R_cb
    truth_lean = depicted_lean_from_gravity(up_cam, R_cb)
    return {
        "lean": lean, "tilt": tilt_from_lean(lean), "truth_lean": truth_lean,
        "up_cam": up_cam, "R_cb": R_cb, "mask": rl.mask[idx],
        "f_px": float(meta["intrinsics_pinhole"]["fx"]),
        "fps": float(meta["fps_measured"]), "n": len(frame_rel),
    }


def choose_windows(candidates: list[dict]) -> list[dict]:
    """Up to two eligible windows per flight, largest spread first, ties by start frame."""
    per: dict[str, list[dict]] = {}
    for c in candidates:
        if c["eligible"]:
            per.setdefault(c["seq"], []).append(c)
    kept: list[dict] = []
    for items in per.values():
        kept.extend(sorted(items, key=lambda c: (-c["spread_deg"], c["start"]))[:MAX_PER_FLIGHT])
    return sorted(kept, key=lambda c: (c["seq"], c["start"]))


def levels_for(index: int) -> tuple[str, list[str]]:
    """Kind alternating over the sorted window list and its four version names."""
    kind = "little" if index % 2 == 0 else "much"
    return kind, ["zero_0"] + [f"{kind}_{s:g}" for s in SIZES if s > 0]


def _write_clip(seq: str, start: int, fps: float, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-n", "-threads", "2",
           "-framerate", f"{fps:.6f}", "-start_number", str(start),
           "-i", str(FRAMES / seq / "%05d.png"), "-frames:v", str(WINDOW_FRAMES),
           "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", str(out)]
    subprocess.run(cmd, check=True)


def prepare() -> list[dict]:
    targets = [CLIPS_DIR, WINDOWS_NPZ, WINDOWS_JSON, READ_JOBS, MOTION_JOBS]
    existing = [str(p) for p in targets if p.exists()]
    if existing:
        raise SystemExit("refusing to overwrite existing: " + ", ".join(existing))

    candidates = []
    flight = {}
    for seq in sorted(s for s in all_sequences() if is_forward(s)):
        data = flight_leans(seq)
        flight[seq] = data
        for start in range(0, data["n"] - WINDOW_FRAMES + 1, WINDOW_FRAMES):
            lean = data["lean"][start:start + WINDOW_FRAMES]
            peak, spread = window_stats(lean)
            eligible = bool(np.isfinite(peak) and MIN_PEAK_DEG <= peak <= MAX_PEAK_DEG
                            and spread >= MIN_SPREAD_DEG)
            candidates.append({"seq": seq, "start": start, "peak_deg": peak,
                               "spread_deg": spread, "eligible": eligible})
    kept = choose_windows(candidates)

    windows = []
    arrays = {}
    read_jobs = []
    motion_jobs = []
    for i, c in enumerate(kept):
        seq, start = c["seq"], c["start"]
        data = flight[seq]
        clip_id = f"{seq}_{start:03d}"
        kind, levels = levels_for(i)
        lean = data["lean"][start:start + WINDOW_FRAMES]
        tilt = data["tilt"][start:start + WINDOW_FRAMES]
        truth_lean = data["truth_lean"][start:start + WINDOW_FRAMES]
        arrays[f"{clip_id}__lean_req"] = lean
        arrays[f"{clip_id}__tilt_req"] = tilt
        arrays[f"{clip_id}__truth_lean"] = truth_lean
        windows.append({
            "id": clip_id, "model": MODEL, "tag": TAG, "seq": seq, "start": int(start),
            "peak_deg": c["peak_deg"], "spread_deg": c["spread_deg"], "kind": kind,
            "levels": levels, "f_px": data["f_px"], "fps": data["fps"],
            "R_cb": data["R_cb"].tolist(),
            "up_cam_start": data["up_cam"][start].tolist(),
            "n_mask": int(data["mask"][start:start + WINDOW_FRAMES].sum()),
        })
        _write_clip(seq, start, data["fps"], CLIPS_DIR / f"{clip_id}.mp4")
        job = {"job": JOB, "model": MODEL, "tag": TAG, "clip_id": clip_id,
               "f_px": data["f_px"], "src": f"t13/real/clips/{clip_id}", "src_volume": "r",
               "levels": levels, "lean_req": lean.tolist(),
               "R_cb": data["R_cb"].tolist()}
        read_jobs.append({**job, "inputs": ["center", "whole", "mirror"]})
        motion_jobs.append(job)

    WINDOWS_NPZ.parent.mkdir(parents=True, exist_ok=True)
    np.savez(WINDOWS_NPZ, **arrays)
    WINDOWS_JSON.write_text(json.dumps({
        "rule": "configs/t13_real_rule.yaml", "window_frames": WINDOW_FRAMES,
        "sizes_deg": list(SIZES), "g": G0, "k_d": KD_FIXED,
        "windows": windows}, indent=1))
    READ_JOBS.parent.mkdir(parents=True, exist_ok=True)
    READ_JOBS.write_text(json.dumps(read_jobs, indent=1))
    MOTION_JOBS.write_text(json.dumps(motion_jobs, indent=1))
    print(f"{len(windows)} windows, {len(read_jobs)} read jobs, {len(motion_jobs)} motion jobs")
    for w in windows:
        print(f"  {w['id']} peak {w['peak_deg']:.2f} deg spread {w['spread_deg']:.2f} "
              f"deg {w['kind']}")
    return windows


# ------------------------------------------------------------------ score
def load_windows(json_path: Path, npz_path: Path) -> tuple[dict, list[dict]]:
    meta = json.loads(Path(json_path).read_text())
    npz = np.load(npz_path)
    windows = []
    for w in meta["windows"]:
        rec = dict(w)
        rec["lean_req"] = np.asarray(npz[f"{w['id']}__lean_req"], float)
        rec["tilt_req"] = np.asarray(npz[f"{w['id']}__tilt_req"], float)
        rec["truth_lean"] = np.asarray(npz[f"{w['id']}__truth_lean"], float)
        rec["R_cb"] = np.asarray(w["R_cb"], float)
        windows.append(rec)
    return meta, windows


def load_rule_sizes(path: Path) -> list[float]:
    """Error sizes of the real-flight rule (configs/t13_real_rule.yaml)."""
    rule = yaml.safe_load(Path(path).read_text())
    sizes = rule["errors"]["sizes_deg"]
    out = sorted({float(s) for s in sizes})
    if not out:
        raise ValueError("errors.sizes_deg is empty")
    return out


def load_frozen_config(path: Path, rule_path: Path = DEFAULT_RULE) -> dict:
    raw = yaml.safe_load(Path(path).read_text())
    check = str(raw["check"])
    if check.upper() in CHECKS:
        check = check.upper()
    elif check.lower() == "s3m":
        check = "S3m"
    else:
        raise ValueError(f"unknown check {check!r}")
    limits = dict(raw["limits"])
    reader_input = str(raw.get("reader_input") or limits.get("reader_input") or "center")
    limits["reader_input"] = reader_input
    return {
        "raw": raw, "check": check, "limits": limits, "reader_input": reader_input,
        "sizes": load_rule_sizes(rule_path),
        "camera_runs": int(raw["camera_runs"]),
        "bootstrap_draws": int(raw["bootstrap_draws"]),
        "seed": int(raw["seed"]),
    }


def effective_check(cfg: dict) -> tuple[str, dict]:
    """Check name and limits for the statistic; S3m is the S3 statistic on a median camera."""
    limits = dict(cfg["limits"])
    if cfg["check"] != "S3m":
        return cfg["check"], limits
    if "S3m" in limits:
        limits["S3"] = limits["S3m"]
    return "S3", limits


def reader_lean_from_json(path: Path, R_cb: np.ndarray) -> dict[str, np.ndarray]:
    """Reader lean per input from one reading json, with the clip's own R_cb."""
    try:
        rec = json.loads(Path(path).read_text())
    except (OSError, ValueError, EOFError):
        return {}
    out = {}
    for name in INPUTS:
        g = rec.get(name)
        if not g:
            continue
        arr = np.asarray(g, float)
        if arr.ndim != 2 or arr.shape[1] != 3:
            continue
        out[name] = depicted_lean_from_gravity(arr, R_cb)
    return out


def level_start_up(lean_req: np.ndarray, level: str, R_cb: np.ndarray,
                   up_cam_start: np.ndarray) -> np.ndarray:
    """Measured world up in the shown camera at the first frame of one version."""
    if level == "orig":
        return np.asarray(up_cam_start, float)
    M0 = retilt_maps(lean_req, level, R_cb=R_cb)[0]
    return M0.T @ np.asarray(up_cam_start, float)


def camera_lean_file(path: Path, R_cb: np.ndarray, u0_cam: np.ndarray) -> np.ndarray | None:
    """Camera-motion lean from one DPVO npz started at up ``u0_cam``; None if unusable."""
    try:
        d = np.load(path)
        c2w = np.asarray(d["c2w"], float)
        n_input = int(np.asarray(d["n_input"]).reshape(-1)[0])
        n_pose = int(np.asarray(d["n_pose"]).reshape(-1)[0])
    except (OSError, ValueError, KeyError, EOFError):
        return None
    if n_pose < 0.9 * n_input or c2w.ndim != 3 or len(c2w) == 0:
        return None
    R = c2w[:, :3, :3]
    w = R[0] @ np.asarray(u0_cam, float)
    ups = np.einsum("nji,j->ni", R, w)
    return depicted_lean_from_gravity(ups, R_cb)


def camera_lean_runs(base: Path, runs: int, R_cb: np.ndarray,
                     u0_cam: np.ndarray) -> np.ndarray | None:
    """Per-frame median camera lean over seed 0..runs-1; needs at least 5 usable runs."""
    paths = [base] + [base.with_name(f"{base.stem}__r{k}.npz") for k in range(1, int(runs))]
    leans = []
    for p in paths:
        y = camera_lean_file(p, R_cb, u0_cam) if p.exists() else None
        if y is not None:
            leans.append(np.asarray(y, float))
    if len(leans) < 5:
        return None
    n = max(len(y) for y in leans)
    stack = np.full((len(leans), n, 2), np.nan)
    for i, y in enumerate(leans):
        stack[i, :len(y)] = y
    with np.errstate(all="ignore"):
        return np.nanmedian(stack, axis=0)


def build_rows(windows: list[dict], cfg: dict, read_root: Path, motion_root: Path) -> list[dict]:
    rows = []
    check, limits = effective_check(cfg)
    for w in windows:
        peak = float(np.max(w["tilt_req"]))
        group = tilt_group(peak)
        measured_gain = float(score(w["lean_req"], w["truth_lean"], w["tilt_req"]).get("gain"))
        for level in w["levels"]:
            size, kind = level_spec(level)
            reader = reader_lean_from_json(
                read_root / f"{w['model']}__{w['tag']}__{w['id']}__{level}.json", w["R_cb"])
            u0 = level_start_up(w["lean_req"], level, w["R_cb"],
                                np.asarray(w["up_cam_start"], float))
            base = motion_root / f"{w['model']}__{w['tag']}__{w['id']}__{level}.npz"
            if cfg["check"] == "S3m":
                cam = camera_lean_runs(base, cfg["camera_runs"], w["R_cb"], u0)
            else:
                cam = camera_lean_file(base, w["R_cb"], u0) if base.exists() else None
            stats = version_statistics(reader, cam, w["lean_req"], w["tilt_req"])
            row = {
                "model": w["model"], "tag": w["tag"], "path": w["id"], "clip_id": w["id"],
                "seq": w["seq"], "start": w["start"], "level": level, "size": size,
                "kind": kind, "required_tilt_deg": peak, "tilt_group": group,
                "spread_deg": w["spread_deg"], "frames": len(w["lean_req"]),
                "measured_gain": measured_gain, **stats,
            }
            row["frozen_stat"] = statistic(row, check, limits)
            row["frozen_rejected"] = bool(decision(row, check, limits))
            row["s0_stat"] = statistic(row, "S0", limits)
            row["s0_rejected"] = bool(decision(row, "S0", limits))
            rows.append(row)
    return rows


# ------------------------------------------------------------------ tables and report
def _table(rows: list[dict], sizes: list[float], decision_key: str,
           n_draws: int, seed: int) -> dict:
    out = {}
    for name in ("gentle", "medium", "steep", "all"):
        sub = [r for r in rows if name == "all" or r["tilt_group"] == name]
        dec = np.array([bool(r[decision_key]) for r in sub], dtype=bool)
        rates = rejection_shares(sub, dec, sizes)
        sm = smallest_error({float(s): rates[float(s)]["share"] for s in sizes})
        boot = bootstrap_smallest_error(sub, dec, sizes, n_boot=n_draws, seed=seed)
        cells = {}
        for s in sizes:
            rate = rates[float(s)]
            cells[float(s)] = {"size": float(s), "caught": int(rate["rejected"]),
                               "total": int(rate["n"]), "share": rate["share"],
                               "ci_lo": None, "ci_hi": None}
        if sub:
            shares, _ = bootstrap_rejection_shares(sub, dec, sizes, n_boot=n_draws, seed=seed)
            for j, s in enumerate(sizes):
                col = shares[:, j]
                ok = np.isfinite(col)
                if ok.any():
                    cells[float(s)]["ci_lo"] = float(np.percentile(col[ok], 2.5))
                    cells[float(s)]["ci_hi"] = float(np.percentile(col[ok], 97.5))
        out[name] = {"cells": cells, "false_rejections": cells[float(sizes[0])],
                     "smallest_error_deg": sm, "smallest_error_lo_deg": boot.get("lo"),
                     "smallest_error_hi_deg": boot.get("hi")}
    return out


def _level_table(rows: list[dict], decision_key: str) -> list[dict]:
    names = sorted({r["level"] for r in rows},
                   key=lambda lv: (level_spec(lv)[0], level_spec(lv)[1]))
    out = []
    for level in names:
        sub = [r for r in rows if r["level"] == level]
        k = sum(1 for r in sub if r[decision_key])
        out.append({"level": level, "kind": level_spec(level)[1],
                    "size": level_spec(level)[0], "caught": k, "total": len(sub)})
    return out


def summarise(windows: list[dict], rows: list[dict], cfg: dict) -> dict:
    sizes = cfg["sizes"]
    check, limits = effective_check(cfg)
    measured = [{
        "id": w["id"], "seq": w["seq"], "start": w["start"],
        "required_tilt_deg": float(np.max(w["tilt_req"])), "spread_deg": w["spread_deg"],
        "tilt_group": tilt_group(float(np.max(w["tilt_req"]))),
        "gain": float(score(w["lean_req"], w["truth_lean"], w["tilt_req"]).get("gain")),
    } for w in windows]
    per_window = []
    for w in windows:
        sub = [r for r in rows if r["clip_id"] == w["id"]]
        cells_f = {}
        cells_s = {}
        for r in sub:
            cells_f[f"{r['size']:g}"] = bool(r["frozen_rejected"])
            cells_s[f"{r['size']:g}"] = bool(r["s0_rejected"])
        per_window.append({"id": w["id"], "seq": w["seq"], "start": w["start"], "kind": w["kind"],
                           "frozen": cells_f, "s0": cells_s})
    return {
        "check": cfg["check"], "effective_check": check, "reader_input": cfg["reader_input"],
        "camera_runs": cfg["camera_runs"],
        "bootstrap_draws": cfg["bootstrap_draws"], "seed": cfg["seed"],
        "limits": cfg["raw"]["limits"], "sizes": sizes,
        "n_windows": len(windows),
        "n_flights": len({w["seq"] for w in windows}),
        "frozen": _table(rows, sizes, "frozen_rejected",
                         cfg["bootstrap_draws"], cfg["seed"]),
        "s0": _table(rows, sizes, "s0_rejected",
                     cfg["bootstrap_draws"], cfg["seed"]),
        "by_level_frozen": _level_table(rows, "frozen_rejected"),
        "by_level_s0": _level_table(rows, "s0_rejected"),
        "measured": measured,
        "per_window": per_window,
    }


def _pct(cell: dict | None) -> str:
    if not cell or not cell.get("total"):
        return "—"
    text = f"{cell['caught']}/{cell['total']}"
    if cell.get("ci_lo") is not None and cell.get("ci_hi") is not None:
        text += f" ({100 * cell['ci_lo']:.0f}–{100 * cell['ci_hi']:.0f}%)"
    return text


def _smallest(row: dict) -> str:
    if row.get("smallest_error_deg") is None:
        return "over 10"
    text = f"{row['smallest_error_deg']:.1f}"
    lo, hi = row.get("smallest_error_lo_deg"), row.get("smallest_error_hi_deg")
    if lo is not None and hi is not None and np.isfinite(lo) and np.isfinite(hi):
        text += f" [{lo:.1f}, {hi:.1f}]"
    return text


def _band_table_lines(table: dict, sizes: list[float]) -> list[str]:
    lines = ["| Required tilt | " + " | ".join(f"{s:g} deg" for s in sizes)
             + " | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |",
             "|---|" + "---|" * (len(sizes) + 2)]
    for name in ("gentle", "medium", "steep", "all"):
        row = table[name]
        vals = [_pct(row["cells"][float(s)]) for s in sizes]
        vals.append(_pct(row["false_rejections"]))
        vals.append(_smallest(row))
        lines.append(f"| {name} | " + " | ".join(vals) + " |")
    return lines


def render_report(summary: dict) -> str:
    sizes = summary["sizes"]
    lines = [
        "# T13 real flights (UZH-FPV forward windows) with measured tilt", "",
        f"Frozen check: **{summary['check']}** (effective statistic {summary['effective_check']}); "
        f"reader input: {summary['reader_input']}; camera runs: {summary['camera_runs']}. "
        "Windows: " + str(summary["n_windows"]) + " from " + str(summary["n_flights"])
        + " flights; " + ", ".join(f"{s:g}" for s in sizes) + " degrees. "
        "Start attitude given: camera motion is propagated from the measured truth attitude of "
        "the window's first frame (moved by the exact re-tilt of each version).", "",
        "Limits: " + json.dumps(summary["limits"], default=float) + ".", "",
        "Rows are required-tilt bands: gentle 5 to 10 degrees, medium 10 to 20, steep 20 to 30. "
        "Cells are caught / total with 95% intervals from resampling windows "
        f"({summary['bootstrap_draws']} draws, seed {summary['seed']}).", "",
        f"## Table A. Frozen check by required tilt ({TABLE_TITLE_NOTE})", "",
    ]
    lines += _band_table_lines(summary["frozen"], sizes)
    lines += ["", f"## Table B. Today's rule S0 beside it ({TABLE_TITLE_NOTE})", ""]
    lines += _band_table_lines(summary["s0"], sizes)
    lines += ["", f"## Table C. Per level, caught / total ({TABLE_TITLE_NOTE})", "",
              "| Level | Size (deg) | Kind | Frozen caught | S0 caught |", "|---|---|---|---|---|"]
    by_s0 = {r["level"]: r for r in summary["by_level_s0"]}
    for r in summary["by_level_frozen"]:
        s0 = by_s0.get(r["level"], {})
        lines.append(f"| {r['level']} | {r['size']:g} | {r['kind']} | "
                     f"{r['caught']}/{r['total']} | {s0.get('caught', 0)}/{s0.get('total', 0)} |")
    lines += ["", f"## Table D. Measured attitude against required lean ({TABLE_TITLE_NOTE})", "",
              "The measured truth attitude is fed in as the shown attitude.", "",
              "| Window | Flight | Start | Required tilt (deg) | Spread (deg) | Band | Gain |",
              "|---|---|---|---|---|---|---|"]
    for m in summary["measured"]:
        lines.append(f"| {m['id']} | {m['seq']} | {m['start']} | {m['required_tilt_deg']:.2f} | "
                     f"{m['spread_deg']:.2f} | {m['tilt_group']} | {m['gain']:.3f} |")
    gains = [m["gain"] for m in summary["measured"] if np.isfinite(m["gain"])]
    if gains:
        lines.append("")
        lines.append(f"Median measured gain: {float(np.median(gains)):.3f} "
                     f"over {len(gains)} windows.")
    lines += ["", f"## Table E. Decisions per window ({TABLE_TITLE_NOTE})", "",
              "| Window | Kind | Frozen caught (0, 2, 5, 10) | S0 caught (0, 2, 5, 10) |",
              "|---|---|---|---|"]
    keys = [f"{s:g}" for s in sizes]
    for w in summary["per_window"]:
        f = ", ".join("yes" if w["frozen"].get(k) else "no" for k in keys)
        s = ", ".join("yes" if w["s0"].get(k) else "no" for k in keys)
        lines.append(f"| {w['id']} | {w['kind']} | {f} | {s} |")
    lines.append("")
    return "\n".join(lines)


def _write_csv(path: Path, rows: list[dict]) -> None:
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            out = {}
            for k in keys:
                v = r.get(k)
                if v is None or (isinstance(v, (float, np.floating)) and np.isnan(v)):
                    v = ""
                out[k] = v
            w.writerow(out)


def check_frozen_git_clean(root: Path = ROOT) -> None:
    """Refuse to score when the rule files or scoring scripts differ from git HEAD."""
    paths = ["configs/t13_test_frozen.yaml", "configs/t13_real_rule.yaml",
             "experiments/t13_real.py", "experiments/t13_score.py"]
    cp = subprocess.run(["git", "status", "--porcelain", "--", *paths],
                        cwd=root, text=True, capture_output=True)
    if cp.returncode != 0:
        raise SystemExit(f"git status failed: {cp.stderr.strip()}")
    if cp.stdout.strip():
        raise SystemExit("frozen files differ from HEAD:\n" + cp.stdout.strip())


def run_score(config: Path, windows_json: Path, windows_npz: Path, read_root: Path,
              motion_root: Path, out: Path, report: Path,
              rule: Path = DEFAULT_RULE, check_git: bool = True) -> dict:
    for p in (out, report):
        if p.exists():
            raise SystemExit(f"refusing to overwrite existing {p}")
    if check_git:
        check_frozen_git_clean(ROOT)
    cfg = load_frozen_config(config, rule)
    _, windows = load_windows(windows_json, windows_npz)
    rows = build_rows(windows, cfg, read_root, motion_root)
    summary = summarise(windows, rows, cfg)
    out.mkdir(parents=True)
    _write_csv(out / "versions.csv", rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(render_report(summary))
    print(f"wrote {out} and {report}; check {cfg['check']}, windows {len(windows)}")
    return summary


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--score", action="store_true")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--rule", type=Path, default=DEFAULT_RULE)
    ap.add_argument("--windows-json", type=Path, default=WINDOWS_JSON)
    ap.add_argument("--windows-npz", type=Path, default=WINDOWS_NPZ)
    ap.add_argument("--read-root", type=Path, default=DEFAULT_READ)
    ap.add_argument("--motion-root", type=Path, default=DEFAULT_MOTION)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.prepare:
        prepare()
    if args.score:
        run_score(args.config, args.windows_json, args.windows_npz, args.read_root,
                  args.motion_root, args.out, args.report, rule=args.rule)
    if not args.prepare and not args.score:
        raise SystemExit("pass --prepare and/or --score")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
