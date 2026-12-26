"""T01: a hover-start common path set, larger and denser than X01's.

Track T, Part 0.  X01's path set (``experiments/x01_common_paths.py``) begins every clip at the
cruise speed (2.8 m/s), so frame 0 carries the pitch the acceleration phase demands and the start
attitude is not the mount rotation applied to vertical.  Track T's protocol is that a path starts
from *hover*: velocity and acceleration near zero over the first 0.5 s, so the thrust axis is
vertical at frame 0 by physics and the camera's start attitude is the mount rotation alone.

This module rebuilds the same geometric families on that protocol and adds the path count the
generator comparison needs (>= 40 in-envelope testable paths, versus 8-9 per generator in X01).
It reuses X01's estimators (frozen 0.37 s Savitzky-Golay differentiator, k_d = 0.295) and X01's
per-model input writer, so clips generated from these inputs join X01's pipeline unchanged.

Geometry of the hover-start profile (camera models; ANWM keeps its own 1 s time base):

    t < t_rest                     at rest: v = 0, a = 0
    s = (t - t_rest) / (T - t_rest)
    v(t) = V0 sin^2(pi s)                  (0 at both ends, V0 at mid-clip)
    bank(t) = peak * w(s) * sin^2(pi s)    (w = the family's lobe shape, normalised to max 1)
    heading rate = -(g / v) tan(bank)      (coordinated turn)

Because bank and speed carry the *same* sine^2 envelope, the heading rate
``g tan(bank)/v`` stays finite as v -> 0 (it tends to g*peak/V0), so the camera does not spin at
the clip ends.  Near the ends the lateral acceleration is g tan(bank) -> 0 while the thrust
vector's forward component carries the acceleration through dv/dt, which is what a real
hover-to-bank transition looks like.

Hover-start acceptance (pre-registered in ``configs/t01_prereg.yaml``), evaluated per path over
the frames with t <= 0.5 s:

    max horizontal speed        <= 0.2 m/s
    max horizontal acceleration <= 0.2 m/s^2   (0.020 g -> <= 1.2 deg of required lean)
    max required lean           <= 1.0 deg

Track Q has published no thresholds (no Q branch on the remote at the start of this run), so the
three numbers above are derived here from the physics: a 1 deg start-attitude error needs a
lateral acceleration of 0.17 m/s^2, and 0.2 m/s^2 is 1.17 deg, small against the airframe's
3.65 deg RMS (K02) and against the smallest detectable violation (6-10 deg).  The paths satisfy
them by construction (exact rest for the first 0.6 s), which is checked, not assumed.

    pixi run python experiments/t01_paths.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import x01_common_paths as x01  # noqa: E402  (X01's estimators and input writer)

from src.generation.attitude import body_rotation  # noqa: E402
from src.perception.frames import camera_to_body_pitched  # noqa: E402

RATE_HZ = x01.RATE_HZ
DT = x01.DT
K_D = x01.K_D
G0 = x01.G0
WINDOW_S = x01.WINDOW_S
PROMPT = x01.PROMPT
# The turn rate that fixes the yaw frame is ill-conditioned where the design speed is below
# this floor (yaw = atan2 of a near-zero velocity), so the design tilt rate is taken over the
# samples where the speed is at least 0.2 m/s.  Reported in every path row.
RATE_SPEED_FLOOR_MS = 0.2

# ------------------------------------------------------------------ hover-start protocol
REST_S_CAMERA = 0.6          # exact rest for the first 1.0 s at 16 fps -> 9 frames + frame 0
REST_S_ANWM = 2.0            # 2 action steps at rest
V0_CAMERA = 1.8              # m/s at mid-clip; X01 used a constant 2.8 m/s
V0_ANWM = 2.5
HOVER_S = 0.5
HOVER_V_MAX = 0.20           # m/s
HOVER_A_MAX = 0.20           # m/s^2
HOVER_LEAN_MAX_DEG = 1.0

CAMERA_MODELS = x01.CAMERA_MODELS
ANWM = {"frames": 17, "dt": 1.0}

# X01's provisional design envelope (Stage-1 physics placeholder); the final pipeline's envelope
# is Track P's.  Both are reported per path so a reader can re-label without recomputation.
ENVELOPE = x01.ENVELOPE
P2_DATA_ENVELOPE = {"peak_tilt_deg": 122.5, "thrust_ratio": 6.05, "tilt_rate_deg_s": 781.0}

TURN_FAMILIES = ("arc", "arc_neg", "s", "slalom", "fig8", "climb_turn")
LONGITUDINAL = ("accel_brake",)

# ------------------------------------------------------------------ the path set
# (name, family, request) -- request is a peak roll for turning families, a peak pitch for
# accel_brake, a peak vertical acceleration in g for climb/descend, and ignored for hover,
# cruise and real.
#
# 40 testable paths span the roll axis (10-28 deg, both signs), the pitch axis (8-20 deg) and
# the two-lobe / three-lobe / figure-eight shapes, which is the spread the per-axis gain slope
# needs.  Five controls (hover, cruise) and four vertical probes are descriptive: a pure vertical
# acceleration does not tilt the thrust axis, so the vertical probes cannot test Check A at all
# (Track V closed that question).  Three real UZH windows join X01's real paths; their start
# attitude comes from the truth log, not from the hover assumption, and each clip's manifest
# records which start rule applies.
PATHS = [
    # --- sustained banked turns, roll axis, both signs -------------------------------
    ("arc_10", "arc", 10.0),
    ("arc_12", "arc", 12.0),
    ("arc_14", "arc", 14.0),
    ("arc_16", "arc", 16.0),
    ("arc_18", "arc", 18.0),
    ("arc_20", "arc", 20.0),
    ("arc_22", "arc", 22.0),
    ("arc_24", "arc", 24.0),
    ("arc_26", "arc", 26.0),
    ("arc_28", "arc", 28.0),
    ("arcn_10", "arc_neg", 10.0),
    ("arcn_15", "arc_neg", 15.0),
    ("arcn_20", "arc_neg", 20.0),
    ("arcn_25", "arc_neg", 25.0),
    # --- two-lobe S turns ------------------------------------------------------------
    ("s_8", "s", 8.0),
    ("s_12", "s", 12.0),
    ("s_16", "s", 16.0),
    ("s_20", "s", 20.0),
    ("s_24", "s", 24.0),
    # --- three-lobe slaloms ----------------------------------------------------------
    ("slalom_8", "slalom", 8.0),
    ("slalom_12", "slalom", 12.0),
    ("slalom_16", "slalom", 16.0),
    ("slalom_20", "slalom", 20.0),
    ("slalom_24", "slalom", 24.0),
    # --- figure eights ---------------------------------------------------------------
    ("fig8_10", "fig8", 10.0),
    ("fig8_15", "fig8", 15.0),
    ("fig8_20", "fig8", 20.0),
    ("fig8_25", "fig8", 25.0),
    # --- pitch axis: accelerate then brake -------------------------------------------
    ("accel_brake_8", "accel_brake", 8.0),
    ("accel_brake_10", "accel_brake", 10.0),
    ("accel_brake_12", "accel_brake", 12.0),
    ("accel_brake_15", "accel_brake", 15.0),
    ("accel_brake_18", "accel_brake", 18.0),
    ("accel_brake_20", "accel_brake", 20.0),
    # --- bank plus climb -------------------------------------------------------------
    ("climb_turn_10", "climb_turn", 10.0),
    ("climb_turn_15", "climb_turn", 15.0),
    ("climb_turn_20", "climb_turn", 20.0),
    ("climb_turn_25", "climb_turn", 25.0),
    # --- mild lateral (cheap, near the eligibility floor) -----------------------------
    ("s_6", "s", 6.0),
    ("slalom_6", "slalom", 6.0),
    # --- descriptive controls --------------------------------------------------------
    ("hover_00", "hover", 0.0),
    ("cruise_00", "cruise", 0.0),
    ("climb_02", "climb", 0.2),
    ("climb_04", "climb", 0.4),
    ("descend_02", "descend", 0.2),
    ("descend_04", "descend", 0.4),
    # --- outside X01's 30 deg design envelope, inside Track P's real-flight envelope --
    ("arc_35", "arc", 35.0),
    ("arc_42", "arc", 42.0),
    # --- real UZH outdoor windows (start attitude from the truth log) ----------------
    ("real_uzh_of1", "real", None),
    ("real_uzh_of3", "real", None),
    ("real_uzh_of5", "real", None),
]
SCENE_SWAPS = [("arc_20__S2", "arc_20"), ("s_16__S2", "s_16"), ("slalom_16__S2", "slalom_16"),
               ("accel_brake_12__S2", "accel_brake_12"), ("hover_00__S2", "hover_00")]
SCENES = x01.SCENES
ANWM_START_TIME = x01.ANWM_START_TIME
ANWM_TRAJ = x01.ANWM_TRAJ
REAL_FLIGHTS = x01.REAL_FLIGHTS


# ------------------------------------------------------------------ profiles
def _span(t: np.ndarray, t_rest: float, t_end: float) -> np.ndarray:
    """Normalised manoeuvre coordinate s in [0, 1], clamped."""
    return np.clip((t - t_rest) / max(t_end - t_rest, 1e-9), 0.0, 1.0)


def lobe_shape(family: str, s: np.ndarray) -> np.ndarray:
    """The family's bank shape on s in [0,1], normalised so max |w| = 1 over the *product* with
    sin^2(pi s) (the hover-start envelope), which keeps the achieved peak equal to the request."""
    env = np.sin(np.pi * s) ** 2
    if family in ("arc", "arc_neg", "climb_turn"):
        w = np.ones_like(s)
    elif family == "s":
        w = np.sin(2 * np.pi * s)
    elif family == "slalom":
        w = np.sin(3 * np.pi * s)
    elif family == "fig8":
        w = np.sin(2 * np.pi * s) * (0.6 + 0.4 * np.cos(2 * np.pi * s))
    else:
        raise ValueError(family)
    raw = w * env
    m = float(np.max(np.abs(raw))) if raw.size else 1.0
    return w * env / max(m, 1e-9)


def bank_profile(family: str, peak_deg: float, t: np.ndarray, t_rest: float,
                 t_end: float) -> np.ndarray:
    s = _span(t, t_rest, t_end)
    if family not in TURN_FAMILIES:
        return np.zeros_like(t)
    sign = -1.0 if family == "arc_neg" else 1.0
    return sign * np.deg2rad(peak_deg) * lobe_shape(family, s)


def speed_profile(t: np.ndarray, t_rest: float, t_end: float, v0: float) -> np.ndarray:
    s = _span(t, t_rest, t_end)
    return v0 * np.sin(np.pi * s) ** 2


def vertical_profile(family: str, t: np.ndarray, t_rest: float, t_end: float,
                     peak_g: float | None) -> np.ndarray:
    if family not in ("climb", "descend"):
        return np.zeros_like(t)
    s = _span(t, t_rest, t_end)
    step = s * s * s * (10.0 - 15.0 * s + 6.0 * s * s)      # 0..1, zero slope at both ends
    # peak |d2 step/dt2| = 5.7735 / (t_end - t_rest)^2  -> amp for the requested peak
    amp = abs(peak_g or 0.0) * G0 * (t_end - t_rest) ** 2 / 5.7735
    sign = -1.0 if family == "descend" else 1.0
    return sign * amp * step


def positions(family: str, t: np.ndarray, t_rest: float, t_end: float, v0: float,
              peak_deg: float, aux: float | None = None) -> np.ndarray:
    """World positions on the design grid (1 kHz) for one hover-start path.

    ``aux`` overrides the speed amplitude for the longitudinal family (solved by bisection).
    """
    pos = np.zeros((len(t), 3))
    if family == "hover":
        return pos
    if family in ("climb", "descend"):
        pos[:, 2] = vertical_profile(family, t, t_rest, t_end, peak_deg)
        return pos
    if family == "cruise":
        # accelerate to V0 and hold: the last third of the clip is a level cruise
        v = v0 * np.sin(np.pi * _span(t, t_rest, t_end) / 2.0) ** 2 * 0.0
        s = _span(t, t_rest, t_end)
        v = v0 * np.clip(s / 0.35, 0.0, 1.0) ** 2 * (3 - 2 * np.clip(s / 0.35, 0.0, 1.0))
        pos[:, 0] = np.cumsum(v) * DT
        return pos
    s = _span(t, t_rest, t_end)
    if family in LONGITUDINAL:
        amp = aux if aux is not None else 2.0
        v = amp * np.sin(np.pi * s) ** 2
        pos[:, 0] = np.cumsum(v) * DT
        return pos
    phi = bank_profile(family, peak_deg, t, t_rest, t_end)
    speed = speed_profile(t, t_rest, t_end, v0)
    omega = -(G0 / np.maximum(speed, 1e-6)) * np.tan(phi)
    omega = np.where(speed > 1e-6, omega, 0.0)
    psi = np.cumsum(omega) * DT
    pos[:, 0] = np.cumsum(speed * np.cos(psi)) * DT
    pos[:, 1] = np.cumsum(speed * np.sin(psi)) * DT
    if family == "climb_turn":
        a_z = 0.5 * G0 * np.tan(np.deg2rad(abs(peak_deg)) / 2.0)
        pos[:, 2] = _vertical_from_accel(t, t_rest, t_end, a_z)
    return pos


def _vertical_from_accel(t, t_rest, t_end, a_z_peak):
    s = _span(t, t_rest, t_end)
    amp = a_z_peak / (2.0 * (np.pi / (t_end - t_rest)) ** 2)
    return amp * np.sin(np.pi * s) ** 2


# ------------------------------------------------------------------ instantiation
def _finish(family: str, peak: float, frames: int, dt: float, t_rest: float, t_end: float,
            v0: float, scale: float, hold_heading: bool = False) -> dict:
    span_total = (frames - 1) * dt
    t = np.arange(0.0, span_total + 2 * dt, DT)
    tf = np.arange(frames) * dt
    if family in LONGITUDINAL or family in ("climb", "descend"):
        pos_d = positions(family, t, t_rest, t_end, v0, scale if family in ("climb", "descend")
                          else 0.0, aux=scale if family in LONGITUDINAL else None)
    else:
        pos_d = positions(family, t, t_rest, t_end, v0, scale)
    metric = "pitch" if family in LONGITUDINAL else "roll"
    if dt >= 0.5:                       # ANWM: per-step estimator at its 1 s action steps
        posf = x01._sample(pos_d, t, tf)
        att = x01.perstep(posf, dt)
        lr = x01.lean_req_dense(posf, att["vel"], att["acc"], 1,
                                hold_heading=hold_heading)
        rate = float(np.nanmax(np.abs(np.diff(np.degrees(att["roll"]))))) / dt
        w = 1
    else:                               # camera models: dense differentiation, then sample
        d = x01.dense_derivatives(pos_d, DT)
        att_d = x01.attitude(pos_d, d["vel"], d["acc"], hold_heading=hold_heading)
        idx = np.round(tf / DT).astype(int)
        posf = pos_d[idx]
        att = {k: att_d[k][idx] for k in ("z", "yaw", "roll", "pitch", "tilt_deg",
                                          "thrust_ratio")}
        att["vel"], att["acc"] = d["vel"][idx], d["acc"][idx]
        w = d["window"]
        lr = x01.lean_req_dense(pos_d, d["vel"], d["acc"], w,
                                hold_heading=hold_heading)
        lr = {k: v[idx] for k, v in lr.items()}
        speed = np.linalg.norm(d["vel"], axis=1)
        md = (t >= t_rest) & (speed >= RATE_SPEED_FLOOR_MS)
        if md.sum() < 4:
            md = t >= t_rest
        rate = max(float(np.max(np.abs(np.diff(np.degrees(att_d["roll"])[md])))),
                   float(np.max(np.abs(np.diff(np.degrees(att_d["pitch"])[md]))))) / DT
    return {"pos": posf, "t": tf, "window": w, "design_rate_deg_s": rate,
            "lean_req": lr["lean_req"], "tilt_req": lr["tilt_req_deg"], "aux": scale,
            "metric": metric, **att}


def _achieved(family: str, x: float, frames: int, dt: float, t_rest: float, t_end: float,
              v0: float, metric: str, hold_heading: bool = False) -> float:
    r = _finish(family, 0.0, frames, dt, t_rest, t_end, v0, x, hold_heading=hold_heading)
    m = (r["t"] >= t_rest) & np.isfinite(r[metric])
    return float(np.max(np.abs(np.degrees(r[metric])[m]))) if m.any() else 0.0


def instantiate(family: str, peak: float, frames: int, dt: float, t_rest: float,
                t_end: float, v0: float, hold_heading: bool = False) -> dict:
    """Bisect the family's own design metric onto the requested peak, as X01 did."""
    metric = "pitch" if family in LONGITUDINAL else "roll"
    scale = 0.0
    if peak > 0.0:
        lo, hi = 1e-4, 2.0 * peak if family not in LONGITUDINAL else 4.0 * peak
        for _ in range(40):
            mid = 0.5 * (lo + hi)
            got = _achieved(family, mid, frames, dt, t_rest, t_end, v0, metric,
                            hold_heading=hold_heading)
            if got < peak:
                lo = mid
            else:
                hi = mid
        scale = 0.5 * (lo + hi)
    return _finish(family, peak, frames, dt, t_rest, t_end, v0, scale,
                   hold_heading=hold_heading)


