"""T13: 24 new hover-start paths in three required-tilt bands (gentle, medium, steep).

    pixi run python experiments/t13_paths.py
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
FPS = t12.FPS
DT = t12.DT
T_REST = t12.T_REST
T_END = t12.T_END
BANDS = {"gentle": (5.0, 10.0), "medium": (10.0, 20.0), "steep": (20.0, 30.0)}
BAND_MARGIN_DEG = 0.5
SLOT_FAMILIES = ("arc", "arc_neg", "s", "s", "slalom", "slalom", "accel_brake",
                 "climb_turn")
CONTRACT_KEYS = ("pos", "vel", "acc", "yaw", "roll", "pitch", "tilt_deg", "lean_req",
                 "tilt_req", "t")
T12_PAIRS = {(f, float(p)) for n, f, p in t12.CANDIDATES if n in t12.EXPECTED_PATHS}

# Frozen after a grid search over V0 and requested peak: slot target peaks are evenly spaced
# across each band's interior (band low + 0.6 to band high - 0.6), and the nearest feasible
# point was kept. V0 5.4 at s8 is the extra speed climb_turn needs to stay under 180 deg.
TABLE: list[dict] = [
    {"path": "g1", "level": "gentle", "family": "arc", "v0": 1.0, "requested_peak_deg": 3.64},
    {"path": "g2", "level": "gentle", "family": "arc_neg", "v0": 1.0, "requested_peak_deg": 4.99},
    {"path": "g3", "level": "gentle", "family": "s", "v0": 0.85, "requested_peak_deg": 5.24},
    {"path": "g4", "level": "gentle", "family": "s", "v0": 1.0, "requested_peak_deg": 5.3},
    {"path": "g5", "level": "gentle", "family": "slalom", "v0": 1.3, "requested_peak_deg": 7.38},
    {"path": "g6", "level": "gentle", "family": "slalom", "v0": 1.3, "requested_peak_deg": 7.96},
    {"path": "g7", "level": "gentle", "family": "accel_brake", "v0": 0.85, "requested_peak_deg": 8.86},
    {"path": "g8", "level": "gentle", "family": "climb_turn", "v0": 1.6, "requested_peak_deg": 7.14},
    {"path": "m1", "level": "medium", "family": "arc", "v0": 1.8, "requested_peak_deg": 8.15},
    {"path": "m2", "level": "medium", "family": "arc_neg", "v0": 2.1, "requested_peak_deg": 8.31},
    {"path": "m3", "level": "medium", "family": "s", "v0": 2.1, "requested_peak_deg": 8.25},
    {"path": "m4", "level": "medium", "family": "s", "v0": 1.8, "requested_peak_deg": 11.52},
    {"path": "m5", "level": "medium", "family": "slalom", "v0": 2.1, "requested_peak_deg": 15.17},
    {"path": "m6", "level": "medium", "family": "slalom", "v0": 2.4, "requested_peak_deg": 16.32},
    {"path": "m7", "level": "medium", "family": "accel_brake", "v0": 1.5, "requested_peak_deg": 18.14},
    {"path": "m8", "level": "medium", "family": "climb_turn", "v0": 3.2, "requested_peak_deg": 16.4},
    {"path": "s1", "level": "steep", "family": "arc", "v0": 3.6, "requested_peak_deg": 16.3},
    {"path": "s2", "level": "steep", "family": "arc_neg", "v0": 4.0, "requested_peak_deg": 15.81},
    {"path": "s3", "level": "steep", "family": "s", "v0": 3.6, "requested_peak_deg": 16.12},
    {"path": "s4", "level": "steep", "family": "s", "v0": 3.6, "requested_peak_deg": 18.09},
    {"path": "s5", "level": "steep", "family": "slalom", "v0": 3.6, "requested_peak_deg": 24.93},
    {"path": "s6", "level": "steep", "family": "slalom", "v0": 4.0, "requested_peak_deg": 25.96},
    {"path": "s7", "level": "steep", "family": "accel_brake", "v0": 2.5, "requested_peak_deg": 28.14},
    {"path": "s8", "level": "steep", "family": "climb_turn", "v0": 5.4, "requested_peak_deg": 23.34},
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
    ap.add_argument("--out", default=str(ROOT / "results/t13"))
    args = ap.parse_args(argv)
    out_dir = Path(args.out)
    summary, _ = build(out_dir)
    print(f"{'name':4s} {'level':7s} {'family':12s} {'v0':>5s} {'request':>7s} "
          f"{'peak_tilt':>9s} {'spread':>6s} {'roll':>6s} {'step':>5s} {'total':>7s} "
          f"{'old':>5s}")
    for r in summary:
        print(f"{r['path']:4s} {r['level']:7s} {r['family']:12s} {r['v0']:5.2f} "
              f"{r['requested_peak_deg']:7.2f} {r['peak_tilt_req_deg']:9.2f} "
              f"{r['spread']:6.2f} {r['peak_required_roll_deg']:6.2f} "
              f"{r['max_heading_step_deg']:5.2f} {r['total_heading_change_deg']:7.1f} "
              f"{str(r['old_eligible']):>5s}")
    print(f"wrote {out_dir}/paths.npz and {out_dir}/paths_summary.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
