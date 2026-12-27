"""Tests for T13 scoring: synthetic series, limits, LOPO, smallest error and dev run."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from experiments.t13_dev import main as dev_main
from experiments.t13_score import (CHECKS, camera_lean, combined_stats, decision,
                                   decisions, fit_limits, lopo_decisions, lopo_limits,
                                   reader_input_choice, reader_leans, smallest_error)
from src.depicted.retilt import target_lean
from src.generation.attitude import body_rotation
from src.perception.frames import camera_to_body_pitched

ROOT = Path(__file__).resolve().parents[1]
R_CB = camera_to_body_pitched(0.0)


def _lean_signal(n: int = 81) -> tuple[np.ndarray, np.ndarray]:
    t = np.arange(n) / 16.0
    lean = np.column_stack([0.25 * np.sin(2 * np.pi * t / 3.0),
                            -0.15 * np.sin(2 * np.pi * t / 4.0 + 0.3)])
    lean[:3] = 0.0
    lean[-1] = 0.0
    tilt = np.degrees(np.arcsin(np.hypot(lean[:, 0], lean[:, 1])))
    return lean, tilt


def _gravity_from_lean(lean: np.ndarray) -> np.ndarray:
    roll = -np.arcsin(np.clip(lean[:, 1], -1.0, 1.0))
    cos_r = np.cos(roll)
    pitch = np.arcsin(np.clip(lean[:, 0] / np.where(np.abs(cos_r) > 1e-9, cos_r, np.nan),
                              -1.0, 1.0))
    ub = np.column_stack([-np.sin(pitch), np.sin(roll) * np.cos(pitch),
                          np.cos(roll) * np.cos(pitch)])
    return ub @ R_CB


def _pose_from_lean(lean: np.ndarray) -> np.ndarray:
    roll = -np.arcsin(np.clip(lean[:, 1], -1.0, 1.0))
    cos_r = np.cos(roll)
    pitch = np.arcsin(np.clip(lean[:, 0] / np.where(np.abs(cos_r) > 1e-9, cos_r, np.nan),
                              -1.0, 1.0))
    R_bw = body_rotation(np.zeros(len(lean)), pitch, roll)
    R_cw = R_bw @ R_CB[None]
    c2w = np.tile(np.eye(4), (len(lean), 1, 1))
    c2w[:, :3, :3] = R_cw
    return c2w


def _zero_row(path: str, camera_gain: float, reader_gain: float = 1.0,
              s3: float = 1.0, s4: float = 0.0, size: float = 0.0,
              kind: str = "zero", correct: bool = True) -> dict:
    row = {
        "model": "solarwm", "tag": "t", "path": path, "clip": f"{path}__S1",
        "level": kind, "size": size, "kind": kind, "correct": correct, "eligible": True,
        "tilt_group": "medium", "required_tilt_deg": 15.0,
    }
    for name in ("center", "whole", "mirror"):
        row[f"reader_gain_{name}"] = reader_gain
        row[f"s3_gain_{name}"] = s3
        row[f"s4_rms_{name}"] = s4
    row["camera_gain"] = camera_gain
    return row


def test_perfect_scaled_and_constant_offset_series():
    lean, tilt = _lean_signal()
    perfect = combined_stats(lean, lean, lean, tilt)
    assert perfect["s3_gain"] == pytest.approx(1.0, abs=1e-9)
    assert perfect["s4_rms"] < 1e-6

    linear_scaled = combined_stats(0.7 * lean, 0.7 * lean, lean, tilt)
    assert linear_scaled["s3_gain"] == pytest.approx(0.7, rel=1e-9)

    scaled_lean = target_lean(lean, "little_5")
    scaled = combined_stats(scaled_lean, scaled_lean, lean, tilt)
    want = ((lean - lean.mean(0)) * (scaled_lean - scaled_lean.mean(0))).sum() \
        / ((lean - lean.mean(0)) ** 2).sum()
    assert scaled["s3_gain"] == pytest.approx(want, rel=1e-9)
    assert scaled["s3_gain"] < 0.95

    offset = np.array([0.04, -0.03])
    const = combined_stats(lean + offset, lean, lean, tilt)
    assert const["s3_gain"] == pytest.approx(1.0, abs=1e-9)
    assert const["s4_rms"] == pytest.approx(perfect["s4_rms"], abs=1e-9)


def test_limit_rejects_at_most_floor_five_percent_of_fit_clips():
    rng = np.random.default_rng(7)
    n = 40
    rows = []
    for i in range(n):
        rows.append(_zero_row(
            f"p{i % 5}", camera_gain=1.0 + 0.1 * rng.standard_normal(),
            reader_gain=1.0 + 0.1 * rng.standard_normal(),
            s3=1.0 + 0.1 * rng.standard_normal(),
            s4=abs(0.1 * rng.standard_normal())))
    limits = fit_limits(rows, "center")
    allowed = int(np.floor(0.05 * n))
    for check in ("S1", "S2", "S3", "S4", "S5"):
        assert int(decisions(rows, check, limits).sum()) <= allowed


def test_left_out_path_never_enters_its_own_fit():
    rows = [
        _zero_row("A", camera_gain=100.0),
        _zero_row("B", camera_gain=0.9),
        _zero_row("C", camera_gain=1.0),
        _zero_row("D", camera_gain=1.1),
    ]
    by_path = lopo_limits(rows, "center")
    without_a = fit_limits([r for r in rows if r["path"] != "A"], "center")
    assert by_path["A"]["S1"]["m"] == pytest.approx(without_a["S1"]["m"])
    assert by_path["A"]["S1"]["w"] == pytest.approx(without_a["S1"]["w"])
    assert decision(rows[0], "S1", by_path["A"]) is True
    assert decision(rows[0], "S1", fit_limits(rows, "center")) is False
    dec = lopo_decisions(rows, "center", ("S1",))["S1"]
    assert dec.tolist() == [True, False, False, False]


def test_smallest_error_uses_straight_lines():
    # between 5 and 10 degrees: share 0.65 -> 0.8 needs 3/5 of the way
    assert smallest_error({0: 0.05, 2: 0.25, 5: 0.65, 10: 0.90}) == pytest.approx(8.0)
    # between 0 and 2 degrees
    assert smallest_error({0: 0.05, 2: 0.85, 5: 0.9, 10: 0.95}) == pytest.approx(
        (0.8 - 0.05) / (0.85 - 0.05) * 2.0)
    assert smallest_error({0: 0.05, 2: 0.25, 5: 0.65, 10: 0.79}) is None


def test_missing_reading_rejects_at_size_zero_and_misses_elsewhere():
    rows = [_zero_row(f"p{i}", camera_gain=1.0) for i in range(4)]
    limits = fit_limits(rows, "center")
    missing_zero = _zero_row("p0", camera_gain=np.nan)
    missing_zero["reader_gain_center"] = np.nan
    missing_zero["s3_gain_center"] = np.nan
    missing_zero["s4_rms_center"] = np.nan
    missing_err = _zero_row("p0", camera_gain=np.nan, size=2.0, kind="little")
    missing_err["reader_gain_center"] = np.nan
    missing_err["s3_gain_center"] = np.nan
    missing_err["s4_rms_center"] = np.nan
    for check in CHECKS:
        assert decision(missing_zero, check, limits) is True
        assert decision(missing_err, check, limits) is False


def test_camera_motion_npz_under_ninety_percent_is_unusable(tmp_path):
    lean, _ = _lean_signal()
    c2w = _pose_from_lean(lean)
    for n_pose, expected_none in ((72, True), (73, False)):
        p = tmp_path / f"pose_{n_pose}.npz"
        np.savez(p, c2w=c2w[:n_pose], t=np.arange(n_pose) / 16.0,
                 n_input=len(lean), n_pose=n_pose, fps=16.0)
        got = camera_lean(p)
        assert (got is None) is expected_none
        if got is not None:
            assert len(got) == n_pose


def test_reader_json_and_reader_input_choice(tmp_path):
    lean, tilt = _lean_signal()
    rec = {"frames": len(lean), "center": _gravity_from_lean(lean).tolist(),
           "whole": _gravity_from_lean(lean + 0.01).tolist(),
           "mirror": _gravity_from_lean(lean - 0.01).tolist()}
    p = tmp_path / "r.json"
    p.write_text(json.dumps(rec))
    got = reader_leans(p)
    assert set(got) == {"center", "whole", "mirror"}
    assert np.allclose(got["center"], lean, atol=1e-9)

    rows = []
    for i in range(4):
        row = _zero_row(f"p{i}", camera_gain=1.0)
        row["reader_gain_center"] = 1.0 + 0.01 * i
        row["reader_gain_whole"] = 1.0 + 0.2 * i
        row["reader_gain_mirror"] = 1.0 + 0.1 * (-1) ** i
        rows.append(row)
    chosen, stats = reader_input_choice(rows)
    assert chosen == "center"
    assert stats["center"]["std"] < stats["whole"]["std"]


def _write_fixture(tmp_path: Path):
    paths_npz = np.load(ROOT / "results/t12/paths.npz")
    jobs_dir = tmp_path / "jobs"
    jobs_dir.mkdir()
    read_dev = tmp_path / "read_dev"
    motion_dev = tmp_path / "motion_dev"
    poses_dev = tmp_path / "poses_dev"
    read_h04 = tmp_path / "read_h04"
    motion_h04 = tmp_path / "motion_h04"
    crop_cause = tmp_path / "crop_cause.json"
    crop_cause.write_text(json.dumps({"clips": 10, "median_difference_gain": 0.018,
                                      "threshold": 0.05, "verdict": "lost view"}))

    dev_paths = ["arc_12", "s_16", "slalom_20", "accel_brake_15"]
    center_factors = [0.4, 0.6, 1.0, 1.6]
    dev_jobs = []
    for model, tag in (("solarwm", "t12f_own_s42"), ("sana", "t12f_sana_s42")):
        for k, path in enumerate(dev_paths):
            clip = f"{path}__S1"
            kind = "little" if k % 2 == 0 else "much"
            levels = ["orig", "zero_0", f"{kind}_2", f"{kind}_5", f"{kind}_10"]
            if model == "solarwm" and path == "arc_12":
                levels += ["late_4", "constp_5", "constr_5"]
            dev_jobs.append({"job": "dev", "model": model, "tag": tag, "clip_id": clip,
                             "f_px": 432.0, "levels": levels})
            lr = np.asarray(paths_npz[f"solarwm__{path}__lean_req"], dtype=float)
            lr_job = np.where(np.isfinite(lr), lr, 0.0)
            p = (poses_dev / ("poses_fov90" if model == "solarwm" else "poses_fov122.38")
                 / model / tag / f"{clip}.npz")
            p.parent.mkdir(parents=True, exist_ok=True)
            np.savez(p, c2w=_pose_from_lean(lr_job), t=np.arange(len(lr_job)) / 16.0,
                     n_input=len(lr_job), n_pose=len(lr_job), fps=16.0)
            for level in levels:
                shown = target_lean(lr_job, "zero_0" if level == "orig" else level)
                g_whole = _gravity_from_lean(shown).tolist()
                # centre exists for most levels; mirror is omitted throughout
                rec = {"frames": len(shown), "whole": g_whole}
                omit_center = (k == 0 and model == "solarwm" and level.endswith("_5"))
                if not omit_center:
                    g_center = _gravity_from_lean(shown * center_factors[k]).tolist()
                    rec["center"] = g_center
                rf = read_dev / f"{model}__{tag}__{clip}__{level}.json"
                rf.parent.mkdir(parents=True, exist_ok=True)
                rf.write_text(json.dumps(rec))
                if level != "orig":
                    mp = motion_dev / f"{model}__{tag}__{clip}__{level}.npz"
                    mp.parent.mkdir(parents=True, exist_ok=True)
                    np.savez(mp, c2w=_pose_from_lean(shown),
                             t=np.arange(len(shown)) / 16.0, n_input=len(shown),
                             n_pose=len(shown), fps=16.0)
    (jobs_dir / "dev_read.json").write_text(json.dumps(dev_jobs))

    h04_csv = list(csv.DictReader(open(ROOT / "results/n04/clips.csv")))
    chosen = []
    for arm in ("B_level", "C_mirrored_roll"):
        for r in h04_csv:
            if r["arm"] == arm and r["draw"] == "0" and r["path"].startswith("main_arc_10"):
                chosen.append(r)
                break
    hp = np.load(ROOT / "results/h04/paths/paths.npz", allow_pickle=True)
    h04_jobs = []
    for r in chosen:
        clip = r["clip"]
        h04_jobs.append({"job": "h04", "model": "h04", "tag": "gen", "clip_id": clip,
                         "f_px": 432.0, "levels": ["orig"]})
        lr = np.asarray(hp["arc_10__lean_req_w037"], dtype=float)
        lr_job = np.where(np.isfinite(lr), lr, 0.0)
        h04_jobs[-1]["levels"] = ["zero_0"]
        h04_jobs[-1]["lean_req"] = np.zeros_like(lr_job).tolist()
        if r["arm"] == "B_level":
            shown = np.zeros_like(lr_job)
        else:
            shown = lr_job.copy()
            shown[:, 1] *= -1.0
        g = _gravity_from_lean(shown).tolist()
        rf = read_h04 / f"h04__gen__{clip}__zero_0.json"
        rf.parent.mkdir(parents=True, exist_ok=True)
        rf.write_text(json.dumps({"frames": len(shown), "center": g,
                                  "whole": g}))
        motion_h04.mkdir(parents=True, exist_ok=True)
        np.savez(motion_h04 / f"h04__gen__{clip}__zero_0.npz",
                 c2w=_pose_from_lean(shown),
                 t=np.arange(len(shown)) / 16.0, n_input=len(shown),
                 n_pose=len(shown), fps=16.0)
    (jobs_dir / "h04_zero.json").write_text(json.dumps(h04_jobs))
    return (jobs_dir, read_dev, motion_dev, poses_dev, read_h04, motion_h04,
            crop_cause, len(dev_jobs), sum(len(j["levels"]) for j in dev_jobs))


def test_t13_dev_end_to_end_on_synthetic_readings(tmp_path):
    (jobs_dir, read_dev, motion_dev, poses_dev, read_h04, motion_h04,
     crop_cause, n_clips, n_versions) = _write_fixture(tmp_path)
    out = tmp_path / "out"
    report = tmp_path / "T13_sensitivity_dev.md"
    argv = ["--out", str(out), "--report", str(report),
            "--jobs-dir", str(jobs_dir), "--read-dev", str(read_dev),
            "--motion-dev", str(motion_dev), "--poses-dev", str(poses_dev),
            "--read-h04", str(read_h04), "--motion-h04", str(motion_h04),
            "--crop-cause", str(crop_cause)]
    assert dev_main(argv) == 0
    for name in ("versions.csv", "tool_check.json", "reader_input.json", "checks.csv",
                 "h04.json", "choice.json"):
        assert (out / name).exists()
    assert report.exists()
    tool = json.loads((out / "tool_check.json").read_text())
    assert tool["pass"] is True
    assert tool["reader"]["pass"] is True and tool["camera"]["pass"] is True
    choice = json.loads((out / "choice.json").read_text())
    assert choice["winner"] in CHECKS
    assert set(choice["final_limits"]) >= {"S0", "S1", "S2", "S3", "S4", "S5"}
    reader_input = json.loads((out / "reader_input.json").read_text())
    assert reader_input["chosen"] == "whole"
    assert reader_input["options"]["center"]["std"] > reader_input["options"]["whole"]["std"]
    versions = list(csv.DictReader(open(out / "versions.csv")))
    assert len(versions) == n_versions
    assert all(r["reader_gain_mirror"] == "" for r in versions)
    assert all(r["reader_gain_center"] == "" for r in versions
               if r["model"] == "solarwm" and r["path"] == "arc_12"
               and r["level"].endswith("_5"))
    checks = list(csv.DictReader(open(out / "checks.csv")))
    assert {r["row_type"] for r in checks} == {"rate", "false_rejection", "smallest_error"}
    text = report.read_text()
    assert "Smallest error at 80% (deg)" in text
    assert "False rejections on untouched clips (level orig, centre crop, fixed S0 limits):" in text
    assert 'Cause test quoted from' in text and '"median_difference_gain": 0.018' in text
    h04 = json.loads((out / "h04.json").read_text())
    assert h04["level"] == "zero_0"
    assert set(h04["checks"]) == set(CHECKS)
    with pytest.raises(SystemExit):
        dev_main(argv)


def test_camera_lean_median_needs_five_usable_runs(tmp_path):
    from experiments.t13_score import camera_lean_median

    lean, _ = _lean_signal()
    noisy = []
    for k in range(9):
        y = lean * (1.0 + 0.01 * (k - 4))
        noisy.append(y)

    def save_run(name, y=None, drop=False):
        p = tmp_path / f"{name}.npz"
        if drop:
            return p
        c2w = _pose_from_lean(y if y is not None else lean)
        np.savez(p, c2w=c2w, t=np.arange(len(c2w)) / 16.0,
                 n_input=len(c2w), n_pose=len(c2w), fps=16.0)
        return p

    paths4 = [save_run(f"r{k}", noisy[k]) for k in range(4)]
    assert camera_lean_median(paths4) is None
    paths5 = [save_run(f"s{k}", noisy[k]) for k in range(5)]
    med5 = camera_lean_median(paths5)
    assert med5 is not None
    assert np.allclose(med5, noisy[2], atol=1e-9)

    # unusable (missing) files do not count toward the five usable runs
    paths9 = [save_run(f"t{k}", noisy[k]) for k in range(8)]
    paths9.append(save_run("bad", drop=True))
    med9 = camera_lean_median(paths9 + [save_run("extra4", noisy[4])])
    assert med9 is not None
    assert np.allclose(med9, noisy[4], atol=1e-9)
