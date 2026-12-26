"""Synthetic checks for the T10 own-mistake rule and heading-follow helper."""
from __future__ import annotations

import numpy as np

from experiments.t10_own_mistakes import heading_follow, own_mistake_table
from experiments.t3_second_method import R_CB
from src.generation.attitude import body_rotation


def _cmd(yaw_deg, n=21):
    yaw = np.deg2rad(np.linspace(0.0, yaw_deg, n))
    return yaw, body_rotation(yaw, np.zeros(n), np.zeros(n)) @ R_CB[None]


def _rel(R_cmd, yaw_shown_deg):
    n = len(R_cmd)
    yaw = np.deg2rad(np.linspace(0.0, yaw_shown_deg, n))
    R_world = body_rotation(yaw, np.zeros(n), np.zeros(n)) @ R_CB[None]
    return np.einsum("ij,njk->nik", R_cmd[0].T, R_world)


def _row(**kw):
    base = dict(set="h04", model="solarwm", path="arc_10", family="arc",
                eligible=True, still=False, reader_gain=0.2, cam_gain=0.2,
                cam_gain_own=0.2, turn_deg=60.0, slope=1.0, heading_err_deg=0.0,
                turn_deg_own=60.0, slope_own=1.0, heading_err_own=0.0,
                braking_path=False)
    base.update(kw)
    return base


def test_perfect_follow_passes_condition2():
    yaw, R_cmd = _cmd(60.0)
    R_est = _rel(R_cmd, 60.0)
    hf = heading_follow(R_est, R_cmd, np.ones(len(R_cmd)))
    assert abs(hf["commanded_turn_deg"] - 60.0) < 1e-6
    assert abs(hf["slope"] - 1.0) < 1e-6
    assert hf["heading_err_deg"] < 1e-6
    r = own_mistake_table([_row(turn_deg=hf["commanded_turn_deg"], slope=hf["slope"],
                                heading_err_deg=hf["heading_err_deg"])])[0]
    assert r["cond2"] and r["own_mistake"]


def test_half_rate_turn_fails_condition2():
    _, R_cmd = _cmd(60.0)
    R_est = _rel(R_cmd, 30.0)
    hf = heading_follow(R_est, R_cmd, np.ones(len(R_cmd)))
    assert abs(hf["slope"] - 0.5) < 1e-3
    assert hf["commanded_turn_deg"] >= 20.0
    r = own_mistake_table([_row(turn_deg=hf["commanded_turn_deg"], slope=hf["slope"],
                                heading_err_deg=hf["heading_err_deg"],
                                slope_own=hf["slope"], heading_err_own=hf["heading_err_deg"])])[0]
    assert not r["cond2"] and not r["own_mistake"]


def test_still_clip_is_not_counted():
    yaw, R_cmd = _cmd(0.0)
    hf = heading_follow(_rel(R_cmd, 0.0), R_cmd, np.ones(len(R_cmd)))
    rows = own_mistake_table([
        _row(still=True, turn_deg=hf["commanded_turn_deg"], slope=1.0, heading_err_deg=0.0),
    ])
    r = rows[0]
    assert not r["cond1"] and not r["own_mistake"]
    assert r["path_n_nonstill_eligible"] == 0 and not r["path_counts"]


def test_methods_on_opposite_sides_do_not_agree():
    same = own_mistake_table([_row(reader_gain=0.2, cam_gain=0.2, cam_gain_own=0.2)])[0]
    assert same["cond3"] and same["own_mistake"]
    opposite = own_mistake_table([_row(reader_gain=0.2, cam_gain=2.0, cam_gain_own=0.2)])[0]
    assert not opposite["cond3"] and not opposite["own_mistake"]
    high = own_mistake_table([_row(reader_gain=2.0, cam_gain=2.0, cam_gain_own=2.0)])[0]
    assert high["cond3"] and high["own_mistake"]


def test_only_one_focal_failing():
    # Heading passes at the picture focal only; condition 2 is an either-focal pass.
    one = own_mistake_table([_row(slope_own=0.5)])[0]
    assert one["cond2_picture"] and not one["cond2_own"]
    assert one["cond2"] and one["cond2_focal"] == "picture" and one["own_mistake"]
    own_only = own_mistake_table([_row(slope=0.5, slope_own=1.0)])[0]
    assert own_only["cond2"] and own_only["cond2_focal"] == "own"
    strict = own_mistake_table([_row(slope=0.5, slope_own=1.0)])[0]
    assert strict["own_mistake"] and not strict["own_mistake_strict"]
    # Condition 4 needs point 3 at both focals; one focal inside the band fails it.
    bad_focal = own_mistake_table([_row(cam_gain=0.2, cam_gain_own=1.0)])[0]
    assert bad_focal["cond3"] and not bad_focal["cond4"]
    assert not bad_focal["own_mistake"]


def test_path_counts_at_least_half_and_lists_any():
    two = own_mistake_table([
        _row(path="p", clip_id="a"),
        _row(path="p", clip_id="b", slope=0.5, slope_own=0.5),
    ])
    assert two[0]["path_counts"] and two[0]["path_any"]
    three = own_mistake_table([
        _row(path="q", clip_id="a"),
        _row(path="q", clip_id="b", slope=0.5, slope_own=0.5),
        _row(path="q", clip_id="c", slope=0.5, slope_own=0.5),
    ])
    assert not three[0]["path_counts"] and three[0]["path_any"]


def test_braking_path_never_counted():
    r = own_mistake_table([_row(path="accel_brake_10", family="accel_brake",
                                braking_path=True)])[0]
    assert r["braking_path"] and not r["own_mistake"]
    assert r["path_n_nonstill_eligible"] == 0 and not r["path_counts"]