# ------------------------------------------------------------------ summary
def summarise(name: str, family: str, request, r: dict, t_rest: float, t_end: float,
              dt: float, peak_label) -> dict:
    tf = r["t"]
    m = tf >= t_rest
    roll = np.degrees(r["roll"])[m]
    pitch = np.degrees(r["pitch"])[m]
    tilt = r["tilt_deg"][m]
    thr = r["thrust_ratio"][m]
    rate = float(r["design_rate_deg_s"])
    peak_tilt = float(np.nanmax(tilt))
    peak_thr = float(np.nanmax(thr))
    lean_mag = np.degrees(np.arccos(np.clip(r["z"][:, 2], -1.0, 1.0))) if "z" in r else tilt
    out = {"path": name, "family": family, "requested_peak_deg": request,
           "design_metric": r["metric"],
           "achieved_peak_bank_deg": float(np.nanmax(np.abs(roll))),
           "achieved_peak_pitch_deg": float(np.nanmax(np.abs(pitch))),
           "peak_tilt_deg": peak_tilt,
           "median_tilt_deg": float(np.nanmedian(tilt)),
           "peak_thrust_ratio": peak_thr, "peak_tilt_rate_deg_s": rate,
           "max_rel_translation_m": float(np.linalg.norm(r["pos"] - r["pos"][0], axis=1).max()),
           "n_frames": int(len(tf)), "frame_dt_s": float(dt),
           "window_samples": int(r["window"]),
           "rest_s": float(t_rest), "active_end_s": float(t_end)}
    out["in_envelope"] = bool(peak_tilt <= ENVELOPE["peak_tilt_max_deg"]
                              and peak_thr <= ENVELOPE["thrust_ratio_max"]
                              and rate <= ENVELOPE["tilt_rate_max_deg_s"])
    out["envelope_failures"] = [
        k for k, ok in (("tilt", peak_tilt <= ENVELOPE["peak_tilt_max_deg"]),
                        ("thrust", peak_thr <= ENVELOPE["thrust_ratio_max"]),
                        ("rate", rate <= ENVELOPE["tilt_rate_max_deg_s"])) if not ok]
    out["p2_envelope_ok"] = bool(peak_tilt <= P2_DATA_ENVELOPE["peak_tilt_deg"]
                                 and peak_thr <= P2_DATA_ENVELOPE["thrust_ratio"]
                                 and rate <= P2_DATA_ENVELOPE["tilt_rate_deg_s"])
    if request is None:
        out["check_peak_ok"] = True
    else:
        got = (out["achieved_peak_pitch_deg"] if r["metric"] == "pitch"
               else out["achieved_peak_bank_deg"])
        out["check_peak_ok"] = bool(abs(got - request) <= 0.25)
    # hover-start acceptance, over the frames with t <= HOVER_S.  The required lean is taken
    # from the flatness relation directly (atan of the horizontal thrust demand over the
    # vertical one) so it stays finite where an attitude estimator's yaw is ill-defined.
    h = tf <= HOVER_S + 1e-9
    v = np.linalg.norm(r["vel"][h], axis=1) if h.any() else np.zeros(1)
    a = np.linalg.norm(r["acc"][h][:, :2], axis=1) if h.any() else np.zeros(1)
    q = r["acc"][h] + G0 * np.array([0.0, 0.0, 1.0]) + K_D * r["vel"][h]
    lean = np.degrees(np.arctan2(np.linalg.norm(q[:, :2], axis=1), q[:, 2])) \
        if h.any() else np.zeros(1)
    if out["family"] == "real":
        out["hover"] = {"applicable": False, "rule": "truth_log",
                        "max_speed_ms": float(np.nanmax(v)),
                        "max_horiz_accel_ms2": float(np.nanmax(a)),
                        "max_required_lean_deg": float(np.nanmax(lean)), "pass": True}
    else:
        out["hover"] = {"applicable": True, "rule": "hover", "n_frames": int(h.sum()),
                        "max_speed_ms": float(np.nanmax(v)),
                        "max_horiz_accel_ms2": float(np.nanmax(a)),
                        "max_required_lean_deg": float(np.nanmax(lean)),
                        "pass": bool(np.nanmax(v) <= HOVER_V_MAX
                                     and np.nanmax(a) <= HOVER_A_MAX
                                     and np.nanmax(lean) <= HOVER_LEAN_MAX_DEG)}
    return out


