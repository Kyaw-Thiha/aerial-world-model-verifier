"""T12: a clean hover-start path set for SolarWM and SANA-WM (HANDOFF_night2 step 3).

T01's hover-start geometry at V0 = 3.5 m/s with yaw held at the nearest moving heading
where speed is under 0.2 m/s. A designed T01 path is kept only when its heading step is at
most 7.5 deg/frame, its total heading change (peak-to-peak range; net gives the same 25) is
at most 180 deg, it is inside the design envelope, and the commanded attitude's own lean is
eligible for the gain. 25 paths pass. Both SolarWM pictures and SANA's inputs are written.

    pixi run python experiments/t12_paths.py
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

import t01_paths as t01  # noqa: E402
import x01_common_paths as x01  # noqa: E402
from experiments.t3_common import score  # noqa: E402
from src.verdict.lean import world_to_yaw_frame  # noqa: E402

PROMPT = x01.PROMPT
SCENES = x01.SCENES
ENVELOPE = x01.ENVELOPE
P2_DATA_ENVELOPE = t01.P2_DATA_ENVELOPE
FRAMES = 81
FPS = 16.0
DT = 1.0 / FPS
T_REST = t01.REST_S_CAMERA
T_END = (FRAMES - 1) * DT
V0_CAMERA = 3.5

HEADING_STEP_MAX_DEG = 7.5
HEADING_TOTAL_MAX_DEG = 180.0
HEADING_TOTAL_DEFINITION = "peak-to-peak"
OWN_CROP_FRAC = 0.556

CAMERA_MODELS = {
    "solarwm": {"frames": FRAMES, "fps": FPS, "size": (864, 480), "f_px": 240.0,
                "picture": "current"},
    "solarwm_own": {"frames": FRAMES, "fps": FPS, "size": (864, 480), "f_px": 432.0,
                    "picture": "own"},
    "sana": {"frames": FRAMES, "fps": FPS, "size": (1280, 704), "f_px": 352.0,
             "picture": "current"},
}

# Every designed T01 path on the turning families and the pitch axis; hover, cruise,
# climb, descend, the out-of-envelope arcs and the real windows are not candidates.
CANDIDATES = [p for p in t01.PATHS
              if p[1] in t01.TURN_FAMILIES or p[1] in t01.LONGITUDINAL]

EXPECTED_PATHS = [
    "arc_10", "arc_12", "arc_14", "arc_16", "arcn_10", "arcn_15",
    "s_6", "s_8", "s_12", "s_16", "s_20", "s_24",
    "slalom_6", "slalom_8", "slalom_12", "slalom_16", "slalom_20", "slalom_24",
    "fig8_10", "fig8_15",
    "accel_brake_15", "accel_brake_18", "accel_brake_20",
    "climb_turn_10", "climb_turn_15",
]


def own_lean(r: dict) -> np.ndarray:
    """The commanded attitude's own lean in the yaw-aligned frame."""
    return world_to_yaw_frame(r["z"][:, :2], r["yaw"])


def heading_metrics(yaw: np.ndarray) -> dict:
    y = np.degrees(np.unwrap(np.asarray(yaw, float)))
    return {"max_heading_step_deg": float(np.max(np.abs(np.diff(y)))),
            "total_heading_change_deg": float(y.max() - y.min()),
            "net_heading_change_deg": float(abs(y[-1] - y[0]))}


def filter_reasons(info: dict, metrics: dict, gain_eligible: bool) -> list[str]:
    reasons = []
    if metrics["max_heading_step_deg"] > HEADING_STEP_MAX_DEG:
        reasons.append("heading_step")
    if metrics["total_heading_change_deg"] > HEADING_TOTAL_MAX_DEG:
        reasons.append("total_heading")
    if not info["in_envelope"]:
        reasons.append("envelope:" + ",".join(info["envelope_failures"]))
    if not gain_eligible:
        reasons.append("gain_eligibility")
    return reasons


def design_row(name: str, family: str, peak: float) -> dict:
    r = t01.instantiate(family, float(peak), FRAMES, DT, T_REST, T_END, V0_CAMERA,
                        hold_heading=True)
    info = t01.summarise(name, family, peak, r, T_REST, T_END, DT, peak)
    metrics = heading_metrics(r["yaw"])
    gain_eligible = bool(score(r["lean_req"], own_lean(r), r["tilt_req"])["eligible"])
    reasons = filter_reasons(info, metrics, gain_eligible)
    testable = bool(t01.testable(info) and gain_eligible)
    info.update(metrics)
    info["gain_eligible"] = gain_eligible
    info["testable"] = testable
    info["filter_reasons"] = reasons
    info["filter_pass"] = not reasons
    info["start_rule"] = "hover"
    info["median_tilt_req_deg"] = float(np.nanmedian(r["tilt_req"]))
    info["expressible"] = info["check_peak_ok"]
    return {"row": info, "arrays": r}


