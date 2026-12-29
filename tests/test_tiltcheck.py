"""Tests for the one-command tilt check: example, six dev clips, refusals, calibrate."""
from __future__ import annotations

import csv
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

from experiments.t14_check import load_versions, verdict as t14_verdict
from src.generation.attitude import body_rotation
from src.perception.frames import camera_to_body_pitched
from src.tiltcheck.__main__ import main
from src.tiltcheck import readings as readings_mod
from src.tiltcheck.check import _fov_or_path
from src.tiltcheck.limits import LimitsError, PACKAGE_LIMITS, load_limits_file, resolve_limits
from src.tiltcheck.path import PathError, load_path, match_to_frames
from src.verdict.lean import lean_to_roll_pitch

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "src/tiltcheck/example"
R_CB = camera_to_body_pitched(0.0)
FROZEN = ROOT / "configs/t14_test_frozen.yaml"


def _make_video(path: Path, source: str = "testsrc2", frames: int = 81) -> None:
    spec = ("testsrc2=s=864x480:r=16" if source == "testsrc2"
            else "color=c=gray:s=864x480:r=16")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", spec,
                    "-frames:v", str(frames), str(path)], check=True)


def _write_path_csv(out: Path, t, pos, heading_deg, fov_deg: float | None = None) -> None:
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        header = ["t", "x", "y", "z", "heading_deg"]
        if fov_deg is not None:
            header.append("fov_deg")
        w.writerow(header)
        for i in range(len(t)):
            row = [repr(float(t[i])), repr(float(pos[i, 0])),
                   repr(float(pos[i, 1])), repr(float(pos[i, 2])),
                   repr(float(heading_deg[i]))]
            if fov_deg is not None:
                row.append(repr(float(fov_deg)))
            w.writerow(row)


def _path_from_npz(paths_npz: Path, name: str, out: Path) -> None:
    d = np.load(paths_npz)
    _write_path_csv(out, d[f"{name}__t"], d[f"{name}__pos"],
                    np.degrees(d[f"{name}__yaw"]))


def _up_cam(lean: np.ndarray) -> np.ndarray:
    roll, pitch = lean_to_roll_pitch(lean)
    up_b = np.column_stack([-np.sin(pitch), np.sin(roll) * np.cos(pitch),
                            np.cos(roll) * np.cos(pitch)])
    return up_b @ R_CB


def _write_synthetic_readings(folder: Path, path_csv: Path, n_frames: int | None = None,
                              reader_scale: float = 1.0,
                              camera_mode: str = "follow", fps: float = 16.0) -> None:
    """Build reader json and DPVO npz from a path: shown lean equals required times scale."""
    folder.mkdir(parents=True, exist_ok=True)
    pd = load_path(path_csv)
    n = int(n_frames) if n_frames is not None else len(pd["t"])
    frame_times = np.arange(n, dtype=float) / fps
    lean, _ = match_to_frames(pd, frame_times)
    lean_f = np.where(np.isfinite(lean), lean, 0.0)
    yaw = np.interp(frame_times, pd["t"], pd["yaw"])
    up_reader = _up_cam(lean_f * float(reader_scale))
    reader = {
        "frames": n,
        "whole": up_reader.tolist(), "center": up_reader.tolist(),
        "unc": {"whole": [0.0] * n, "center": [0.0] * n},
        "meta": {"fps": fps, "level": "synthetic"},
    }
    (folder / "reader.json").write_text(json.dumps(reader))
    if camera_mode == "fixed":
        R_est = np.tile(np.eye(3), (n, 1, 1))
    else:
        roll, pitch = lean_to_roll_pitch(lean_f)
        R_bw = body_rotation(yaw, pitch, roll) @ R_CB
        R_est = np.einsum("ij,njk->nik", R_bw[0].T, R_bw)
    c2w = np.tile(np.eye(4), (n, 1, 1))
    c2w[:, :3, :3] = R_est
    np.savez_compressed(folder / "motion.npz", c2w=c2w, t=frame_times,
                        n_input=n, n_pose=n, fps=fps)


def _run_main(args: list, capsys) -> tuple[int, str, str]:
    rc = main([str(a) for a in args])
    got = capsys.readouterr()
    return rc, got.out, got.err


