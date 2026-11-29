"""Track Q, Part A: the start-attitude audit.

For every population this project scores: how the conditioning frame and the start attitude
were set, whether the commanded path starts from hover under the pre-registered physical
threshold, and what start each earlier analysis assumed.

Pre-registration ``configs/q_start_power_prereg.yaml`` (part_A).  Development data only.

    PYTHONPATH=. pixi run python experiments/q1_start_audit.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
from scipy.signal import savgol_filter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.h04_paths import CLIP_S, DT, PATHS, positions, solve_scale  # noqa: E402
from src.depicted.uzh import published_mount  # noqa: E402
from src.verdict.lean import world_to_yaw_frame  # noqa: E402

from experiments.q_common import G0, KD_FIXED, OUT, write_json  # noqa: E402

HOVER_TILT_DEG = 2.0
HOVER_THRUST_BAND = 0.10
HOVER_WINDOW_S = 0.5


def hover_metrics(t: np.ndarray, pos_or_vel: np.ndarray, vel: np.ndarray,
                  acc: np.ndarray) -> dict:
    """Pre-registered hover test over the first 0.5 s of a commanded/measured path."""
    m = t <= HOVER_WINDOW_S + 1e-9
    if not m.any():
        return {"ok": None, "n": 0}
    vxy = np.linalg.norm(vel[m, :2], axis=1)
    axy = np.linalg.norm(acc[m, :2], axis=1)
    tilt = np.degrees(np.arctan((axy + KD_FIXED * vxy) / G0))
    thrust = np.linalg.norm(acc[m] + G0 * np.array([0.0, 0.0, 1.0]) + KD_FIXED * vel[m],
                            axis=1) / G0
    return {"ok": bool(tilt.max() <= HOVER_TILT_DEG),
            "tilt_equiv_max_deg": float(tilt.max()),
            "tilt_equiv_at_0_deg": float(tilt[0]),
            "thrust_band_ok": bool(np.max(np.abs(thrust - 1.0)) <= HOVER_THRUST_BAND),
            "thrust_min": float(thrust.min()), "thrust_max": float(thrust.max()),
            "speed_max_mps": float(vxy.max()), "acc_max_mps2": float(axy.max()),
            "n": int(m.sum())}


def derivatives(pos: np.ndarray, dt: float, window_s: float = 0.37) -> dict:
    w = int(round(window_s / dt)) | 1
    w = max(5, min(w, (len(pos) - 1) if (len(pos) - 1) % 2 else len(pos) - 2))
    vel = savgol_filter(pos, w, 3, deriv=1, delta=dt, axis=0, mode="interp")
    acc = savgol_filter(pos, w, 3, deriv=2, delta=dt, axis=0, mode="interp")
    return {"vel": vel, "acc": acc}


# ------------------------------------------------------------------ populations
def h04_paths() -> tuple[list[dict], np.ndarray]:
    t = np.arange(0.0, CLIP_S, DT)
    out = []
    for name, family, target in PATHS:
        scale = solve_scale(family, target, t)
        pos = positions(family, scale, t)
        idx = np.round(np.linspace(0, len(t) - 1, 81)).astype(int)
        tf = t[idx]
        d = derivatives(pos, DT)
        rp = np.degrees(np.arctan2(pos[:, 1], pos[:, 0]))
        yaw = np.unwrap(rp)
        q = d["acc"] + G0 * np.array([0.0, 0.0, 1.0]) + KD_FIXED * d["vel"]
        u = q / np.linalg.norm(q, axis=1, keepdims=True)
        tilt = np.degrees(np.arccos(np.clip(u[:, 2], -1, 1)))
        out.append({"path": name, "family": family, "requested_peak_deg": target,
                    "tilt_deg": tilt[idx].tolist(), **hover_metrics(tf, pos[idx], d["vel"][idx],
                                                                    d["acc"][idx])})
    return out, t


def x01_paths() -> list[dict]:
    d = np.load(ROOT / "results/x01/paths.npz")
    summary = json.loads((ROOT / "results/x01/paths_summary.json").read_text())
    out = []
    for s in summary:
        key = f"{s['model']}__{s['path']}"
        t = d[f"{key}__t"]
        vel = d[f"{key}__vel"]
        acc = d[f"{key}__acc"]
        pos = d[f"{key}__pos"]
        tilt = d[f"{key}__tilt_deg"]
        out.append({"model": s["model"], "path": s["path"], "family": s["family"],
                    "requested_peak_deg": s["requested_peak_deg"],
                    "in_envelope": s["in_envelope"], "expressible": s.get("expressible"),
                    "n_frames": int(len(t)), "frame_dt_s": float(np.median(np.diff(t))),
                    "tilt_at_frame0_deg": float(tilt[0]),
                    "peak_tilt_deg": float(s["peak_tilt_deg"]),
                    **hover_metrics(t, pos, vel, acc)})
    return out


def uzh_flights() -> list[dict]:
    out = []
    for seq in ("outdoor_forward_1", "outdoor_forward_3", "outdoor_forward_5",
                "outdoor_45_1"):
        meta = json.loads((ROOT / f"data/uzh/{seq}/meta.json").read_text())
        z = np.load(ROOT / f"data/uzh/{seq}/truth.npz")
        gt = np.asarray(z["gt"], float)
        t = gt[:, 0] - float(z["gt_t0"])
        pos = gt[:, 1:4]
        fs = 1.0 / float(np.median(np.diff(t)))
        d = derivatives(pos, 1.0 / fs)
        R_cb, _ = published_mount(meta)
        # true body up at the first sample: lean of the measured attitude is not in gt here;
        # the wet compass rows carry euler angles, so the tilt is read from the position
        # derivatives (the thrust axis the path implies) with the same flatness model.
        q = d["acc"] + G0 * np.array([0.0, 0.0, 1.0]) + KD_FIXED * d["vel"]
        u = q / np.linalg.norm(q, axis=1, keepdims=True)
        tilt0 = float(np.degrees(np.arccos(np.clip(u[0, 2], -1, 1))))
        out.append({"flight": seq, "fs_hz": fs, "duration_s": float(t[-1]),
                    "published_vmax_mps": meta.get("published_vmax_mps"),
                    "mount_known": True,
                    "start_tilt_from_flatness_deg": tilt0,
                    **hover_metrics(t, pos, d["vel"], d["acc"])})
    return out


def tii_flights() -> list[dict]:
    from src.datasets.tii import load_tii
    dev = ["flight-01a-ellipse", "flight-04a-ellipse", "flight-13a-trackRATM",
           "flight-01p-ellipse", "flight-07p-lemniscate", "flight-16p-trackRATM"]
    out = []
    for f in dev:
        kind = "autonomous" if f.endswith("a") or "-0" in f else "piloted"
        # the folders are autonomous/ and piloted/; find the file
        cands = list((ROOT / "data/raw/tii").rglob(f"mocap_{f}.csv"))
        if not cands:
            out.append({"flight": f, "error": "mocap not found"})
            continue
        clip = load_tii(cands[0])
        pos = np.asarray(clip.pos, float)
        t = np.asarray(clip.t, float)
        fs = 1.0 / float(np.median(np.diff(t)))
        d = derivatives(pos, 1.0 / fs, window_s=0.37)
        lean_body = None
        quat = getattr(clip, "quat", None)
        if quat is not None:
            from scipy.spatial.transform import Rotation
            R_bw = Rotation.from_quat(np.asarray(quat, float)).as_matrix()
            up_b = R_bw[:, 2, :]                    # body z in world, per sample
            lean_body = world_to_yaw_frame(up_b[:, :2], np.zeros(len(up_b)))
        out.append({"flight": f, "kind": kind, "fs_hz": fs,
                    "duration_s": float(t[-1]),
                    "start_body_lean_deg": (float(np.degrees(np.arcsin(
                        np.clip(np.linalg.norm(lean_body[0]), 0, 1))))
                        if lean_body is not None else None),
                    **hover_metrics(t, pos, d["vel"], d["acc"])})
    return out


def main() -> int:
    out = OUT / "q1"
    out.mkdir(parents=True, exist_ok=True)
    h04, _ = h04_paths()
    x01 = x01_paths()
    uzh = uzh_flights()
    tii = tii_flights()

    # ---- H04 clips: which path, which arm, and what the commanded attitude is at frame 0
    clip_rows = list(csv.DictReader(open(ROOT / "results/n04/clips.csv")))
    h04_by_path = {r["path"]: r for r in h04}
    h04_by_clip = []
    import re
    for c in clip_rows:
        base = c["path"]
        token = re.sub(r"^swap_", "", re.sub(r"^main_", "", base))
        token = re.sub(r"_F\d+$", "", token)
        hp = h04_by_path.get(token)
        if hp is None:
            continue
        h04_by_clip.append({"clip": c["clip"], "path": base, "arm": c["arm"],
                            "hover_ok": hp["ok"],
                            "tilt_equiv_max_deg": hp["tilt_equiv_max_deg"],
                            "tilt_at_frame0_path_deg": hp["tilt_deg"][0]})

    def frac(rows, key="ok"):
        ok = [r for r in rows if r.get(key) is not None]
        k = sum(bool(r[key]) for r in ok)
        return f"{k}/{len(ok)}"

    summary = {
        "definition": {"hover_tilt_deg": HOVER_TILT_DEG, "window_s": HOVER_WINDOW_S,
                       "k_d": KD_FIXED,
                       "tilt_equiv": "atan((|a_xy| + k_d |v_xy|)/g)"},
        "h04": {"paths": h04, "clips": h04_by_clip,
                "hover_paths": frac([{"ok": p["ok"]} for p in h04]),
                "hover_paths_by_family": {
                    fam: frac([{"ok": p["ok"]} for p in h04 if p["family"] == fam])
                    for fam in sorted({p["family"] for p in h04})},
                "clips_hover": frac(h04_by_clip, "hover_ok")},
        "x01": {"paths": x01,
                "hover_by_model": {m: frac([p for p in x01 if p["model"] == m])
                                   for m in sorted({p["model"] for p in x01})},
                "hover_by_model_family": {
                    f"{m}|{fam}": frac([p for p in x01 if p["model"] == m
                                        and p["family"] == fam])
                    for m in sorted({p["model"] for p in x01})
                    for fam in sorted({p["family"] for p in x01 if p["model"] == m})}},
        "uzh": uzh, "tii": tii,
    }
    write_json(out / "summary.json", summary)

    # ---- markdown tables
    lines = ["# Q1 start-attitude audit — machine tables", "",
             f"hover test: max tilt_equiv over the first {HOVER_WINDOW_S} s "
             f"<= {HOVER_TILT_DEG} deg, tilt_equiv = atan((|a_xy| + {KD_FIXED}|v_xy|)/g)", ""]
    lines += ["## H04 paths", "", "| path | family | request | tilt@f0 | tilt_eq max | hover |",
              "| --- | --- | --- | --- | --- | --- |"]
    for p in h04:
        lines.append(f"| {p['path']} | {p['family']} | {p['requested_peak_deg']:.0f} | "
                     f"{p['tilt_deg'][0]:.2f} | {p['tilt_equiv_max_deg']:.2f} | "
                     f"{'yes' if p['ok'] else 'NO'} |")
    lines += ["", f"H04 paths satisfying hover: {summary['h04']['hover_paths']}; "
                  f"clips: {summary['h04']['clips_hover']}", "",
              "## X01 paths by model", "",
              "| model | path | family | tilt@f0 | tilt_eq max | thrust band | hover |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for p in x01:
        lines.append(f"| {p['model']} | {p['path']} | {p['family']} | "
                     f"{p['tilt_at_frame0_deg']:.2f} | {p['tilt_equiv_max_deg']:.2f} | "
                     f"{'ok' if p['thrust_band_ok'] else 'out'} | "
                     f"{'yes' if p['ok'] else 'NO'} |")
    lines += ["", "By model: " + ", ".join(f"{k} {v}" for k, v
                                           in summary["x01"]["hover_by_model"].items()), "",
              "## Real flights (start of the recording)", "",
              "| flight | fs Hz | start tilt-equiv | max tilt-equiv 0.5 s | speed max | hover |",
              "| --- | --- | --- | --- | --- | --- |"]
    for r in uzh + tii:
        if "error" in r:
            lines.append(f"| {r['flight']} | — | — | — | — | error: {r['error']} |")
            continue
        lines.append(f"| {r['flight']} | {r['fs_hz']:.1f} | {r['tilt_equiv_at_0_deg']:.2f} | "
                     f"{r['tilt_equiv_max_deg']:.2f} | {r['speed_max_mps']:.2f} | "
                     f"{'yes' if r['ok'] else 'NO'} |")
    (out / "tables.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[-40:]))
    print("h04 hover paths", summary["h04"]["hover_paths"],
          "clips", summary["h04"]["clips_hover"])
    print("x01", summary["x01"]["hover_by_model"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
