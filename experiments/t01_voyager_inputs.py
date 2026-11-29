"""T01e: the three hover-start inputs for the Voyager smoke test.

Voyager's native conditioning is a per-frame OpenCV world-to-camera trajectory plus one reference
image and its monocular depth; the release's ``data_engine/create_input.py`` renders the
conditioning cache from a camera list.  This script produces the camera list for three T01 paths
on Voyager's own time base (49 frames at 24 fps, the release's default clip), so the smoke test
feeds the model the *same family at the same peak* as the T01 set, on Voyager's native grid —
exactly the per-model instantiation X01 used.

    pixi run python experiments/t01_voyager_inputs.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import t01_paths as t  # noqa: E402
import x01_common_paths as x01  # noqa: E402

FRAMES = 49
FPS = 24.0
DT = 1.0 / FPS
REST_S = 0.6
V0 = 1.0
PATHS = [("arc_20", "arc", 20.0), ("arc_10", "arc", 10.0), ("hover_00", "hover", 0.0)]
SIZE = (1280, 720)          # the release resizes every input to 720p before rendering


def main() -> int:
    out = ROOT / "data/t01/voyager"
    out.mkdir(parents=True, exist_ok=True)
    scene = x01.SCENES["S1"]
    src = ROOT / "data/raw/anwm_frames" / scene / sorted(
        (ROOT / "data/raw/anwm_frames" / scene).glob("*.jpg"),
        key=lambda p: int(p.stem))[0].name
    im = Image.open(src).convert("RGB").resize(SIZE, Image.BICUBIC)
    span = (FRAMES - 1) * DT
    rows = []
    for name, family, peak in PATHS:
        if family == "hover":
            r = t._finish(family, 0.0, FRAMES, DT, REST_S, span, V0, 0.0)
        else:
            r = t.instantiate(family, peak, FRAMES, DT, REST_S, span, V0)
        poses = x01.c2w_positions(r["pos"], r["yaw"], r["roll"], r["pitch"])
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        im.save(d / "image.png")
        np.save(d / "c2w.npy", poses.astype(np.float32))
        (d / "prompt.txt").write_text(t.PROMPT)
        info = t.summarise(name, family, peak, r, REST_S, span, DT, peak)
        info["frames"] = FRAMES
        info["fps"] = FPS
        info["v0_ms"] = V0
        rows.append(info)
        print(f"{name:9s} peak tilt {info['peak_tilt_deg']:6.2f} bank "
              f"{info['achieved_peak_bank_deg']:6.2f} pitch {info['achieved_peak_pitch_deg']:6.2f} "
              f"rate {info['peak_tilt_rate_deg_s']:6.1f} hover {info['hover']['pass']}")
    (out / "summary.json").write_text(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