def test_limits_yaml_matches_frozen_and_resolves_models():
    lim = load_limits_file(PACKAGE_LIMITS)
    assert lim["source"] == "configs/t14_test_frozen.yaml"
    assert lim["provisional"] is False
    assert set(lim["centres"]) >= {"solarwm", "sana"}
    for name in ("solarwm", "sana"):
        got, model = resolve_limits(name, None)
        assert model == name
        assert math.isfinite(got["centres"][name]) and math.isfinite(got["width"])
        assert got["variant"] == "c" and got["alpha"] == pytest.approx(0.025)
    assert lim["late"]["width"] == pytest.approx(0.2)
    assert lim["late"]["centres"]["solarwm"] == pytest.approx(-0.01)
    assert lim["late"]["centres"]["sana"] == pytest.approx(-0.02)
    if FROZEN.exists():
        frozen = load_limits_file(FROZEN)
        assert frozen["centres"] == pytest.approx(lim["centres"])
        assert frozen["width"] == pytest.approx(lim["width"])
    with pytest.raises(LimitsError):
        resolve_limits("mystery", None)


def test_example_folder_is_small_and_has_no_video():
    files = sorted(p for p in EXAMPLE.rglob("*") if p.is_file())
    rel = [str(p.relative_to(EXAMPLE)) for p in files]
    assert rel == ["little_10/motion.npz", "little_10/reader.json",
                   "motion.npz", "path.csv", "reader.json"]
    assert all(p.suffix.lower() not in (".mp4", ".mov", ".avi", ".mkv") for p in files)
    assert sum(p.stat().st_size for p in files) < 1_000_000


def test_worked_example_commands_run(tmp_path, capsys):
    video = tmp_path / "clip.mp4"
    _make_video(video, "testsrc2")
    out = tmp_path / "verdict.json"
    cmd = [sys.executable, "-m", "src.tiltcheck", str(video),
           "--path", "src/tiltcheck/example/path.csv", "--fov", "90",
           "--model", "solarwm", "--readings", "src/tiltcheck/example",
           "--out", str(out)]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    line = proc.stdout.strip()
    assert line.startswith("pass:")
    assert "gain" in line and "estimated error" in line and "limits solarwm" in line
    assert "Late-tilt note (camera delay):" in line and "inside 0.20 s" in line
    res = json.loads(out.read_text())
    assert res["verdict"] == "pass"
    assert res["gain"] == pytest.approx(0.8794, abs=1e-3)
    assert res["estimated_error_deg"] == pytest.approx(4.86, abs=0.05)
    assert res["limits"]["provisional"] is False
    assert res["limits"]["source"] == "configs/t14_test_frozen.yaml"
    assert res["details"]["still"] is False
    assert res["details"]["mad_median"] >= 1.0
    assert res["details"]["heading_error_deg"] < 15.0
    assert res["details"]["usable_frames"] >= 24
    assert res["note"].startswith("Late-tilt note (camera delay):")
    assert set(res) == {"verdict", "reason", "gain", "estimated_error_deg", "limits",
                        "details", "sentence", "note", "diagnosis"}
    assert res["diagnosis"]["experimental"] is True
    assert res["diagnosis"]["limits_deg"] == {"forward": 6.0, "sideways": 5.0}
    assert proc.stdout.splitlines()[0] == res["sentence"]
    assert proc.stdout.splitlines()[1:] == res["diagnosis"]["lines"]
    # the little_10 readings of the same clip give a fail
    fail_out = tmp_path / "verdict_fail.json"
    fail_cmd = [sys.executable, "-m", "src.tiltcheck", str(video),
                "--path", "src/tiltcheck/example/path.csv", "--fov", "90",
                "--model", "solarwm", "--readings",
                "src/tiltcheck/example/little_10", "--out", str(fail_out)]
    fail_proc = subprocess.run(fail_cmd, cwd=ROOT, capture_output=True, text=True)
    assert fail_proc.returncode == 0, fail_proc.stderr
    assert fail_proc.stdout.strip().startswith("fail:")
    fail_res = json.loads(fail_out.read_text())
    assert fail_res["verdict"] == "fail"
    assert fail_res["gain"] == pytest.approx(0.166, abs=1e-3)
    assert "below the lower limit" in fail_res["reason"]
    # default output goes next to the video
    no_out = [video, "--path", "src/tiltcheck/example/path.csv", "--fov", "90",
              "--model", "solarwm", "--readings", "src/tiltcheck/example"]
    rc, stdout, stderr = _run_main(no_out, capsys)
    assert rc == 0, stderr
    default_out = video.parent / f"{video.stem}_tiltcheck.json"
    assert default_out.exists()


