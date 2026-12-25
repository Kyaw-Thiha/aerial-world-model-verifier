"""Track R, R02: the pose-adherence baseline (B1), as published.

Definitions fixed in ``configs/r01_baselines_prereg.yaml``:

* align the estimated camera centres to the commanded centres with Sim(3) Umeyama;
* AUC@30/AUC@15 over min(RRA, RTA) relative to frame 0 (Captain Safari arXiv:2511.22815 Sec. 5.2,
  citing EvoWorld arXiv:2510.01183 App. A.7);
* rotation-only and translation-only AUCs as decompositions, ATE, and the cosine similarity of
  the flattened relative camera pose.

Population: the 200 simulated development clips, the TII development flights' clips, and (once
``remote/r_dpvo.py`` has run) the X01 generated clips.  No held-out clip is read.

    PYTHONPATH=. pixi run python experiments/r02_pose_adherence.py --which sim
    PYTHONPATH=. pixi run python experiments/r02_pose_adherence.py --which real
    PYTHONPATH=. pixi run python experiments/r02_pose_adherence.py --which gen
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/r"

MANIFEST = ROOT / "results/i02/manifest.csv"
N05_CLIPS = ROOT / "results/n05/clips.csv"
GT = ROOT / "data/n05/gt"
SIM_POSES = ROOT / "data/n05/poses/sim200/scale1"

REAL = ROOT / "data/processed/track_d/clips"
P3A = ROOT / "data/processed/p3a/p3a_v1"
TII_DPVO = ROOT / "data/raw/dpvo"
DEV_FLIGHTS = ["flight-01a-ellipse", "flight-04a-ellipse", "flight-13a-trackRATM",
               "flight-01p-ellipse", "flight-07p-lemniscate", "flight-16p-trackRATM"]

X01_PATHS = ROOT / "results/x01/paths.npz"
GEN_POSES = ROOT / "data/r/r_volume/poses/gen2"  # pulled from awmv-r-data:/r/poses/gen2
GEN_CLIPS = ROOT / "data/r/x01_clips"         # pulled from awmv-x-results:/x01


# ------------------------------------------------------------------ geometry
def umeyama(src: np.ndarray, dst: np.ndarray, with_scale: bool = True):
    """Least-squares similarity transform mapping src -> dst (Umeyama 1991)."""
    src = np.asarray(src, float)
    dst = np.asarray(dst, float)
    mu_s, mu_d = src.mean(0), dst.mean(0)
    xs, xd = src - mu_s, dst - mu_d
    cov = (xd.T @ xs) / len(src)
    u, d, vt = np.linalg.svd(cov)
    s = np.eye(3)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        s[-1, -1] = -1.0
    R = u @ s @ vt
    var_s = float((xs ** 2).sum() / len(src))
    scale = float(np.trace(np.diag(d) @ s) / var_s) if with_scale and var_s > 0 else 1.0
    t = mu_d - scale * (R @ mu_s)
    return R, t, scale


def angle_deg(Ra: np.ndarray, Rb: np.ndarray) -> np.ndarray:
    """Angle between rotation matrices (broadcast over leading axes)."""
    tr = np.trace(np.transpose(Ra, (*range(Ra.ndim - 2), -1, -2)) @ Rb
                  if Ra.ndim > 2 else Ra.T @ Rb, axis1=-2, axis2=-1)
    return np.degrees(np.arccos(np.clip((tr - 1.0) / 2.0, -1.0, 1.0)))


def rel_rot(R: np.ndarray) -> np.ndarray:
    R0 = R[0]
    return np.transpose(R0)[None] @ R


def auc(err: np.ndarray, theta: float) -> float:
    """Area under the accuracy-threshold curve over [0, theta], normalised to [0, 1]."""
    e = np.asarray(err, float)
    e = e[np.isfinite(e)]
    if len(e) == 0:
        return float("nan")
    grid = np.linspace(0.0, theta, 301)
    acc = np.array([np.mean(e <= g) for g in grid])
    return float(np.trapezoid(acc, grid) / theta)


def pose_metrics(c_est: np.ndarray, c_cmd: np.ndarray,
                 R_est: np.ndarray, R_cmd: np.ndarray) -> dict:
    """Every B1 score for one clip."""
    n = min(len(c_est), len(c_cmd), len(R_est), len(R_cmd))
    c_est, c_cmd = np.asarray(c_est[:n], float), np.asarray(c_cmd[:n], float)
    R_est, R_cmd = np.asarray(R_est[:n], float), np.asarray(R_cmd[:n], float)
    ok = (np.isfinite(c_est).all(1) & np.isfinite(c_cmd).all(1)
          & np.isfinite(R_est).all((1, 2)) & np.isfinite(R_cmd).all((1, 2)))
    if ok.sum() < 8:
        return {"n": int(ok.sum()), "error": "too_few_frames"}
    try:
        Rr, t, s = umeyama(c_est[ok], c_cmd[ok], with_scale=True)
    except np.linalg.LinAlgError:
        return {"n": int(ok.sum()), "error": "umeyama_failed"}
    aligned = (s * (Rr @ c_est[ok].T).T) + t
    err = aligned - c_cmd[ok]
    ate = float(np.sqrt(np.mean((err ** 2).sum(1))))
    path_len = float(np.sum(np.linalg.norm(np.diff(c_cmd[ok], axis=0), axis=1)))
    extent = float(np.max(np.linalg.norm(c_cmd[ok] - c_cmd[ok][0], axis=1)))
    # relative errors against frame 0 (EvoWorld A.7)
    dep = aligned - aligned[0]
    dc = c_cmd[ok] - c_cmd[ok][0]
    rt = np.degrees(np.arccos(np.clip(
        (dep * dc).sum(1) / np.maximum(np.linalg.norm(dep, axis=1)
                                       * np.linalg.norm(dc, axis=1), 1e-12), -1.0, 1.0)))
    Re, Rc = rel_rot(R_est[ok]), rel_rot(R_cmd[ok])
    # remove the estimator's unknown world gauge on rotations (the rotation analogue of the
    # Sim(3) translation alignment): A = argmin_A sum_k ||A Rc_k - Re_k||_F
    H = np.einsum("kij,klj->il", Re, Rc)
    u, _, vt = np.linalg.svd(H)
    D = np.eye(3)
    D[-1, -1] = np.sign(np.linalg.det(u @ vt))
    A = u @ D @ vt
    rr = angle_deg(Re, A[None] @ Rc)
    if extent < 0.05 * max(path_len, 1e-9) or path_len < 1e-6:
        rt = np.full_like(rt, np.nan)          # no translation direction to test
    both = np.where(np.isfinite(rt), np.minimum(rr, rt), rr)
    # cosine similarity of the flattened relative pose [R|t] (3x4)
    def flat(Rs, ts):
        out = np.zeros((len(Rs), 12))
        out[:, :9] = Rs.reshape(len(Rs), 9)
        out[:, 9:] = ts if ts is not None else 0.0
        return out
    fe, fc = flat(Re, dep), flat(A[None] @ Rc, dc)
    cos = (fe * fc).sum(1) / np.maximum(np.linalg.norm(fe, axis=1)
                                        * np.linalg.norm(fc, axis=1), 1e-12)
    return {"n": int(ok.sum()), "ate_m": ate,
            "ate_norm": ate / path_len if path_len > 1e-6 else np.nan,
            "scale": s, "path_len_m": path_len,
            "auc30": auc(both, 30.0), "auc15": auc(both, 15.0),
            "auc30_rot": auc(rr, 30.0), "auc30_trans": auc(rt, 30.0),
            "rot_med_deg": float(np.nanmedian(rr)), "rot_mean_deg": float(np.nanmean(rr)),
            "trans_med_deg": float(np.nanmedian(rt)) if np.isfinite(rt).any() else np.nan,
            "cos_sim": float(np.nanmedian(cos)), "error": ""}


# ------------------------------------------------------------------ sim
def run_sim():
    man = {r["clip_id"]: r for r in csv.DictReader(open(MANIFEST))}
    mounts = {r["clip_id"]: r for r in csv.DictReader(open(N05_CLIPS))}
    rows = []
    for cid in sorted(c for c, r in man.items() if r["split"] == "dev"):
        gt = np.load(GT / f"{cid}.npz")
        tg = np.asarray(gt["t"], float)
        pos = np.asarray(gt["pos"], float)
        R_bw = np.asarray(gt["R_bw"], float)          # camera->world in this gt (checked)
        d = np.load(SIM_POSES / f"{cid}.npz")
        c2w = np.asarray(d["c2w"], float)
        n = min(len(c2w), 1)  # placeholder to keep the linter honest
        m = len(c2w)
        t = np.arange(m) / 30.0
        c_cmd = np.column_stack([np.interp(t, tg, pos[:, k]) for k in range(3)])
        idx = np.clip((t * 30.0).round().astype(int), 0, len(R_bw) - 1)
        ref = man[cid]
        rec = pose_metrics(c2w[:, :3, 3], c_cmd, c2w[:, :3, :3], R_bw[idx])
        rec.update({"population": "sim", "clip_id": cid, "family": ref["family"],
                    "seed": ref["scene_seed"], "mount": mounts[cid]["mount"],
                    "condition": mounts[cid]["condition"],
                    "defect_family": ref["defect_family"],
                    "interval_fraction": mounts[cid]["interval_fraction"]})
        rows.append(rec)
    write_csv(OUT / "pose_sim.csv", rows)
    print(f"sim: {len(rows)} clips, errors "
          f"{sum(1 for r in rows if r.get('error'))}")


def run_sim_oracle():
    """B1 with a perfect estimator: the rendered camera attitude and position are the estimate.

    This is the ceiling of the baseline, not a deployment result: it answers whether the
    published AUC@30 = AUC(min(RRA, RTA)) aggregation can see an attitude defect when the
    estimator makes no error at all.
    """
    man = {r["clip_id"]: r for r in csv.DictReader(open(MANIFEST))}
    mounts = {r["clip_id"]: r for r in csv.DictReader(open(N05_CLIPS))}
    rows = []
    for cid in sorted(c for c, r in man.items() if r["split"] == "dev"):
        gt = np.load(GT / f"{cid}.npz")
        tg = np.asarray(gt["t"], float)
        pos = np.asarray(gt["pos"], float)
        R_rend = np.asarray(gt["R_bw_cam"], float)     # rendered camera->world
        R_cmd = np.asarray(gt["R_bw"], float)          # commanded camera->world
        m = int(round(tg[-1] * 30.0)) + 1
        t = np.arange(m) / 30.0
        c = np.column_stack([np.interp(t, tg, pos[:, k]) for k in range(3)])
        idx = np.clip((t * 30.0).round().astype(int), 0, len(R_cmd) - 1)
        rec = pose_metrics(c, c, R_rend[idx], R_cmd[idx])
        ref = man[cid]
        rec.update({"population": "sim_oracle", "clip_id": cid, "family": ref["family"],
                    "seed": ref["scene_seed"], "mount": mounts[cid]["mount"],
                    "condition": mounts[cid]["condition"],
                    "defect_family": ref["defect_family"],
                    "interval_fraction": mounts[cid]["interval_fraction"]})
        rows.append(rec)
    write_csv(OUT / "pose_sim_oracle.csv", rows)
    print(f"sim_oracle: {len(rows)} clips")


# ------------------------------------------------------------------ real
def run_real():
    import yaml  # noqa: F401  (kept local; no config read needed)
    from src.perception.frames import camera_to_body_pitched

    # Only the unedited clip has a cached estimate.  The edited TII clips were rendered from
    # edited frames and were never re-tracked, so edit detection on TII is reported as NOT
    # COMPUTABLE with the cached estimator (amendment r01_amend1, committed before scoring).
    conds = ["real"]
    rows = []
    for f in DEV_FLIGHTS:
        spec = np.load(P3A / f"{f}.npz", allow_pickle=False)
        pos = np.asarray(spec["pos"], float)
        from scipy.spatial.transform import Rotation
        R_cam = Rotation.from_quat(np.asarray(spec["quat"], float)).as_matrix()
        uptilt = float(spec["uptilt_deg"])
        R_cb = camera_to_body_pitched(np.deg2rad(uptilt))
        # commanded camera rotation: body attitude composed with the recorded mount
        R_cmd = R_cam @ np.transpose(R_cb)
        d = np.load(TII_DPVO / f"{f}_stride10_fov100_s0.5/poses.npz")
        poses = np.asarray(d["poses"], float)
        c_est = poses[:, :3]
        from scipy.spatial.transform import Rotation as Rot2
        R_est = Rot2.from_quat(poses[:, 3:7] / np.linalg.norm(poses[:, 3:7], axis=1,
                                                             keepdims=True)).as_matrix()
        for cdir in sorted((REAL / f).iterdir()):
            if not cdir.is_dir():
                continue
            cid, cond = cdir.name.split("__", 1)
            if cond not in conds:
                continue
            meta = json.loads((cdir / "meta.json").read_text()) if False else None
            # clip frame range: read the 49 clip frames' own pos and use the matching stride
            clip = np.load(cdir / "verdict_clip.npz")
            c_clip = np.asarray(clip["pos"], float)
            # match the clip to the flight grid by its first frame position
            k0 = int(np.argmin(np.linalg.norm(pos - c_clip[0], axis=1)))
            n = len(c_clip)
            if k0 + n > len(pos):
                continue
            rec = pose_metrics(c_est[k0:k0 + n], c_clip,
                               R_est[k0:k0 + n], R_cmd[k0:k0 + n])
            rec.update({"population": "real", "clip_id": cid, "flight": f,
                        "condition": cond, "k0": k0})
            rows.append(rec)
    write_csv(OUT / "pose_real.csv", rows)
    print(f"real: {len(rows)} clips, errors {sum(1 for r in rows if r.get('error'))}")


# ------------------------------------------------------------------ UZH edited clips
UZH_CLIPS = ROOT / "data/clips_v3"
UZH_POSES = ROOT / "data/n01/poses/uzh_edits"
UZH_SEQS = ["outdoor_forward_1", "outdoor_forward_3", "outdoor_forward_5"]


def run_uzh():
    rows = []
    for seq in UZH_SEQS:
        for f in sorted((UZH_CLIPS / seq).glob("*.npz")):
            clip = f.stem
            cond = clip.split("_", 3)[-1] if clip.endswith("_real") else clip.rsplit("_", 2)[-2] + "_" + clip.rsplit("_", 1)[-1]
            # robust condition parse: the clip id is <seq>_<k>_<condition>
            cond = clip[len(seq) + 1:].split("_", 1)[1]
            d = np.load(f)
            pz = UZH_POSES / f"{clip}.npz"
            if not pz.exists():
                rows.append({"population": "uzh", "sequence": seq, "clip_id": clip,
                             "condition": cond, "error": "no_pose"})
                continue
            c2w = np.load(pz)["c2w"]
            n = min(len(c2w), len(d["pos"]))
            rec = pose_metrics(c2w[:n, :3, 3], np.asarray(d["pos"], float)[:n],
                               c2w[:n, :3, :3], c2w[:n, :3, :3])   # rotations unused
            rec.update({"population": "uzh", "sequence": seq, "clip_id": clip,
                        "condition": cond})
            rec.pop("auc30_rot", None); rec.pop("auc30", None); rec.pop("auc15", None)
            rec.pop("rot_med_deg", None); rec.pop("rot_mean_deg", None); rec.pop("cos_sim", None)
            rows.append(rec)
    write_csv(OUT / "pose_uzh.csv", rows)
    print(f"uzh: {len(rows)} clips, errors {sum(1 for r in rows if r.get('error'))}")


# ------------------------------------------------------------------ generated
def _gen_path(model: str, clip: str) -> str:
    c = clip.replace("x01_", "") if model == "anwm" else clip
    if "__S" in c:
        return c.split("__S")[0]
    if model == "anwm":
        return c.rsplit("_S", 1)[0]
    return c


def run_gen():
    from src.generation.attitude import body_rotation
    from src.perception.frames import camera_to_body_pitched

    paths = np.load(X01_PATHS)
    R_bc = camera_to_body_pitched(0.0)
    rows = []
    for pz in sorted(GEN_POSES.glob("*/*.npz")):
        model_tag = pz.parent.name              # <model>__<tag>
        model, tag = model_tag.split("__")
        clip = pz.stem
        path = _gen_path(model, clip)
        key = f"{model}__{path}__pos"
        if key not in paths.files:
            rows.append({"population": "gen", "model": model, "tag": tag,
                         "clip_id": clip, "path": path, "error": "no_command"})
            continue
        pos = np.asarray(paths[key], float)
        yaw = np.asarray(paths[f"{model}__{path}__yaw"], float)
        roll = np.asarray(paths[f"{model}__{path}__roll"], float)
        pitch = np.asarray(paths[f"{model}__{path}__pitch"], float)
        if model == "anwm" and len(yaw) != len(pos):
            n = min(len(yaw), len(pos))
            yaw, roll, pitch, pos = yaw[:n], roll[:n], pitch[:n], pos[:n]
        R_cmd = body_rotation(yaw, pitch, roll) @ R_bc[None]
        d = np.load(pz)
        c2w = np.asarray(d["c2w"], float)
        n = min(len(c2w), len(pos))
        if n < 8:
            rows.append({"population": "gen", "model": model, "tag": tag,
                         "clip_id": clip, "path": path, "error": "too_few_frames"})
            continue
        rec = pose_metrics(c2w[:n, :3, 3], pos[:n], c2w[:n, :3, :3], R_cmd[:n])
        rec.update({"population": "gen", "model": model, "tag": tag, "clip_id": clip,
                    "path": path, "n_pose": len(c2w), "n_cmd": len(pos)})
        rows.append(rec)
    write_csv(OUT / "pose_gen.csv", rows)
    print(f"gen: {len(rows)} clips, errors {sum(1 for r in rows if r.get('error'))}")


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--which", default="sim")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.which == "sim":
        run_sim()
    elif a.which == "sim_oracle":
        run_sim_oracle()
    elif a.which == "real":
        run_real()
    elif a.which == "uzh":
        run_uzh()
    else:
        run_gen()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
