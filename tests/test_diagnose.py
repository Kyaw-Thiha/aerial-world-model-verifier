"""Tests for the experimental stretch diagnosis and clip verdict."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from src.tiltcheck.diagnose import assess
from src.tiltcheck.path import load_path, match_to_frames
from src.tiltcheck.readings import leans_from_record

ROOT = Path(__file__).resolve().parents[1]
PATHS = {night: ROOT / f"results/{night}/paths.npz" for night in ("t13", "t14")}
needs_paths = pytest.mark.skipif(
    any(not p.exists() for p in PATHS.values()),
    reason="results/*/paths.npz is not tracked by git",
)


def _reader(path: str) -> dict:
    return leans_from_record(json.loads((ROOT / path).read_text()))


def _run(reader_path: str, night: str, path_name: str, fps: float = 16.0) -> dict:
    lean = _reader(reader_path)
    required = np.asarray(np.load(PATHS[night])[f"{path_name}__lean_req"], dtype=float)
    return assess(lean.get("whole"), lean.get("center"), required, fps)


def _rows(actual: list[dict]) -> list[tuple]:
    out = []
    for s in actual:
        out.append((s["axis"], round(s["from_s"], 2), round(s["to_s"], 2), s["type"],
                    round(s["required_deg"], 1), round(s["shown_deg"], 1),
                    round(s["error_deg"], 1), s["readings_disagree"]))
    return out


@needs_paths
def test_csv_match_sana_t13_with_stretches():
    out = _run("results/t13/read/testA/sana__testA__g3__p05__correct__zero_0.json",
               "t13", "g3")
    assert _rows(out["stretches"]) == [
        ("forward", 1.75, 2.31, "late", 4.1, -8.7, -12.8, False),
        ("forward", 3.56, 4.19, "too much", -2.5, -11.2, -8.6, False),
        ("sideways", 1.69, 2.12, "reversed", -4.8, 9.3, 14.1, True),
        ("sideways", 2.25, 2.69, "too much", -3.6, -21.7, -18.1, False),
        ("sideways", 3.06, 3.56, "reversed", 4.3, -11.5, -15.8, True),
    ]
    assert out["clip"] == "reject"


@needs_paths
def test_csv_match_solarwm_t14_with_stretches():
    out = _run("results/t14/read/testA/solarwm__t14A__nm1__q04__correct__zero_0.json",
               "t14", "nm1")
    assert _rows(out["stretches"]) == [
        ("forward", 1.19, 3.25, "too much", 6.3, 13.9, 7.6, False),
        ("sideways", 2.5, 4.94, "missing", -4.7, 3.8, 8.5, False),
    ]
    assert out["clip"] == "reject"


@needs_paths
def test_no_stretch_clips_approve():
    sana = _run("results/t14/read/testA/sana__t14A__ng7__q07__correct__zero_0.json",
                "t14", "ng7")
    solar = _run("results/t13/read/testA43/solarwm__testA43__g7__p16__correct__zero_0.json",
                 "t13", "g7")
    assert sana["stretches"] == [] and sana["clip"] == "approve"
    assert solar["stretches"] == [] and solar["clip"] == "approve"
    assert sana["lines"][-1] == \
        "clip: approve (experimental): no error of about 10 degrees or more seen"


@needs_paths
def test_cant_tell_and_approve_verdicts():
    # every stretch is doubtful (whole and center disagree over half of it)
    doubtful = _run("results/t13/read/testA/sana__testA__g8__p17__correct__zero_0.json",
                    "t13", "g8")
    assert all(s["readings_disagree"] for s in doubtful["stretches"])
    assert doubtful["clip"] == "can't tell"

    # no stretch, but the readings disagree for over a second
    unclear = _run("results/t14/read/testA/sana__t14A__ng6__q06__correct__zero_0.json",
                   "t14", "ng6")
    assert unclear["stretches"] == [] and unclear["clip"] == "can't tell"
    assert unclear["lines"] == ["clip: can't tell (experimental)"]


@needs_paths
def test_signs_and_line_wording_on_saved_clip():
    out = _run("results/t14/read/testA/solarwm__t14A__nm1__q04__correct__zero_0.json",
               "t14", "nm1")
    lines = {s["axis"]: s["line"] for s in out["stretches"]}
    assert lines["forward"] == \
        "1.2 to 3.2 s: forward tilt too large, needs 6.3 degrees nose down, shows 13.9 nose down"
    assert lines["sideways"] == \
        "2.5 to 4.9 s: sideways tilt missing, needs 4.7 degrees right, shows 3.8 left"
    assert out["lines"][-1] == "clip: reject (experimental)"
    assert out["experimental"] is True
    assert out["limits_deg"] == {"forward": 6.0, "sideways": 5.0}
    json.dumps(out)  # plain JSON types, NaN allowed


def _write_path(path: Path, t, pos, heading_deg) -> None:
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "x", "y", "z", "heading_deg"])
        for i in range(len(t)):
            w.writerow([repr(float(t[i])), repr(float(pos[i, 0])),
                        repr(float(pos[i, 1])), repr(float(pos[i, 2])),
                        repr(float(heading_deg[i]))])


def _path_lean(tmp_path: Path, name: str, pos, yaw, t):
    p = tmp_path / f"{name}.csv"
    _write_path(p, t, pos, np.degrees(yaw))
    return match_to_frames(load_path(p), t)[0]


def test_synthetic_left_turn_needs_left_bank(tmp_path):
    n, fps = 96, 16.0
    t = np.arange(n) / fps
    yaw = 0.35 * t                      # heading increasing: a left turn
    speed, rate = 8.0, 0.35
    radius = speed / rate
    pos = np.column_stack([radius * np.sin(yaw), radius * (1 - np.cos(yaw)), np.zeros(n)])
    required = _path_lean(tmp_path, "left", pos, yaw, t)
    assert np.nanmean(required[:, 1]) > 0          # left bank has positive sideways lean
    shown = -np.where(np.isfinite(required), required, 0.0)
    out = assess(shown, None, required, fps)
    sideways = [s["line"] for s in out["stretches"] if s["axis"] == "sideways"]
    assert sideways
    assert "degrees left" in sideways[0] and sideways[0].endswith("right")


def test_synthetic_forward_acceleration_needs_nose_down(tmp_path):
    n, fps = 81, 16.0
    t = np.arange(n) / fps
    pos = np.column_stack([0.5 * 2.0 * t ** 2, np.zeros(n), np.zeros(n)])
    yaw = np.zeros(n)
    required = _path_lean(tmp_path, "accel", pos, yaw, t)
    assert np.nanmean(required[:, 0]) > 0          # forward acceleration pitches nose down
    shown = -np.where(np.isfinite(required), required, 0.0)
    out = assess(shown, None, required, fps)
    forward = [s["line"] for s in out["stretches"] if s["axis"] == "forward"]
    assert forward
    assert "degrees nose down" in forward[0] and forward[0].endswith("nose up")


def test_too_few_comparable_frames_is_cant_tell():
    fps = 16.0
    req = np.full((81, 2), np.radians(10.0))
    whole = req.copy()
    cases = [
        (whole, np.full((81, 2), np.nan), 0),
        (np.full((81, 2), np.nan), req, 0),
        (whole[:5], req[:5], 5),
        (whole, np.where(np.arange(81)[:, None] < 23, req, np.nan), 23),
    ]
    for w, r, n_ok in cases:
        out = assess(w, None, r, fps)
        assert out["stretches"] == []
        assert out["clip"] == "can't tell"
        assert out["lines"][-2] == f"only {n_ok} frames could be compared"
        assert out["lines"][-1] == "clip: can't tell (experimental)"
    enough = np.where(np.arange(81)[:, None] < 24, req, np.nan)
    assert assess(whole, None, enough, fps)["clip"] == "approve"


def test_other_frame_rates_keep_seconds_not_frames():
    deg = np.radians(10.0)
    required16 = np.column_stack([np.full(81, deg), np.zeros(81)])
    shown16 = required16.copy()
    shown16[20:70, 0] = 0.0
    out16 = assess(shown16, None, required16, 16.0)
    assert [s["axis"] for s in out16["stretches"]] == ["forward"]
    s16 = out16["stretches"][0]

    required32 = np.column_stack([np.full(162, deg), np.zeros(162)])
    shown32 = required32.copy()
    shown32[40:140, 0] = 0.0
    out32 = assess(shown32, None, required32, 32.0)
    assert [s["axis"] for s in out32["stretches"]] == ["forward"]
    s32 = out32["stretches"][0]
    assert s16["type"] == s32["type"]
    assert abs(s16["from_s"] - s32["from_s"]) <= 0.1
    assert abs(s16["to_s"] - s32["to_s"]) <= 0.1
    assert abs(s16["required_deg"] - s32["required_deg"]) <= 0.1

    short_req = np.column_stack([np.full(40, deg), np.zeros(40)])
    short_shown = short_req.copy()
    short_shown[12:32, 0] = 0.0
    assert assess(short_shown, None, short_req, 16.0)["stretches"]
