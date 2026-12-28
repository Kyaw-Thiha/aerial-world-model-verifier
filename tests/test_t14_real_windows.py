"""Tests for the T14 real-flight window selection, reading cases and job lists."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.q_common import E3, G0, KD_FIXED, ang_lean  # noqa: E402
from experiments.t14_real_windows import (  # noqa: E402
    GAIN_HI, GAIN_LO, MAX_PEAK_DEG, MIN_PEAK_DEG, MIN_SPREAD_DEG, SIZES, TRUTH_ROOT,
    WINDOW_FRAMES, evaluate_flight, levels_for, prepare, reading_case, select_windows,
    window_stats)
from experiments.t3_common import score  # noqa: E402
from src.depicted.uzh import all_sequences, is_forward  # noqa: E402
from src.generation.attitude import body_rotation  # noqa: E402
from src.verdict.lean import (  # noqa: E402
    lean_to_roll_pitch, required_lean, world_to_yaw_frame)


def _circle_lean(n: int, peak_deg: float, phase: float = 0.0) -> np.ndarray:
    """Constant tilt of peak_deg whose azimuth turns one full circle over n frames."""
    tilt = np.radians(peak_deg)
    az = 2.0 * np.pi * np.arange(n) / n + phase
    return np.column_stack([np.sin(tilt) * np.cos(az), np.sin(tilt) * np.sin(az)])


def _blocks(n_blocks: int, peak_deg: float = 12.0) -> np.ndarray:
    return np.concatenate([_circle_lean(WINDOW_FRAMES, peak_deg)
                           for _ in range(n_blocks)], axis=0)


def _selection_flight(lean: np.ndarray, truth_lean: np.ndarray | None = None) -> dict:
    truth_lean = lean.copy() if truth_lean is None else truth_lean
    return {"n": len(lean), "lean": lean, "truth_lean": truth_lean,
            "tilt": np.degrees(np.arcsin(np.clip(np.hypot(lean[:, 0], lean[:, 1]), 0, 1)))}


def test_levels_alternate_and_sizes():
    assert levels_for(0) == ("little", ["zero_0", "little_5", "little_10"])
    assert levels_for(1) == ("much", ["zero_0", "much_5", "much_10"])
    assert levels_for(2) == ("little", ["zero_0", "little_5", "little_10"])
    assert levels_for(3)[0] == "much"
    assert all(not lv.endswith("_0") for lv in levels_for(0)[1][1:])
    assert SIZES == (0.0, 5.0, 10.0)


def test_reading_case_thresholds():
    assert reading_case(30, 7) == "use_all"
    assert reading_case(35, 9) == "use_all"
    assert reading_case(30, 6) == "counts_only"
    assert reading_case(29, 7) == "counts_only"
    assert reading_case(15, 3) == "counts_only"
    assert reading_case(14, 9) == "under_15"
    assert reading_case(0, 0) == "under_15"


def test_eligibility_bounds_and_finite_lean():
    for peak, want in ((5.000001, True), (44.999999, True),
                       (4.999999, False), (45.000001, False)):
        lean = _circle_lean(WINDOW_FRAMES, peak)
        got_peak, got_spread = window_stats(lean)
        assert got_spread >= MIN_SPREAD_DEG
        data = _selection_flight(lean)
        rec = evaluate_flight("s", data)[0]
        assert rec["eligible"] is want, (peak, got_peak, got_spread)
    # low spread fails even with tilt in range
    const = np.tile(np.array([[0.17, 0.0]]), (WINDOW_FRAMES, 1))
    assert window_stats(const)[1] < 1e-9
    assert evaluate_flight("s", _selection_flight(const))[0]["eligible"] is False
    # a single missing lean frame fails the window
    nan_lean = _circle_lean(WINDOW_FRAMES, 12.0)
    nan_lean[40, 0] = np.nan
    assert evaluate_flight("s", _selection_flight(nan_lean))[0]["eligible"] is False


def test_select_keeps_all_eligible_sorted_no_cap():
    lean = _blocks(8, 12.0)
    flights = {"b_seq": _selection_flight(lean), "a_seq": _selection_flight(lean)}
    kept, info = select_windows(flights)
    assert info["reading_case"] == "counts_only"
    assert info["step_frames"] == WINDOW_FRAMES
    assert info["gain_filtered"] is False and info["n_left_out"] == 0
    assert len(kept) == 16  # 8 per flight, more than the old cap of 2
    assert [(c["seq"], c["start"]) for c in kept] == (
        [("a_seq", 81 * k) for k in range(8)] +
        [("b_seq", 81 * k) for k in range(8)])
    assert all(c["eligible"] for c in kept)


def test_under_15_allows_half_overlap_and_counts_flights():
    lean = _blocks(5, 12.0)
    kept, info = select_windows({"only_flight": _selection_flight(lean)})
    assert info["reading_case"] == "under_15"
    assert info["step_frames"] == 41
    starts = [c["start"] for c in kept]
    assert starts == list(range(0, len(lean) - WINDOW_FRAMES + 1, 41))
    assert len(kept) > 5
    assert info["n_flights"] == 1 and info["n_windows"] == len(kept)


def test_gain_filter_threshold_and_bounds():
    # 4 of 16 outside is exactly one quarter: no filter; 5 of 16 is over one quarter: filter
    lean = _blocks(16, 12.0)
    for n_bad, want_filtered in ((4, False), (5, True)):
        truth = lean.copy()
        for k in range(n_bad):
            sl = slice(k * WINDOW_FRAMES, (k + 1) * WINDOW_FRAMES)
            truth[sl] = 0.5 * lean[sl]
        kept, info = select_windows({"f": _selection_flight(lean, truth)})
        assert info["reading_case"] == "counts_only"
        assert info["gain_filtered"] is want_filtered
        assert info["n_gain_out"] == n_bad
        assert info["n_left_out"] == (n_bad if want_filtered else 0)
        assert len(kept) == (16 - n_bad if want_filtered else 16)
        if want_filtered:
            assert all(c["gain_ok"] for c in kept)
        else:
            assert sum(not c["gain_ok"] for c in kept) == n_bad

    # measured gain bounds are inclusive; the RMS angle is between thrust axes
    for factor, want_ok in ((0.800001, True), (1.199999, True),
                            (0.799999, False), (1.200001, False)):
        l = _circle_lean(WINDOW_FRAMES, 10.0)
        t = factor * l
        rec = evaluate_flight("f", _selection_flight(l, t))[0]
        assert rec["gain_ok"] is want_ok, (factor, rec["measured_gain"])
    l = _circle_lean(WINDOW_FRAMES, 10.0)
    rec = evaluate_flight("f", _selection_flight(l, l.copy()))[0]
    assert abs(rec["rms_angle_deg"]) < 1e-9
    t = 0.5 * l
    rec = evaluate_flight("f", _selection_flight(l, t))[0]
    want = float(np.sqrt(np.mean(ang_lean(t, l) ** 2)))
    assert abs(rec["rms_angle_deg"] - want) < 1e-9
    rec = evaluate_flight("f", _selection_flight(l, np.zeros_like(l)))[0]
    tilt = np.degrees(np.arcsin(np.hypot(l[:, 0], l[:, 1])))
    assert abs(rec["rms_angle_deg"] - float(np.sqrt(np.mean(tilt ** 2)))) < 1e-9
    assert score(l, l, tilt)["gain"] > 0.999


def _synthetic_truth(root: Path, seq: str, n_frames: int = 16 * WINDOW_FRAMES) -> None:
    """Write a 500 Hz truth and frame table for a circular flight with known tilt."""
    dt = 0.002
    fps = 15.0
    t0 = 1000.0
    t_frames = t0 + np.arange(n_frames) / fps
    t_gt = t0 + np.arange(0, int((t_frames[-1] - t0 + 0.5) / dt) + 1) * dt
    rel_gt = t_gt - t0
    omega, radius = 1.5, 2.0
    pos_gt = np.column_stack([radius * np.cos(omega * rel_gt),
                              radius * np.sin(omega * rel_gt),
                              0.05 * rel_gt])
    yaw_gt = 0.05 * rel_gt
    rl = required_lean(pos_gt, yaw_gt, rel_gt, window_s=0.37)
    q = rl.acc + G0 * E3 + KD_FIXED * rl.vel
    u = q / np.maximum(np.linalg.norm(q, axis=1), 1e-9)[:, None]
    lean500 = world_to_yaw_frame(u[:, :2], yaw_gt)
    roll, pitch = lean_to_roll_pitch(lean500)
    R_bw_gt = body_rotation(yaw_gt, pitch, roll)
    quat_gt = Rotation.from_matrix(R_bw_gt).as_quat()

    gt = np.column_stack([t_gt, pos_gt, quat_gt])
    rel_frames = t_frames - t0
    idx = np.abs(rel_gt[None, :] - rel_frames[:, None]).argmin(axis=1)
    pos = gt[idx, 1:4]
    quat = gt[idx, 4:8]
    d = root / seq
    d.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(d / "truth.npz", t=rel_frames, pos=pos, quat=quat,
                        t_unix=t_frames, gt=gt, gt_t0=float(t_frames[0]))
    meta = {
        "sequence": seq, "n": n_frames, "fps_measured": fps,
        "clock_offset_applied_s": 0.0,
        "intrinsics_pinhole": {"fx": 278.0, "fy": 278.0, "cx": 320.0, "cy": 240.0,
                               "w": 640, "h": 480},
        "kalibr_imu_cam0": {"T_cam_imu": np.eye(4).tolist()},
        "t_unix": t_frames.tolist(),
    }
    (d / "meta.json").write_text(json.dumps(meta))


def test_prepare_writes_windows_arrays_and_jobs(tmp_path):
    truth_root = tmp_path / "truth"
    _synthetic_truth(truth_root, "synth_forward_1")
    out_dir = tmp_path / "real"
    jobs_dir = tmp_path / "jobs"
    windows = prepare(truth_root, out_dir, jobs_dir, seqs=["synth_forward_1"])
    assert len(windows) == 16

    meta = json.loads((out_dir / "windows.json").read_text())
    assert meta["rule"] == "configs/t14_real_rule.yaml"
    assert meta["window_frames"] == WINDOW_FRAMES
    assert meta["sizes_deg"] == [0.0, 5.0, 10.0]
    assert meta["reading"]["reading_case"] == "counts_only"
    assert meta["reading"]["step_frames"] == WINDOW_FRAMES
    assert len(meta["windows"]) == 16
    ids = [w["id"] for w in meta["windows"]]
    assert ids == [f"synth_forward_1_{81 * k:03d}" for k in range(16)]
    npz = np.load(out_dir / "windows.npz")
    read_jobs = json.loads((jobs_dir / "real_read.json").read_text())
    motion_jobs = json.loads((jobs_dir / "real_motion.json").read_text())
    assert len(read_jobs) == 16 and len(motion_jobs) == 16
    for i, w in enumerate(meta["windows"]):
        assert w["model"] == "uzh" and w["tag"] == "forward"
        assert w["start"] == 81 * i
        assert MIN_PEAK_DEG <= w["peak_deg"] <= MAX_PEAK_DEG
        assert w["spread_deg"] >= MIN_SPREAD_DEG
        kind = "little" if i % 2 == 0 else "much"
        assert w["kind"] == kind
        assert w["levels"] == ["zero_0", f"{kind}_5", f"{kind}_10"]
        assert w["f_px"] == 278.0 and w["fps"] == 15.0
        assert w["gain_ok"] is True
        assert GAIN_LO <= w["measured_gain"] <= GAIN_HI
        assert w["rms_angle_deg"] >= 0.0
        assert w["median_speed_mps"] >= w["min_speed_mps"] > 0.0
        assert len(w["up_cam_start"]) == 3
        assert np.asarray(w["R_cb"]).shape == (3, 3)
        wid = w["id"]
        assert npz[f"{wid}__lean_req"].shape == (WINDOW_FRAMES, 2)
        assert npz[f"{wid}__tilt_req"].shape == (WINDOW_FRAMES,)
        assert npz[f"{wid}__truth_lean"].shape == (WINDOW_FRAMES, 2)
        assert npz[f"{wid}__pos"].shape == (WINDOW_FRAMES, 3)
        assert npz[f"{wid}__vel"].shape == (WINDOW_FRAMES, 3)
        assert npz[f"{wid}__acc"].shape == (WINDOW_FRAMES, 3)
        assert npz[f"{wid}__yaw"].shape == (WINDOW_FRAMES,)
        assert npz[f"{wid}__R_bw"].shape == (WINDOW_FRAMES, 3, 3)
        for suffix in ("lean_req", "tilt_req", "truth_lean", "pos", "vel", "acc",
                       "yaw", "R_bw"):
            assert np.isfinite(npz[f"{wid}__{suffix}"]).all()
        job = read_jobs[i]
        assert job["job"] == "t14_real"
        assert job["model"] == "uzh" and job["tag"] == "forward"
        assert job["clip_id"] == wid
        assert job["src"] == f"t14/real/clips/{wid}"
        assert job["src_volume"] == "r"
        assert job["inputs"] == ["center", "whole"]
        assert job["levels"] == w["levels"]
        assert len(job["lean_req"]) == WINDOW_FRAMES
        assert np.asarray(job["R_cb"]).shape == (3, 3)
        mjob = motion_jobs[i]
        assert "inputs" not in mjob
        assert {k: v for k, v in mjob.items()} == {k: v for k, v in job.items()
                                                  if k != "inputs"}

    before = (out_dir / "windows.json").read_text()
    again = prepare(truth_root, out_dir, jobs_dir, seqs=["synth_forward_1"])
    assert len(again) == 16
    assert (out_dir / "windows.json").read_text() == before


def test_real_full_truth_matches_prepared_first_frames():
    for seq in sorted(s for s in all_sequences() if is_forward(s)):
        full = TRUTH_ROOT / seq
        old = ROOT / "data/uzh" / seq
        if not (full / "truth.npz").exists():
            continue
        a = np.load(full / "truth.npz")
        b = np.load(old / "truth.npz")
        n = len(b["t"])
        assert len(a["t"]) >= n
        for k in ("t", "pos", "quat", "t_unix"):
            assert np.array_equal(a[k][:n], b[k])
        ma = json.loads((full / "meta.json").read_text())
        mb = json.loads((old / "meta.json").read_text())
        assert ma["clock_offset_applied_s"] == mb["clock_offset_applied_s"]
        assert ma["intrinsics_pinhole"]["fx"] == mb["intrinsics_pinhole"]["fx"]


def test_real_windows_json_matches_rule_and_npz():
    meta_path = ROOT / "data/t14/real/windows.json"
    if not meta_path.exists():
        return
    meta = json.loads(meta_path.read_text())
    npz = np.load(ROOT / "data/t14/real/windows.npz")
    windows = meta["windows"]
    assert windows
    assert meta["rule"] == "configs/t14_real_rule.yaml"
    assert [w["id"] for w in windows] == sorted(w["id"] for w in windows)
    assert [(w["seq"], w["start"]) for w in windows] == sorted(
        (w["seq"], w["start"]) for w in windows)
    for i, w in enumerate(windows):
        assert w["start"] % WINDOW_FRAMES == 0
        assert MIN_PEAK_DEG <= w["peak_deg"] <= MAX_PEAK_DEG
        assert w["spread_deg"] >= MIN_SPREAD_DEG
        kind = "little" if i % 2 == 0 else "much"
        assert w["kind"] == kind
        assert w["levels"] == ["zero_0", f"{kind}_5", f"{kind}_10"]
        assert w["gain_ok"] is (GAIN_LO <= w["measured_gain"] <= GAIN_HI)
        assert np.isfinite(npz[f"{w['id']}__lean_req"]).all()
    read_jobs = json.loads((ROOT / "data/t14/jobs/real_read.json").read_text())
    motion_jobs = json.loads((ROOT / "data/t14/jobs/real_motion.json").read_text())
    assert len(read_jobs) == len(motion_jobs) == len(windows)
    assert [j["clip_id"] for j in read_jobs] == [w["id"] for w in windows]
    assert all(j["job"] == "t14_real" and j["inputs"] == ["center", "whole"]
               for j in read_jobs)
    assert all("inputs" not in j for j in motion_jobs)
