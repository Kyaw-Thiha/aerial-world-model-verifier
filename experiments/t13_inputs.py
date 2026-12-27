"""T13 model inputs: one folder per (set, model, clip) with picture, poses and prompt.

    pixi run python experiments/t13_inputs.py --set test --clips "g1:p01:correct,g2:p02:none" \\
        --models solarwm,sana
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import x01_common_paths as x01  # noqa: E402
from src.depicted import retilt  # noqa: E402
from src.verdict.lean import lean_to_roll_pitch, roll_pitch_to_lean  # noqa: E402

ARMS = ("correct", "none", "mirrored", "half", "onehalf", "little5")
MODELS = {"solarwm": {"view": "view_solarwm", "size": (864, 480), "f_px": 432.0},
          "sana": {"view": "view_sana", "size": (1280, 704), "f_px": 640.0}}
LEVEL_SHIFT = {"gentle": 0, "medium": 3, "steep": 5}
LEVEL_PREFIX = {"gentle": "g", "medium": "m", "steep": "s"}
PICTURES = ROOT / "configs/t13_pictures.yaml"
PATHS_T13 = ROOT / "results/t13/paths.npz"
SUMMARY_T13 = ROOT / "results/t13/paths_summary.json"
PATHS_T12 = ROOT / "results/t12/paths.npz"
SUMMARY_T12 = ROOT / "results/t12/paths_summary.json"


def load_pictures(path: Path = PICTURES) -> dict[str, dict]:
    data = yaml.safe_load(Path(path).read_text())
    return {p["id"]: p for p in data["pictures"]}


def load_paths(which: str = "t13") -> tuple[dict[str, dict[str, np.ndarray]], dict[str, dict]]:
    """Arrays and summary rows by path name. T12 keys carry the solarwm__ prefix."""
    if which == "t12":
        npz = np.load(PATHS_T12)
        rows = json.loads(SUMMARY_T12.read_text())
        rows = {r["path"]: r for r in rows if r["model"] == "solarwm" and r["scene"] == "S1"}
        arrays = {}
        for name in rows:
            arrays[name] = {k: np.asarray(npz[f"solarwm__{name}__{k}"])
                            for k in ("pos", "vel", "acc", "yaw", "roll", "pitch",
                                      "tilt_deg", "lean_req", "tilt_req", "t")}
        for name, row in rows.items():
            peak = float(row["peak_tilt_deg"])
            row["level"] = "gentle" if peak < 10.0 else ("medium" if peak < 20.0 else "steep")
        return arrays, rows
    npz = np.load(PATHS_T13)
    rows = {r["path"]: r for r in json.loads(SUMMARY_T13.read_text())}
    arrays = {}
    for name in rows:
        arrays[name] = {k: np.asarray(npz[f"{name}__{k}"])
                        for k in ("pos", "vel", "acc", "yaw", "roll", "pitch",
                                  "tilt_deg", "lean_req", "tilt_req", "t")}
    return arrays, rows


def commanded_lean(roll: np.ndarray, pitch: np.ndarray) -> np.ndarray:
    """Lean of the commanded attitude in the yaw-aligned frame."""
    return roll_pitch_to_lean(roll, pitch)


def arm_roll_pitch(roll: np.ndarray, pitch: np.ndarray, arm: str) -> tuple[np.ndarray, np.ndarray]:
    """Roll and pitch of an arm. Heading and position are never changed."""
    roll = np.asarray(roll, dtype=np.float64)
    pitch = np.asarray(pitch, dtype=np.float64)
    if arm == "correct":
        return roll.copy(), pitch.copy()
    if arm == "none":
        return np.zeros_like(roll), np.zeros_like(pitch)
    if arm == "mirrored":
        return -roll, pitch.copy()
    lean = commanded_lean(roll, pitch)
    if arm == "half":
        lean = retilt.target_lean(lean, "scale_0.5")
    elif arm == "onehalf":
        lean = retilt.target_lean(lean, "scale_1.5")
    elif arm == "little5":
        lean = retilt.target_lean(lean, "little_5")
    else:
        raise ValueError(f"unknown arm {arm!r}")
    return lean_to_roll_pitch(lean)


def arm_poses(path_arrays: dict[str, np.ndarray], arm: str) -> np.ndarray:
    """Camera-to-world poses (n, 4, 4) for one arm; position and heading unchanged."""
    roll, pitch = arm_roll_pitch(path_arrays["roll"], path_arrays["pitch"], arm)
    return x01.c2w_positions(path_arrays["pos"], path_arrays["yaw"], roll, pitch)


def tilt_deg_from_lean(lean: np.ndarray) -> np.ndarray:
    return np.degrees(np.arcsin(np.clip(np.hypot(lean[:, 0], lean[:, 1]), 0.0, 1.0)))


def test_plan(test_picture_ids: list[str] | None = None) -> list[dict]:
    """Assign each of the 24 T13 paths to a test picture, one per level and picture when K=8."""
    if test_picture_ids is None:
        pics = load_pictures()
        test_picture_ids = [p["id"] for p in pics.values() if p.get("split") == "test"]
    ids = sorted(test_picture_ids)
    if not ids:
        raise ValueError("test_plan needs at least one test picture")
    k = len(ids)
    rows = []
    for level in ("gentle", "medium", "steep"):
        shift = LEVEL_SHIFT[level]
        for i in range(1, 9):
            rows.append({"path": f"{LEVEL_PREFIX[level]}{i}", "level": level,
                         "picture": ids[(i - 1 + shift) % k]})
    return rows


def _parse_clips(spec: str) -> list[tuple[str, str, str]]:
    out = []
    for chunk in spec.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = chunk.split(":")
        if len(parts) != 3:
            raise SystemExit(f"clip spec must be <path>:<picture>:<arm>, got {chunk!r}")
        path, picture, arm = parts
        if arm not in ARMS:
            raise SystemExit(f"unknown arm {arm!r} in {chunk!r}; arms are {ARMS}")
        out.append((path, picture, arm))
    return out


def write_inputs(set_name: str, clips: list[tuple[str, str, str]], models: list[str],
                 paths: str = "t13", out_root: Path = ROOT / "data/t13/inputs",
                 pictures_path: Path = PICTURES) -> list[Path]:
    """Write the clip folders; refuse to overwrite an existing clip folder."""
    pictures = load_pictures(pictures_path)
    arrays, rows = load_paths(paths)
    planned = []
    for path, picture, arm in clips:
        if path not in arrays:
            raise SystemExit(f"unknown path {path!r} for --paths {paths}")
        if picture not in pictures:
            raise SystemExit(f"unknown picture {picture!r}")
        for model in models:
            if model not in MODELS:
                raise SystemExit(f"unknown model {model!r}")
            clip_id = f"{path}__{picture}__{arm}"
            dst = out_root / set_name / model / clip_id
            if dst.exists():
                raise SystemExit(f"refusing to overwrite existing clip folder {dst}")
            planned.append((dst, path, picture, arm, model))
    if len({p[0] for p in planned}) != len(planned):
        raise SystemExit("duplicate clip specs")

    written = []
    for dst, path, picture, arm, model in planned:
        spec = MODELS[model]
        pic = pictures[picture]
        view = Path(pic[spec["view"]])
        if not view.is_absolute():
            view = ROOT / view
        a = arrays[path]
        poses = arm_poses(a, arm).astype(np.float32)
        if not np.isfinite(poses).all():
            raise SystemExit(f"non-finite pose for {path} {arm}")
        lean_cmd = commanded_lean(a["roll"], a["pitch"])
        lean_arm = commanded_lean(*arm_roll_pitch(a["roll"], a["pitch"], arm))
        dst.mkdir(parents=True)
        shutil.copyfile(view, dst / "image.png")
        np.save(dst / "poses.npy", poses)
        if model == "sana":
            np.save(dst / "camera.npy", poses)
            W, H = spec["size"]
            np.save(dst / "intrinsics.npy",
                    np.array([spec["f_px"], spec["f_px"], W / 2.0, H / 2.0], np.float32))
        (dst / "prompt.txt").write_text(pic["prompt"])
        meta = {
            "path": path, "level": rows[path]["level"], "picture": picture,
            "arm": arm, "model": model, "f_px": spec["f_px"],
            "picture_split": pic.get("split"),
            "family": rows[path].get("family"),
            "commanded_peak_deg": float(tilt_deg_from_lean(lean_cmd).max()),
            "arm_peak_deg": float(tilt_deg_from_lean(lean_arm).max()),
            "source": f"results/{paths}/paths.npz",
        }
        (dst / "meta.json").write_text(json.dumps(meta, indent=1))
        written.append(dst)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True)
    ap.add_argument("--clips", required=True)
    ap.add_argument("--models", default="solarwm,sana")
    ap.add_argument("--paths", choices=("t13", "t12"), default="t13")
    ap.add_argument("--pictures", type=Path, default=PICTURES)
    ap.add_argument("--out", type=Path, default=ROOT / "data/t13/inputs")
    args = ap.parse_args(argv)
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    written = write_inputs(args.set, _parse_clips(args.clips), models, args.paths,
                           args.out, args.pictures)
    for d in written:
        print(d)
    print(f"wrote {len(written)} clip folders under {args.out / args.set}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
