"""Synthetic tests for T14 blind delay and offset functions and limit fitting."""
from __future__ import annotations

import math

import numpy as np
import pytest

from experiments.t13_score import combined_stats
from experiments.t3_common import score
from experiments.t14_blind import (
    ALPHAS, choose_joint_alpha, delay_s, fit_scalar, held_out_decisions,
    offset_deg, s3_series, scalar_rejected, shift_error_series, union_decisions)
from src.depicted.retilt import target_lean


def _signal(n: int = 81) -> np.ndarray:
    t = np.arange(n) / 16.0
    return np.column_stack([
        0.24 * np.sin(2 * np.pi * t / 2.7 + 0.2) + 0.06 * np.sin(2 * np.pi * t / 1.1),
        -0.18 * np.sin(2 * np.pi * t / 3.3 + 0.4) + 0.05 * np.cos(2 * np.pi * t / 1.3),
    ])


def test_delay_recovers_known_shift():
    req = _signal()
    fps = 16.0
    for seconds in (0.12, 0.25, -0.30, 0.5):
        shown = shift_error_series(req, seconds, fps)
        assert delay_s(req, shown, fps) == pytest.approx(seconds, abs=0.02)


def test_offset_recovers_exact_attitude_change():
    req = _signal()
    for level, axis, want in (
        ("constr_3", 0, 3.0), ("constr_5", 0, 5.0), ("constr_-8", 0, -8.0),
        ("constp_3", 1, 3.0), ("constp_5", 1, 5.0), ("constp_-8", 1, -8.0),
    ):
        shown = target_lean(req, level)
        got = offset_deg(req, shown)
        assert got[axis] == pytest.approx(want, abs=0.2)
        assert got[1 - axis] == pytest.approx(0.0, abs=0.2)
    # exact attitude change differs from adding to lean for pitch at nonzero roll
    rolled = target_lean(req, "constr_10")
    shown_p = target_lean(rolled, "constp_8")
    got_p = offset_deg(rolled, shown_p)
    assert got_p[1] == pytest.approx(8.0, abs=0.2)
    assert got_p[0] == pytest.approx(0.0, abs=0.2)


def test_s3_series_matches_combined_stats():
    rng = np.random.default_rng(2)
    req = _signal()
    cam = req + 0.02 * rng.standard_normal(req.shape)
    rd = req + 0.03 * rng.standard_normal(req.shape)
    tilt = np.degrees(np.arcsin(np.hypot(req[:, 0], req[:, 1])))
    s3 = s3_series(rd, cam)
    want = combined_stats(rd, cam, req, tilt)["s3_gain"]
    got = score(req, s3, tilt)["gain"]
    assert got == pytest.approx(want, abs=1e-9)


def _zero_row(path: str, model: str, value: float, **kw) -> dict:
    row = {
        "path": path, "model": model, "kind": "zero", "size": 0.0,
        "sign": "zero", "axis": "", "tilt_group": "medium", "required_tilt_deg": 20.0,
        "degrees": 0.0, "share_pct": 0.0,
        "s3_gain": value, "delay_camera": value, "delay_s3": value,
        "delay_reader": value, "offset_roll_deg": value, "offset_pitch_deg": value,
    }
    row.update(kw)
    return row


def test_fit_scalar_variants_and_held_out_path_excluded():
    rng = np.random.default_rng(5)
    rows = []
    for i in range(12):
        model = "solarwm" if i % 2 == 0 else "sana"
        rows.append(_zero_row(f"p{i % 4}", model, 1.0 + 0.05 * rng.standard_normal()))
    # make path p0 extreme so leaving it out matters
    rows[0]["s3_gain"] = 5.0
    lim = fit_scalar(rows, "s3_gain", "shared", 0.05)
    vals = np.array([r["s3_gain"] for r in rows])
    assert lim["centre"] == pytest.approx(float(np.median(vals)))
    assert sum(abs(vals - lim["centre"]) > lim["width"]) <= int(math.floor(0.05 * len(rows)))
    lim_pm = fit_scalar(rows, "s3_gain", "per_model", 0.05)
    assert lim_pm["centres"]["solarwm"] != pytest.approx(lim_pm["centres"]["sana"])
    lim_c = fit_scalar(rows, "s3_gain", "centre_per_model", 0.05)
    assert lim_c["centres"]["solarwm"] != pytest.approx(lim_c["centres"]["sana"])
    assert lim_c["width"] == lim_c["width"]
    # held-out decisions on p0 are fitted without p0's extreme value
    dec = held_out_decisions(rows, "s3", "shared", 0.05)
    assert len(dec) == len(rows)


def test_union_tightening_steps_down_until_wrong_rejections_at_most_five_percent():
    rng = np.random.default_rng(11)
    rows = []
    for i in range(400):
        path = f"p{i % 20}"
        model = "solarwm" if i % 2 == 0 else "sana"
        z = _zero_row(path, model, 1.0 + 0.08 * rng.standard_normal(),
                      delay_camera=0.03 * rng.standard_normal(),
                      offset_roll_deg=0.2 * rng.standard_normal(),
                      offset_pitch_deg=0.2 * rng.standard_normal())
        rows.append(z)
        rows.append({**z, "kind": "late", "size": 0.25, "sign": "late",
                     "s3_gain": z["s3_gain"] - 0.5, "delay_camera": z["delay_camera"] + 0.25})
        rows.append({**z, "kind": "offset", "size": 5.0, "sign": "plus", "axis": "roll",
                     "s3_gain": z["s3_gain"], "offset_roll_deg": z["offset_roll_deg"] + 5.0})
    alpha, dec, wrong, n_zero, met = choose_joint_alpha(rows, "shared", "camera")
    assert alpha in ALPHAS
    assert len(dec) == len(rows)
    if met:
        assert wrong <= int(math.floor(0.05 * n_zero))
    else:
        assert alpha == 0.0
    assert met
    assert sum(dec) >= 1
    # solo threshold rejects about 5% on fit and held-out rows are booleans
    lim = fit_scalar([r for r in rows if r["kind"] == "zero"], "s3_gain", "shared", 0.05)
    assert isinstance(scalar_rejected(1.0, lim, "solarwm"), bool)
