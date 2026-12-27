"""Tests for the T13 real-flight window selection, geometry and scoring rehearsal."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.t13_real import (  # noqa: E402
    build_rows, camera_lean_file, check_frozen_git_clean, choose_windows,
    level_start_up, levels_for, load_frozen_config, load_windows, run_score,
    window_stats)
from experiments.t3_common import score  # noqa: E402
from src.depicted.retilt import error_deg, retilt_maps, target_lean  # noqa: E402
from src.depicted.uzh import published_mount  # noqa: E402
from src.generation.attitude import body_rotation  # noqa: E402
from src.verdict.lean import (  # noqa: E402
    depicted_lean_from_gravity, lean_to_roll_pitch, roll_pitch_to_lean)

E3 = np.array([0.0, 0.0, 1.0])


def _pitched_mount() -> np.ndarray:
    meta = json.loads((ROOT / "data/uzh/outdoor_forward_1/meta.json").read_text())
    R_cb, _ = published_mount(meta)
    return R_cb


def _required_series(n: int = 81) -> np.ndarray:
    """Smooth required lean over azimuths and tilts 3 to 18 degrees."""
    t = np.linspace(0.0, 4.2, n)
    tilt = np.radians(10.0 + 8.0 * np.sin(0.8 * t) + 2.0 * np.sin(2.3 * t))
    azim = 0.7 * t + 0.4
    return np.column_stack([np.sin(tilt) * np.cos(azim), np.sin(tilt) * np.sin(azim)])


def test_pitched_retilt_moves_true_tilt_exact():
    R_cb = _pitched_mount()
    lean_req = _required_series()
    roll, pitch = lean_to_roll_pitch(lean_req)
    R_bw = body_rotation(np.zeros(len(lean_req)), pitch, roll)
    R_cw_true = R_bw @ R_cb[None]
    for level, asked in (("zero_0", 0.0), ("little_2", 2.0), ("little_5", 5.0),
                         ("little_10", 10.0), ("much_2", 2.0), ("much_10", 10.0)):
        M = retilt_maps(lean_req, level, R_cb=R_cb)
        R_cw_new = R_cw_true @ M
        ups = np.einsum("nji,j->ni", R_cw_new, E3)
        lean_new = depicted_lean_from_gravity(ups, R_cb)
        expected = target_lean(lean_req, level)
        assert float(np.max(error_deg(lean_new, expected))) < 1e-5
        got = float(np.max(error_deg(lean_req, lean_new)))
        assert abs(got - asked) < 1e-4
    # the level-camera map would miss the real tilt of a pitched camera by about 2 degrees
    M_true = retilt_maps(lean_req, "little_5", R_cb=R_cb)
    M_level = retilt_maps(lean_req, "little_5")
    ups_true = np.einsum("nji,j->ni", R_cw_true @ M_true, E3)
    ups_level = np.einsum("nji,j->ni", R_cw_true @ M_level, E3)
    lean_true = depicted_lean_from_gravity(ups_true, R_cb)
    lean_level = depicted_lean_from_gravity(ups_level, R_cb)
    diff = float(np.max(error_deg(lean_true, lean_level)))
    assert diff > 0.05


def test_measured_start_attitude_gives_true_gain(tmp_path):
    R_cb = _pitched_mount()
    lean_req = _required_series()
    tilt_req = np.degrees(np.arcsin(np.clip(np.hypot(lean_req[:, 0], lean_req[:, 1]), 0, 1)))
    roll, pitch = lean_to_roll_pitch(lean_req)
    # truth attitude is a scaled and slightly tilted version of the required lean
    true_lean_body = roll_pitch_to_lean(0.8 * roll + 0.02, 0.8 * pitch - 0.015)
    r_t, p_t = lean_to_roll_pitch(true_lean_body)
    yaw = 0.3 * np.linspace(0.0, 1.0, len(lean_req))
    R_bw = body_rotation(yaw, p_t, r_t)
    R_cw = R_bw @ R_cb[None]
    up_cam = np.einsum("nji,j->ni", R_cw, E3)
    truth_lean = depicted_lean_from_gravity(up_cam, R_cb)
    true_gain = float(score(lean_req, truth_lean, tilt_req)["gain"])

    # the reader on the truth gravity, with the clip's own R_cb
    lean_reader = depicted_lean_from_gravity(up_cam, R_cb)
    assert abs(float(score(lean_req, lean_reader, tilt_req)["gain"]) - true_gain) < 1e-9

    # camera motion from DPVO rotations, started at the measured first-frame attitude
    A = body_rotation(0.5, 0.2, -0.1)[0]  # arbitrary DPVO world frame
    c2w = np.tile(np.eye(3), (len(lean_req), 1, 1))
    c2w = A[None] @ R_cw
    pose = tmp_path / "pose.npz"
    np.savez(pose, c2w=c2w, n_input=len(lean_req), n_pose=len(lean_req))
    u0 = level_start_up(lean_req, "zero_0", R_cb, up_cam[0])
    lean_cam = camera_lean_file(pose, R_cb, u0)
    assert lean_cam is not None
    gain_cam = float(score(lean_req, lean_cam, tilt_req)["gain"])
    assert abs(gain_cam - true_gain) < 1e-6
    # the level mount would misread the lean by degrees even when the gain barely moves
    wrong = depicted_lean_from_gravity(up_cam, np.asarray([[0, 0, 1], [-1, 0, 0], [0, -1, 0]],
                                                         float))
    assert float(np.max(error_deg(truth_lean, wrong))) > 1.0


def test_level_start_up_applies_edit():
    R_cb = _pitched_mount()
    lean_req = _required_series()
    roll, pitch = lean_to_roll_pitch(lean_req)
    R_bw = body_rotation(np.zeros(len(lean_req)), pitch, roll)
    up_cam = np.einsum("nji,j->ni", R_bw @ R_cb[None], E3)
    level = "little_5"
    M = retilt_maps(lean_req, level, R_cb=R_cb)
    u0 = level_start_up(lean_req, level, R_cb, up_cam[0])
    assert np.allclose(u0, M[0].T @ up_cam[0])
    # exact truth attitude makes the shown lean equal the target lean after the edit
    R_cw_new = R_bw @ R_cb[None] @ M
    ups = np.einsum("nji,j->ni", R_cw_new, E3)
    lean_new = depicted_lean_from_gravity(ups, R_cb)
    assert float(np.max(error_deg(lean_new, target_lean(lean_req, level)))) < 1e-5
    assert float(np.max(error_deg(lean_req, target_lean(lean_req, level)))) > 4.9


def test_window_choice_and_kind_alternation():
    cands = [
        {"seq": "b_seq", "start": 162, "spread_deg": 4.0, "eligible": True},
        {"seq": "b_seq", "start": 0, "spread_deg": 4.0, "eligible": True},
        {"seq": "b_seq", "start": 81, "spread_deg": 5.0, "eligible": True},
        {"seq": "b_seq", "start": 243, "spread_deg": 9.0, "eligible": False},
        {"seq": "a_seq", "start": 0, "spread_deg": 3.0, "eligible": True},
    ]
    kept = choose_windows(cands)
    assert [(c["seq"], c["start"]) for c in kept] == [
        ("a_seq", 0), ("b_seq", 0), ("b_seq", 81)]
    kinds = [levels_for(i)[0] for i in range(len(kept))]
    assert kinds == ["little", "much", "little"]
    assert levels_for(0)[1] == ["zero_0", "little_2", "little_5", "little_10"]
    assert levels_for(1)[1] == ["zero_0", "much_2", "much_5", "much_10"]
    peak, spread = window_stats(np.zeros((81, 2)))
    assert peak == 0.0 and spread == 0.0
    assert np.isnan(window_stats(np.full((81, 2), np.nan))[0])
    # spread is the covariance eigenvalue (ddof=1), as in experiments/t13_test.py
    g = np.random.default_rng(3)
    lean = g.normal(0.0, 0.3, (30, 2))
    lean[:, 1] = 0.5 * lean[:, 0] + 0.1 * lean[:, 1] + 0.05
    _, spread = window_stats(lean)
    want = np.degrees(np.sqrt(max(np.linalg.eigvalsh(np.cov(lean.T))[-1], 0.0)))
    assert abs(spread - want) < 1e-12
    pop = lean - lean.mean(0)
    ddof0 = np.degrees(np.sqrt(max(np.linalg.eigvalsh(pop.T @ pop / len(pop))[-1], 0.0)))
    assert abs(spread - ddof0) > 1e-4


def _synthetic_rehearsal(tmp_path: Path, check: str = "S3m") -> tuple[dict, Path, Path]:
    R_cb = _pitched_mount()
    lean_req = _required_series()
    t = np.linspace(0.0, 4.0, len(lean_req))
    yaw = 0.1 * t
    R_bw = body_rotation(yaw, np.zeros(len(lean_req)), np.zeros(len(lean_req)))
    # truth body attitude built directly from the required lean
    roll, pitch = lean_to_roll_pitch(lean_req)
    R_bw = body_rotation(yaw, pitch, roll)
    R_cw_true = R_bw @ R_cb[None]
    up_cam = np.einsum("nji,j->ni", R_cw_true, E3)
    truth_lean = depicted_lean_from_gravity(up_cam, R_cb)
    tilt_req = np.degrees(np.arcsin(np.clip(np.hypot(lean_req[:, 0], lean_req[:, 1]), 0, 1)))

    windows = []
    arrays = {}
    read_root = tmp_path / "read"
    motion_root = tmp_path / "motion"
    read_root.mkdir()
    motion_root.mkdir()
    for i, (clip_id, kind) in enumerate((("a_000", "little"), ("b_000", "much"))):
        levels = ["zero_0", f"{kind}_2", f"{kind}_5", f"{kind}_10"]
        R_cb_list = R_cb.tolist()
        windows.append({
            "id": clip_id, "model": "uzh", "tag": "forward", "seq": clip_id.split("_")[0],
            "start": 0, "peak_deg": float(tilt_req.max()),
            "spread_deg": 5.0, "kind": kind, "levels": levels, "f_px": 278.0,
            "fps": 15.07, "R_cb": R_cb_list, "up_cam_start": up_cam[0].tolist(),
            "n_mask": 81,
        })
        arrays[f"{clip_id}__lean_req"] = lean_req
        arrays[f"{clip_id}__tilt_req"] = tilt_req
        arrays[f"{clip_id}__truth_lean"] = truth_lean
        A = body_rotation(0.4, 0.1, -0.2)[0]
        for level in levels:
            M = retilt_maps(lean_req, level, R_cb=R_cb)
            R_cw = R_cw_true @ M
            # reader json gets world up in camera as gravity array
            ups = np.einsum("nji,j->ni", R_cw, E3)
            rec = {"center": ups.tolist(), "whole": ups.tolist(),
                   "mirror": ups.tolist(), "frames": len(ups)}
            (read_root / f"uzh__forward__{clip_id}__{level}.json").write_text(json.dumps(rec))
            c2w = A[None] @ R_cw
            for run in range(5):
                suffix = "" if run == 0 else f"__r{run}"
                np.savez(motion_root / f"uzh__forward__{clip_id}__{level}{suffix}.npz",
                         c2w=c2w, n_input=len(ups), n_pose=len(ups))
    wjson = tmp_path / "windows.json"
    wnpz = tmp_path / "windows.npz"
    wjson.write_text(json.dumps({"windows": windows}))
    np.savez(wnpz, **arrays)
    limits = {"reader_input": "whole", "S0": {"lo": 0.5, "hi": 1.5},
              "S3m": {"m": 1.0, "w": 0.15}}
    cfg_path = tmp_path / "frozen.yaml"
    cfg_path.write_text(yaml.safe_dump({
        "check": check, "limits": limits, "reader_input": "whole",
        "sizes": [0, 1, 2, 3, 5, 7.5, 10], "camera_runs": 5,
        "bootstrap_draws": 300, "seed": 7}))
    rule_path = tmp_path / "rule.yaml"
    rule_path.write_text(yaml.safe_dump({"errors": {"sizes_deg": [0, 2, 5, 10]}}))
    return {"config": cfg_path, "rule": rule_path, "windows_json": wjson,
            "windows_npz": wnpz, "read_root": read_root,
            "motion_root": motion_root}, tmp_path / "out", tmp_path / "T13_real.md"


def test_scoring_rehearsal_refuses_overwrite(tmp_path):
    paths, out, report = _synthetic_rehearsal(tmp_path)
    summary = run_score(**paths, out=out, report=report, check_git=False)
    assert summary["n_windows"] == 2
    assert summary["sizes"] == [0.0, 2.0, 5.0, 10.0]
    assert summary["bootstrap_draws"] == 300 and summary["seed"] == 7
    assert summary["frozen"]["all"]["cells"][0.0]["total"] == 2
    assert summary["frozen"]["all"]["cells"][10.0]["share"] == 1.0
    assert summary["frozen"]["all"]["false_rejections"]["caught"] == 0
    assert set(summary["frozen"]["all"]["cells"]) == {0.0, 2.0, 5.0, 10.0}
    text = report.read_text()
    assert "300 draws, seed 7" in text
    assert "| 1 deg |" not in text and "7.5 deg" not in text
    assert "start attitude given" in text
    assert "Measured attitude against required lean" in text
    assert "Today's rule S0" in text
    assert (out / "versions.csv").exists() and (out / "summary.json").exists()
    try:
        run_score(**paths, out=out, report=report, check_git=False)
        raise AssertionError("second run should refuse")
    except SystemExit:
        pass


def test_s0_config_loads_and_rows_match(tmp_path):
    paths, out, report = _synthetic_rehearsal(tmp_path, check="S0")
    cfg = load_frozen_config(paths["config"], paths["rule"])
    assert cfg["check"] == "S0" and cfg["camera_runs"] == 5
    assert cfg["sizes"] == [0.0, 2.0, 5.0, 10.0]
    assert cfg["bootstrap_draws"] == 300 and cfg["seed"] == 7
    assert cfg["limits"]["reader_input"] == "whole"
    _, windows = load_windows(paths["windows_json"], paths["windows_npz"])
    rows = build_rows(windows, cfg, paths["read_root"], paths["motion_root"])
    assert len(rows) == 8
    zero = [r for r in rows if r["size"] == 0.0]
    assert all(not r["frozen_rejected"] for r in zero)
    assert all(r["frozen_rejected"] for r in rows if r["size"] == 10.0)


def test_git_clean_check_refuses_dirty_tree(tmp_path):
    paths = ["configs/t13_test_frozen.yaml", "configs/t13_real_rule.yaml",
             "experiments/t13_real.py", "experiments/t13_score.py"]
    for rel in paths:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x = 1\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-q", "-m", "init"], cwd=tmp_path, check=True)
    check_frozen_git_clean(tmp_path)
    (tmp_path / paths[2]).write_text("x = 2\n")
    try:
        check_frozen_git_clean(tmp_path)
        raise AssertionError("dirty tree should refuse to score")
    except SystemExit as exc:
        assert "frozen files differ from HEAD" in str(exc)
