"""T14: 24 new hover-start paths in three required-tilt bands (gentle, medium, steep).

    pixi run python experiments/t14_paths.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import t01_paths as t01  # noqa: E402
import t12_paths as t12  # noqa: E402
from experiments.t3_common import score  # noqa: E402
from src.verdict.lean import principal_spread_deg  # noqa: E402

FRAMES = t12.FRAMES
DT = t12.DT
T_REST = t12.T_REST
T_END = t12.T_END
BANDS = {"gentle": (5.0, 10.0), "medium": (10.0, 20.0), "steep": (20.0, 30.0)}
BAND_MARGIN_DEG = 0.5
SLOT_FAMILIES = ("arc", "arc_neg", "s", "s", "slalom", "accel_brake",
                 "accel_brake", "climb_turn")
CONTRACT_KEYS = ("pos", "vel", "acc", "yaw", "roll", "pitch", "tilt_deg", "lean_req",
                 "tilt_req", "t")
T12_PAIRS = {(f, float(p)) for n, f, p in t12.CANDIDATES if n in t12.EXPECTED_PATHS}
T13_SUMMARY = ROOT / "results/t13/paths_summary.json"
T13_ROWS = json.loads(T13_SUMMARY.read_text()) if T13_SUMMARY.exists() else []
USED_REQUESTED_PEAKS = ({float(p) for _, _, p in t12.CANDIDATES
                         if _ in t12.EXPECTED_PATHS}
                        | {float(r["requested_peak_deg"]) for r in T13_ROWS})
USED_ACHIEVED_PEAKS = {float(r["peak_tilt_req_deg"]) for r in T13_ROWS}
USED_SPEEDS = {float(t12.V0_CAMERA)} | {float(r["v0"]) for r in T13_ROWS}

# Frozen grid search over V0 and requested peak: new peaks and speeds, two accel_brake
# slots per band, and the same heading, envelope and hover filters as T12 and T13.
TABLE: list[dict] = [
    {"path": "ng1", "level": "gentle", "family": "arc", "v0": 1.1, "requested_peak_deg": 3.25},
    {"path": "ng2", "level": "gentle", "family": "arc_neg", "v0": 1.2, "requested_peak_deg": 5.15},
    {"path": "ng3", "level": "gentle", "family": "s", "v0": 1.1, "requested_peak_deg": 5.55},
    {"path": "ng4", "level": "gentle", "family": "s", "v0": 1.2, "requested_peak_deg": 5.9},
    {"path": "ng5", "level": "gentle", "family": "slalom", "v0": 1.4, "requested_peak_deg": 7.55},
    {"path": "ng6", "level": "gentle", "family": "accel_brake", "v0": 0.9, "requested_peak_deg": 8.35},
    {"path": "ng7", "level": "gentle", "family": "accel_brake", "v0": 1.1, "requested_peak_deg": 9.15},
    {"path": "ng8", "level": "gentle", "family": "climb_turn", "v0": 1.7, "requested_peak_deg": 6.25},
    {"path": "nm1", "level": "medium", "family": "arc", "v0": 1.9, "requested_peak_deg": 8.05},
    {"path": "nm2", "level": "medium", "family": "arc_neg", "v0": 2.2, "requested_peak_deg": 8.75},
    {"path": "nm3", "level": "medium", "family": "s", "v0": 2.2, "requested_peak_deg": 8.65},
    {"path": "nm4", "level": "medium", "family": "s", "v0": 2.0, "requested_peak_deg": 11.85},
    {"path": "nm5", "level": "medium", "family": "slalom", "v0": 2.2, "requested_peak_deg": 15.55},
    {"path": "nm6", "level": "medium", "family": "accel_brake", "v0": 1.7, "requested_peak_deg": 17.35},
    {"path": "nm7", "level": "medium", "family": "accel_brake", "v0": 2.3, "requested_peak_deg": 19.15},
    {"path": "nm8", "level": "medium", "family": "climb_turn", "v0": 3.3, "requested_peak_deg": 15.88},
    {"path": "ns1", "level": "steep", "family": "arc", "v0": 3.7, "requested_peak_deg": 16.26},
    {"path": "ns2", "level": "steep", "family": "arc_neg", "v0": 4.2, "requested_peak_deg": 16.05},
    {"path": "ns3", "level": "steep", "family": "s", "v0": 3.7, "requested_peak_deg": 16.35},
    {"path": "ns4", "level": "steep", "family": "s", "v0": 3.8, "requested_peak_deg": 18.35},
    {"path": "ns5", "level": "steep", "family": "slalom", "v0": 3.8, "requested_peak_deg": 25.15},
    {"path": "ns6", "level": "steep", "family": "accel_brake", "v0": 2.8, "requested_peak_deg": 22.45},
    {"path": "ns7", "level": "steep", "family": "accel_brake", "v0": 4.4, "requested_peak_deg": 26.75},
    {"path": "ns8", "level": "steep", "family": "climb_turn", "v0": 5.6, "requested_peak_deg": 21.8},
]


def filter_reasons(info: dict, metrics: dict, eligible: bool) -> list[str]:
    """T12's heading and envelope filter; T12's gain slot carries tonight's eligibility."""
    reasons = t12.filter_reasons(info, metrics, eligible)
    if not info["hover"]["pass"]:
        reasons.append("hover")
    return reasons


