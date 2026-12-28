"""Synthetic tests for T14 own-path rule and statistics."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from experiments.t14_own_path import (
    FPS, OLD_HI, OLD_LO, R_CB, _corr, _wrap_deg, classify_path, command_headings,
    expansion_from_points, image_summary, load_rule, motion_seen_share,
    new_tilt_wrong, path_limits, path_outcome_amended, path_stats,
    select_still_rule, seed44_jobs, still_by_candidate, still_candidates,
    tilt_wrong, two_readings, verdict_amended, verdict_for)

ROOT = Path(__file__).resolve().parents[1]


def _turn_case(omega=0.25, V=3.0, n=81, fps=FPS):
    """Horizontal flight with exact poses; body x follows the travel heading."""
    t = np.arange(n, dtype=float) / fps
    dt = 1.0 / fps
    omega_t = omega * (0.6 + 0.4 * np.sin(2.0 * np.pi * t / 4.0)) if omega else np.zeros(n)
    psi = np.concatenate([[0.0], np.cumsum(0.5 * (omega_t[1:] + omega_t[:-1]) * dt)])
    speed_t = V * (0.7 + 0.3 * np.sin(2.0 * np.pi * t / 5.0))
    c, s = np.cos(psi), np.sin(psi)
    vel = np.column_stack([speed_t * c, speed_t * s, np.zeros(n)])
    pos = np.vstack([[0.0, 0.0, 0.0], np.cumsum(0.5 * (vel[1:] + vel[:-1]) * dt, axis=0)])
    yaw = psi.copy()
    Rz = np.zeros((n, 3, 3))
    Rz[:, 0, 0], Rz[:, 0, 1] = c, -s
    Rz[:, 1, 0], Rz[:, 1, 1] = s, c
    Rz[:, 2, 2] = 1.0
    c2w = np.tile(np.eye(4), (n, 1, 1))
    c2w[:, :3, :3] = np.einsum("ij,njk,kl->nil", R_CB.T, Rz, R_CB)
    c2w[:, :3, 3] = (R_CB.T @ pos.T).T
    cmd = {"vel": vel, "acc": np.zeros((n, 3)), "yaw": yaw, "pos": pos,
           "roll": np.zeros(n), "pitch": np.zeros(n),
           "lean_req": np.zeros((n, 2)), "tilt_req": np.zeros(n)}
    return c2w, cmd


def test_rule_file_has_two_readings_and_new_limits():
    rule = load_rule()
    assert "two_readings" in rule["tilt_judgement"]
    assert "new_limits" in rule["tilt_judgement"]
    assert rule["population"]["suspect_paths"] == ["s7", "m1", "s2"]


def test_corr_and_wrap():
    x = np.arange(10, dtype=float)
    assert _corr(x, 2 * x + 1) == pytest.approx(1.0)
    assert _corr(x, -x) == pytest.approx(-1.0)
    assert math.isnan(_corr(x, np.ones_like(x)))
    assert _wrap_deg(np.array([0.0, 2 * np.pi, -2 * np.pi])).tolist() == \
        pytest.approx([0.0, 0.0, 0.0], abs=1e-9)


def test_command_headings_straight_has_no_turn():
    vel = np.tile([2.0, 0.0, 0.0], (81, 1))
    speed, heading, turn = command_headings(vel)
    assert np.allclose(speed, 2.0)
    assert np.nanmax(np.abs(turn)) < 1e-6
    assert np.allclose(heading, 0.0)


def test_path_stats_follows_synthetic_turn():
    c2w, cmd = _turn_case(omega=0.25)
    stats = path_stats(c2w, cmd)
    assert stats["poses_ok"]
    assert stats["moving_frames"] >= 40
    assert stats["direction_error_deg"] < 5.0
    assert stats["turn_testable"]
    assert stats["max_cmd_turn_deg"] > 10.0
    assert stats["turn_rate_corr"] > 0.5
    assert stats["speed_corr"] > 0.3
    assert abs(stats["body_travel_angle_median_deg"]) < 20.0
    assert stats["body_travel_angle_spread_deg"] < 20.0
    assert stats["own_path_readable"]
    speed = np.hypot(cmd["vel"][:, 0], cmd["vel"][:, 1])
    assert stats["v_avg"] == pytest.approx(float(np.mean(speed)))
    assert stats["lean"] is not None and stats["lean"].shape == (81, 2)


def test_path_stats_straight_skips_turn_and_stationary_is_not_moving():
    c2w, cmd = _turn_case(omega=0.0, V=3.0)
    straight = path_stats(c2w, cmd)
    assert straight["direction_error_deg"] < 5.0
    assert not straight["turn_testable"]
    assert math.isnan(straight["turn_rate_corr"])
    assert straight["speed_corr"] > 0.3
    still_c2w = c2w.copy()
    still_c2w[:, :3, 3] = 0.0
    still = path_stats(still_c2w, cmd)
    assert still["moving_frames"] == 0
    assert math.isnan(still["direction_error_deg"])


def test_motion_seen_share_and_image_summary():
    speed = np.full(81, 1.0)
    speed[:5] = 0.0
    mads = np.ones(80)
    share = motion_seen_share(mads, speed)
    assert share["motion_seen_share"] == pytest.approx(1.0)
    assert share["commanded_moving_pairs"] == 75
    share0 = motion_seen_share(np.zeros(80), speed)
    assert share0["motion_seen_share"] == pytest.approx(0.0)
    assert math.isnan(motion_seen_share(mads, np.zeros(81))["motion_seen_share"])

    low = image_summary(np.full(80, 0.7), np.full(80, 0.1))
    assert low["still"] is True
    edge = image_summary(np.array([0.7] * 20 + [1.5] * 60), np.full(80, 1.0))
    assert edge["moving_pair_fraction"] == pytest.approx(0.75)
    assert edge["still"] is False
    moving = image_summary(np.full(80, 0.7), np.full(80, 0.1))
    assert moving["still"] is True
    assert image_summary(np.full(80, 1.5), np.full(80, 0.1))["still"] is False


def test_expansion_from_points():
    center = np.array([100.0, 100.0])
    p0 = np.array([[140.0, 100.0], [60.0, 100.0], [100.0, 140.0], [100.0, 60.0]])
    p1 = center + 1.1 * (p0 - center)
    assert expansion_from_points(p0, p1, center) == pytest.approx(0.1)
    assert expansion_from_points(p0, p0, center) == pytest.approx(0.0)
    near = np.array([[101.0, 100.0], [99.0, 100.0], [100.0, 101.0]])
    assert math.isnan(expansion_from_points(near, near, center))


def _ref(path, model="solarwm", **kw):
    row = {"path": path, "model": model, "turn_testable": False,
           "direction_error_deg": 5.0, "turn_rate_corr": float("nan"),
           "speed_corr": 0.9, "motion_seen_share": 0.95,
           "reader_gain_command": 1.0, "camera_gain_command": 1.0}
    row.update(kw)
    return row


def test_path_limits_leave_judged_path_out():
    ref = [_ref("p1", direction_error_deg=99.0),
           _ref("p2", direction_error_deg=2.0),
           _ref("p3", direction_error_deg=4.0)]
    lim_p1 = path_limits(ref, "p1")
    lim_p2 = path_limits(ref, "p2")
    assert lim_p1["direction_error_upper_deg"] <= 4.0
    assert lim_p2["direction_error_upper_deg"] >= 4.0
    assert lim_p1["n_reference"] == 2


def test_classify_path_states():
    lim = {"direction_error_upper_deg": 20.0, "turn_corr_lower": -0.5,
           "speed_corr_lower": 0.2, "motion_seen_lower": 0.5}
    good = {"poses_ok": True, "moving_frames": 40, "direction_error_deg": 3.0,
            "turn_testable": False, "turn_rate_corr": float("nan"),
            "speed_corr": 0.8, "motion_seen_share": 0.9}
    assert classify_path(good, lim, False)[0] == "path flown"
    assert classify_path({**good, "motion_seen_share": 0.1}, lim, False)[0] == "nearly still"
    assert classify_path(good, lim, True)[0] == "nearly still"
    assert classify_path({**good, "direction_error_deg": 30.0}, lim, False)[0] == \
        "path not followed"
    assert classify_path({**good, "speed_corr": 0.0}, lim, False)[0] == "path not followed"
    assert classify_path({**good, "poses_ok": False}, lim, False)[0] == "unsure"
    assert classify_path({**good, "moving_frames": 5}, lim, False)[0] == "unsure"
    assert classify_path({**good, "turn_testable": True,
                          "turn_rate_corr": float("nan")}, lim, False)[0] == "unsure"
    assert classify_path({**good, "turn_testable": True,
                          "turn_rate_corr": -0.9}, lim, False)[0] == "path not followed"
    assert classify_path({**good, "turn_testable": True,
                          "turn_rate_corr": 0.7}, lim, False)[0] == "path flown"


def test_two_readings_and_verdict():
    lim = {"reader_lo": 0.5, "reader_hi": 1.5, "camera_lo": 0.4, "camera_hi": 1.6}
    low = two_readings(0.2, 0.1, lim)
    assert low["two_readings_agree_wrong"] and low["two_readings_side"] == "low"
    high = two_readings(1.9, 1.8, lim)
    assert high["two_readings_agree_wrong"] and high["two_readings_side"] == "high"
    mixed = two_readings(0.2, 1.8, lim)
    assert not mixed["two_readings_agree_wrong"]
    ok = two_readings(1.0, 1.0, lim)
    assert not ok["two_readings_agree_wrong"]

    assert verdict_for("path flown", True, True, True) == "mistake by the model"
    assert verdict_for("path flown", True, True, False) == "unsure"
    assert verdict_for("path flown", True, False, True) == "unsure"
    assert verdict_for("path flown", False, False, False) == "tilt agrees"
    assert verdict_for("nearly still", True, True, True) == "nearly still"
    assert verdict_for("path not followed", True, True, True) == "path not followed"


def test_tilt_wrong_and_new_limits():
    assert not tilt_wrong(1.0)
    assert tilt_wrong(0.2)
    assert tilt_wrong(2.0)
    assert not tilt_wrong(OLD_LO + 1e-6) and tilt_wrong(OLD_LO - 1e-6)
    assert not tilt_wrong(OLD_HI - 1e-6) and tilt_wrong(OLD_HI + 1e-6)
    choice = {"per_model": {"solarwm": {"centre": 0.93, "width": 0.48}}}
    assert not new_tilt_wrong(1.2, "solarwm", choice)
    assert new_tilt_wrong(1.5, "solarwm", choice)
    assert not new_tilt_wrong(1.5, "sana", choice)


def test_still_candidates_and_selection():
    row = {"mad_median": 0.7, "moving_pair_fraction": 0.25,
           "motion_seen_share": 0.3}
    flags = still_candidates(row, 0.5)
    assert flags == {"C1": False, "C2": True, "C3": False, "C4": True}
    rows = [
        {"job": "testA", "model": "solarwm", "path": "p1", "clip_id": "c1",
         "mad_median": 0.7, "moving_pair_fraction": 0.2, "motion_seen_share": 0.3},
        {"job": "testA", "model": "solarwm", "path": "p2", "clip_id": "c2",
         "mad_median": 2.0, "moving_pair_fraction": 0.3, "motion_seen_share": 0.9},
    ]
    s7 = {"job": "testA43", "model": "solarwm", "path": "s7", "clip_id": "s7",
          "mad_median": 0.7, "moving_pair_fraction": 0.25, "motion_seen_share": 0.3}
    limits = {"p1": {"motion_seen_lower": 0.5}, "p2": {"motion_seen_lower": 0.5},
              "s7": {"motion_seen_lower": 0.5}}
    chosen, table = select_still_rule(rows, s7, limits)
    # C2 and C4 both flag s7 and the same single correct row; C2 wins by order C2 before C4
    assert chosen == "C2"
    assert {o["candidate"] for o in table} == {"C1", "C2", "C3", "C4"}
    assert next(o for o in table if o["candidate"] == "C1")["flagged_correct"] == 1


def test_seed44_job_lists():
    jobs = seed44_jobs()
    assert set(jobs) == {"own_seed44_read.json", "own_seed44_motion.json",
                         "own_seed44_orig_motion.json"}
    read = jobs["own_seed44_read.json"]
    assert len(read) == 3
    assert {r["clip_id"] for r in read} == {
        "s7__p08__correct", "m1__p08__correct", "s2__p16__correct"}
    for r in read:
        assert r["job"] == "t14_seed44"
        assert r["tag"] == "t14S44"
        assert r["levels"] == ["orig", "zero_0"]
        assert r["inputs"] == ["whole"]
        assert r["src"].startswith("t14/solarwm/t14S44/")
        assert len(r["lean_req"]) == 81
    assert all(r["levels"] == ["zero_0"] for r in jobs["own_seed44_motion.json"])
    assert all(r["levels"] == ["orig"] for r in jobs["own_seed44_orig_motion.json"])


def test_body_travel_angle_flags_sideways_direction():
    c2w, cmd = _turn_case(omega=0.0, V=3.0)
    # swap camera rotation relative to travel so the recovered travel is 90 deg off the nose
    sideways = c2w.copy()
    yaw90 = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    rot = R_CB.T @ yaw90 @ R_CB
    sideways[:, :3, :3] = rot[None] @ sideways[:, :3, :3]
    stats = path_stats(sideways, cmd)
    assert abs(stats["body_travel_angle_median_deg"]) > 20.0
    assert not stats["own_path_readable"]


def test_amended_path_outcome():
    base = {"mad_median": 5.0, "moving_pair_fraction": 0.9,
            "motion_seen_share": 0.9, "heading_err_deg": 5.0}
    assert path_outcome_amended(base, "C2")[0] == "path flown"
    assert path_outcome_amended({**base, "mad_median": 0.7}, "C2")[0] == "nearly still"
    assert path_outcome_amended({**base, "mad_median": float("nan")}, "C2")[0] == "nearly still"
    assert path_outcome_amended({**base, "heading_err_deg": 20.0}, "C2")[0] == "path not followed"
    assert path_outcome_amended({**base, "heading_err_deg": float("nan")}, "C2")[0] == "unsure"
    assert still_by_candidate({"mad_median": 0.7, "moving_pair_fraction": 0.2}, "C1")
    assert not still_by_candidate({"mad_median": 0.7, "moving_pair_fraction": 0.25}, "C1")
    assert still_by_candidate({"mad_median": 0.7, "moving_pair_fraction": 0.25}, "C2")
    assert not still_by_candidate({"mad_median": 0.7, "moving_pair_fraction": 0.25}, "C3")


def test_amended_verdict():
    lim = {"reader_lo": 0.5, "reader_hi": 1.5, "camera_lo": 0.4, "camera_hi": 1.6}
    assert verdict_amended("nearly still", 0.0, 0.0, lim) == "nearly still"
    assert verdict_amended("path not followed", 0.0, 0.0, lim) == "path not followed"
    assert verdict_amended("path flown", 0.2, 0.1, lim) == "mistake by the model"
    assert verdict_amended("path flown", 1.0, 1.0, lim) == "tilt agrees"
    assert verdict_amended("path flown", 0.2, 1.0, lim) == "unsure"
    assert verdict_amended("path flown", 0.2, 0.1, lim, speed_unsure=True) == "unsure"