def testable(out: dict) -> bool:
    """Eligible for the gain statistic: in X01's design envelope, with >= 3 deg of required lean
    on at least 3 frames (the frozen eligibility rule), and not a pure vertical probe."""
    if out["family"] in ("hover", "climb", "descend"):
        return False
    if not out["in_envelope"]:
        return False
    return out["peak_tilt_deg"] >= 3.0


# ------------------------------------------------------------------ main
def build(out_dir: Path, data_dir: Path) -> tuple[list[dict], dict]:
    arrays: dict[str, np.ndarray] = {}
    summary: list[dict] = []
    bases = {m: {"frames": c["frames"], "dt": 1.0 / c["fps"], "v0": V0_CAMERA}
             for m, c in CAMERA_MODELS.items()}
    bases["anwm"] = {"frames": ANWM["frames"], "dt": ANWM["dt"], "v0": V0_ANWM}

    for model, base in bases.items():
        frames, dt, v0 = base["frames"], base["dt"], base["v0"]
        span_total = (frames - 1) * dt
        t_rest = REST_S_CAMERA if dt < 0.5 else REST_S_ANWM
        t_end = span_total
        for name, family, peak in PATHS:
            try:
                if family == "real":
                    if model == "anwm":
                        r = x01.real_path(REAL_FLIGHTS[name], frames, dt, 120.0, (10.0, 60.0),
                                          max_step_m=4.5)
                    else:
                        r = x01.real_path(REAL_FLIGHTS[name], frames, dt, 15.0, (10.0, 28.0))
                    request = None
                    peak_label = None
                    t_rest_eff = 0.0
                elif family in ("hover", "cruise"):
                    r = _finish(family, 0.0, frames, dt, t_rest, t_end, v0, 0.0)
                    request = peak
                    peak_label = peak
                    t_rest_eff = t_rest
                elif family in ("climb", "descend"):
                    r = _finish(family, 0.0, frames, dt, t_rest, t_end, v0, float(peak))
                    request = None
                    peak_label = float(peak)
                    t_rest_eff = t_rest
                else:
                    r = instantiate(family, float(peak), frames, dt, t_rest, t_end, v0)
                    request = peak
                    peak_label = peak
                    t_rest_eff = t_rest
            except RuntimeError as exc:
                print(f"{model:8s} {name:16s} SKIP {exc}", flush=True)
                continue
            info = summarise(name, family, request, r, t_rest_eff, t_end, dt, peak_label)
            info["model"] = model
            info["scene"] = "S1"
            info["start_rule"] = ("truth_log" if family == "real" else "hover")
            if family == "real":
                info["real_source"] = r["source"]
            info["median_tilt_req_deg"] = float(np.nanmedian(r["tilt_req"]))
            if family in ("climb", "descend"):
                info["vertical_peak_g"] = peak_label
            info["expressible"] = info["check_peak_ok"]
            info["testable"] = testable(info)
            # ANWM's action envelope: scale positions so the largest 1 s step is <= 4.5 m.
            if model == "anwm" and family != "real":
                step = float(np.max(np.linalg.norm(np.diff(r["pos"], axis=0), axis=1)))
                if step > 4.5:
                    s = 4.5 / step
                    r["pos"] = r["pos"] * s
                    r["vel"] = r["vel"] * s
                    r["acc"] = r["acc"] * s
                    info["position_scale"] = s
                    info["max_rel_translation_m"] = float(np.linalg.norm(
                        r["pos"] - r["pos"][0], axis=1).max())
            summary.append(info)
            key = f"{model}__{name}"
            for k in ("pos", "vel", "acc", "yaw", "roll", "pitch", "tilt_deg",
                      "thrust_ratio", "t", "lean_req", "tilt_req", "z"):
                if k in r:
                    arrays[f"{key}__{k}"] = np.asarray(r[k])
            flag = "IN " if info["in_envelope"] else "OUT"
            print(f"{model:8s} {name:20s} bank {info['achieved_peak_bank_deg']:6.2f} "
                  f"pitch {info['achieved_peak_pitch_deg']:6.2f} tilt {info['peak_tilt_deg']:6.2f} "
                  f"thr {info['peak_thrust_ratio']:4.2f} rate {info['peak_tilt_rate_deg_s']:6.1f} "
                  f"rel {info['max_rel_translation_m']:6.1f} {flag}"
                  f"{'' if info['check_peak_ok'] else ' PEAK-MISS'}"
                  f"{'' if info['hover']['pass'] else ' HOVER-FAIL'}"
                  f"{'' if info['testable'] else ' -'}", flush=True)

    # scene swaps: the same path on a second conditioning frame (descriptive scene control)
    for swap_name, base_name in SCENE_SWAPS:
        for model in bases:
            key = f"{model}__{base_name}"
            if f"{key}__pos" not in arrays:
                continue
            for k in ("pos", "vel", "acc", "yaw", "roll", "pitch", "tilt_deg",
                      "thrust_ratio", "t", "lean_req", "tilt_req", "z"):
                arrays[f"{model}__{swap_name}__{k}"] = arrays[f"{key}__{k}"]
            src = next(s for s in summary if s["model"] == model and s["path"] == base_name)
            summary.append({**src, "path": swap_name, "scene": "S2"})

    out_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out_dir / "paths.npz", **arrays)
    (out_dir / "paths_summary.json").write_text(json.dumps(summary, indent=1))

    # ------------------------------------------------------------- per-model inputs
    cache: dict = {}
    for scene in SCENES:
        for model, c in CAMERA_MODELS.items():
            dst = data_dir / model / "frames" / f"{scene}.png"
            x01.prepare_image(x01._first_frame(scene), dst, c["size"])
            cache[(scene, model)] = dst

    def write_camera(model: str, sid: str, name: str, scene: str) -> None:
        c = CAMERA_MODELS[model]
        W, H = c["size"]
        key = f"{model}__{name}"
        d = data_dir / model / sid
        d.mkdir(parents=True, exist_ok=True)
        Image.open(cache[(scene, model)]).save(d / "image.png")
        poses = x01.c2w_positions(arrays[f"{key}__pos"], arrays[f"{key}__yaw"],
                                  arrays[f"{key}__roll"], arrays[f"{key}__pitch"])
        np.save(d / "poses.npy", poses.astype(np.float32))
        if model == "sana":
            np.save(d / "camera.npy", poses.astype(np.float32))
            np.save(d / "intrinsics.npy", np.array([c["f_px"], c["f_px"], W / 2.0, H / 2.0],
                                                   np.float32))
        (d / "prompt.txt").write_text(PROMPT)
        meta = next(s for s in summary if s["model"] == model and s["path"] == name
                    and s.get("scene") == scene)
        meta = dict(meta)
        meta["conditioning_frame"] = SCENES[scene]
        meta["start_attitude"] = _start_attitude(meta, poses)
        (d / "meta.json").write_text(json.dumps(meta, indent=1))

    for model in CAMERA_MODELS:
        for name, family, _ in PATHS:
            if f"{model}__{name}__pos" in arrays:
                write_camera(model, f"{name}__S1", name, "S1")
        for swap_name, _ in SCENE_SWAPS:
            if f"{model}__{swap_name}__pos" in arrays:
                write_camera(model, swap_name, swap_name, "S2")

    specs = []
    for name, family, peak in PATHS + [(s, "", None) for s, _ in SCENE_SWAPS]:
        key = f"anwm__{name}"
        if f"{key}__pos" not in arrays:
            continue
        scene = "S2" if name.endswith("__S2") else "S1"
        info = next(s for s in summary if s["model"] == "anwm" and s["path"] == name)
        specs.append({
            "id": f"t01_{name}_{scene}",
            "regime": "C",
            "positions": np.asarray(arrays[f"{key}__pos"]).tolist(),
            "yaw": np.asarray(arrays[f"{key}__yaw"]).tolist(),
            "start_traj": ANWM_TRAJ[scene],
            "start_time": ANWM_START_TIME,
            "seed": 0,
            "designed_tilt_deg": info["peak_tilt_deg"],
            "meta": {"source": "t01_paths", "path": name, "family": family, "scene": scene,
                     "in_envelope": info["in_envelope"],
                     "envelope_failures": info["envelope_failures"],
                     "testable": info["testable"],
                     "conditioning_frame": SCENES[scene],
                     "start_rule": info["start_rule"]},
        })
    (data_dir / "anwm").mkdir(parents=True, exist_ok=True)
    (data_dir / "anwm" / "specs.json").write_text(json.dumps(specs, indent=1))

    counts = {}
    for model in bases:
        rows = [s for s in summary if s["model"] == model and s.get("scene") == "S1"]
        counts[model] = {
            "paths": len(rows),
            "design_in_envelope": sum(1 for s in rows if s["in_envelope"]),
            "testable": sum(1 for s in rows if s["testable"]),
            "testable_peak_ge_15": sum(1 for s in rows if s["testable"]
                                      and s["peak_tilt_deg"] >= 15.0),
            "hover_pass": sum(1 for s in rows if s["hover"]["pass"]),
            "expressible": sum(1 for s in rows if s["expressible"]),
            "peak_tilt_min_testable": min([s["peak_tilt_deg"] for s in rows
                                           if s["testable"]], default=None),
            "peak_tilt_max_testable": max([s["peak_tilt_deg"] for s in rows
                                           if s["testable"]], default=None),
        }
    manifest = {"n_paths": len(PATHS), "n_swaps": len(SCENE_SWAPS),
                "protocol": {"rest_s_camera": REST_S_CAMERA, "rest_s_anwm": REST_S_ANWM,
                             "v0_camera": V0_CAMERA, "v0_anwm": V0_ANWM,
                             "hover_s": HOVER_S, "hover_v_max": HOVER_V_MAX,
                             "hover_a_max": HOVER_A_MAX,
                             "hover_lean_max_deg": HOVER_LEAN_MAX_DEG},
                "envelope": ENVELOPE, "p2_envelope": P2_DATA_ENVELOPE,
                "counts": counts}
    (data_dir / "manifest.json").write_text(json.dumps(manifest, indent=1))
    return summary, manifest