def _expected_dev_clips():
    return [
        ("solarwm", "g1__p03__correct", "zero_0"),
        ("solarwm", "s2__p16__correct", "much_10"),
        ("solarwm", "m3__p12__correct", "little_10"),
        ("sana", "s3__p17__correct", "little_1"),
        ("sana", "s7__p08__correct", "little_10"),
        ("sana", "m1__p08__correct", "little_10"),
    ]


def test_six_dev_clips_match_experiment_verdict_and_gain(tmp_path, capsys):
    lim = load_limits_file(PACKAGE_LIMITS)
    rows = load_versions(ROOT / "results/t13/test/versions.csv", "testA", "A")
    paths_npz = ROOT / "results/t13/paths.npz"
    verdicts = set()
    for model, clip_id, level in _expected_dev_clips():
        path_name = clip_id.split("__")[0]
        pcsv = tmp_path / f"{path_name}.csv"
        _path_from_npz(paths_npz, path_name, pcsv)
        stem = f"{model}__testA__{clip_id}__{level}"
        out = tmp_path / f"{model}_{clip_id}_{level}.json"
        video = ROOT / f"data/t13/clips/{model}/testA/{clip_id}/clip.mp4"
        args = [str(video), "--path", str(pcsv), "--fov", "90", "--model", model,
                "--readings", str(ROOT / f"results/t13/read/testA/{stem}.json"),
                "--readings", str(ROOT / f"data/t13/motion/testA/{stem}.npz"),
                "--out", str(out)]
        rc, stdout, stderr = _run_main(args, capsys)
        assert rc == 0, (model, clip_id, stderr)
        res = json.loads(out.read_text())
        row = next(r for r in rows
                   if r["model"] == model and r["clip_id"] == clip_id and r["level"] == level)
        expected = t14_verdict(row, lim, model)
        assert res["verdict"] == expected
        assert abs(res["gain"] - row["s3_gain_whole"]) < 0.001
        assert res["details"]["still"] is False
        verdicts.add(res["verdict"])
    assert verdicts == {"pass", "fail"}


def test_check_refusals_exit_2_and_messages(tmp_path, capsys):
    video = tmp_path / "clip.mp4"
    _make_video(video, "testsrc2")
    pcsv = ROOT / "src/tiltcheck/example/path.csv"
    readings = str(ROOT / "src/tiltcheck/example")

    # no path
    rc, out, err = _run_main([video, "--fov", "90", "--model", "solarwm",
                              "--readings", readings, "--out", tmp_path / "x.json"], capsys)
    assert rc == 2 and "--path is required" in err
    # no field of view
    rc, out, err = _run_main([video, "--path", pcsv, "--model", "solarwm",
                              "--readings", readings, "--out", tmp_path / "x.json"], capsys)
    assert rc == 2 and "--fov is required" in err
    # unknown model without --limits: diagnosis still runs, gain check is not run
    unknown_out = tmp_path / "unknown.json"
    rc, out, err = _run_main([video, "--path", pcsv, "--fov", "90", "--model", "mystery",
                              "--readings", readings, "--out", unknown_out], capsys)
    assert rc == 0, err
    assert out.splitlines()[0].startswith("gain check not run: unknown model")
    assert "unknown model" in json.loads(unknown_out.read_text())["reason"]
    # path shorter than the video
    pd = load_path(pcsv)
    short_csv = tmp_path / "short.csv"
    _write_path_csv(short_csv, pd["t"][:40], pd["pos"][:40], pd["heading_deg"][:40])
    rc, out, err = _run_main([video, "--path", short_csv, "--fov", "90", "--model", "solarwm",
                              "--readings", readings, "--out", tmp_path / "x.json"], capsys)
    assert rc == 2 and "path is shorter than the video" in err
    # under 24 usable frames
    short_read = tmp_path / "short_readings"
    _write_synthetic_readings(short_read, pcsv, n_frames=16)
    (tmp_path / "empty.mp4").write_bytes(b"")
    rc, out, err = _run_main([tmp_path / "empty.mp4", "--path", pcsv, "--fov", "90",
                              "--model", "solarwm", "--readings", short_read,
                              "--out", tmp_path / "x.json"], capsys)
    assert rc == 2 and "under 24" in err and "usable frames" in err
    # no required tilt change
    t = np.arange(81) / 16.0
    straight = np.column_stack([2.0 * t, np.zeros(81), np.zeros(81)])
    flat_csv = tmp_path / "flat.csv"
    _write_path_csv(flat_csv, t, straight, np.zeros(81))
    rc, out, err = _run_main([video, "--path", flat_csv, "--fov", "90", "--model", "solarwm",
                              "--readings", readings, "--out", tmp_path / "x.json"], capsys)
    assert rc == 2 and "required tilt changes too little" in err
    assert "says nothing on such a flight" in err
    # missing readings and no GPU stack
    rc, out, err = _run_main([video, "--path", pcsv, "--fov", "90", "--model", "solarwm",
                              "--out", tmp_path / "x.json"], capsys)
    assert rc == 2 and "GeoCalib" in err and "DPVO" in err
    assert "A10" in err and "0.009 to 0.03" in err and "GPU memory was not measured" in err
    # missing video and missing path file
    rc, out, err = _run_main(["--path", pcsv, "--fov", "90", "--model", "solarwm",
                              "--readings", readings], capsys)
    assert rc == 2 and "no video given" in err
    rc, out, err = _run_main([video, "--path", tmp_path / "nope.csv", "--fov", "90",
                              "--model", "solarwm", "--readings", readings], capsys)
    assert rc == 2 and "path file not found" in err


