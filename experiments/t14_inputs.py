"""T14 model inputs: one folder per (set, model, clip) with picture, poses and prompt."""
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
LEVEL_SHIFT = {"gentle": 0, "medium": 3, "steep": 6}
LEVEL_PREFIX = {"gentle": "ng", "medium": "nm", "steep": "ns"}
PICTURES = ROOT / "configs/t14_pictures.yaml"
PATHS_T14 = ROOT / "results/t14/paths.npz"
SUMMARY_T14 = ROOT / "results/t14/paths_summary.json"
MIRRORED_MIN_ROLL_DEG = 5.0


def load_pictures(path: Path = PICTURES) -> dict[str, dict]:
    data = yaml.safe_load(Path(path).read_text())
    return {p["id"]: p for p in data["pictures"]}


def load_paths(which: str = "t14") -> tuple[dict[str, dict[str, np.ndarray]], dict[str, dict]]:
    """Arrays and summary rows by path name."""
    if which != "t14":
        raise ValueError(f"unknown path set {which!r}")
    npz = np.load(PATHS_T14)
    rows = {r["path"]: r for r in json.loads(SUMMARY_T14.read_text())}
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
    """Assign 24 paths to 8 pictures: one of each level per picture, never twice in a level."""
    if test_picture_ids is None:
        test_picture_ids = sorted(load_pictures())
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


def test_b_paths(rows: list[dict] | dict[str, dict]) -> list[str]:
    """Eight B paths: 4 medium and 4 steep with roll peak at least 5 deg.

    Within each group keep mirrored-eligible paths (roll peak at least 5 deg), sort by
    peak_tilt_req_deg and take 4 evenly spaced positions. Gentle paths are never used.
    """
    if isinstance(rows, dict):
        rows = list(rows.values())
    chosen = []
    for level in ("medium", "steep"):
        group = sorted((r for r in rows if r["level"] == level
                        and float(r["peak_required_roll_deg"]) >= MIRRORED_MIN_ROLL_DEG),
                       key=lambda r: (float(r["peak_tilt_req_deg"]), r["path"]))
        if not group:
            continue
        ix = np.unique(np.round(np.linspace(0, len(group) - 1, min(4, len(group)))).astype(int))
        chosen.extend(group[i]["path"] for i in ix)
    return sorted(chosen)


def test_b_clips(rows: list[dict] | dict[str, dict],
                 pictures: dict[str, dict] | None = None) -> list[tuple[str, str, str]]:
    """B clips: none for all chosen paths, mirrored only when peak roll is at least 5 deg."""
    if isinstance(rows, dict):
        row_map = rows
        row_list = list(rows.values())
    else:
        row_list = rows
        row_map = {r["path"]: r for r in rows}
    if pictures is None:
        pictures = load_pictures()
    picture = {r["path"]: r["picture"] for r in test_plan(sorted(pictures))}
    clips = []
    for path in test_b_paths(row_list):
        clips.append((path, picture[path], "none"))
        roll_peak = float(row_map[path]["peak_required_roll_deg"])
        if roll_peak >= MIRRORED_MIN_ROLL_DEG:
            clips.append((path, picture[path], "mirrored"))
    return clips


def test_a_clips(pictures: dict[str, dict] | None = None) -> list[tuple[str, str, str]]:
    if pictures is None:
        pictures = load_pictures()
    return [(r["path"], r["picture"], "correct")
            for r in test_plan(sorted(pictures))]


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
                 paths: str = "t14", out_root: Path = ROOT / "data/t14/inputs",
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
    ap.add_argument("--paths", choices=("t14",), default="t14")
    ap.add_argument("--pictures", type=Path, default=PICTURES)
    ap.add_argument("--out", type=Path, default=ROOT / "data/t14/inputs")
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
