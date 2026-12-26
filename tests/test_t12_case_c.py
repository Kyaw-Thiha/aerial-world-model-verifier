"""Synthetic tests for T12 case C helpers."""
from __future__ import annotations

import numpy as np

from experiments.t12_case_c import (agreement_stats, heading_error_series,
                                    leave_one_path_out, path_bootstrap, spread_stats)
from experiments.t3_second_method import R_CB
from src.generation.attitude import body_rotation


def _rows(rg, cg, paths=None):
    if paths is None:
        paths = [f"p{i}" for i in range(len(rg))]
    return [{"path": p, "reader_gain": float(a), "cam_gain": float(b),
             "still": False, "braking_path": False}
            for p, a, b in zip(paths, rg, cg)]


def test_agreement_stats_pass_fail_and_sensitivity():
    ok = agreement_stats(_rows([0, 1, 2, 3, 4], [0, 1, 2, 3, 4]), bootstrap=False)
    assert ok["n_clips"] == 5 and ok["passed"]
    assert abs(ok["median_abs_diff"]) < 1e-12
    assert abs(ok["spearman"] - 1.0) < 1e-12
    rev = agreement_stats(_rows([0, 1, 2, 3, 4], [4, 3, 2, 1, 0]), bootstrap=False)
    assert not rev["passed"] and rev["spearman"] < 0
    shifted = agreement_stats(_rows([0, 1, 2, 3, 4], [0.3, 1.3, 2.3, 3.3, 4.3]),
                              bootstrap=False)
    assert abs(shifted["median_abs_diff"] - 0.3) < 1e-12
    assert not shifted["passed"]


def test_path_bootstrap_is_seeded_and_bounded():
    rows = _rows([0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
                 [0.12, 0.18, 0.35, 0.37, 0.55, 0.58])
    a = path_bootstrap(rows, n_boot=200, seed=1)
    b = path_bootstrap(rows, n_boot=200, seed=1)
    assert a == b
    assert a["n_boot"] > 0 and a["lo"] <= a["hi"]
    assert -1.0 <= a["lo"] <= 1.0 and -1.0 <= a["hi"] <= 1.0


def test_leave_one_path_out_ranks_and_finds_passing_removal():
    # p5 is an inversion that lowers the rank correlation; dropping it raises rho.
    rows = _rows([1, 2, 3, 4, 5, 6], [1, 2, 3, 4, 5, 0])
    loo = leave_one_path_out(rows)
    assert len(loo["rows"]) == 6
    assert loo["rows"][0]["path"] == "p5"
    assert loo["top_movers"][0]["path"] == "p5"
    assert [z["path"] for z in loo["paths_that_bring_inside"]] == ["p5"]
    assert all(z["passed"] for z in loo["paths_that_bring_inside"])


def test_spread_stats_basic():
    s = spread_stats(np.array([0, 1, 2, 3], float))
    assert s["range"] == 3.0 and s["iqr"] == 1.5
    assert abs(s["median"] - 1.5) < 1e-12


def _rotation_follow(shown_yaw_deg, cmd_yaw_deg):
    R_cmd = body_rotation(np.deg2rad(cmd_yaw_deg), np.zeros(len(cmd_yaw_deg)),
                          np.zeros(len(cmd_yaw_deg))) @ R_CB[None]
    R_world = body_rotation(np.deg2rad(shown_yaw_deg), np.zeros(len(cmd_yaw_deg)),
                            np.zeros(len(cmd_yaw_deg))) @ R_CB[None]
    R_est = np.einsum("ij,njk->nik", R_cmd[0].T, R_world)
    return R_est, R_cmd


def test_heading_error_series_perfect_and_drifting():
    n = 81
    cmd = np.linspace(0, 60, n)
    t = np.linspace(0, 5, n)
    R_est, R_cmd = _rotation_follow(cmd, cmd)
    perfect = heading_error_series(R_est, R_cmd, np.ones(n), t)
    assert perfect["heading_err_deg"] < 1e-6
    assert abs(perfect["slope_deg_per_s"]) < 1e-6
    # Shown heading turns at half the commanded rate and lags growing with time.
    shown = cmd * 0.5 + 4.0 * (t ** 2)
    R_est2, R_cmd2 = _rotation_follow(shown, cmd)
    drift = heading_error_series(R_est2, R_cmd2, np.ones(n), t)
    assert drift["heading_err_deg"] > 1.0
    assert drift["second_half_err_deg"] > drift["first_half_err_deg"]
    assert drift["slope_deg_per_s"] > 0