def test_refusal_exit_code_from_real_process(tmp_path):
    video = tmp_path / "clip.mp4"
    _make_video(video, "testsrc2")
    proc = subprocess.run(
        [sys.executable, "-m", "src.tiltcheck", str(video),
         "--path", "src/tiltcheck/example/path.csv",
         "--model", "solarwm", "--readings", "src/tiltcheck/example"],
        cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 2
    assert "cannot check" in proc.stderr and "--fov is required" in proc.stderr


def test_path_not_followed_for_still_picture(tmp_path, capsys):
    video = tmp_path / "static.mp4"
    _make_video(video, "static")
    out = tmp_path / "still.json"
    rc, stdout, stderr = _run_main(
        [video, "--path", ROOT / "src/tiltcheck/example/path.csv", "--fov", "90",
         "--model", "solarwm", "--readings", ROOT / "src/tiltcheck/example",
         "--out", out], capsys)
    assert rc == 0, stderr
    res = json.loads(out.read_text())
    assert res["verdict"] == "path not followed"
    assert "still" in res["reason"]
    assert res["details"]["mad_median"] < 1.0


def test_path_not_followed_for_heading_error(tmp_path, capsys):
    video = tmp_path / "clip.mp4"
    _make_video(video, "testsrc2")
    readings = tmp_path / "wrong_heading"
    _write_synthetic_readings(readings, EXAMPLE / "path.csv", camera_mode="fixed")
    out = tmp_path / "wrong.json"
    rc, stdout, stderr = _run_main(
        [video, "--path", EXAMPLE / "path.csv", "--fov", "90", "--model", "solarwm",
         "--readings", readings, "--out", out], capsys)
    assert rc == 0, stderr
    res = json.loads(out.read_text())
    assert res["verdict"] == "path not followed"
    assert "heading error" in res["reason"] and "above 15" in res["reason"]


def test_unsure_when_reader_and_camera_disagree(tmp_path, capsys):
    video = tmp_path / "clip.mp4"
    _make_video(video, "testsrc2")
    readings = tmp_path / "disagree"
    _write_synthetic_readings(readings, EXAMPLE / "path.csv", reader_scale=1.3)
    lim_path = tmp_path / "limits.yaml"
    lim_path.write_text(yaml.safe_dump({
        "version": 1, "source": "test limits", "provisional": False, "model": None,
        "variant": "c", "alpha": 0.025, "disagreement": "p95",
        "disagreement_limit": 0.001, "few_frames": False, "hardly_moves": False,
        "min_frames": 24, "min_spread_deg": 2.0, "max_heading_err_deg": 15.0,
        "reader_input": "whole", "centres": {"solarwm": 1.1}, "width": 0.7,
    }))
    out = tmp_path / "unsure.json"
    rc, stdout, stderr = _run_main(
        [video, "--path", EXAMPLE / "path.csv", "--fov", "90", "--limits", lim_path,
         "--model", "solarwm", "--readings", readings, "--out", out], capsys)
    assert rc == 0, stderr
    res = json.loads(out.read_text())
    assert res["verdict"] == "unsure"
    assert "disagree" in res["reason"]
    assert abs(res["details"]["reader_gain"] - res["details"]["camera_gain"]) > 0.001


def test_calibrate_writes_limits_warns_under_15_and_round_trips(tmp_path, capsys):
    cal = tmp_path / "clips"
    for i in range(3):
        d = cal / f"clip{i}"
        d.mkdir(parents=True)
        shutil.copy(EXAMPLE / "path.csv", d / "path.csv")
        shutil.copy(EXAMPLE / "reader.json", d / "reader.json")
        shutil.copy(EXAMPLE / "motion.npz", d / "motion.npz")
    lim_out = tmp_path / "demo_limits.yaml"
    rc, out, stderr = _run_main(
        ["--calibrate", cal, "--model", "demo", "--out", lim_out], capsys)
    assert rc == 0, stderr
    assert "warning:" in out
    assert "10 clips for SolarWM and 15 for SANA-WM" in out
    lim = load_limits_file(lim_out)
    assert lim["model"] == "demo"
    assert lim["centres"]["demo"] == pytest.approx(0.8794, abs=1e-3)
    assert math.isfinite(lim["width"])
    assert "warning" in yaml.safe_load(lim_out.read_text())
    # the calibrated file works with --limits and needs no --model
    video = tmp_path / "clip.mp4"
    _make_video(video, "testsrc2")
    result = tmp_path / "cal_check.json"
    rc, out, stderr = _run_main(
        [video, "--path", EXAMPLE / "path.csv", "--fov", "90", "--limits", lim_out,
         "--readings", EXAMPLE, "--out", result], capsys)
    assert rc == 0, stderr
    assert json.loads(result.read_text())["verdict"] == "pass"


def test_calibrate_15_clips_no_warning(tmp_path, capsys):
    cal = tmp_path / "clips"
    for i in range(15):
        d = cal / f"clip{i:02d}"
        d.mkdir(parents=True)
        shutil.copy(EXAMPLE / "path.csv", d / "path.csv")
        shutil.copy(EXAMPLE / "reader.json", d / "reader.json")
        shutil.copy(EXAMPLE / "motion.npz", d / "motion.npz")
    lim_out = tmp_path / "fifteen.yaml"
    rc, out, stderr = _run_main(
        ["--calibrate", cal, "--model", "demo", "--out", lim_out], capsys)
    assert rc == 0, stderr
    assert "warning:" not in out
    lim = load_limits_file(lim_out)
    assert lim["model"] == "demo" and math.isfinite(lim["width"])
    assert "warning" in yaml.safe_load(lim_out.read_text())
    assert yaml.safe_load(lim_out.read_text())["warning"] is None


def test_calibrate_video_only_refuses_without_gpu_stack(tmp_path, capsys):
    cal = tmp_path / "video_clips"
    d = cal / "clip0"
    d.mkdir(parents=True)
    shutil.copy(EXAMPLE / "path.csv", d / "path.csv")
    _make_video(d / "clip.mp4", "testsrc2")
    rc, out, stderr = _run_main(
        ["--calibrate", cal, "--model", "demo", "--fov", "90",
         "--out", tmp_path / "demo.yaml"], capsys)
    assert rc == 2 and "GeoCalib" in stderr and "DPVO" in stderr


def test_path_fov_deg_column_and_override(tmp_path, capsys):
    video = tmp_path / "clip.mp4"
    _make_video(video, "testsrc2")
    pd = load_path(EXAMPLE / "path.csv")
    with_fov = tmp_path / "path_fov.csv"
    _write_path_csv(with_fov, pd["t"], pd["pos"], pd["heading_deg"], fov_deg=90.0)
    assert load_path(with_fov)["fov_deg"] == pytest.approx(90.0)
    assert _fov_or_path(None, {"fov_deg": 90.0}) == pytest.approx(90.0)
    assert _fov_or_path(60.0, {"fov_deg": 90.0}) == pytest.approx(60.0)
    out = tmp_path / "fov.json"
    rc, stdout, stderr = _run_main(
        [video, "--path", with_fov, "--model", "solarwm",
         "--readings", EXAMPLE, "--out", out], capsys)
    assert rc == 0, stderr
    assert json.loads(out.read_text())["verdict"] == "pass"
    # a second different fov value in the column is refused
    bad = tmp_path / "bad_fov.csv"
    with open(bad, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "x", "y", "z", "heading_deg", "fov_deg"])
        for i in range(len(pd["t"])):
            w.writerow([pd["t"][i], pd["pos"][i, 0], pd["pos"][i, 1], pd["pos"][i, 2],
                        pd["heading_deg"][i], 90.0 if i < 40 else 80.0])
    with pytest.raises(PathError, match="one value"):
        load_path(bad)


