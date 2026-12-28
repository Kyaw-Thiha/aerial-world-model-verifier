import csv, json, numpy as np
from src.depicted.camera_tilt import *
from src.verdict.lean import depicted_lean_from_gravity, lean_to_roll_pitch
from experiments.t13_score import reader_leans, camera_lean, R_CB
from scipy.ndimage import gaussian_filter1d
marks=list(csv.DictReader(open('results/t15/kit/horizon_marks_12_long_turns.csv')))
clips={}
for r in marks: clips.setdefault((r['path'],r['seed']),[]).append(r)
def fill(a):
    a=np.array(a,float); i=np.arange(len(a))
    for c in range(2):
        ok=np.isfinite(a[:,c]); a[:,c]=np.interp(i,i[ok],a[ok,c])
    return a
rows=[]
import glob
for (p,seed),ms in clips.items():
    job='testA' if seed=='42' else 'testA43'
    d=glob.glob(f'data/t14/clips/solarwm/t14A{"" if seed=="42" else "43"}/{p}__*__correct'); assert len(d)==1,(p,seed,d)
    cid=d[0].split('/')[-1]; tag=d[0].split('/')[-2]
    name=f'solarwm__{tag}__{cid}__zero_0'
    rd=reader_leans(f'results/t14/read/{job}/{name}.json')['whole']
    cam=camera_lean(f'data/t14/motion/{job}/{name}.npz')
    mp4=glob.glob(d[0]+'/*.mp4')[0]
    fr=load_frames(mp4)
    R,_=rotations(fr,432*fr.shape[2]/864,fr.shape[2]/2,fr.shape[1]/2)
    new=depicted_lean_from_gravity(up_series(R,(0,-1,0)),R_CB)
    n=min(len(rd),len(cam),len(new)); rd,cam,new=fill(rd[:n]),fill(cam[:n]),new[:n]
    s={'reader':rd,'s3':cam+gaussian_filter1d(rd-cam,sigma=16,axis=0,mode='reflect'),'dpvo':cam,'camera':new,
       'mean_reader_dpvo':(rd+cam)/2,'mean_reader_camera':(rd+new)/2}
    roll={k:np.degrees(lean_to_roll_pitch(v)[0]) for k,v in s.items()}
    for m in ms:
        i=min(int(round(float(m['time_s'])*16)),n-1)
        rows.append(dict(path=p,seed=seed,frame=i,required=float(m['required_bank_deg']),mark=float(m['shown_bank_deg']),**{k:float(v[i]) for k,v in roll.items()}))
keys=['reader','s3','dpvo','camera','mean_reader_dpvo','mean_reader_camera']
q=np.array([[r['mark'],r['required']]+[r[k] for k in keys] for r in rows])
print(len(rows))
res={}
for j,k in enumerate(keys):
    for sign in (1,-1):
        e=np.abs(sign*q[:,2+j]-q[:,0]); res.setdefault(k,[]).append((int((e<=2).sum()),float(np.median(e))))
    print(k,res[k])
w=csv.DictWriter(open('results/t15/choice_generated_frames.csv','x'),rows[0].keys());w.writeheader();w.writerows(rows)
