"""T15 test B failed: a picture of each of the worst 5 clips. White: hand mark. Red/green: roll read by
the old and the camera reader, drawn as a horizon through the mark's middle. Explanation only."""
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from experiments.t13_score import R_CB, reader_leans
from experiments.t15_testB import mark_bank
from src.depicted.camera_tilt import load_frames, rotations, up_series
from src.verdict.lean import depicted_lean_from_gravity

key = json.loads(Path("results/t15/testB_key.json").read_text())
rows = json.loads(Path("results/t15/testB.json").read_text())["clips"]
marks = {(r["clip"], int(r["frame"])): r for r in csv.DictReader(open("results/t15/marks_pass1.csv"))}
bad = sorted((r for r in rows if np.isfinite(r["hand_gain"])),
             key=lambda r: -abs(r["read_gain"] - r["hand_gain"]))[:5]
out = Path("results/t15/testB_worst")
out.mkdir(exist_ok=True)
for r in bad:
    c = key[r["id"]]
    frames = load_frames(c["video"])
    h, w = frames.shape[1:3]
    R, _ = rotations(frames, c["f_px"], w / 2, h / 2)
    leans = [reader_leans(c["reading"])["whole"],
             depicted_lean_from_gravity(up_series(R, (0, -1, 0)), R_CB)]
    roll = [np.degrees(-np.arcsin(x[:, 1])) for x in leans]
    usable = [(k, mark_bank(marks[r["id"], k])) for k in range(8)]
    k, hand = max(((k, m) for k, m in usable if np.isfinite(m)),
                  key=lambda km: abs(roll[1][c["frames"][km[0]]] - km[1]))
    i, m = c["frames"][k], marks[r["id"], k]
    im = Image.fromarray(frames[i].copy())
    d = ImageDraw.Draw(im)
    x1, y1, x2, y2 = (float(m[n]) for n in ("x1", "y1", "x2", "y2"))
    d.line([(x1, y1), (x2, y2)], fill="white", width=3)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    for colour, series in zip(("red", "lime"), roll):
        slope = np.tan(np.radians(series[i]))
        d.line([(cx - 350, cy + 350 * slope), (cx + 350, cy - 350 * slope)], fill=colour, width=2)
    d.text((8, 8), f"{r['model']} {r['clip']} frame {i}: hand {hand:.1f}, old {roll[0][i]:.1f}, "
                   f"camera {roll[1][i]:.1f}, required "
                   f"{np.degrees(-np.arcsin(np.nan_to_num(np.array(c['required'])[i, 1]))):.1f} deg",
           fill="yellow")
    im.save(out / f"{r['model']}__{r['tag']}__{r['clip']}.jpg", quality=85)
    print(r["id"], r["model"], r["clip"], i, round(hand, 1), round(roll[0][i], 1), round(roll[1][i], 1))
