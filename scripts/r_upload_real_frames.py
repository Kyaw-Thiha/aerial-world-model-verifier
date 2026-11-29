"""Upload the TII development flights' frames and the real clip job list to awmv-r-data."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import modal

ROOT = Path(__file__).resolve().parents[1]
DEV = ["flight-01a-ellipse", "flight-04a-ellipse", "flight-13a-trackRATM",
       "flight-01p-ellipse", "flight-07p-lemniscate", "flight-16p-trackRATM"]
src = ROOT / "data/g03_frames"
p3a = ROOT / "data/processed/p3a/p3a_v1"
trackd = ROOT / "data/processed/track_d/clips"

vol = modal.Volume.from_name("awmv-r-data", create_if_missing=True)
jobs = []
for f in DEV:
    pos = np.load(p3a / f"{f}.npz")["pos"]
    for cdir in sorted((trackd / f).iterdir()):
        if not cdir.is_dir():
            continue
        c = np.load(cdir / "verdict_clip.npz")["pos"]
        k0 = int(np.argmin(np.linalg.norm(pos - c[0], axis=1)))
        jobs.append([cdir.name, f"{f}:{k0}:{len(c)}"])
print(len(jobs), "real clip jobs")
with vol.batch_upload() as b:
    for f in DEV:
        for p in sorted((src / f).glob("*.jpg")):
            b.put_file(p, f"/r/real_frames/{f}/{p.name}")
tmp = Path("/tmp/r_real_jobs.json"); tmp.write_text(json.dumps(jobs))
with vol.batch_upload() as b:
    b.put_file(tmp, "/r/real_jobs.json")
vol.commit()
print("uploaded")
