"""T15: the "started on time" note on test B's clips (a note only, no score)."""
import json
from pathlib import Path

import numpy as np

from src.depicted.camera_tilt import START_LIMIT, START_MIN_PX, load_frames, start_ratio

key = json.loads(Path("results/t15/testB_key.json").read_text())
out = []
for c in key.values():
    if c["repeat_of"]:
        continue
    night = c["video"].split("/")[1]
    yaw = np.load(f"results/{night}/paths.npz")[c["clip"].split("__")[0] + "__yaw"]
    ratio, expected = start_ratio(load_frames(c["video"]), yaw, c["f_px"], 16.0)
    judged = expected >= START_MIN_PX
    out.append(dict(model=c["model"], tag=c["tag"], clip=c["clip"], ratio=ratio, expected_px=expected,
                    starts_late=bool(judged and ratio < START_LIMIT), judged=bool(judged)))
Path("results/t15/testB_start.json").write_text(json.dumps(out, indent=1))
for m in ("solarwm", "sana"):
    sub = [r for r in out if r["model"] == m]
    print(m, "judged", sum(r["judged"] for r in sub), "late",
          [(r["tag"], r["clip"], round(r["ratio"], 2)) for r in sub if r["starts_late"]])
