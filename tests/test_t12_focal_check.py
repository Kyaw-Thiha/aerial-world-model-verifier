"""Synthetic tests for T12 focal check helpers."""
from __future__ import annotations

import math

import numpy as np

from experiments.t12_focal_check import metric_stats, paired_path_difference


def _row(path, rg, cg, rr=float("nan"), cr=float("nan"), re=True, ce=True):
    return {"path": path, "reader_gain": float(rg), "cam_gain": float(cg),
            "reader_roll_gain": float(rr), "cam_roll_gain": float(cr),
            "reader_eligible": re, "cam_score_eligible": ce}


def test_metric_stats_medians_band_and_spearman():
    rows = [_row("p1", 0.4, 1.6), _row("p2", 0.8, 1.2), _row("p3", 1.1, 0.9),
            _row("p4", float("nan"), 1.0)]
    s = metric_stats(rows, "combined")
    assert s["n_clips"] == 3 and s["n_paths"] == 3
    assert abs(s["median_reader"] - 0.8) < 1e-12
    assert abs(s["median_camera"] - 1.2) < 1e-12
    assert abs(s["median_abs_diff"] - 0.4) < 1e-12
    assert s["reader_inside_0.5_1.5"] == 2  # 0.8, 1.1
    assert s["camera_inside_0.5_1.5"] == 2  # 1.2, 0.9
    assert s["both_inside_0.5_1.5"] == 2  # p2 and p3
    assert not s["agreement_pass"]  # diff > 0.15
    # Perfect monotonic roll pair passes.
    roll = metric_stats([_row("p1", 1, 1, 0.8, 0.82),
                         _row("p2", 1, 1, 1.0, 1.01),
                         _row("p3", 1, 1, 1.2, 1.19)], "roll")
    assert abs(roll["median_abs_diff"]) < 0.03
    assert abs(roll["spearman"] - 1.0) < 1e-12
    assert roll["agreement_pass"]


def test_metric_stats_handles_empty():
    s = metric_stats([], "combined")
    assert s["n_clips"] == 0 and math.isnan(s["median_reader"])
    assert not s["agreement_pass"]


def test_paired_path_difference_cur_minus_ref():
    cur = [_row("p1", 0.6, 0.9, 0.5, 0.7), _row("p2", 0.9, 1.1, 0.8, 0.9),
           _row("p3", 1.2, 1.0, 1.0, 1.1)]
    ref = [_row("p1", 0.8, 1.0, 0.6, 0.8), _row("p2", 0.9, 1.0, 0.7, 0.9),
           _row("p3", 1.0, 1.0, 0.9, 1.0)]
    p = paired_path_difference(cur, ref, "combined")
    assert p["n_paths"] == 3
    diffs = {r["path"]: (r["reader_diff"], r["camera_diff"]) for r in p["paths"]}
    assert abs(diffs["p1"][0] - (-0.2)) < 1e-12
    assert abs(diffs["p1"][1] - (-0.1)) < 1e-12
    assert abs(diffs["p2"][0]) < 1e-12
    assert p["n_reader_positive"] == 1  # p3
    assert p["n_camera_positive"] == 1  # p2
    assert abs(p["reader_diff_median"] - 0.0) < 1e-12
    roll = paired_path_difference(cur, ref, "roll")
    assert roll["n_paths"] == 3
    assert abs(roll["reader_diff_median"] - 0.1) < 1e-12
