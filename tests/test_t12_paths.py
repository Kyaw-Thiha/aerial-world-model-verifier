"""T12 path set, filter and input-picture checks (CPU, no GPU)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))

import t01_paths as t01  # noqa: E402
import t12_paths as t12  # noqa: E402
import x01_common_paths as x01  # noqa: E402
from experiments.t3_common import score  # noqa: E402
from src.verdict.lean import world_to_yaw_frame  # noqa: E402

RESULTS = ROOT / "results/t12"
DATA = ROOT / "data/t12"


def _summary() -> list[dict]:
    return json.loads((RESULTS / "paths_summary.json").read_text())


def _arrays():
    return np.load(RESULTS / "paths.npz")


def test_path_set_is_25_and_every_path_passes_the_filter():
    rows = [r for r in _summary() if r["model"] == "solarwm" and r["scene"] == "S1"]
    assert [r["path"] for r in rows] == t12.EXPECTED_PATHS
    assert len(rows) == 25
    d = _arrays()
    for r in rows:
        name = r["path"]
        assert r["filter_pass"] and r["filter_reasons"] == [], name
        yaw = np.asarray(d[f"solarwm__{name}__yaw"], float)
        metrics = t12.heading_metrics(yaw)
        assert metrics["max_heading_step_deg"] <= t12.HEADING_STEP_MAX_DEG, name
        assert metrics["total_heading_change_deg"] <= t12.HEADING_TOTAL_MAX_DEG, name
        assert metrics["net_heading_change_deg"] <= t12.HEADING_TOTAL_MAX_DEG, name
        assert r["max_heading_step_deg"] == metrics["max_heading_step_deg"], name
        assert r["total_heading_change_deg"] == metrics["total_heading_change_deg"], name
        assert r["in_envelope"] and r["gain_eligible"], name
        own = world_to_yaw_frame(d[f"solarwm__{name}__z"][:, :2], yaw)
        sc = score(d[f"solarwm__{name}__lean_req"], own,
                   d[f"solarwm__{name}__tilt_req"])
        assert sc["eligible"], name
        assert 0.95 <= sc["gain"] <= 1.05, (name, sc["gain"])


def test_t01_paths_as_generated_fail_the_filter_and_match_old_data():
    d = _arrays()
    for name, family, peak in (("arc_10", "arc", 10.0), ("s_20", "s", 20.0)):
        r = t01.instantiate(family, peak, t12.FRAMES, t12.DT, t12.T_REST, t12.T_END,
                            t01.V0_CAMERA)
        poses = x01.c2w_positions(r["pos"], r["yaw"], r["roll"], r["pitch"]).astype(np.float32)
        old = np.load(ROOT / f"data/t01/solarwm/{name}__S1/poses.npy")
        assert np.array_equal(poses, old), name
        metrics = t12.heading_metrics(r["yaw"])
        assert metrics["max_heading_step_deg"] > t12.HEADING_STEP_MAX_DEG, name
        reasons = t12.filter_reasons({"in_envelope": True, "envelope_failures": []},
                                     metrics, True)
        assert "heading_step" in reasons, name
    # the clean set's own geometry is visibly gentler than T01's on the same path
    assert t12.heading_metrics(d["solarwm__arc_10__yaw"])["total_heading_change_deg"] < \
        t12.HEADING_TOTAL_MAX_DEG


def test_hover_frames_are_level():
    rows = [r for r in _summary() if r["model"] == "solarwm" and r["scene"] == "S1"]
    d = _arrays()
    for r in rows:
        name = r["path"]
        assert r["hover"]["pass"], name
        assert r["hover"]["max_required_lean_deg"] <= t01.HOVER_LEAN_MAX_DEG, name
        t = np.asarray(d[f"solarwm__{name}__t"], float)
        m = t <= t01.HOVER_S + 1e-9
        roll = np.degrees(np.asarray(d[f"solarwm__{name}__roll"], float))[m]
        pitch = np.degrees(np.asarray(d[f"solarwm__{name}__pitch"], float))[m]
        assert np.max(np.abs(roll)) < 0.5, (name, np.max(np.abs(roll)))
        assert np.max(np.abs(pitch)) < 0.5, (name, np.max(np.abs(pitch)))


def test_matching_picture_is_not_padded_and_has_432_px_focal():
    src = x01._first_frame("S1")
    im = Image.open(src).convert("RGB")
    w, h = im.size
    crop_h = int(round(h * t12.OWN_CROP_FRAC))
    top = (h - crop_h) // 2
    expect = np.asarray(im.crop((0, top, w, top + crop_h)).resize((864, 480), Image.BICUBIC))
    own = np.asarray(Image.open(DATA / "solarwm_own/frames/S1.png").convert("RGB"))
    assert own.shape == (480, 864, 3)
    assert np.array_equal(own, expect)
    assert np.array_equal(own, np.asarray(Image.open(
        DATA / "solarwm_own/arc_10__S1/image.png").convert("RGB")))
    current = np.asarray(Image.open(DATA / "solarwm/frames/S1.png").convert("RGB"))
    assert current.shape == (480, 864, 3) and not np.array_equal(current, own)
    meta = json.loads((DATA / "solarwm_own/arc_10__S1/meta.json").read_text())
    assert meta["f_px"] == 432.0 and meta["picture"] == "own"


def test_input_directories_and_s2_exist_for_all_three_groups():
    for model, f_px in (("solarwm", 240.0), ("solarwm_own", 432.0), ("sana", 352.0)):
        for name in t12.EXPECTED_PATHS:
            for scene in ("S1", "S2"):
                d = DATA / model / f"{name}__{scene}"
                for fn in ("image.png", "poses.npy", "prompt.txt", "meta.json"):
                    assert (d / fn).exists(), (model, name, scene, fn)
                meta = json.loads((d / "meta.json").read_text())
                assert meta["f_px"] == f_px and meta["scene"] == scene
                poses = np.load(d / "poses.npy")
                assert poses.shape == (t12.FRAMES, 4, 4)
                if model == "sana":
                    assert np.array_equal(np.load(d / "camera.npy"), poses)
                    intr = np.load(d / "intrinsics.npy")
                    assert intr[0] == 352.0 and intr[1] == 352.0
    for name in t12.EXPECTED_PATHS:
        assert np.array_equal(np.load(DATA / f"solarwm/{name}__S1/poses.npy"),
                              np.load(DATA / f"solarwm_own/{name}__S1/poses.npy"))