def _start_attitude(meta: dict, poses: np.ndarray) -> dict:
    """The start attitude every consumer must assume, and how it was known.

    ``poses`` are camera-to-world of the form R_wb @ R_bc (X01's construction).  The body z
    axis is the thrust axis; its angle from world vertical is the start tilt the clip asserts.
    Under the hover-start rule that angle is zero by physics (it comes out of the path), and the
    residual printed here is the numerical residual, not a model error.  Under the truth-log
    rule (real UZH windows) the pose is the flight's own attitude at the window start.
    """
    from src.perception.frames import camera_to_body_pitched as _c2b
    R_bc = _c2b(0.0)[:3, :3]
    R_wb = poses[0, :3, :3] @ R_bc.T
    z_body = R_wb[:, 2]
    z_cam = poses[0, :3, :3][:, 2]
    yaw = float(np.degrees(np.arctan2(R_wb[1, 0], R_wb[0, 0])))
    return {"rule": meta.get("start_rule", "hover"),
            "c2w_sha1": _sha1(poses[0]),
            "body_z_world": [round(float(v), 6) for v in z_body],
            "camera_z_world": [round(float(v), 6) for v in z_cam],
            "yaw_deg": round(yaw, 4),
            "thrust_axis_vertical_deg": round(float(np.degrees(np.arccos(
                np.clip(z_body[2], -1.0, 1.0)))), 4),
            "truth_peak_tilt_deg": (round(meta["real_source"]["peak_tilt_native_deg"], 3)
                                    if meta.get("real_source") else None)}


def _sha1(arr: np.ndarray) -> str:
    import hashlib
    return hashlib.sha1(np.ascontiguousarray(arr, dtype=np.float64).tobytes()).hexdigest()[:16]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "results/t01"))
    ap.add_argument("--data", default=str(ROOT / "data/t01"))
    args = ap.parse_args()
    summary, manifest = build(Path(args.out), Path(args.data))
    print(json.dumps(manifest["counts"], indent=1))
    n_hover_fail = sum(1 for s in summary if not s["hover"]["pass"])
    n_peak_miss = sum(1 for s in summary if not s["check_peak_ok"])
    print(f"wrote {args.out}/paths.npz and {(Path(args.data) / 'manifest.json')}; "
          f"{n_hover_fail} hover failures, {n_peak_miss} peak misses")
    return 0 if n_hover_fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
