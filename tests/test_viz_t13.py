"""Tests for the overlay geometry and frame repetition in experiments/viz_t13.py."""
from __future__ import annotations

import numpy as np
import pytest

from experiments import viz_t13

# T12 dev geometries: solarwm (864x480, f=432) and sana (1280x704, f=352).
GEOMETRIES = [(864, 480, 432.0), (1280, 704, 352.0)]
ANGLES_DEG = [(0.0, 0.0), (5.0, 0.0), (-8.0, 0.0), (0.0, 6.0), (0.0, -9.0),
              (7.0, 4.0), (-12.0, 10.0), (3.0, -15.0)]


@pytest.mark.parametrize("w,h,focal", GEOMETRIES)
@pytest.mark.parametrize("roll_deg,pitch_deg", ANGLES_DEG)
def test_horizon_line_position_for_known_roll_and_pitch(w, h, focal, roll_deg, pitch_deg):
    roll, pitch = np.radians(roll_deg), np.radians(pitch_deg)
    lean = np.array([[np.cos(roll) * np.sin(pitch), -np.sin(roll)]])
    up = viz_t13.up_cam_from_lean(lean)[0]
    expected = np.array([-np.sin(roll) * np.cos(pitch),
                         -np.cos(roll) * np.cos(pitch),
                         -np.sin(pitch)])
    np.testing.assert_allclose(up, expected, atol=1e-12)

    seg = viz_t13.horizon_line(up, focal, w, h)
    assert seg is not None
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    for u, v in seg:
        assert -1e-6 <= u <= w - 1 + 1e-6 and -1e-6 <= v <= h - 1 + 1e-6
        # each endpoint sits on the picture boundary
        assert (abs(u) < 1e-6 or abs(u - (w - 1)) < 1e-6
                or abs(v) < 1e-6 or abs(v - (h - 1)) < 1e-6)
        # every endpoint lies on the pinhole horizon of that attitude and focal
        ray = np.array([(u - cx) / focal, (v - cy) / focal, 1.0])
        assert abs(float(up @ ray)) < 1e-5

    # horizon row at the centre column from the pinhole equation
    (u0, v0), (u1, v1) = seg
    if abs(u1 - u0) > 1e-9:
        vc = v0 + (v1 - v0) * (cx - u0) / (u1 - u0) if u0 <= cx <= u1 or u1 <= cx <= u0 else None
    else:
        vc = None
    assert vc is not None
    v_expected = cy - focal * up[2] / up[1]
    assert abs(vc - v_expected) < 1e-6


@pytest.mark.parametrize("w,h,focal", GEOMETRIES)
def test_horizon_is_level_and_centred_for_level_camera(w, h, focal):
    seg = viz_t13.horizon_line(np.array([0.0, -1.0, 0.0]), focal, w, h)
    assert seg is not None
    (u0, v0), (u1, v1) = seg
    assert sorted((u0, u1)) == pytest.approx([0.0, float(w - 1)])
    assert v0 == pytest.approx((h - 1) / 2.0)
    assert v1 == pytest.approx((h - 1) / 2.0)


@pytest.mark.parametrize("w,h,focal", GEOMETRIES)
@pytest.mark.parametrize("roll_deg,pitch_deg", [(0.0, 6.0), (0.0, -9.0)])
def test_pure_pitch_puts_horizon_at_known_row(w, h, focal, roll_deg, pitch_deg):
    pitch = np.radians(pitch_deg)
    lean = np.array([[np.sin(pitch), 0.0]])
    seg = viz_t13.horizon_line(viz_t13.up_cam_from_lean(lean)[0], focal, w, h)
    assert seg is not None
    expected_v = (h - 1) / 2.0 - focal * np.tan(pitch)
    assert seg[0][1] == pytest.approx(expected_v, abs=1e-6)
    assert seg[1][1] == pytest.approx(expected_v, abs=1e-6)


def test_repeat_indices_keeps_every_source_frame_and_adds_none():
    n = 81
    idx = viz_t13.repeat_indices(n, fps=16.0, out_fps=30)
    assert len(idx) == 152  # ceil(81 * 30 / 16)
    assert idx.dtype.kind == "i"
    assert idx[0] == 0 and idx[-1] == n - 1
    assert set(idx.tolist()) == set(range(n))
    assert np.all(np.diff(idx) >= 0)
    assert set(np.diff(idx).tolist()) <= {0, 1}
    counts = np.bincount(idx, minlength=n)
    assert counts.min() >= 1 and counts.max() <= 2
    assert int(counts.sum()) == len(idx)


def test_repeat_indices_edge_lengths():
    for n in (1, 2, 5, 16, 30, 31):
        idx = viz_t13.repeat_indices(n, fps=16.0, out_fps=30)
        assert len(idx) == int(np.ceil(n * 30 / 16))
        assert set(idx.tolist()) == set(range(n))
        assert np.all(np.diff(idx) >= 0)
        assert set(np.diff(idx).tolist()) <= {0, 1}
        assert int(idx.min()) == 0 and int(idx.max()) == n - 1


def test_repeat_indices_duration_matches_source():
    n = 81
    idx = viz_t13.repeat_indices(n, fps=16.0, out_fps=30)
    source_s = (n - 1) / 16.0
    out_s = (len(idx) - 1) / 30.0
    assert abs(out_s - source_s) < 1.0 / 30.0 + 1e-9


def test_make_showcase_rejects_clip_under_20_fps(tmp_path, monkeypatch):
    import sys

    sys.path.insert(0, str(viz_t13.ROOT / "scripts"))
    import make_showcase

    monkeypatch.setattr(make_showcase, "_probe",
                        lambda path: {"w": 1920, "h": 1080, "fps": 16.0, "duration": 5.0})
    with pytest.raises(SystemExit) as excinfo:
        make_showcase._chapter_clip(tmp_path / "clip.mp4", tmp_path / "out.mp4", start=0.0,
                                    duration=5.0, caption="")
    assert "20" in str(excinfo.value)
