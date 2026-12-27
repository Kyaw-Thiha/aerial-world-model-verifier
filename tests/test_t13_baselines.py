"""T13 baseline rule: score columns, limits, missing readings, row selection and outputs."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import t13_baselines as base  # noqa: E402
from src.generation.attitude import body_rotation  # noqa: E402
from src.perception.frames import camera_to_body_pitched  # noqa: E402

R_CB = camera_to_body_pitched(0.0)


def test_fit_limit_upper_lower_and_missing():
    rows = [{"size": 0.0, "rot_error_command_seed_0": float(i)} for i in range(20)]
    # 20 zero flights, allowed = 1: upper limit rejects the one value above 18
    info = base.fit_limit(rows, "rot_error_command", "seed_0")
    assert info["allowed"] == 1 and info["missing"] == 0
    assert info["limit"] == 18.0
    rej = [base.is_rejected(r, "rot_error_command", "seed_0", info["limit"]) for r in rows]
    assert sum(rej) == 1 and rej[19]
    # lower-is-better limit rejects the one value below 1 (value 0)
    rows_b = [{"size": 0.0, "auc30_seed_0": float(i)} for i in range(20)]
    info_b = base.fit_limit(rows_b, "auc30", "seed_0")
    assert info_b["limit"] == 1.0
    rej_b = [base.is_rejected(r, "auc30", "seed_0", info_b["limit"]) for r in rows_b]
    assert sum(rej_b) == 1 and rej_b[0]
    # a missing zero-flight consumes the one allowed rejection; no finite value rejected
    rows_m = rows[:-1] + [{"size": 0.0, "rot_error_command_seed_0": float("nan")}]
    info_m = base.fit_limit(rows_m, "rot_error_command", "seed_0")
    assert info_m["missing"] == 1 and info_m["limit"] == 18.0
    assert not base.is_rejected(rows_m[0], "rot_error_command", "seed_0", info_m["limit"])
    assert base.is_rejected(rows_m[-1], "rot_error_command", "seed_0", info_m["limit"])
    # missing at an error size is missed; missing at size 0 is rejected
    err = {"size": 2.0, "rot_error_command_seed_0": float("nan")}
    assert not base.is_rejected(err, "rot_error_command", "seed_0", info_m["limit"])
    # strict boundary: equal to the limit is not rejected
    assert not base.is_rejected({"size": 2.0, "rot_error_command_seed_0": 18.0},
                                "rot_error_command", "seed_0", 18.0)
    assert base.is_rejected({"size": 2.0, "rot_error_command_seed_0": 18.01},
                            "rot_error_command", "seed_0", 18.0)


def test_load_versions_filters_test_part_and_arm(tmp_path):
    path = tmp_path / "versions.csv"
    fields = ["part", "model", "tag", "path", "clip", "level", "size", "kind", "correct",
              "arm", "required_tilt_deg", "tilt_group"]
    rows = [
        {"part": "A", "model": "solarwm", "tag": "testA", "path": "g1",
         "clip": "g1__p03__correct", "level": "zero_0", "size": "0.0", "kind": "zero",
         "correct": "True", "arm": "correct", "required_tilt_deg": "5",
         "tilt_group": "gentle"},
        {"part": "A", "model": "solarwm", "tag": "testA", "path": "g1",
         "clip": "g1__p03__correct", "level": "little_2", "size": "2.0",
         "kind": "little", "correct": "True", "arm": "correct",
         "required_tilt_deg": "5", "tilt_group": "gentle"},
        {"part": "B", "model": "solarwm", "tag": "testB", "path": "g1",
         "clip": "g1__p03__none", "level": "zero_0", "size": "0.0", "kind": "zero",
         "correct": "True", "arm": "none", "required_tilt_deg": "5",
         "tilt_group": "gentle"},
        {"part": "A", "model": "solarwm", "tag": "testA", "path": "g1",
         "clip": "g1__p03__correct", "level": "orig", "size": "", "kind": "orig",
         "correct": "True", "arm": "correct", "required_tilt_deg": "5",
         "tilt_group": "gentle"},
        {"part": "A", "model": "solarwm", "tag": "testA", "path": "g1",
         "clip": "g1__p03__correct", "level": "little_2", "size": "2.0",
         "kind": "little", "correct": "False", "arm": "correct",
         "required_tilt_deg": "5", "tilt_group": "gentle"},
    ]
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    got = base.load_versions(path, "test")
    assert [r["level"] for r in got] == ["little_2", "zero_0"]
    assert all(r["correct"] == "True" for r in got)
    # development file has no part/arm columns: rate rows only
    dev = tmp_path / "dev.csv"
    with dev.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["model", "tag", "path", "clip", "level", "size",
                                           "kind", "correct", "required_tilt_deg",
                                           "tilt_group"])
        w.writeheader()
        w.writerow({"model": "sana", "tag": "t12f_sana_s42", "path": "s_8",
                    "clip": "s_8__S1", "level": "zero_0", "size": "0.0", "kind": "zero",
                    "correct": "True", "required_tilt_deg": "18.7", "tilt_group": "medium"})
        w.writerow({"model": "sana", "tag": "t12f_sana_s42", "path": "s_8",
                    "clip": "s_8__S1", "level": "orig", "size": "", "kind": "orig",
                    "correct": "True", "required_tilt_deg": "18.7",
                    "tilt_group": "medium"})
    assert [r["level"] for r in base.load_versions(dev, "dev")] == ["zero_0"]


def _write_motion(root: Path, model: str, tag: str, clip: str, level: str, runs: int,
                  cmd: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    stem = f"{model}__{tag}__{clip}__{level}"
    n = len(cmd["pos"])
    c2w = np.tile(np.eye(4), (n, 1, 1))
    c2w[:, :3, :3] = cmd["R_cmd"]
    c2w[:, :3, 3] = cmd["pos"]
    for k in range(runs):
        name = f"{stem}.npz" if k == 0 else f"{stem}__r{k}.npz"
        np.savez(root / name, c2w=c2w, t=np.arange(n, dtype=float) / 16.0,
                 n_input=n, n_pose=n, fps=np.float32(16.0))


def _write_path_npz(path: Path) -> None:
    n = 81
    t = np.arange(n, dtype=float)
    pos = np.column_stack([t * 0.05, 0.3 * np.sin(t / 10.0), np.zeros(n)])
    zeros = np.zeros(n)
    np.savez(path, **{
        "g1__pos": pos, "g1__yaw": zeros, "g1__pitch": zeros, "g1__roll": zeros,
    })


def test_score_rows_camera_runs_quality_and_outputs(tmp_path):
    versions = tmp_path / "versions.csv"
    fields = ["model", "tag", "path", "clip", "level", "size", "kind", "correct",
              "required_tilt_deg", "tilt_group"]
    with versions.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for level, size, kind in (("zero_0", "0.0", "zero"),
                                  ("little_2", "2.0", "little")):
            w.writerow({"model": "solarwm", "tag": "testA", "path": "g1",
                        "clip": "g1__p03__correct", "level": level, "size": size,
                        "kind": kind, "correct": "True",
                        "required_tilt_deg": "5", "tilt_group": "gentle"})
    paths_npz = tmp_path / "paths.npz"
    _write_path_npz(paths_npz)
    cmd = base.load_command(paths_npz, "g1")
    motion = tmp_path / "motion" / "testA"
    for level in ("zero_0", "little_2"):
        _write_motion(motion, "solarwm", "testA", "g1__p03__correct", level, 9, cmd)
    qroot = tmp_path / "quality_v"
    qdir = qroot / "testA"
    qdir.mkdir(parents=True)
    for level, val in (("zero_0", 50.0), ("little_2", 49.0)):
        (qdir / f"solarwm__testA__g1__p03__correct__{level}.json").write_text(
            json.dumps({"musiq_med": val}))
    frozen = tmp_path / "frozen.yaml"
    frozen.write_text(yaml.safe_dump({"camera_runs": 9}))
    rows = base.score_rows(versions, "test", motion, paths_npz, qroot, "testA", 9)
    assert len(rows) == 2
    for r in rows:
        assert abs(r["rot_error_command_seed_0"]) < 1e-6
        assert abs(r["rot_error_command_frozen_runs"]) < 1e-6
        assert abs(r["auc30_frozen_runs"] - 1.0) < 1e-6
        assert r["auc30_trans_seed_0"] > 0.95
    assert rows[0]["musiq_med"] in (49.0, 50.0)
    # with 4 usable runs the frozen-check median is missing (needs at least 5)
    motion4 = tmp_path / "motion4" / "testA"
    for level in ("zero_0", "little_2"):
        _write_motion(motion4, "solarwm", "testA", "g1__p03__correct", level, 4, cmd)
    rows4 = base.score_rows(versions, "test", motion4, paths_npz, qroot, "testA", 9)
    assert np.isfinite(rows4[0]["rot_error_command_seed_0"])
    assert not np.isfinite(rows4[0]["rot_error_command_frozen_runs"])

    # one dev row so the development limit can be fitted
    dev_versions = tmp_path / "dev_versions.csv"
    with dev_versions.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerow({"model": "solarwm", "tag": "t12f_own_s42", "path": "g1",
                    "clip": "g1__p03__correct", "level": "zero_0", "size": "0.0",
                    "kind": "zero", "correct": "True", "required_tilt_deg": "5",
                    "tilt_group": "gentle"})
    dev_motion = tmp_path / "dev_motion"
    _write_motion(dev_motion, "solarwm", "t12f_own_s42", "g1__p03__correct", "zero_0",
                  9, cmd)
    out_root = tmp_path / "out"
    report = tmp_path / "T13_baselines.md"
    summary = base.run("test", out_root=out_root, report=report,
                       dev_versions=dev_versions, test_versions=versions,
                       dev_motion=dev_motion, test_motion=motion,
                       dev_paths=paths_npz, test_paths=paths_npz,
                       quality_root=qroot, frozen_config=frozen)
    assert summary["dataset"] == "test"
    assert len(summary["tables"]) == len(base.SCORES) * 2 * 2 - 2
    assert (out_root / "test" / "scores.csv").exists()
    assert (out_root / "test" / "tables.csv").exists()
    assert (out_root / "test" / "summary.json").exists()
    assert "test results" in report.read_text()
    with pytest.raises(SystemExit):
        base.run("test", out_root=out_root, report=report,
                 dev_versions=dev_versions, test_versions=versions,
                 dev_motion=dev_motion, test_motion=motion,
                 dev_paths=paths_npz, test_paths=paths_npz,
                 quality_root=qroot, frozen_config=frozen)
    missing = tmp_path / "missing_versions.csv"
    with pytest.raises(SystemExit):
        base.run("test", out_root=tmp_path / "out2", report=tmp_path / "r2.md",
                 dev_versions=dev_versions, test_versions=missing,
                 dev_motion=dev_motion, test_motion=motion,
                 dev_paths=paths_npz, test_paths=paths_npz,
                 quality_root=qroot, frozen_config=frozen)


def test_quality_jobs_and_remote_estimate(tmp_path):
    versions = tmp_path / "versions.csv"
    fields = ["model", "tag", "path", "clip", "level", "size", "kind", "correct",
              "required_tilt_deg", "tilt_group"]
    with versions.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for level, size, kind in (("zero_0", "0.0", "zero"),
                                  ("much_10", "10.0", "much")):
            w.writerow({"model": "solarwm", "tag": "testA", "path": "g1",
                        "clip": "g1__p03__correct", "level": level, "size": size,
                        "kind": kind, "correct": "True", "required_tilt_deg": "5",
                        "tilt_group": "gentle"})
    jobs = tmp_path / "motion_jobs.json"
    jobs.write_text(json.dumps([{"model": "solarwm", "tag": "testA",
                                 "clip_id": "g1__p03__correct", "f_px": 432.0,
                                 "src": "t13/solarwm/testA/g1__p03__correct",
                                 "src_volume": "r", "lean_req": [[0.0, 0.0]] * 81,
                                 "levels": ["zero_0", "much_10"]}]))
    out = tmp_path / "vq.json"
    p = base.write_quality_jobs(versions, "test", jobs, out)
    got = json.loads(p.read_text())
    assert got[0]["job"] == "test" and got[0]["levels"] == ["zero_0", "much_10"]
    with pytest.raises(SystemExit):
        base.write_quality_jobs(versions, "test", jobs, out)

    from remote import t13_vquality as vq

    idx = vq._sample_indices(81)
    assert len(idx) == 16 and idx[0] == 0 and idx[-1] == 80
    est = vq._estimate([{"levels": ["zero_0", "much_10"]}])
    assert est["versions"] == 2 and est["images"] == 32
    assert est["est_cost_usd"] > 0
