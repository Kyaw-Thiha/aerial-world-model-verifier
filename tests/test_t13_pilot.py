"""T13 picture pilot numbers and verdict rules (CPU, no GPU)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import t13_pilot as pilot  # noqa: E402

PICTURES = ROOT / "configs/t13_pictures.yaml"
RULE = ROOT / "configs/t13_pilot.yaml"
T12_PATHS = ROOT / "results/t12/paths.npz"


def _pictures() -> dict[str, dict]:
    return pilot.load_pictures(PICTURES)


def _rule() -> dict:
    return yaml.safe_load(RULE.read_text())


def _motion_for(paths_npz, path: str, dst: Path) -> None:
    geom = pilot.t12_score._geometry(paths_npz, path)
    R_cmd = geom["R_cmd"]
    R_est = np.einsum("ij,njk->nik", R_cmd[0].T, R_cmd)
    c2w = np.tile(np.eye(4), (len(R_est), 1, 1))
    c2w[:, :3, :3] = R_est
    dst.parent.mkdir(parents=True, exist_ok=True)
    n = len(R_est)
    np.savez(dst, c2w=c2w, t=np.arange(n, dtype=float) / 16.0, n_input=n,
             n_pose=n, fps=np.float32(16.0))


def test_expected_clips_follow_the_yaml():
    pics = _pictures()
    clips = pilot.expected_clips(_rule(), pics)
    assert len(clips) == 9
    pilot_rows = [c for c in clips if c["tag"] == "pilot"]
    assert len(pilot_rows) == 8
    for model, steps in (("solarwm", 4), ("sana", 20)):
        rows = [c for c in pilot_rows if c["model"] == model]
        assert {r["picture"] for r in rows} == {"p01", "p06", "p13", "uzh02"}
        assert all(r["steps"] == steps and r["path"] == "s_8" for r in rows)
    # SolarWM's release supports 4 steps only, so pilot_steps8 is left out
    assert not [c for c in clips if c["tag"] == "pilot_steps8"]
    s40 = [c for c in clips if c["tag"] == "pilot_steps40"]
    assert [(c["model"], c["picture"], c["steps"]) for c in s40] == [
        ("sana", "p01", 40)]


def test_heading_error_is_zero_for_matching_poses_on_both_paths(tmp_path):
    with np.load(T12_PATHS) as paths_npz:
        for path in ("s_8", "slalom_6"):
            motion = tmp_path / f"{path}.npz"
            _motion_for(paths_npz, path, motion)
            err = pilot.heading_error(paths_npz, path, motion)
            assert abs(err) < 1e-6, (path, err)


def test_pass_flags_ratio_and_missing(tmp_path):
    pics = _pictures()
    with np.load(T12_PATHS) as paths_npz:
        clip_id = "s_8__p01__correct"
        mp4 = tmp_path / "clips" / "solarwm" / "pilot" / clip_id / "clip.mp4"
        mp4.parent.mkdir(parents=True)
        mp4.write_bytes(b"")
        motion = tmp_path / "motion" / "pilot" / f"solarwm__pilot__{clip_id}__orig.npz"
        _motion_for(paths_npz, "s_8", motion)
        expected = [{"model": "solarwm", "tag": "pilot", "steps": 4,
                     "clip_id": clip_id, "path": "s_8", "picture": "p01"},
                    {"model": "sana", "tag": "pilot", "steps": 20,
                     "clip_id": "s_8__p06__correct", "path": "s_8", "picture": "p06"}]
        still = {str(mp4): {"still": False}}
        quality = {("solarwm", "pilot", clip_id): {"last_s_med": 52.5, "start_med": 70.0},
                   ("sana", "pilot", "s_8__p06__correct"):
                       {"last_s_med": 48.9, "start_med": 70.0}}
        rows = pilot.build_rows(expected, pics, still, quality, paths_npz,
                                tmp_path / "clips", tmp_path / "motion" / "pilot")
        a, b = rows
        assert a["pass_not_still"] and a["pass_heading"] and a["pass_quality"]
        assert a["pass_all"] and a["missing"] == []
        assert np.isclose(a["musiq_ratio"], 0.75)
        # 0.6986 is below the 70 % rule; both clip and motion are absent
        assert not b["pass_not_still"] and not b["pass_quality"] and not b["pass_all"]
        assert b["missing"] == ["clip", "motion"]


def test_verdict_step_and_greyscale_rules():
    pics = _pictures()
    base = {"path": "s_8", "tag": "pilot", "missing": [], "still": False,
            "heading_err_deg": 5.0, "pass_not_still": True, "pass_heading": True,
            "pass_quality": True, "pass_all": True, "musiq_last_s": 60.0,
            "musiq_start": 60.0}
    rows = []
    for model in ("solarwm", "sana"):
        for i, pid in enumerate(("p01", "p06", "p13", "uzh02")):
            r = {**base, "model": model, "clip_id": f"s_8__{pid}__correct",
                 "picture": pid, "split": pics[pid]["split"],
                 "greyscale": bool(pics[pid].get("greyscale"))}
            if model == "solarwm" and pid == "p13":
                r["pass_quality"] = r["pass_all"] = False
            if model == "sana" and pid == "p06":
                r["pass_heading"] = r["pass_all"] = False
            rows.append(r)
    verdict = pilot.model_verdict(rows, pics)
    assert verdict["solarwm"]["n_passed"] == 2 and verdict["solarwm"]["model_passes"]
    assert verdict["sana"]["n_passed"] == 2 and verdict["sana"]["model_passes"]

    # only sana has the more-steps comparison; diff 5.5 on p01
    rows.append({**base, "model": "sana", "tag": "pilot_steps40",
                 "clip_id": "s_8__p01__correct", "picture": "p01",
                 "steps": 40, "musiq_last_s": 65.5, "heading_err_deg": 9.0})
    steps = pilot.step_comparison(rows)
    assert steps["n_pairs"] == 1 and steps["complete"]
    assert steps["per_model"]["solarwm"]["supported"] is False
    assert np.isclose(steps["median_diff_musiq_last_s"], 5.5)
    assert steps["musiq_rise_at_least_5"] and steps["heading_within_15"]
    assert steps["rule_pass_excluding_money"]
    bad = [dict(r) for r in rows]
    bad[-1]["heading_err_deg"] = 20.0
    assert not pilot.step_comparison(bad)["rule_pass_excluding_money"]

    grey = pilot.greyscale_comparison(rows, pics)
    # solarwm uzh02 passes all here, colour p01/p06 pass all -> not worse
    assert grey["solarwm"]["clearly_worse"] is False
    assert grey["solarwm"]["uzh_can_join_test"] is True
    for r in rows:
        if r["model"] == "sana" and r["picture"] == "uzh02":
            r["pass_heading"] = False
    grey = pilot.greyscale_comparison(rows, pics)
    assert grey["sana"]["criteria"]["heading"]["clearly_worse"] is True
    assert grey["sana"]["clearly_worse"] is True
    assert grey["sana"]["uzh_can_join_test"] is False


def test_write_outputs_refuses_overwrite(tmp_path):
    out = tmp_path / "res"
    row = {k: "" for k in pilot.CSV_FIELDS}
    pilot.write_outputs(out, {"clips": []}, [row])
    assert (out / "pilot.json").exists() and (out / "pilot.csv").exists()
    with pytest.raises(SystemExit):
        pilot.write_outputs(out, {"clips": []}, [row])
