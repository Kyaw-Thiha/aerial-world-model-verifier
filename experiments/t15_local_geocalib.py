"""T15 step 5: read 3 saved clips with GeoCalib on the laptop GPU and compare with the night-4 readings."""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from geocalib import GeoCalib

CLIPS = ["nm8__q03__correct", "ng1__q01__correct", "ns1__q07__correct"]
gc = GeoCalib(weights="pinhole").to("cuda")
out = []
for cid in CLIPS:
    cap = cv2.VideoCapture(f"data/t14/clips/solarwm/t14A/{cid}/clip.mp4")
    frames = []
    while (got := cap.read())[0]:
        frames.append(got[1])
    saved = np.array(json.loads(Path(
        f"results/t14/read/testA/solarwm__t14A__{cid}__orig.json").read_text())["whole"])
    h, w = frames[0].shape[:2]
    prior = torch.tensor(432.0 * 224 / min(h, w), device="cuda")
    torch.cuda.reset_peak_memory_stats()
    t0, got_g = time.time(), []
    for fr in frames:
        im = cv2.resize(fr, (round(w * 224 / h), 224), interpolation=cv2.INTER_AREA)
        feed = torch.from_numpy(cv2.cvtColor(im, cv2.COLOR_BGR2RGB)).permute(2, 0, 1).float().to("cuda") / 255
        torch.manual_seed(0)
        with torch.no_grad():
            res = gc.calibrate(feed, camera_model="pinhole", priors={"focal": prior})
        got_g.append(res["gravity"].vec3d.cpu().numpy().ravel())
    d = np.degrees(np.arccos(np.clip((np.array(got_g) * saved).sum(1), -1, 1)))
    out.append(dict(clip=cid, frames=len(frames), seconds=time.time() - t0,
                    peak_gpu_mb=torch.cuda.max_memory_allocated() / 2**20,
                    median_diff_deg=float(np.median(d)), max_diff_deg=float(d.max())))
    print(out[-1], flush=True)
Path("results/t15/local_geocalib.json").write_text(json.dumps(out, indent=1))
