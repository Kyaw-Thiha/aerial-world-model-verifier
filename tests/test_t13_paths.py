"""T13 path set, bands, arms and input-writer checks (CPU, no GPU)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import t01_paths as t01  # noqa: E402
import t12_paths as t12  # noqa: E402
import t13_inputs as ti  # noqa: E402
import t13_paths as t13  # noqa: E402
from experiments.t3_common import score  # noqa: E402
from src.depicted import retilt  # noqa: E402
from src.perception.frames import camera_to_body_pitched  # noqa: E402
from src.verdict.lean import principal_spread_deg, roll_pitch_to_lean  # noqa: E402

RESULTS = ROOT / "results/t13"
KEYS = ("pos", "vel", "acc", "yaw", "roll", "pitch", "tilt_deg", "lean_req",
        "tilt_req", "t")


def _summary() -> list[dict]:
    return json.loads((RESULTS / "paths_summary.json").read_text())


def _arrays():
    return np.load(RESULTS / "paths.npz")


def _path_arrays(d, name: str) -> dict[str, np.ndarray]:
    return {k: np.asarray(d[f"{name}__{k}"]) for k in KEYS}


def _wrap(a: np.ndarray) -> np.ndarray:
    return (a + np.pi) % (2 * np.pi) - np.pi


def test_path_set_is_24_with_eight_per_level_and_mixed_families():
    rows = _summary()
    assert len(rows) == 24
    assert [r["path"] for r in rows] == (
        [f"g{i}" for i in range(1, 9)] + [f"m{i}" for i in range(1, 9)]
        + [f"s{i}" for i in range(1, 9)])
    for level, prefix in (("gentle", "g"), ("medium", "m"), ("steep", "s")):
        lv = [r for r in rows if r["level"] == level]
        assert len(lv) == 8
        assert [r["path"] for r in lv] == [f"{prefix}{i}" for i in range(1, 9)]
        assert [r["family"] for r in lv] == list(t13.SLOT_FAMILIES)
    d = _arrays()
    for r in rows:
        for k in KEYS:
            assert f"{r['path']}__{k}" in d.files, (r["path"], k)
        for k in ("level", "family", "v0", "requested_peak_deg", "peak_tilt_req_deg",
                  "spread", "peak_required_roll_deg", "max_heading_step_deg",
                  "total_heading_change_deg", "old_eligible"):
            assert k in r, (r["path"], k)


def test_bands_margin_and_peaks_spread_over_each_band():
    rows = _summary()
    for level, (lo, hi) in t13.BANDS.items():
        peaks = [r["peak_tilt_req_deg"] for r in rows if r["level"] == level]
        assert len(peaks) == 8
        assert all(lo + t13.BAND_MARGIN_DEG <= p <= hi - t13.BAND_MARGIN_DEG
                   for p in peaks), (level, peaks)
        assert max(peaks) - min(peaks) >= (hi - lo) - 1.5, (level, peaks)
        assert len({round(p, 2) for p in peaks}) >= 7, (level, peaks)


def test_filter_eligibility_hover_and_arrays_agree_with_summary():
    rows = _summary()
    d = _arrays()
    for r in rows:
        name = r["path"]
        t = np.asarray(d[f"{name}__t"], float)
        assert len(t) == t13.FRAMES and np.isclose(np.median(np.diff(t)), t13.DT)
        yaw = np.asarray(d[f"{name}__yaw"], float)
        hm = t12.heading_metrics(yaw)
        assert hm["max_heading_step_deg"] <= t12.HEADING_STEP_MAX_DEG, name
        assert hm["total_heading_change_deg"] <= t12.HEADING_TOTAL_MAX_DEG, name
        assert np.isclose(r["max_heading_step_deg"], hm["max_heading_step_deg"]), name
        assert np.isclose(r["total_heading_change_deg"],
                          hm["total_heading_change_deg"]), name

        lean_req = np.asarray(d[f"{name}__lean_req"], float)
        spread = principal_spread_deg(lean_req)
        assert len(lean_req) >= 24 and spread >= 2.0, (name, spread)
        assert np.isclose(r["spread"], spread), name
        assert r["eligible"] is True and r["filter_pass"] is True
        assert r["filter_reasons"] == [], name

        roll = np.asarray(d[f"{name}__roll"], float)
        pitch = np.asarray(d[f"{name}__pitch"], float)
        own = roll_pitch_to_lean(roll, pitch)
        sc = score(lean_req, own, np.asarray(d[f"{name}__tilt_req"], float))
        assert bool(sc["eligible"]) == bool(r["old_eligible"]), name
        if r["level"] == "gentle":
            assert r["old_eligible"] is False, name

        tilt_req = np.asarray(d[f"{name}__tilt_req"], float)
        assert np.isclose(np.nanmax(tilt_req), r["peak_tilt_req_deg"]), name
        assert np.isclose(np.degrees(np.nanmax(np.abs(roll))),
                          r["peak_required_roll_deg"]), name
        assert r["in_envelope"] is True and r["hover"]["pass"] is True
        assert r["peak_thrust_ratio"] <= 1.8
        assert r["peak_tilt_rate_deg_s"] <= 200.0

        # hover-start acceptance recomputed from the stored arrays
        h = t <= t01.HOVER_S + 1e-9
        vel = np.asarray(d[f"{name}__vel"], float)[h]
        acc = np.asarray(d[f"{name}__acc"], float)[h]
        q = acc + t01.G0 * np.array([0.0, 0.0, 1.0]) + t01.K_D * vel
        hover_lean = np.degrees(np.arctan2(np.linalg.norm(q[:, :2], axis=1), q[:, 2]))
        assert np.max(np.linalg.norm(vel, axis=1)) <= t01.HOVER_V_MAX
        assert np.max(np.linalg.norm(acc[:, :2], axis=1)) <= t01.HOVER_A_MAX
        assert np.max(hover_lean) <= t01.HOVER_LEAN_MAX_DEG


def test_no_t12_pair_and_no_speed_3_5():
    t12_pairs = {(f, float(p)) for n, f, p in t12.CANDIDATES
                 if n in t12.EXPECTED_PATHS}
    rows = _summary()
    for r in rows:
        fam, req = r["family"], float(r["requested_peak_deg"])
        assert not any(f == fam and abs(req - p) < 1e-9 for f, p in t12_pairs), r["path"]
        assert float(r["v0"]) != 3.5, r["path"]
    assert len({float(r["v0"]) for r in rows}) >= 4


def test_arms_attitudes_and_poses():
    rows = _summary()
    d = _arrays()
    R_bc = camera_to_body_pitched(0.0)[:3, :3]
    for r in rows:
        name = r["path"]
        a = _path_arrays(d, name)
        roll, pitch = a["roll"], a["pitch"]
        lean_cmd = ti.commanded_lean(roll, pitch)
        peak = float(ti.tilt_deg_from_lean(lean_cmd).max())
        assert np.isclose(peak, r["peak_tilt_req_deg"], atol=0.05), name

        r0, p0 = ti.arm_roll_pitch(roll, pitch, "none")
        assert np.allclose(r0, 0.0) and np.allclose(p0, 0.0), name

        rm, pm = ti.arm_roll_pitch(roll, pitch, "mirrored")
        assert np.allclose(rm, -roll) and np.allclose(pm, pitch), name
        lean_m = ti.commanded_lean(rm, pm)
        assert np.allclose(lean_m[:, 0], lean_cmd[:, 0])
        assert np.allclose(lean_m[:, 1], -lean_cmd[:, 1])

        rh, ph = ti.arm_roll_pitch(roll, pitch, "half")
        lean_h = ti.commanded_lean(rh, ph)
        err_h = float(retilt.error_deg(lean_cmd, lean_h).max())
        assert np.isclose(err_h, 0.5 * peak, atol=0.02), (name, err_h, peak)
        assert np.isclose(float(ti.tilt_deg_from_lean(lean_h).max()), 0.5 * peak,
                          atol=0.02), name

        ro, po = ti.arm_roll_pitch(roll, pitch, "onehalf")
        lean_o = ti.commanded_lean(ro, po)
        assert np.isclose(float(ti.tilt_deg_from_lean(lean_o).max()), 1.5 * peak,
                          atol=0.02), name

        rl, pl = ti.arm_roll_pitch(roll, pitch, "little5")
        lean_l = ti.commanded_lean(rl, pl)
        err_l = float(retilt.error_deg(lean_cmd, lean_l).max())
        assert np.isclose(err_l, 5.0, atol=0.02), (name, err_l)
        assert np.isclose(float(ti.tilt_deg_from_lean(lean_l).max()), peak - 5.0,
                          atol=0.02), name

        h = a["t"] <= t01.HOVER_S + 1e-9
        for arm in ti.ARMS:
            poses = ti.arm_poses(a, arm)
            assert poses.shape == (t13.FRAMES, 4, 4), (name, arm)
            assert np.isfinite(poses).all(), (name, arm)
            assert np.allclose(poses[:, :3, 3], a["pos"]), (name, arm)
            R_wb = poses[:, :3, :3] @ R_bc.T
            yaw_pose = np.arctan2(R_wb[:, 1, 0], R_wb[:, 0, 0])
            assert np.allclose(_wrap(yaw_pose - a["yaw"]), 0.0, atol=1e-4), (name, arm)
            tilt_pose = np.degrees(np.arccos(np.clip(R_wb[:, 2, 2], -1.0, 1.0)))
            assert np.max(tilt_pose[h]) < 0.5, (name, arm, np.max(tilt_pose[h]))
        none_poses = ti.arm_poses(a, "none")
        R_none = none_poses[:, :3, :3] @ R_bc.T
        none_tilt = np.degrees(np.arccos(np.clip(R_none[:, 2, 2], -1.0, 1.0)))
        assert np.max(none_tilt) < 1e-4, name


def test_test_plan_assignment():
    ids = ["p_c", "p_a", "p_b"]
    plan = ti.test_plan(ids)
    assert len(plan) == 24
    assert len({r["path"] for r in plan}) == 24
    k = len(ids)
    for r in plan:
        i = int(r["path"][1:])
        shift = ti.LEVEL_SHIFT[r["level"]]
        assert r["picture"] == sorted(ids)[(i - 1 + shift) % k]
    ids8 = [f"p{i:02d}" for i in range(8)]
    plan8 = ti.test_plan(ids8)
    for level in ("gentle", "medium", "steep"):
        pics = [r["picture"] for r in plan8 if r["level"] == level]
        assert sorted(pics) == ids8


def test_input_writer_layout_and_refusal(tmp_path):
    views = {}
    for model, size in (("solarwm", (864, 480)), ("sana", (1280, 704))):
        p = tmp_path / f"view_{model}.png"
        Image.new("RGB", size, (40, 80, 120)).save(p)
        views[model] = str(p)
    pics_yaml = tmp_path / "pictures.yaml"
    pics_yaml.write_text(yaml.safe_dump({"pictures": [{
        "id": "p01", "split": "dev", "prompt": "a plain photo", "place": "x",
        "view_solarwm": views["solarwm"], "view_sana": views["sana"],
    }], "rejected": []}))
    out = tmp_path / "inputs"
    written = ti.write_inputs("unit", [("g1", "p01", "half")], ["solarwm", "sana"],
                              "t13", out, pics_yaml)
    assert len(written) == 2
    clip = "g1__p01__half"
    for model, f_px in (("solarwm", 432.0), ("sana", 640.0)):
        d = out / "unit" / model / clip
        for fn in ("image.png", "poses.npy", "prompt.txt", "meta.json"):
            assert (d / fn).exists(), (model, fn)
        assert (d / "image.png").read_bytes() == Path(views[model]).read_bytes()
        assert (d / "prompt.txt").read_text() == "a plain photo"
        poses = np.load(d / "poses.npy")
        assert poses.shape == (t13.FRAMES, 4, 4) and poses.dtype == np.float32
        assert np.isfinite(poses).all()
        meta = json.loads((d / "meta.json").read_text())
        assert meta["path"] == "g1" and meta["level"] == "gentle"
        assert meta["picture"] == "p01" and meta["arm"] == "half"
        assert meta["model"] == model and meta["f_px"] == f_px
        assert meta["commanded_peak_deg"] > meta["arm_peak_deg"] > 0.0
        if model == "sana":
            assert np.array_equal(np.load(d / "camera.npy"), poses)
            intr = np.load(d / "intrinsics.npy")
            assert np.array_equal(intr, np.array([640.0, 640.0, 640.0, 352.0], np.float32))
    with pytest.raises(SystemExit):
        ti.write_inputs("unit", [("g1", "p01", "half")], ["solarwm"],
                        "t13", out, pics_yaml)
