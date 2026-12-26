"""Overlay geometry: the horizon line from required lean, and the printed gain text."""
from __future__ import annotations

import numpy as np
import pytest

from experiments.viz_overlay import (R_CB, fits_text, format_gain, gain_line,
                                     horizon_endpoints, horizon_v_at, required_up_body,
                                     up_body_to_cam)
from src.verdict.lean import depicted_lean_from_gravity, roll_pitch_to_lean


def _up_cam(roll_deg: float = 0.0, pitch_deg: float = 0.0) -> np.ndarray:
    lean = roll_pitch_to_lean(np.deg2rad(roll_deg), np.deg2rad(pitch_deg))
    return up_body_to_cam(required_up_body(lean), R_CB)[0]


def test_level_flight_has_up_body_z_and_horizon_at_centre_row():
    assert np.allclose(required_up_body(np.zeros((1, 2))), [[0.0, 0.0, 1.0]])
    up = _up_cam(0.0, 0.0)
    assert np.allclose(up, [0.0, -1.0, 0.0])
    f, cx, cy = 240.0, 432.0, 240.0
    for u in (0.0, 100.0, cx, 800.0):
        assert horizon_v_at(up, f, cx, cy, u) == pytest.approx(cy)
    seg = horizon_endpoints(up, f, 864, 480)
    assert seg is not None
    assert all(abs(y - (480 - 1) / 2.0) < 1e-9 for _, y in seg)


def test_pure_roll_slope_sign():
    f, cx, cy = 240.0, 432.0, 240.0
    phi = np.deg2rad(10.0)
    up = _up_cam(10.0, 0.0)
    slope = (horizon_v_at(up, f, cx, cy, cx + 100.0)
             - horizon_v_at(up, f, cx, cy, cx - 100.0)) / 200.0
    assert slope == pytest.approx(-np.tan(phi), abs=1e-6)
    assert slope < 0.0
    assert horizon_v_at(up, f, cx, cy, cx) == pytest.approx(cy, abs=1e-6)

    up_m = _up_cam(-10.0, 0.0)
    slope_m = (horizon_v_at(up_m, f, cx, cy, cx + 100.0)
               - horizon_v_at(up_m, f, cx, cy, cx - 100.0)) / 200.0
    assert slope_m == pytest.approx(np.tan(phi), abs=1e-6)
    assert np.sign(slope_m) == -np.sign(slope)


def test_pitch_moves_horizon_the_right_way():
    f, cx, cy = 240.0, 432.0, 240.0
    theta = np.deg2rad(10.0)
    up_up = _up_cam(0.0, 10.0)     # thrust tilted forward: camera looks down, horizon rises
    v_up = horizon_v_at(up_up, f, cx, cy, cx)
    assert v_up == pytest.approx(cy - f * np.tan(theta), abs=1e-6)
    assert v_up < cy
    up_down = _up_cam(0.0, -10.0)
    v_down = horizon_v_at(up_down, f, cx, cy, cx)
    assert v_down == pytest.approx(cy + f * np.tan(theta), abs=1e-6)
    assert v_down > cy


@pytest.mark.parametrize("roll_deg,pitch_deg", [(0.0, 0.0), (12.0, 5.0), (-7.0, -15.0)])
def test_up_body_round_trip_to_lean(roll_deg, pitch_deg):
    lean = roll_pitch_to_lean(np.deg2rad(roll_deg), np.deg2rad(pitch_deg))
    up_cam = up_body_to_cam(required_up_body(lean), R_CB)
    got = depicted_lean_from_gravity(up_cam, R_CB)
    assert np.allclose(got, lean, atol=1e-9)


def test_printed_gain_and_whole_clip_label():
    v = 0.8703145015654021
    assert format_gain(v) == "0.870"
    assert format_gain(np.nan) == "n/a"
    assert gain_line("reader gain", v) == "reader gain 0.870 (whole clip)"
    assert gain_line("camera motion gain", 1.3666789) == "camera motion gain 1.367 (whole clip)"
    assert round(float(format_gain(1.3666789)), 3) == round(1.3666789, 3)
    assert fits_text(True, 0.870) == "fits"
    assert fits_text(True, 1.5) == "fits"
    assert fits_text(True, 0.5) == "fits"
    assert fits_text(True, 0.499) == "doesn't fit"
    assert fits_text(True, 1.501) == "doesn't fit"
    assert fits_text(False, 0.870) == "not eligible"