def matching_picture(src: Path, dst: Path, size: tuple[int, int]) -> None:
    """SolarWM's matching picture: middle 55.6 % of the square source, full width, no padding."""
    W, H = size
    im = Image.open(src).convert("RGB")
    w, h = im.size
    crop_h = int(round(h * OWN_CROP_FRAC))
    top = (h - crop_h) // 2
    im = im.crop((0, top, w, top + crop_h)).resize((W, H), Image.BICUBIC)
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst)


def build(out_dir: Path, data_dir: Path) -> tuple[list[dict], dict]:
    designed = {}
    for name, family, peak in CANDIDATES:
        designed[name] = design_row(name, family, peak)
    selected = [n for n, d in designed.items() if d["row"]["filter_pass"]]
    if set(selected) != set(EXPECTED_PATHS):
        raise RuntimeError(f"T12 filter selected {sorted(selected)}, expected {EXPECTED_PATHS}")
    ordered = [(n, next(p for p in CANDIDATES if p[0] == n)) for n in EXPECTED_PATHS]

    arrays: dict[str, np.ndarray] = {}
    summary: list[dict] = []
    for model in CAMERA_MODELS:
        for name, (_, family, peak) in ordered:
            src = designed[name]
            row = dict(src["row"])
            row["model"] = model
            row["scene"] = "S1"
            summary.append(row)
            for k in ("pos", "vel", "acc", "yaw", "roll", "pitch", "tilt_deg",
                      "thrust_ratio", "t", "lean_req", "tilt_req", "z"):
                arrays[f"{model}__{name}__{k}"] = np.asarray(src["arrays"][k])

    for name, _ in ordered:
        for model in CAMERA_MODELS:
            key = f"{model}__{name}"
            for k in ("pos", "vel", "acc", "yaw", "roll", "pitch", "tilt_deg",
                      "thrust_ratio", "t", "lean_req", "tilt_req", "z"):
                arrays[f"{model}__{name}__S2__{k}"] = arrays[f"{key}__{k}"]
            src = next(s for s in summary if s["model"] == model and s["path"] == name
                       and s["scene"] == "S1")
            summary.append({**src, "path": f"{name}__S2", "scene": "S2"})

    out_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out_dir / "paths.npz", **arrays)
    (out_dir / "paths_summary.json").write_text(json.dumps(summary, indent=1))

    # ------------------------------------------------------------- per-model inputs
    cache: dict = {}
    for scene in SCENES:
        src = x01._first_frame(scene)
        for model, c in CAMERA_MODELS.items():
            dst = data_dir / model / "frames" / f"{scene}.png"
            if c["picture"] == "own":
                matching_picture(src, dst, c["size"])
            else:
                x01.prepare_image(src, dst, c["size"])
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
                    and s["scene"] == scene)
        meta = dict(meta)
        meta["conditioning_frame"] = SCENES[scene]
        meta["start_attitude"] = t01._start_attitude(meta, poses)
        meta["f_px"] = c["f_px"]
        meta["picture"] = c["picture"]
        (d / "meta.json").write_text(json.dumps(meta, indent=1))

    for model in CAMERA_MODELS:
        for name, _ in ordered:
            write_camera(model, f"{name}__S1", name, "S1")
            write_camera(model, f"{name}__S2", f"{name}__S2", "S2")

    counts = {}
    for model in CAMERA_MODELS:
        rows = [s for s in summary if s["model"] == model and s["scene"] == "S1"]
        counts[model] = {
            "paths": len(rows),
            "hover_pass": sum(1 for s in rows if s["hover"]["pass"]),
            "gain_eligible": sum(1 for s in rows if s["gain_eligible"]),
            "max_heading_step_deg": max(s["max_heading_step_deg"] for s in rows),
            "max_total_heading_change_deg": max(s["total_heading_change_deg"] for s in rows),
            "peak_tilt_min_deg": min(s["peak_tilt_deg"] for s in rows),
            "peak_tilt_max_deg": max(s["peak_tilt_deg"] for s in rows),
        }
    manifest = {"n_paths": len(ordered), "n_swaps": len(ordered),
                "protocol": {"frames": FRAMES, "fps": FPS, "rest_s": T_REST,
                             "active_end_s": T_END, "v0_camera": V0_CAMERA,
                             "hold_heading_floor_ms": 0.2},
                "filter": {"heading_step_max_deg": HEADING_STEP_MAX_DEG,
                           "heading_total_max_deg": HEADING_TOTAL_MAX_DEG,
                           "heading_total_definition": HEADING_TOTAL_DEFINITION,
                           "envelope": ENVELOPE, "p2_envelope": P2_DATA_ENVELOPE,
                           "gain_eligibility": "t3_common.score on commanded own lean"},
                "counts": counts}
    (data_dir / "manifest.json").write_text(json.dumps(manifest, indent=1))
    return summary, manifest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "results/t12"))
    ap.add_argument("--data", default=str(ROOT / "data/t12"))
    args = ap.parse_args()
    summary, manifest = build(Path(args.out), Path(args.data))
    print(json.dumps(manifest["counts"], indent=1))
    print(f"wrote {args.out}/paths.npz, paths_summary.json and {args.data}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
