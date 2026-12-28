"""T14 assignment, arms, input writer and job-list checks (CPU, no GPU)."""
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

import t14_inputs as ti  # noqa: E402
import t14_jobs as tj  # noqa: E402

RESULTS = ROOT / "results/t14"


def _summary() -> list[dict]:
    return json.loads((RESULTS / "paths_summary.json").read_text())


def test_test_plan_assignment():
    ids = [f"q{i:02d}" for i in range(1, 9)]
    plan = ti.test_plan(ids)
    assert len(plan) == 24
    assert [r["path"] for r in plan] == (
        [f"ng{i}" for i in range(1, 9)] + [f"nm{i}" for i in range(1, 9)]
        + [f"ns{i}" for i in range(1, 9)])
    for level in ("gentle", "medium", "steep"):
        lv = [r for r in plan if r["level"] == level]
        pics = [r["picture"] for r in lv]
        assert sorted(pics) == ids
        assert len(set(pics)) == 8
    for q in ids:
        assert sum(r["picture"] == q for r in plan) == 3


def test_test_b_paths_are_medium_and_steep_with_mirrored_arms():
    rows = _summary()
    chosen = ti.test_b_paths(rows)
    assert len(chosen) == 8
    by_path = {r["path"]: r for r in rows}
    assert all(by_path[p]["level"] in ("medium", "steep") for p in chosen)
    assert all(float(by_path[p]["peak_required_roll_deg"]) >= 5.0 for p in chosen)
    assert sum(by_path[p]["level"] == "medium" for p in chosen) == 4
    assert sum(by_path[p]["level"] == "steep" for p in chosen) == 4
    assert all(by_path[p]["level"] != "gentle" for p in chosen)

    clips = ti.test_b_clips(rows)
    assert len(clips) == 16
    assert {(p, arm) for p, _, arm in clips} == (
        {(p, "none") for p in chosen} | {(p, "mirrored") for p in chosen})
    assert len({(p, pic, arm) for p, pic, arm in clips}) == len(clips)


def test_input_writer_layout_and_refusal(tmp_path):
    views = {}
    for model, size in (("solarwm", (864, 480)), ("sana", (1280, 704))):
        p = tmp_path / f"view_{model}.png"
        Image.new("RGB", size, (40, 80, 120)).save(p)
        views[model] = str(p)
    pics_yaml = tmp_path / "pictures.yaml"
    pics_yaml.write_text(yaml.safe_dump({"pictures": [{
        "id": "q01", "split": "test", "prompt": "a plain photo", "place": "x",
        "view_solarwm": views["solarwm"], "view_sana": views["sana"],
    }], "rejected": []}))
    out = tmp_path / "inputs"
    written = ti.write_inputs("testA", [("ng1", "q01", "half")], ["solarwm", "sana"],
                              "t14", out, pics_yaml)
    assert len(written) == 2
    clip = "ng1__q01__half"
    for model, f_px in (("solarwm", 432.0), ("sana", 640.0)):
        d = out / "testA" / model / clip
        for fn in ("image.png", "poses.npy", "prompt.txt", "meta.json"):
            assert (d / fn).exists(), (model, fn)
        assert (d / "image.png").read_bytes() == Path(views[model]).read_bytes()
        assert (d / "prompt.txt").read_text() == "a plain photo"
        poses = np.load(d / "poses.npy")
        assert poses.shape == (81, 4, 4) and poses.dtype == np.float32
        assert np.isfinite(poses).all()
        meta = json.loads((d / "meta.json").read_text())
        assert meta["path"] == "ng1" and meta["level"] == "gentle"
        assert meta["picture"] == "q01" and meta["arm"] == "half"
        assert meta["model"] == model and meta["f_px"] == f_px
        assert meta["source"] == "results/t14/paths.npz"
        if model == "sana":
            assert np.array_equal(np.load(d / "camera.npy"), poses)
            intr = np.load(d / "intrinsics.npy")
            assert np.array_equal(intr, np.array([640.0, 640.0, 640.0, 352.0], np.float32))
    with pytest.raises(SystemExit):
        ti.write_inputs("testA", [("ng1", "q01", "half")], ["solarwm"],
                        "t14", out, pics_yaml)


def test_job_lists_levels_and_constant_offset_option():
    paths_npz = np.load(RESULTS / "paths.npz")
    jobs = tj.test_jobs(paths_npz, 8.0)
    assert set(jobs) == set(tj.JOB_NAMES)
    assert len(jobs["testA_read"]) == 48
    assert len(jobs["testA_motion"]) == 48
    assert len(jobs["testA_orig_motion"]) == 48
    assert len(jobs["testB_read"]) == 32
    assert len(jobs["testB_motion"]) == 32
    assert len(jobs["testB_orig_motion"]) == 32

    names = sorted({r["path"] for r in _summary()})
    kinds = tj.path_kinds(names)
    const_a = tj.constant_levels(names, 8.0)
    b_paths = ti.test_b_paths(_summary())
    b_kinds = tj.path_kinds(b_paths)
    const_b = tj.constant_levels(b_paths, 8.0)

    for name, rows in jobs.items():
        is_a = name.startswith("testA")
        for job in rows:
            assert job["job"] == ("t14_testA" if is_a else "t14_testB")
            tag = "t14A" if is_a else "t14B"
            assert job["tag"] == tag
            assert job["src"] == f"t14/{job['model']}/{tag}/{job['clip_id']}"
            assert job["src_volume"] == "r"
            if "_read" in name:
                assert job["inputs"] == ["center", "whole"]
            if name.endswith("_orig_motion"):
                assert job["levels"] == ["orig"]
            elif "_motion" in name:
                assert "orig" not in job["levels"]
            else:
                assert job["levels"][0] == "orig"

    for job in jobs["testA_read"]:
        path = job["clip_id"].split("__")[0]
        peak = float(np.nanmax(np.asarray(paths_npz[f"{path}__tilt_req"], float)))
        assert job["levels"][:2] == ["orig", "zero_0"]
        assert "late_4" in job["levels"]
        assert const_a[path] in job["levels"]
        for size in tj.TEST_SIZES:
            lv = f"{kinds[path]}_{size:g}"
            if kinds[path] == "little" and size > peak + 1e-9:
                assert lv not in job["levels"], (path, lv)
            else:
                assert lv in job["levels"], (path, lv)

    for job in jobs["testB_read"]:
        path = job["clip_id"].split("__")[0]
        assert path in b_paths
        peak = float(np.nanmax(np.asarray(paths_npz[f"{path}__tilt_req"], float)))
        assert job["levels"][:2] == ["orig", "zero_0"]
        assert "late_4" in job["levels"]
        assert const_b[path] in job["levels"]
        for size in tj.TEST_SIZES:
            lv = f"{b_kinds[path]}_{size:g}"
            if b_kinds[path] == "little" and size > peak + 1e-9:
                assert lv not in job["levels"], (path, lv)
            else:
                assert lv in job["levels"], (path, lv)

    jobs6 = tj.test_jobs(paths_npz, 6.5)
    assert any("constp_6.5" in j["levels"] or "constr_6.5" in j["levels"]
               for j in jobs6["testA_read"])
    assert not any("constp_8" in j["levels"] or "constr_8" in j["levels"]
                   for j in jobs6["testA_read"])
