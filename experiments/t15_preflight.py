import csv, json, numpy as np, sys
from pathlib import Path
from src.depicted.camera_tilt import *
from src.verdict.lean import depicted_lean_from_gravity
from experiments.t3_common import score
from experiments.t13_real import load_windows, tilt_from_lean
meta, W = load_windows('data/t14/real/windows.json','data/t14/real/windows.npz')
ref={r['window']:r for r in csv.DictReader(open('results/t15/kit/camera_motion_real_flights.csv'))}
out=[]
for w in W:
    fr=load_frames(f"data/t14/real/clips/{w['id']}.mp4")
    h,wd=fr.shape[1:3]
    pm=json.load(open(f"data/uzh/{w['seq']}/meta.json"))['intrinsics_pinhole']
    R,_=rotations(fr,pm['fx'],pm['cx'],pm['cy'])
    lean=depicted_lean_from_gravity(up_series(R,w['up_cam_start']),w['R_cb'])
    s=score(w['lean_req'],lean,w['tilt_req'])
    ang=lambda l: np.c_[l, np.sqrt(np.clip(1-(l**2).sum(1),0,1))]
    err=float(angle_deg(ang(lean),ang(w['truth_lean'])).max())
    med=float(np.median(angle_deg(ang(lean),ang(w['truth_lean']))))
    r=ref[w['id']]
    out.append(dict(window=w['id'],tilt_gain=float(s['gain']),bank_gain=float(s['roll_gain']),err_med=med,err_max=err,
        ref_err=float(r['tilt_error_camera_deg']),ref_tg=float(r['tilt_gain_camera']),ref_bg=r['bank_gain_camera'],shape=[h,wd]))
    print(out[-1], flush=True)
json.dump(out,open('results/t15/preflight_reproduce.json','w'),indent=1)
