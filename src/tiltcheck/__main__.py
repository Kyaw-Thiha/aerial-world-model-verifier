"""Command line entry: python -m src.tiltcheck VIDEO --path PATH.csv ..."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

from src.tiltcheck.calibrate import calibrate_folder
from src.tiltcheck.check import Refusal, run_check


def _clean(obj):
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        x = float(obj)
        return x if math.isfinite(x) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return _clean(obj.tolist())
    return obj


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        prog="python -m src.tiltcheck",
        description="Check whether a drone video shows the tilt its commanded path requires.")
    ap.add_argument("video", nargs="?", help="video file to check")
    ap.add_argument("--path", help="commanded path csv (columns t, x, y, z, heading_deg; "
                                   "optional fov_deg column)")
    ap.add_argument("--fov", type=float,
                    help="horizontal field of view in degrees; wins over a path fov_deg column")
    ap.add_argument("--model", help="known model name (solarwm, sana) for the gain check, "
                                    "or name for --calibrate")
    ap.add_argument("--limits", dest="limits_file", help="limits yaml file to use")
    ap.add_argument("--readings", action="append", metavar="FOLDER|FILE",
                    help="saved readings folder or file: the reader json, plus the DPVO npz "
                         "for the gain check; repeat for both files")
    ap.add_argument("--reader", choices=["default", "camera"], default="default",
                    help="camera: tilt from camera motion, no GPU, no pass or fail")
    ap.add_argument("--start-roll", type=float, help="camera reader: roll at the first frame, deg, right wing down +")
    ap.add_argument("--start-pitch", type=float, help="camera reader: pitch at the first frame, deg, nose down +")
    ap.add_argument("--start-level", action="store_true", help="camera reader: the drone starts level")
    ap.add_argument("--camera-pitch", type=float,
                    help="camera reader: mounting angle, deg, 0 straight ahead, negative looks down")
    ap.add_argument("--out", help="output json (check) or yaml (calibrate)")
    ap.add_argument("--calibrate", metavar="FOLDER",
                    help="fit limits for a new model from one subfolder per correct clip")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.calibrate is not None:
            res = calibrate_folder(args.calibrate, args.model or "", args.fov, args.out)
            print(f"wrote {res['path']} from {res['n_clips']} clips "
                  f"(centre {res['centre']:.3f}, width {res['width']:.3f}); "
                  f"{res['n_skipped']} clips skipped")
            for s in res["skipped"]:
                print(f"skipped {s['clip']}: {s['reason']}")
            if res["warning"]:
                print("warning: " + res["warning"])
            return 0
        if args.reader == "camera":
            from src.tiltcheck.camera_reader import run_camera
            result = run_camera(args.video, args.path, args.fov, args.start_roll,
                                args.start_pitch, args.start_level, args.camera_pitch)
        else:
            result = run_check(
                video=args.video, path_csv=args.path, fov=args.fov, model=args.model,
            limits_file=args.limits_file, readings_values=args.readings)
    except Refusal as e:
        print(f"cannot check: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # keep an unexpected failure a polite refusal, not a traceback
        print(f"cannot check: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    video = Path(args.video)
    out = Path(args.out) if args.out else video.parent / f"{video.stem}_tiltcheck.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(_clean(result), indent=1))
    print(result["sentence"])
    for line in (result.get("diagnosis") or {}).get("lines") or []:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
