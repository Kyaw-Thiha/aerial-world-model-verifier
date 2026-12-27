"""Build the T13 job lists for remote/t13_read.py and remote/t13_motion.py.

    pixi run python experiments/t13_jobs.py
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.t13_inputs import MODELS, test_plan  # noqa: E402
RULE = ROOT / "configs/t13_sensitivity_prereg.yaml"
PATHS = ROOT / "results/t12/paths.npz"
TEST_PATHS = ROOT / "results/t13/paths.npz"
FULL_CLIPS = ROOT / "results/t12/full_clips.csv"
H04_CLIPS = ROOT / "results/n04/clips.csv"
OUT = ROOT / "data/t13/jobs"

T12_TAGS = {"solarwm": "t12f_own_s42", "sana": "t12f_sana_s42"}
H04_F_PX = 432.0
H04_ARMS = ("B_level", "C_mirrored_roll")
EXTRA_PATHS = ("s_16", "slalom_12", "arc_12")
EXTRA_LEVELS = ("late_4", "constp_5", "constr_5")
INPUTS = ["center", "whole", "mirror"]
TEST_INPUTS = ["center", "whole"]
TEST_SIZES = (1.0, 2.0, 3.0, 5.0, 7.5, 10.0)
TEST_B12 = ("m1", "m2", "m4", "m5", "m7", "m8", "s1", "s2", "s3", "s6", "s7", "s8")
TEST_B8 = ("m1", "m4", "m5", "m8", "s2", "s3", "s6", "s7")
TEST_ARMS = {"solarwm": ("none", "mirrored", "half", "onehalf", "little5"),
             "sana": ("none", "mirrored", "half")}


def sana_paths() -> list[str]:
    rows = [r for r in csv.DictReader(open(FULL_CLIPS))
            if r["model"] == "sana" and r["still"] == "False"
            and np.isfinite(float(r["heading_err_deg"]))
            and float(r["heading_err_deg"]) <= 15.0]
    cand = sorted(r["path"] for r in rows)
    ix = np.round(np.linspace(0, len(cand) - 1, 15)).astype(int)
    return [cand[i] for i in ix]


def path_kinds(all_paths: list[str]) -> dict[str, str]:
    return {p: ("little" if i % 2 == 0 else "much") for i, p in enumerate(sorted(all_paths))}


def _levels(kind: str, sizes: list[float], extra: bool) -> list[str]:
    out = ["zero_0"] + [f"{kind}_{s:g}" for s in sizes if s > 0]
    return out + (list(EXTRA_LEVELS) if extra else [])


def dev_jobs(paths_npz) -> tuple[list[dict], list[dict]]:
    clips = list(csv.DictReader(open(FULL_CLIPS)))
    f_px = {}
    for r in clips:
        if np.isfinite(float(r["focal_px"])):
            f_px.setdefault(r["model"], float(r["focal_px"]))
    sizes = [float(s) for s in yaml.safe_load(RULE.read_text())["errors"]["sizes_deg"]]

    names = sorted({k.split("__")[1] for k in paths_npz.files
                    if k.startswith("solarwm__") and k.endswith("__lean_req")})
    kinds = path_kinds(names)
    lists = {"solarwm": names, "sana": sana_paths()}
    read, motion = [], []
    for model, tag in T12_TAGS.items():
        present = sorted(p for p in names if (ROOT / "data/t12/clips" / model / tag
                                              / f"{p}__S1" / "clip.mp4").exists())
        chosen = list(lists[model])
        extras = []
        for want in EXTRA_PATHS:
            p = want if want in chosen else next((q for q in present if q > want), present[-1])
            extras.append(p)
        for path in chosen + [p for p in extras if p not in chosen]:
            clip_id = f"{path}__S1"
            lean = np.asarray(paths_npz[f"solarwm__{path}__lean_req"], float)
            # hover and last-frame rows have no heading; the re-tilt treats them as level
            lean = np.where(np.isfinite(lean), lean, 0.0).tolist()
            base = {"model": model, "tag": tag, "clip_id": clip_id,
                    "f_px": f_px[model], "src": f"t12/{model}/{tag}/{clip_id}",
                    "src_volume": "r", "lean_req": lean}
            extra = path in extras
            lv = _levels(kinds[path], sizes, extra)
            read.append({"job": "dev", **base, "levels": ["orig"] + lv,
                         "inputs": INPUTS})
            motion.append({"job": "dev", **base, "levels": lv})
    return read, motion


def h04_jobs() -> list[dict]:
    out = []
    for r in sorted(csv.DictReader(open(H04_CLIPS)), key=lambda r: r["clip"]):
        if r["arm"] not in H04_ARMS or r["draw"] != "0":
            continue
        clip = r["clip"]
        out.append({"job": "h04", "model": "h04", "tag": "gen", "clip_id": clip,
                    "f_px": H04_F_PX, "levels": ["orig"], "inputs": INPUTS,
                    "src": f"gen/videos/{clip}.mp4", "src_volume": "n"})
    return out



def test_jobs(paths_npz) -> dict[str, list[dict]]:
    plan = test_plan()
    picture = {r["path"]: r["picture"] for r in plan}
    names = sorted(picture)
    kinds = path_kinds(names)
    out = {name: [] for name in (
        "testA_read", "testA_motion", "testA_orig_motion",
        "testB_read", "testB_motion", "testB_orig_motion")}

    def lean_of(path: str) -> list[list[float]]:
        lean = np.asarray(paths_npz[f"{path}__lean_req"], float)
        # hover and last-frame rows have no heading; the re-tilt treats them as level
        return np.where(np.isfinite(lean), lean, 0.0).tolist()

    def base(model: str, tag: str, clip_id: str, path: str) -> dict:
        return {"model": model, "tag": tag, "clip_id": clip_id,
                "f_px": float(MODELS[model]["f_px"]),
                "src": f"t13/{model}/{tag}/{clip_id}", "src_volume": "r",
                "lean_req": lean_of(path)}

    for model in ("solarwm", "sana"):
        for row in plan:
            path, pic = row["path"], row["picture"]
            clip_id = f"{path}__{pic}__correct"
            peak = float(np.nanmax(np.asarray(paths_npz[f"{path}__tilt_req"], float)))
            kind = kinds[path]
            errors = [f"{kind}_{s:g}" for s in TEST_SIZES
                      if not (kind == "little" and s > peak + 1e-9)]
            levels = ["orig", "zero_0"] + errors
            job = {"job": "testA", **base(model, "testA", clip_id, path)}
            out["testA_read"].append({**job, "levels": levels, "inputs": TEST_INPUTS})
            out["testA_motion"].append(
                {**job, "levels": [lv for lv in levels if lv != "orig"]})
            out["testA_orig_motion"].append({**job, "levels": ["orig"]})

    for model, paths, arms in (("solarwm", TEST_B12, TEST_ARMS["solarwm"]),
                               ("sana", TEST_B8, TEST_ARMS["sana"])):
        for path in paths:
            roll_peak = float(np.degrees(np.max(np.abs(
                np.asarray(paths_npz[f"{path}__roll"], float)))))
            for arm in arms:
                if arm == "mirrored" and roll_peak < 5.0:
                    continue
                clip_id = f"{path}__{picture[path]}__{arm}"
                job = {"job": "testB", **base(model, "testB", clip_id, path)}
                out["testB_read"].append({**job, "levels": ["zero_0"],
                                          "inputs": TEST_INPUTS})
                out["testB_motion"].append({**job, "levels": ["zero_0"]})
                out["testB_orig_motion"].append({**job, "levels": ["orig"]})
    return out


def write_test_jobs(paths_npz, out_dir: Path) -> dict[str, list[dict]]:
    jobs = test_jobs(paths_npz)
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
    args = ap.parse_args(argv)
    if args.command == "test":
        write_test_jobs(np.load(TEST_PATHS), args.out)
        return 0
    paths_npz = np.load(PATHS)
    read, motion = dev_jobs(paths_npz)
    h04 = h04_jobs()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("dev_read", read), ("dev_motion", motion), ("h04_read", h04)):
        (args.out / f"{name}.json").write_text(json.dumps(rows, indent=1))
        print(name, len(rows), "jobs", sum(len(j["levels"]) for j in rows), "level clips")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
