"""Write re-tilted versions of one finished clip for the requested levels.

Example:
    pixi run -e gpu python experiments/t13_retilt.py \\
        --clip data/t12/clips/solarwm/t12f_own_s42/s_20__S1/clip.mp4 \\
        --paths results/t12/paths.npz --path solarwm__s_20 --f-px 432 \\
        --levels zero_0,little_2,little_5,much_10 --out results/t13/retilt/s_20__S1
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.depicted.retilt import (error_deg, retilt_frames, retilt_maps, safe_crop,
                                 target_lean)  # noqa: E402

DEFAULT_LEVELS = ("zero_0,little_1,little_2,little_3,little_5,little_7.5,little_10,"
                  "much_1,much_2,much_3,much_5,much_7.5,much_10")


def _load_clip(path: Path):
    import cv2

    if path.is_file():
        source = path
    elif (path / "frames").is_dir():
        source = path / "frames"
    elif (path / "clip.mp4").is_file():
        source = path / "clip.mp4"
    elif path.is_dir():
        source = path
    else:
        raise SystemExit(f"clip not found: {path}")

    if source.is_dir():
        exts = {".png", ".jpg", ".jpeg"}
        files = sorted(p for p in source.iterdir() if p.suffix.lower() in exts)
        if not files:
            raise SystemExit(f"no frames found in {source}")
        frames = []
        for p in files:
            img = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
            if img is None:
                raise SystemExit(f"cannot read frame {p}")
            frames.append(img)
        return np.stack(frames)

    cap = cv2.VideoCapture(str(source))
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    cap.release()
    if not frames:
        raise SystemExit(f"could not decode {source}")
    return np.stack(frames)


def _lean_key(npz, path: str) -> str:
    keys = set(npz.keys())
    direct = f"{path}__lean_req"
    if direct in keys:
        return direct
    prefixed = f"solarwm__{path}__lean_req"
    if prefixed in keys:
        return prefixed
    matches = [k for k in sorted(keys)
               if k.endswith(f"__{path}__lean_req") or k == direct]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise SystemExit(f"no lean key for --path {path!r} in {sorted(keys)[:4]} ...")
    raise SystemExit(f"--path {path!r} matches several keys: {matches}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--clip", required=True, help="mp4 file, frame folder, or clip folder")
    ap.add_argument("--paths", required=True, help="npz with lean_req series")
    ap.add_argument("--path", required=True, help="path name or full key prefix")
    ap.add_argument("--f-px", type=float, required=True, help="focal length in full-frame px")
    ap.add_argument("--levels", default=DEFAULT_LEVELS, help="comma-separated level names")
    ap.add_argument("--out", required=True, help="output folder (must not exist)")
    args = ap.parse_args(argv)

    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"output folder already exists: {out}")
    out.mkdir(parents=True, exist_ok=False)

    with np.load(args.paths) as npz:
        key = _lean_key(npz, args.path)
        lean_req = np.asarray(npz[key], dtype=np.float64)
    # T12 path edges carry NaN outside the smoothing mask; treat them as level.
    lean_req = np.where(np.isfinite(lean_req), lean_req, 0.0)

    frames = _load_clip(Path(args.clip))
    n, h, w = frames.shape[:3]
    if n != len(lean_req):
        raise SystemExit(f"clip has {n} frames but {key} has {len(lean_req)} samples")

    crop = safe_crop(w, h, args.f_px)
    x0, y0, x1, y1 = crop
    levels = [lv.strip() for lv in args.levels.split(",") if lv.strip()]
    peak_deg = float(np.degrees(np.arcsin(
        np.hypot(lean_req[:, 0], lean_req[:, 1]).max())))

    info = {
        "clip": str(Path(args.clip).resolve()),
        "path_key": key,
        "f_px": float(args.f_px),
        "frame_width": int(w),
        "frame_height": int(h),
        "crop": [int(x0), int(y0), int(x1), int(y1)],
        "peak_required_tilt_deg": peak_deg,
        "levels": {},
    }
    frames_root = out / "frames"
    frames_root.mkdir()
    import cv2

    for level in levels:
        try:
            target = target_lean(lean_req, level)
        except ValueError as exc:
            # little_E beyond the required peak leaves that cell empty.
            info["levels"][level] = {"skipped": str(exc)}
            print(f"{level}: skipped ({exc})")
            continue

        err = error_deg(lean_req, target)
        entry = {
            "true_error_deg": [round(float(v), 5) for v in err],
            "peak_error_deg": round(float(err.max()), 5),
            "mean_error_deg": round(float(err.mean()), 5),
        }
        level_dir = frames_root / level
        level_dir.mkdir(parents=True)

        if level == "orig":
            written = frames
        else:
            M = retilt_maps(lean_req, level)
            written = retilt_frames(frames, M, args.f_px, crop)
        entry["frames_dir"] = str(level_dir.relative_to(out))
        entry["shape"] = list(written.shape[1:])
        for i, frame in enumerate(written):
            path = level_dir / f"{i:03d}.png"
            if not cv2.imwrite(str(path), frame):
                raise SystemExit(f"failed to write {path}")
        info["levels"][level] = entry
        print(f"{level}: {written.shape[1:]} peak_error={entry['peak_error_deg']}")

    (out / "retilt.json").write_text(json.dumps(info, indent=2) + "\n")
    print(f"wrote {out / 'retilt.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
