"""Tests for T14 extra analyses: limits, share bins, still counts and gains."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from experiments.t14_extra import (
    T14_FROZEN, analyse_task1, bin_index, bootstrap_cells, calibration_plot,
    cluster_bootstrap_median, cross_at_80, fit_limit, gain_stats, is_rejected,
    load_model_clips, load_t13_test_share_rows, share_analysis, share_bin,
    share_of, still_by_family)


def test_fit_limit_direction_and_missing_budget():
    vals = list(range(1, 21))
    lo = fit_limit(vals, False)
    assert lo["allowed"] == 1 and lo["missing"] == 0
    assert lo["limit"] == 2.0
    assert sum(v < lo["limit"] for v in vals) <= 1
    hi = fit_limit(vals, True)
    assert hi["limit"] == 19.0
    assert sum(v > hi["limit"] for v in vals) <= 1
    with_missing = fit_limit(vals[:-1] + [float("nan")], False)
    assert with_missing["missing"] == 1 and with_missing["allowed"] == 0
    assert with_missing["limit"] == 1.0
    small = fit_limit([1.0, 2.0, 3.0], False)
    assert small["allowed"] == 0 and small["limit"] == 1.0


def test_share_bins_and_crossing():
    assert share_of({"kind": "zero", "size": 0.0, "required_tilt_deg": 20.0}) == 0.0
    assert share_of({"kind": "little", "size": 5.0,
                     "required_tilt_deg": 20.0}) == pytest.approx(25.0)
    assert bin_index(0.0) == 0
    assert bin_index(7.5) == 1
    assert bin_index(22.5) == 3
    assert bin_index(100.0) == 8
    assert bin_index(float("nan")) is None
    assert share_bin({"kind": "little", "size": 7.5,
                      "required_tilt_deg": 100.0}) == 1
    assert cross_at_80([(0, 0.5), (10, 0.9)]) == pytest.approx(7.5)
    assert cross_at_80([(0, 0.8), (10, 0.9)]) == 0.0
    assert cross_at_80([(0, 0.1), (10, 0.7)]) is None


def test_rejection_rules_cover_missing_and_bands():
    lower = {"kind": "threshold", "limit": 5.0, "higher_worse": False}
    higher = {"kind": "threshold", "limit": 5.0, "higher_worse": True}
    assert not is_rejected(5.0, "zero", lower)
    assert is_rejected(4.9, "zero", lower)
    assert not is_rejected(5.0, "zero", higher)
    assert is_rejected(5.1, "zero", higher)
    assert is_rejected(float("nan"), "zero", lower)
    assert not is_rejected(float("nan"), "little", lower)
    band = {"kind": "band", "centre": 1.0, "width": 0.2}
    assert not is_rejected(1.2, "zero", band)
    assert is_rejected(1.21, "zero", band)
    per_model = {"kind": "band_per_model",
                 "centres": {"solarwm": 1.0, "sana": 0.5}, "width": 0.1}
    assert not is_rejected(0.55, "zero", per_model, "sana")
    assert is_rejected(0.55, "zero", per_model, "solarwm")


def test_bootstrap_cells_counts_and_interval():
    rows = [{"path": "p1"}, {"path": "p1"}, {"path": "p2"}, {"path": "p3"}]
    flags = [True, False, True, False]
    cells = bootstrap_cells(rows, flags, lambda r: "a", ["a", "empty"],
                            n_boot=100, seed=1)
    cell = cells["a"]
    assert cell["n"] == 4 and cell["caught"] == 2
    assert cell["rate"] == pytest.approx(0.5)
    assert cell["n_paths"] == 3
    assert 0.0 <= cell["ci_lo"] <= cell["ci_hi"] <= 1.0
    assert cells["empty"]["n"] == 0
    assert not math.isfinite(cells["empty"]["rate"])


def test_task1_synthetic_fits_keep_five_percent_budget():
    rng = np.random.default_rng(3)
    rows = []
    for i in range(39):
        model = "solarwm" if i < 22 else "sana"
        path = f"p{i}"
        rows.append({
            "model": model, "path": path, "kind": "zero", "size": 0.0,
            "required_tilt_deg": 20.0, "s3_gain_whole": 1.0 + 0.1 * rng.standard_normal(),
            "rot_error_command": 15.0 + rng.standard_normal(),
            "auc30": 0.6 + 0.05 * rng.standard_normal(),
            "auc30_trans": 0.4 + 0.03 * rng.standard_normal(),
            "auc30_rot": 0.5 + 0.05 * rng.standard_normal(),
        })
    for i in range(39):
        for size in (2.0, 5.0, 10.0):
            r = dict(rows[i])
            r.update({"kind": "much", "size": size,
                      "s3_gain_whole": 1.0 + 0.02 * size,
                      "rot_error_command": 15.0 + 0.1 * size,
                      "auc30": max(0.0, 0.6 - 0.005 * size)})
            rows.append(r)
    out = analyse_task1(rows, n_boot=50, seed=1)
    for name, info in out["infos"].items():
        sub = [r for r in rows if r["model"] in ("solarwm", "sana")]
        zero = [r for r in sub if r["kind"] == "zero"]
        zero_rej = sum(
            is_rejected(float(r.get(name, r["s3_gain_whole"]))
                        if name.startswith("s3_") else float(r[name]),
                        r["kind"], info, r["model"]) for r in zero)
        assert zero_rej <= 1
    assert out["infos"]["s3_frozen"]["centres"] == T14_FROZEN["centres"]


def test_t13_test_share_counts_and_smallest_share():
    rows = load_t13_test_share_rows()
    assert len(rows) == 242
    assert sum(1 for r in rows if r["kind"] == "zero") == 36
    assert sum(1 for r in rows if r["kind"] == "zero" and r["frozen_rejected"]) == 6
    res = share_analysis(rows, n_boot=100, seed=1)
    assert res["all"]["cells"][0]["n"] == 55
    assert res["all"]["cells"][0]["caught"] == 10
    assert res["gentle"]["cells"][0]["n"] == 15
    assert res["gentle"]["cells"][0]["caught"] == 2
    assert res["all"]["smallest_share_80"] == pytest.approx(52.43671644487343)


def test_still_and_gain_summaries():
    clips = [
        {"family": "arc", "model": "solarwm", "path": "p1", "mad": 0.5,
         "s3_gain_whole": 1.0, "reader_gain_whole": 1.1, "camera_gain": 0.9},
        {"family": "arc", "model": "solarwm", "path": "p1", "mad": 2.0,
         "s3_gain_whole": 1.2, "reader_gain_whole": 1.3, "camera_gain": 1.1},
        {"family": "arc", "model": "solarwm", "path": "p2", "mad": 3.0,
         "s3_gain_whole": 1.4, "reader_gain_whole": 1.5, "camera_gain": 1.3},
        {"family": "arc", "model": "sana", "path": "p1", "mad": 0.8,
         "s3_gain_whole": 0.8, "reader_gain_whole": 0.8, "camera_gain": 0.8},
    ]
    stills = still_by_family(clips)
    arc_all = next(s for s in stills if s["family"] == "arc" and s["model"] == "all")
    assert arc_all["clips_total"] == 4 and arc_all["clips_still"] == 2
    assert arc_all["paths_total"] == 2 and arc_all["paths_still"] == 1
    stats = gain_stats(clips, n_boot=50, seed=1)
    solar = next(s for s in stats if s["family"] == "arc"
                 and s["model"] == "solarwm" and s["gain"] == "s3_gain_whole")
    assert solar["n_clips"] == 3 and solar["n_paths"] == 2
    assert solar["median"] == pytest.approx(1.2)
    assert solar["q10"] <= solar["median"] <= solar["q90"]
    assert solar["ci_lo"] <= solar["median"] <= solar["ci_hi"]
    med, lo, hi = cluster_bootstrap_median([1.0, 2.0, 3.0], ["a", "a", "b"],
                                           n_boot=50, seed=1)
    assert med == 2.0 and lo <= med <= hi


def test_loaded_model_clips_have_still_counts():
    clips = load_model_clips()
    assert len(clips) == 147
    assert len({c["path"] for c in clips}) == 48
    stills = still_by_family(clips)
    total = next(s for s in stills
                 if s["family"] == "accel_brake" and s["model"] == "all")
    assert total["clips_total"] == 28 and total["clips_still"] == 4
    assert total["paths_total"] == 9 and total["paths_still"] == 3
    slalom = next(s for s in stills if s["family"] == "slalom" and s["model"] == "all")
    assert slalom["clips_still"] == 1 and slalom["paths_still"] == 1


def test_calibration_plot_writes_png(tmp_path):
    out = tmp_path / "calibration.png"
    calibration_plot(out)
    assert out.exists() and out.stat().st_size > 5000
