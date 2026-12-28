"""Build the T14 job lists for remote/t13_read.py and remote/t13_motion.py.

    pixi run python experiments/t14_jobs.py test
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.t14_inputs import MODELS, test_b_clips, test_plan  # noqa: E402

TEST_PATHS = ROOT / "results/t14/paths.npz"
OUT = ROOT / "data/t14/jobs"

TEST_INPUTS = ["center", "whole"]
TEST_SIZES = (2.0, 5.0, 7.5, 10.0)
DEFAULT_CONST_OFFSET_DEG = 8.0
JOB_NAMES = ("testA_read", "testA_motion", "testA_orig_motion",
             "testB_read", "testB_motion", "testB_orig_motion")


def path_kinds(all_paths: list[str]) -> dict[str, str]:
    return {p: ("little" if i % 2 == 0 else "much") for i, p in enumerate(sorted(all_paths))}


def constant_levels(all_paths: list[str], size_deg: float) -> dict[str, str]:
    """Alternating constant pitch (even sorted positions) and roll (odd) offset levels."""
    tag = f"{size_deg:g}"
    return {p: (f"constp_{tag}" if i % 2 == 0 else f"constr_{tag}")
            for i, p in enumerate(sorted(all_paths))}


def _error_levels(path: str, kind: str, peak: float, const_level: str) -> list[str]:
    levels = [f"{kind}_{s:g}" for s in TEST_SIZES
              if not (kind == "little" and s > peak + 1e-9)]
    return levels + ["late_4", const_level]


def test_jobs(paths_npz, const_offset_deg: float = DEFAULT_CONST_OFFSET_DEG) -> dict[str, list[dict]]:
    plan = test_plan()
    picture = {r["path"]: r["picture"] for r in plan}
    names = sorted(picture)
    kinds = path_kinds(names)
    const_a = constant_levels(names, float(const_offset_deg))
    out = {name: [] for name in JOB_NAMES}

    def base(model: str, tag: str, clip_id: str, path: str, job: str) -> dict:
        lean = np.asarray(paths_npz[f"{path}__lean_req"], float)
        # hover and last-frame rows have no heading; the re-tilt treats them as level
        lean = np.where(np.isfinite(lean), lean, 0.0)
        return {"job": job, "model": model, "tag": tag, "clip_id": clip_id,
                "f_px": float(MODELS[model]["f_px"]),
                "src": f"t14/{model}/{tag}/{clip_id}", "src_volume": "r",
                "lean_req": lean.tolist()}

    for model in ("solarwm", "sana"):
        for row in plan:
            path, pic = row["path"], row["picture"]
            clip_id = f"{path}__{pic}__correct"
            peak = float(np.nanmax(np.asarray(paths_npz[f"{path}__tilt_req"], float)))
            errors = _error_levels(path, kinds[path], peak, const_a[path])
            levels = ["orig", "zero_0"] + errors
            job = base(model, "t14A", clip_id, path, "t14_testA")
            out["testA_read"].append({**job, "levels": levels, "inputs": TEST_INPUTS})
            out["testA_motion"].append({**job, "levels": [lv for lv in levels if lv != "orig"]})
            out["testA_orig_motion"].append({**job, "levels": ["orig"]})

    b_clips = test_b_clips(paths_npz_rows(paths_npz))
    b_paths = sorted({path for path, _, _ in b_clips})
    b_kinds = path_kinds(b_paths)
    const_b = constant_levels(b_paths, float(const_offset_deg))
    for model in ("solarwm", "sana"):
        for path, pic, arm in b_clips:
            clip_id = f"{path}__{pic}__{arm}"
            peak = float(np.nanmax(np.asarray(paths_npz[f"{path}__tilt_req"], float)))
            errors = _error_levels(path, b_kinds[path], peak, const_b[path])
            levels = ["orig", "zero_0"] + errors
            job = base(model, "t14B", clip_id, path, "t14_testB")
            out["testB_read"].append({**job, "levels": levels, "inputs": TEST_INPUTS})
            out["testB_motion"].append({**job, "levels": [lv for lv in levels if lv != "orig"]})
            out["testB_orig_motion"].append({**job, "levels": ["orig"]})
    return out


def paths_npz_rows(paths_npz) -> list[dict]:
    from experiments.t14_inputs import SUMMARY_T14

    return json.loads(SUMMARY_T14.read_text())


def write_test_jobs(paths_npz, out_dir: Path,
                    const_offset_deg: float = DEFAULT_CONST_OFFSET_DEG) -> dict[str, list[dict]]:
    jobs = test_jobs(paths_npz, const_offset_deg)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in jobs.items():
        (out_dir / f"{name}.json").write_text(json.dumps(rows, indent=1))
        print(name, len(rows), "jobs",
              sum(len(j["levels"]) for j in rows), "level clips")
    return jobs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", nargs="?", choices=("test",), default=None)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--const-offset-deg", type=float, default=DEFAULT_CONST_OFFSET_DEG)
    args = ap.parse_args(argv)
    if args.command != "test":
        raise SystemExit("usage: experiments/t14_jobs.py test")
    write_test_jobs(np.load(TEST_PATHS), args.out, args.const_offset_deg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
