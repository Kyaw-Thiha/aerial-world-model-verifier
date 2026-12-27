"""Count checks for the T13 test job command."""
from __future__ import annotations

import json

from experiments.t13_jobs import main


def test_test_jobs_counts(tmp_path):
    assert main(["test", "--out", str(tmp_path)]) == 0
    jobs = {p.stem: json.loads(p.read_text()) for p in tmp_path.glob("*.json")}
    assert set(jobs) == {
        "testA_read", "testA_motion", "testA_orig_motion",
        "testB_read", "testB_motion", "testB_orig_motion",
    }
    expect = {
        "testA_read": (48, 372), "testA_motion": (48, 324),
        "testA_orig_motion": (48, 48),
        "testB_read": (81, 81), "testB_motion": (81, 81),
        "testB_orig_motion": (81, 81),
    }
    for name, (n_jobs, n_levels) in expect.items():
        rows = jobs[name]
        assert len(rows) == n_jobs, name
        assert sum(len(r["levels"]) for r in rows) == n_levels, name
        if name.endswith("_read"):
            assert all(r["inputs"] == ["center", "whole"] for r in rows), name
    b = jobs["testB_read"]
    assert sum(r["model"] == "solarwm" for r in b) == 58
    assert sum(r["model"] == "sana" for r in b) == 23
    mirrored = {r["clip_id"].split("__")[0] for r in b
                if r["clip_id"].endswith("__mirrored")}
    assert "m7" not in mirrored and "s7" not in mirrored
    assert "m1" in mirrored and "s8" in mirrored
    assert all(r["levels"] == ["zero_0"] for r in jobs["testB_read"])
    assert all(r["levels"] == ["orig"] for r in jobs["testA_orig_motion"])
    assert all(r["levels"] == ["orig"] for r in jobs["testB_orig_motion"])
    # g1 is little and its peak is below 7.5 deg, so those two sizes are left out
    g1 = next(r for r in jobs["testA_read"]
              if r["model"] == "solarwm" and r["clip_id"].startswith("g1__"))
    assert g1["levels"] == ["orig", "zero_0", "little_1", "little_2",
                            "little_3", "little_5"]
    assert g1["src"].startswith("t13/solarwm/testA/")
    assert g1["f_px"] == 432.0
