"""Tests for the night 4 overlay helpers, window choice, path alignment and page."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from experiments import viz_t13, viz_t14

ROOT = Path(__file__).resolve().parents[1]


def _window(wid: str, gain: float, rms: float = 2.0) -> dict:
    return {"id": wid, "measured_gain": gain, "rms_angle_deg": rms,
            "seq": wid.rsplit("_", 1)[0], "start": 0}


def test_pick_real_windows_one_indoor_two_outdoor_closest_to_one():
    windows = [
        _window("indoor_forward_1", 1.20), _window("indoor_forward_2", 0.99),
        _window("indoor_forward_3", 1.03),
        _window("outdoor_forward_1", 1.50), _window("outdoor_forward_2", 0.98),
        _window("outdoor_forward_3", 1.01), _window("outdoor_forward_4", 0.70),
    ]
    picked = viz_t14.pick_real_windows(windows)
    assert [w["id"] for w in picked] == [
        "indoor_forward_2", "outdoor_forward_3", "outdoor_forward_2"]


def test_real_window_pick_on_actual_metadata_is_near_gain_one():
    meta = json.loads(viz_t14.WINDOWS_JSON.read_text())["windows"]
    picked = viz_t14.pick_real_windows(meta)
    assert len(picked) == 3
    assert sum(w["id"].startswith("indoor_") for w in picked) == 1
    assert sum(w["id"].startswith("outdoor_") for w in picked) == 2
    assert all(abs(float(w["measured_gain"]) - 1.0) < 0.02 for w in picked)


def test_suspect_seeds_cover_three_seeds_and_files_exist():
    for key, spec in viz_t14.SUSPECTS.items():
        seeds = viz_t14.suspect_seeds(spec["clip_id"])
        assert [s["seed"] for s in seeds] == ["42", "43", "44"]
        assert set(spec["seeds"]) == {"42", "43", "44"}
        for s in seeds:
            assert s["clip"].is_file(), s["clip"]
            assert s["read"].is_file(), s["read"]
            assert s["motion"].is_file(), s["motion"]
        assert spec["result"] in ("nearly still", "unsure")
    assert viz_t14.SUSPECTS["s7"]["seeds"]["42"][0] == "flies the path; tilt agrees"
    assert viz_t14.SUSPECTS["s7"]["seeds"]["43"][0] == "nearly still"
    assert viz_t14.SUSPECTS["s7"]["seeds"]["44"][0] == "nearly still"
    assert all(v[0] == "unsure" for v in viz_t14.SUSPECTS["m1"]["seeds"].values())
    assert all(v[0] == "unsure" for v in viz_t14.SUSPECTS["s2"]["seeds"].values())


def test_top_down_starts_at_origin_points_heading_up_and_keeps_lengths():
    xy = np.array([[3.0, 2.0], [4.0, 2.0], [5.0, 3.0], [3.0, 4.0]])
    out = viz_t14.top_down(xy, np.array([1.0, 0.0]))
    np.testing.assert_allclose(out[0], [0.0, 0.0], atol=1e-12)
    np.testing.assert_allclose(out[1], [0.0, 1.0], atol=1e-12)
    for i in range(len(xy)):
        for j in range(len(xy)):
            assert np.linalg.norm(out[i] - out[j]) == pytest.approx(
                np.linalg.norm(xy[i] - xy[j]))
    # a diagonal heading itself rotates to point straight up
    out2 = viz_t14.top_down(np.array([[0.0, 0.0], [1.0, 1.0]]), np.array([1.0, 1.0]))
    np.testing.assert_allclose(out2[1], [0.0, np.sqrt(2.0)], atol=1e-12)


def test_picture_horizon_sits_at_mid_row_for_level_generated_camera():
    frame = np.zeros((480, 864, 3), dtype=np.uint8)
    canvas = Image.new("RGB", (400, 300), viz_t14.BG)
    draw = ImageDraw.Draw(canvas)
    viz_t14._paste_picture_r(canvas, draw, frame, (0, 0, 400, 300), 432.0,
                             viz_t13.R_CB, np.zeros(2), np.zeros(2))
    arr = np.asarray(canvas)
    bright = arr.max(axis=2) > 50
    mid = int(round(((480 - 1) / 2.0) * (300 - 1) / (480 - 1)))
    assert bright[mid - 2:mid + 3].any()
    assert not bright[60].any()
    assert not bright[240].any()


def test_suspect_canvas_has_expected_size():
    n = 9
    frames = [np.zeros((48, 86, 3), dtype=np.uint8) for _ in range(3)]
    req = np.zeros((n, 2))
    shown = [np.zeros((n, 2)) for _ in range(3)]
    req_tilt = np.zeros(n)
    shown_tilts = [np.zeros(n) for _ in range(3)]
    canvas = viz_t14._frame_suspects(viz_t14.SUSPECTS["s7"], frames, shown, req,
                                     req_tilt, shown_tilts, 4, 16.0, 5.0)
    assert canvas.size == (viz_t14.W, viz_t14.H)


def test_index_lists_each_video_once_with_relative_links_and_filters():
    entries = viz_t14.video_entries()
    assert len(entries) == 7
    assert len({e["file"] for e in entries}) == len(entries)
    page = viz_t14.build_index_html(entries)
    for e in entries:
        assert page.count(f'clips/{e["file"]}') == 1
    assert page.count('<article class="card"') == len(entries)
    assert page.count('<div class="line">') == len(entries)
    assert 'href="../night3/index.html"' in page
    assert 'id="kind_filter"' in page and 'id="result_filter"' in page
    assert "http://" not in page and "https://" not in page
    assert "path_from_video_outdoor_forward_3_810.mp4" in page