def test_run_without_model_and_without_dpvo_npz(tmp_path, capsys):
    video = tmp_path / "clip.mp4"
    _make_video(video, "testsrc2")
    out = tmp_path / "diag_only.json"
    rc, stdout, stderr = _run_main(
        [video, "--path", EXAMPLE / "path.csv", "--fov", "90",
         "--readings", EXAMPLE / "reader.json", "--out", out], capsys)
    assert rc == 0, stderr
    lines = stdout.strip().splitlines()
    assert lines[0].startswith("gain check not run: no model given")
    assert lines[-1].startswith("clip: ") and "(experimental)" in lines[-1]
    res = json.loads(out.read_text())
    assert res["verdict"] is None and res["gain"] is None
    assert res["diagnosis"]["experimental"] is True
    assert res["diagnosis"]["lines"] == lines[1:]


def test_live_run_without_model_or_dpvo_uses_geocalib_reader_only(tmp_path, capsys, monkeypatch):
    video = tmp_path / "clip.mp4"
    _make_video(video, "testsrc2")
    reader_only = readings_mod.load_reader(EXAMPLE / "reader.json")
    calls = []

    def fake_reader_local(path, f_px):
        calls.append((Path(path), f_px))
        return reader_only

    monkeypatch.setattr(readings_mod, "missing_reader_stack", lambda: [])
    monkeypatch.setattr(readings_mod, "dpvo_unavailable", lambda: "DPVO is not installed")
    monkeypatch.setattr(readings_mod, "run_reader_local", fake_reader_local)

    no_model = tmp_path / "no_model.json"
    rc, stdout, stderr = _run_main(
        [video, "--path", EXAMPLE / "path.csv", "--fov", "90", "--out", no_model], capsys)
    assert rc == 0, stderr
    assert stdout.splitlines()[0].startswith("gain check not run: no model given")
    assert json.loads(no_model.read_text())["diagnosis"]["experimental"] is True
    # with a model but no DPVO, the diagnosis still runs and the gain check says why
    with_model = tmp_path / "with_model.json"
    rc, stdout, stderr = _run_main(
        [video, "--path", EXAMPLE / "path.csv", "--fov", "90", "--model", "solarwm",
         "--out", with_model], capsys)
    assert rc == 0, stderr
    assert stdout.splitlines()[0] == "gain check not run: DPVO is not installed"
    assert json.loads(with_model.read_text())["diagnosis"]["experimental"] is True
    assert len(calls) == 2 and all(f_px > 0 for _, f_px in calls)


def test_path_csv_errors_are_plain(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("t,x,y\n0,0,0\n")
    with pytest.raises(PathError, match="missing columns"):
        load_path(bad)
    few = tmp_path / "few.csv"
    _write_path_csv(few, np.arange(3.0), np.zeros((3, 3)), np.zeros(3))
    with pytest.raises(PathError, match="at least 7"):
        load_path(few)
    non_inc = tmp_path / "non_inc.csv"
    _write_path_csv(non_inc, np.array([1.0, 0.0, 2, 3, 4, 5, 6]),
                    np.zeros((7, 3)), np.zeros(7))
    with pytest.raises(PathError, match="strictly increasing"):
        load_path(non_inc)