def design_row(name: str, level: str, family: str, peak: float, v0: float) -> dict:
    r = t01.instantiate(family, float(peak), FRAMES, DT, T_REST, T_END, float(v0),
                        hold_heading=True)
    info = t01.summarise(name, family, peak, r, T_REST, T_END, DT, peak)
    metrics = t12.heading_metrics(r["yaw"])
    old_eligible = bool(score(r["lean_req"], t12.own_lean(r), r["tilt_req"])["eligible"])
    spread = float(principal_spread_deg(r["lean_req"]))
    n_finite = int(np.isfinite(r["lean_req"]).all(axis=1).sum())
    eligible = bool(n_finite >= 24 and spread >= 2.0)
    reasons = filter_reasons(info, metrics, eligible)
    info.update(metrics)
    info["level"] = level
    info["v0"] = float(v0)
    info["peak_tilt_req_deg"] = float(np.nanmax(r["tilt_req"]))
    info["spread"] = spread
    info["n_finite_frames"] = n_finite
    info["peak_required_roll_deg"] = float(np.degrees(np.nanmax(np.abs(r["roll"]))))
    info["old_eligible"] = old_eligible
    info["eligible"] = eligible
    info["filter_reasons"] = reasons
    info["filter_pass"] = not reasons
    info["start_rule"] = "hover"
    info["median_tilt_req_deg"] = float(np.nanmedian(r["tilt_req"]))
    return {"row": info, "arrays": r}


def build(out_dir: Path) -> tuple[list[dict], dict[str, np.ndarray]]:
    if (out_dir / "paths.npz").exists() or (out_dir / "paths_summary.json").exists():
        raise SystemExit(f"refusing to overwrite {out_dir}/paths.npz or paths_summary.json")
    if sum(1 for spec in TABLE if spec["family"] == "accel_brake") < 4:
        raise RuntimeError("T14 needs at least 4 accel_brake paths")
    arrays: dict[str, np.ndarray] = {}
    summary: list[dict] = []
    for spec in TABLE:
        name = spec["path"]
        d = design_row(name, spec["level"], spec["family"], spec["requested_peak_deg"],
                       spec["v0"])
        row = d["row"]
        lo, hi = BANDS[row["level"]]
        if not (lo + BAND_MARGIN_DEG <= row["peak_tilt_req_deg"] <= hi - BAND_MARGIN_DEG):
            raise RuntimeError(f"{name}: peak {row['peak_tilt_req_deg']:.3f} outside {lo}-{hi}")
        if not row["filter_pass"]:
            raise RuntimeError(f"{name}: filter failed {row['filter_reasons']}")
        if float(row["requested_peak_deg"]) in USED_REQUESTED_PEAKS:
            raise RuntimeError(f"{name}: requested peak already used")
        if float(row["peak_tilt_req_deg"]) in USED_ACHIEVED_PEAKS:
            raise RuntimeError(f"{name}: required peak already used")
        if float(row["v0"]) in USED_SPEEDS:
            raise RuntimeError(f"{name}: speed {row['v0']} already used")
        if any(f == row["family"] and abs(row["requested_peak_deg"] - p) < 1e-9
               for f, p in T12_PAIRS):
            raise RuntimeError(f"{name}: (family, request) is a T12 pair")
        summary.append(row)
        for k in CONTRACT_KEYS:
            arrays[f"{name}__{k}"] = np.asarray(d["arrays"][k])
    out_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out_dir / "paths.npz", **arrays)
    (out_dir / "paths_summary.json").write_text(json.dumps(summary, indent=1))
    return summary, arrays


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "results/t14"))
    args = ap.parse_args(argv)
    out_dir = Path(args.out)
    summary, _ = build(out_dir)
    print(f"{'name':4s} {'level':7s} {'family':12s} {'v0':>5s} {'request':>7s} "
          f"{'peak_tilt':>9s} {'spread':>6s} {'roll':>6s} {'step':>5s} {'total':>7s} "
          f"{'old':>5s}")
    for r in summary:
        print(f"{r['path']:4s} {r['level']:7s} {r['family']:12s} {r['v0']:5.2f} "
              f"{r['requested_peak_deg']:7.2f} {r['peak_tilt_req_deg']:9.3f} "
              f"{r['spread']:6.2f} {r['peak_required_roll_deg']:6.2f} "
              f"{r['max_heading_step_deg']:5.2f} {r['total_heading_change_deg']:7.1f} "
              f"{str(r['old_eligible']):>5s}")
    print(f"wrote {out_dir}/paths.npz and {out_dir}/paths_summary.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
