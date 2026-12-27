"""Tests for the frozen T13 test script: table rules, refusal, and rehearsal."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np
import pytest
import yaml

from experiments.t13_test import (
    _effective_check, _signed_deviation, _shown_change, _smallest_text,
    build_a_section, build_table, group_table, load_config, main as cli_main,
    table_for_rows)
from src.depicted.retilt import target_lean
from src.generation.attitude import body_rotation
from src.perception.frames import camera_to_body_pitched

ROOT = Path(__file__).resolve().parents[1]
R_CB = camera_to_body_pitched(0.0)


def _gravity_from_lean(lean: np.ndarray) -> np.ndarray:
    roll = -np.arcsin(np.clip(lean[:, 1], -1.0, 1.0))
    cos_r = np.cos(roll)
    pitch = np.arcsin(np.clip(lean[:, 0] / np.where(np.abs(cos_r) > 1e-9, cos_r, np.nan),
                              -1.0, 1.0))
    ub = np.column_stack([-np.sin(pitch), np.sin(roll) * np.cos(pitch),
                          np.cos(roll) * np.cos(pitch)])
    return ub @ R_CB


def _rpy_from_lean(lean: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    from src.verdict.lean import lean_to_roll_pitch

    return lean_to_roll_pitch(lean)


def _c2w(yaw: np.ndarray, pitch: np.ndarray, roll: np.ndarray) -> np.ndarray:
    c2w = np.tile(np.eye(4), (len(yaw), 1, 1))
    c2w[:, :3, :3] = body_rotation(yaw, pitch, roll) @ R_CB[None]
    return c2w


def _pose_from_lean(lean: np.ndarray, yaw_extra: float = 0.0) -> np.ndarray:
    roll, pitch = _rpy_from_lean(lean)
    return _c2w(np.full(len(lean), yaw_extra), pitch, roll)


def _synthetic_path(name: str, peak: float) -> dict[str, np.ndarray]:
    n = 81
    t = np.arange(n) / 16.0
    u = np.linspace(0.0, 1.0, n)
    tilt = np.radians(peak * np.sin(np.pi * u) ** 2)
    az = np.radians(25.0)
    lean = np.column_stack([np.sin(tilt) * np.cos(az), np.sin(tilt) * np.sin(az)])
    lean[:3] = 0.0
    lean[-1] = 0.0
    roll, pitch = _rpy_from_lean(lean)
    yaw = np.full(n, 0.01 * t[-1] / 2)
    return {
        "pos": np.zeros((n, 3)), "vel": np.column_stack([np.ones(n), np.zeros(n), np.zeros(n)]),
        "acc": np.zeros((n, 3)), "yaw": yaw, "roll": roll, "pitch": pitch,
        "tilt_deg": np.degrees(np.arcsin(np.hypot(lean[:, 0], lean[:, 1]))),
        "lean_req": lean,
        "tilt_req": np.degrees(np.arcsin(np.clip(np.hypot(lean[:, 0], lean[:, 1]), 0, 1))),
        "t": t,
    }


def _write_read(path: Path, lean: np.ndarray, center_factor: float = 1.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    whole = _gravity_from_lean(lean).tolist()
    center = _gravity_from_lean(lean * center_factor).tolist()
    path.write_text(json.dumps({"frames": len(lean), "whole": whole, "center": center}))


def _write_motion(path: Path, c2w: np.ndarray, n_input: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = len(c2w)
    # DPVO stores camera-to-world rotations relative to the first frame
    rel = np.tile(np.eye(4), (n, 1, 1))
    rel[:, :3, :3] = np.einsum("ij,njk->nik", c2w[0, :3, :3].T, c2w[:, :3, :3])
    np.savez(path, c2w=rel, t=np.arange(n) / 16.0, n_input=n_input or n,
             n_pose=n, fps=16.0)


def _base_limit_checks():
    return {
        "S0": {"lo": 0.5, "hi": 1.5},
        "S1": {"m": 1.0, "w": 0.4},
        "S2": {"a": 0.5, "m": 1.0, "w": 0.4},
        "S3": {"m": 1.0, "w": 0.4},
        "S3m": {"m": 1.0, "w": 0.4},
        "S4": {"L": 100.0},
        "S5": {"m": 1.0, "q3": 1.0, "q4": 1.0, "limit": 10.0},
    }


def test_table_a_rule_and_empty_cells():
    rows = []
    for i, path in enumerate(["a", "b", "c", "d"]):
        for size, kind, caught in ((0.0, "zero", False), (2.0, "little", True)):
            rows.append({
                "part": "A", "model": "solarwm", "path": path, "clip_id": path,
                "tilt_group": "medium", "size": size, "kind": kind,
                "frozen_rejected": caught, "s0_rejected": False, "correct": True,
                "eligible": True, "old_eligible": True,
            })
    # one too-much clip at 10 deg; a gentle path has no little_10 version
    rows.append({
        "part": "A", "model": "solarwm", "path": "d", "clip_id": "d",
        "tilt_group": "medium", "size": 10.0, "kind": "much",
        "frozen_rejected": True, "s0_rejected": False, "correct": True,
        "eligible": True, "old_eligible": True,
    })
    table = build_table(rows, [0.0, 2.0, 10.0], "frozen_rejected", 120, 1)
    med = table["all"]
    assert med["cells"][0]["caught"] == 0 and med["cells"][0]["total"] == 4
    assert med["cells"][1]["caught"] == 4 and med["cells"][1]["total"] == 4
    assert med["cells"][2]["caught"] == 1 and med["cells"][2]["total"] == 1
    assert med["smallest_error_deg"] == pytest.approx(0.0 + 0.8 * 2.0)
    # gentle has no rows -> empty, reported as over 10
    assert table["gentle"]["cells"][2]["total"] == 0
    assert table["gentle"]["smallest_error_deg"] is None
    assert _smallest_text(None, None, None) == "over 10"


def test_b_change_rule_uses_difference_gain():
    n = 40
    cmd = np.zeros((n, 2))
    cmd[:, 0] = np.linspace(-0.2, 0.2, n)
    cmd[:, 1] = np.linspace(0.1, -0.1, n)
    shown = 0.6 * cmd
    tilt = np.full(n, 15.0)
    gain = _shown_change(cmd, shown, tilt)
    assert gain == pytest.approx(0.6, rel=1e-6)
    assert gain >= 0.5
    assert _shown_change(cmd, np.zeros_like(cmd), tilt) == pytest.approx(0.0, abs=1e-9)


def test_group_signed_deviation_and_limit():
    cfg = {"check": "S1", "limits": _base_limit_checks()}
    lit = {"kind": "little", "frozen_stat": 0.5}
    much = {"kind": "much", "frozen_stat": 1.5}
    assert _signed_deviation(lit, cfg) > 0
    assert _signed_deviation(much, cfg) > 0
    assert _signed_deviation({"kind": "much", "frozen_stat": 1.2}, cfg) == pytest.approx(0.2)
    # size 0 follows its path's error kind, not the "zero" label
    zero = {"kind": "zero", "size": 0.0, "frozen_stat": 0.8}
    assert _signed_deviation(zero, cfg, "little") == pytest.approx(0.2)
    assert _signed_deviation({**zero, "frozen_stat": 1.2}, cfg, "much") == pytest.approx(0.2)
    assert np.isnan(_signed_deviation(zero, cfg))
    cfg_s4 = {"check": "S4", "limits": _base_limit_checks()}
    assert _signed_deviation({"kind": "much", "frozen_stat": 3.0}, cfg_s4) == 3.0

    # asymmetric: a little path whose zero is 0.8 and whose 2 deg error is 1.1
    # has zero deviation +0.2 but 2 deg deviation -0.1, so the group miss is 0.
    rows = [
        {"part": "A", "model": "solarwm", "path": "p_lit", "kind": "zero",
         "size": 0.0, "correct": True, "frozen_stat": 0.8},
        {"part": "A", "model": "solarwm", "path": "p_lit", "kind": "little",
         "size": 2.0, "correct": True, "frozen_stat": 1.1},
    ]
    gcfg = {"check": "S1", "limits": _base_limit_checks(), "sizes": [0.0, 2.0],
            "groups": [1], "group_draws": 20, "seed": 1, "models": ["solarwm"]}
    g = group_table(rows, gcfg)["groups"][0]
    assert g["limit"] == pytest.approx(0.2)
    assert g["cells"][1]["share"] == 0.0

    rows = []
    for k in range(6):
        path = f"p{k}"
        rows.append({"part": "A", "model": "solarwm", "path": path, "kind": "zero",
                     "size": 0.0, "correct": True, "frozen_stat": 1.0 - 0.02 * k})
        rows.append({"part": "A", "model": "solarwm", "path": path, "kind": "little",
                     "size": 2.0, "correct": True, "frozen_stat": 0.5})
    gcfg = {"check": "S1", "limits": _base_limit_checks(), "sizes": [0.0, 2.0],
            "groups": [2], "group_draws": 80, "seed": 1, "models": ["solarwm"]}
    g = group_table(rows, gcfg)["groups"][0]
    assert g["group_size"] == 2
    assert g["cells"][1]["share"] == 1.0
    assert 0.0 <= g["smallest_shared_error_deg"] <= 2.0


def test_a_section_splits_and_exclusions():
    rows = []
    for model in ("solarwm", "sana"):
        for path in ("g1", "m1"):
            for size, kind in ((0.0, "zero"), (2.0, "little"), (10.0, "much")):
                rows.append({
                    "part": "A", "model": model, "path": path, "clip_id": f"{path}__{model}",
                    "tilt_group": "gentle" if path == "g1" else "medium",
                    "size": size, "kind": kind, "frozen_rejected": size >= 10,
                    "s0_rejected": size == 10, "correct": True,
                    "eligible": True, "old_eligible": path == "m1",
                    "frames": 81, "spread_deg": 5.0, "still": False,
                    "heading_err_deg": 0.0,
                })
    rows.append({
        "part": "A", "model": "solarwm", "path": "x1", "clip_id": "x1__solarwm",
        "tilt_group": "medium", "size": 0.0, "kind": "zero",
        "frozen_rejected": False, "s0_rejected": False, "correct": False,
        "eligible": True, "old_eligible": False, "frames": 81, "spread_deg": 5.0,
        "still": False, "heading_err_deg": 20.0,
    })
    cfg = {"sizes": [0.0, 2.0, 10.0], "models": ["solarwm", "sana"],
           "bootstrap_draws": 40, "seed": 1,
           "eligibility": {"min_frames": 24, "min_spread_deg": 2.0,
                           "max_heading_err_deg": 15.0},
           "check": "S1", "limits": _base_limit_checks()}
    out = build_a_section(rows, cfg)
    assert out["counts"]["correct"] == 4
    assert out["counts"]["eligible"] == 5
    assert set(out["by_model"]) == {"solarwm", "sana"}
    assert set(out["by_kind"]) == {"little", "much"}
    assert any("heading error" in r["reasons"][0] for r in out["excluded"])


def _write_fixture(tmp_path: Path):
    arrs = {
        "g1": _synthetic_path("g1", 8.0),
        "m1": _synthetic_path("m1", 15.0),
        "s1": _synthetic_path("s1", 26.0),
        "u1": _synthetic_path("u1", 12.0),
    }
    npz = {}
    for name, a in arrs.items():
        for k, v in a.items():
            npz[f"{name}__{k}"] = v
    paths_npz = tmp_path / "paths.npz"
    np.savez_compressed(paths_npz, **npz)
    roots = {part: tmp_path / f"read_{part}" for part in ("A", "B", "C")}
    mroots = {part: tmp_path / f"motion_{part}" for part in ("A", "B", "C")}
    for p in (*roots.values(), *mroots.values()):
        p.mkdir(exist_ok=True)

    sizes = [0.0, 2.0, 10.0]
    # exact versions for A and C
    center_factor = {"g1": 0.4, "m1": 0.6, "s1": 1.0, "u1": 1.0}
    a_clips = []
    for model in ("solarwm", "sana"):
        for name, levels in (
            ("g1", ["orig", "zero_0", "little_2"]),
            ("m1", ["orig", "zero_0", "much_2", "much_10"]),
            ("s1", ["orig", "zero_0", "little_2", "little_10"]),
        ):
            a = arrs[name]
            tag = "synthA"
            clip = f"{name}__p1__correct"
            still = bool(model == "solarwm" and name == "s1")
            a_clips.append({"model": model, "tag": tag, "path": name, "picture": "p1",
                            "clip_id": clip, "arm": "correct", "levels": levels,
                            "still": still})
            for level in levels:
                shown = a["lean_req"] if level in ("orig", "zero_0") \
                    else target_lean(a["lean_req"], level)
                _write_read(roots["A"] / f"{model}__{tag}__{clip}__{level}.json",
                            shown, center_factor[name])
                if level == "orig":
                    yaw_shown = a["yaw"].copy()
                    if model == "sana" and name == "s1":
                        yaw_shown = yaw_shown + 0.5 * np.sin(
                            2 * np.pi * np.linspace(0.0, 1.0, len(yaw_shown)))
                    c2w = _c2w(yaw_shown, a["pitch"], a["roll"])
                else:
                    roll, pitch = _rpy_from_lean(shown)
                    c2w = _c2w(a["yaw"], pitch, roll)
                _write_motion(mroots["A"] / f"{model}__{tag}__{clip}__{level}.npz", c2w)

    # commanded-error B clips and their A correct pairs on path m1
    b_clips = []
    m = arrs["m1"]
    from experiments.t13_test import _command_lean
    correct_clip = "m1__p1__correct"
    shown_cases = {
        "none": ("m1__p1__none", np.zeros_like(m["lean_req"]), 0.0),
        "half": ("m1__p1__half", None, 0.0),
        "onehalf": ("m1__p1__onehalf", m["lean_req"].copy(), 0.0),
    }
    half_cmd = _command_lean(m, "half")
    shown_cases["half"] = ("m1__p1__half", m["lean_req"] + 0.6 * (half_cmd - m["lean_req"]), 0.0)
    for arm, (clip, shown, yaw_extra) in shown_cases.items():
        b_clips.append({"model": "solarwm", "tag": "synthB", "path": "m1", "picture": "p1",
                        "clip_id": clip, "arm": arm, "levels": ["zero_0"],
                        "pair": correct_clip, "still": False})
        _write_read(roots["B"] / f"solarwm__synthB__{clip}__zero_0.json", shown, 1.0)
        roll, pitch = _rpy_from_lean(shown)
        _write_motion(mroots["B"] / f"solarwm__synthB__{clip}__zero_0.npz",
                      _c2w(m["yaw"], pitch, roll))

    c_clips = [{"model": "real", "tag": "synthC", "path": "u1", "picture": "p1",
                "clip_id": "u1__p1__correct", "arm": "correct",
                "levels": ["orig", "zero_0", "little_2", "much_5", "little_10"],
                "still": False}]
    u = arrs["u1"]
    for level in c_clips[0]["levels"]:
        if level in ("orig", "zero_0"):
            shown = u["lean_req"]
        else:
            shown = target_lean(u["lean_req"], level)
        _write_read(roots["C"] / f"real__synthC__u1__p1__correct__{level}.json",
                    shown, 1.0)
        if level == "orig":
            c2w = _c2w(u["yaw"], u["pitch"], u["roll"])
        else:
            roll, pitch = _rpy_from_lean(shown)
            c2w = _c2w(u["yaw"], pitch, roll)
        _write_motion(mroots["C"] / f"real__synthC__u1__p1__correct__{level}.npz", c2w)

    cfg = {
        "check": "S1", "limits": _base_limit_checks(), "reader_input": "whole",
        "sizes": sizes, "groups": [2], "camera_runs": 5,
        "bootstrap_draws": 80, "group_draws": 50, "seed": 1,
        "models": ["solarwm", "sana"],
        "eligibility": {"min_frames": 24, "min_spread_deg": 2.0,
                        "max_heading_err_deg": 15.0},
        "paths_npz": str(paths_npz),
        "read_root": {k: str(v) for k, v in roots.items()},
        "motion_root": {k: str(v) for k, v in mroots.items()},
        "clips": {"A": a_clips, "B": b_clips, "C": c_clips},
    }
    cfg_path = tmp_path / "frozen.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False))
    return cfg_path


def test_end_to_end_tables_refusal_and_rehearsal_fixture(tmp_path):
    cfg_path = _write_fixture(tmp_path)
    (tmp_path / "read_A" / "solarwm__synthA__g1__p1__correct__little_2.json").unlink()
    out = tmp_path / "out"
    report = tmp_path / "report.md"
    argv = ["--rehearsal", "--config", str(cfg_path), "--out", str(out),
            "--report", str(report)]
    assert cli_main(argv) == 0
    for name in ("versions.csv", "summary.json"):
        assert (out / name).exists()
    assert report.exists()
    summary = json.loads((out / "summary.json").read_text())
    assert summary["mode"] == "rehearsal"
    assert summary["A"]["counts"]["correct"] == 4
    assert summary["A"]["counts"]["eligible"] == 5
    assert summary["A"]["main"]["gentle"]["cells"][2]["total"] == 0
    assert summary["A"]["main"]["all"]["cells"][2]["caught"] == 2
    assert summary["B"]["n_rows"] == 3
    assert summary["missing_readings"]["missing"] == 1
    assert all("s0_caught" in r and "s0_total" in r for r in summary["B"]["rows"])
    outcomes = {r["clip_id"]: r["b_outcome"] for r in
                csv.DictReader(open(out / "versions.csv")) if r["part"] == "B"}
    assert outcomes["m1__p1__none"] == "caught"
    assert outcomes["m1__p1__half"] == "missed_shown"
    assert outcomes["m1__p1__onehalf"] == "missed_not_shown"
    assert summary["C"]["available"] is True
    assert summary["groups"]["groups"]
    text = report.read_text()
    assert "groups of clips" in text.lower()
    assert "judges a set of clips together, not one clip" in text
    assert "Missed, change shown" in text
    assert "S0 caught / total" in text
    assert "Size-0 or error versions with a missing reading: 1 of" in text
    with pytest.raises(SystemExit):
        cli_main(["--rehearsal", "--config", str(cfg_path)])
    before = {p.name: p.read_bytes() for p in (out / "summary.json", report)}
    with pytest.raises(SystemExit):
        cli_main(argv)
    assert {p.name: p.read_bytes() for p in (out / "summary.json", report)} == before


@pytest.mark.skipif(not (ROOT / "configs/t13_test_frozen.yaml").exists(),
                    reason="frozen config not present yet")
def test_rehearsal_reproduces_dev_frozen_check(tmp_path):
    dev_paths = [
        "data/t13/jobs/dev_read.json", "data/t12/clips", "data/t12/poses",
        "results/t13/read/dev", "data/t13/motion/dev",
        "results/t12/paths.npz", "results/t13/dev/versions.csv",
    ]
    missing = [rel for rel in dev_paths if not (ROOT / rel).exists()]
    if missing:
        pytest.skip(f"development inputs missing: {missing[0]}")

    cfg = yaml.safe_load((ROOT / "configs/t13_test_frozen.yaml").read_text())
    dev_jobs = json.loads((ROOT / "data/t13/jobs/dev_read.json").read_text())
    records = []
    for job in dev_jobs:
        model, tag, clip = job["model"], job["tag"], job["clip_id"]
        path = clip.rsplit("__", 1)[0]
        levels = [lv for lv in job["levels"]
                  if not lv.startswith(("late_", "constp_", "constr_"))]
        pose_dir = "poses_fov90" if model == "solarwm" else "poses_fov122.38"
        records.append({
            "arm": "correct",
            "clip_file": f"data/t12/clips/{model}/{tag}/{clip}/clip.mp4",
            "clip_id": clip,
            "levels": levels,
            "model": model,
            "orig_pose": f"data/t12/poses/{pose_dir}/{model}/{tag}/{clip}.npz",
            "path": path,
            "picture": "",
            "tag": tag,
        })
    cfg["clips"] = {"A": records, "B": [], "C": []}
    cfg["sizes"] = [0, 2, 5, 10]
    cfg["paths_npz"] = "results/t12/paths.npz"
    cfg["read_root"] = {"A": "results/t13/read/dev", "B": None, "C": None}
    cfg["motion_root"] = {"A": "data/t13/motion/dev", "B": None, "C": None}
    dev_cfg = tmp_path / "dev_frozen.yaml"
    dev_cfg.write_text(yaml.safe_dump(cfg, sort_keys=False))

    out = tmp_path / "rehearsal"
    report = tmp_path / "T13_test.md"
    assert cli_main(["--rehearsal", "--config", str(dev_cfg),
                     "--out", str(out), "--report", str(report)]) == 0
    summary = json.loads((out / "summary.json").read_text())

    dev_versions = list(csv.DictReader(open(ROOT / "results/t13/dev/versions.csv")))
    reh = {(r["model"], r["clip"], r["level"]): r
           for r in csv.DictReader(open(out / "versions.csv")) if r["part"] == "A"}
    cols = ("camera_gain", "reader_gain_whole", "s3_gain_whole", "s4_rms_whole",
            "reader_gain_center")
    matched = 0
    for row in dev_versions:
        key = (row["model"], row["clip"], row["level"])
        if key not in reh:
            continue
        for col in cols:
            if row.get(col) not in (None, "") and reh[key].get(col) not in (None, ""):
                assert float(reh[key][col]) == pytest.approx(
                    float(row[col]), rel=0, abs=1e-12)
                matched += 1
    assert matched > 0

    got = {cell["size"]: (cell["caught"], cell["total"])
           for cell in summary["A"]["main"]["all"]["cells"]}
    assert got == {0.0: (1, 39), 2.0: (2, 39), 5.0: (11, 39), 10.0: (31, 39)}


def test_s3m_uses_camera_run_median(tmp_path):
    import shutil

    cfg_path = _write_fixture(tmp_path)
    cfg = yaml.safe_load(cfg_path.read_text())
    for root_s in cfg["motion_root"].values():
        root = Path(root_s)
        for p in sorted(root.glob("*.npz")):
            if "__r" in p.stem:
                continue
            for k in range(1, 5):
                shutil.copyfile(p, p.with_name(f"{p.stem}__r{k}.npz"))
    # make the seed-0 copy of one zero-size A clip an outlier; four copies stay correct
    m = _synthetic_path("m1", 15.0)
    outlier = _pose_from_lean(0.4 * m["lean_req"])
    base = Path(cfg["motion_root"]["A"]) / "solarwm__synthA__m1__p1__correct__zero_0.npz"
    _write_motion(base, outlier)
    cfg["check"] = "S3m"
    cfg["camera_runs"] = 5
    s3m_cfg = tmp_path / "frozen_s3m.yaml"
    s3m_cfg.write_text(yaml.safe_dump(cfg, sort_keys=False))
    out = tmp_path / "out_s3m"
    report = tmp_path / "report_s3m.md"
    assert cli_main(["--rehearsal", "--config", str(s3m_cfg),
                     "--out", str(out), "--report", str(report)]) == 0
    summary = json.loads((out / "summary.json").read_text())
    assert summary["config"]["check"] == "S3m"
    all_zero = summary["A"]["main"]["all"]["cells"][0]
    assert all_zero["caught"] == 0 and all_zero["total"] == 4


def test_config_missing_key_raises_keyerror(tmp_path):
    from experiments.t13_test import load_config

    cfg_path = _write_fixture(tmp_path)
    cfg = yaml.safe_load(cfg_path.read_text())
    del cfg["camera_runs"]
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump(cfg, sort_keys=False))
    with pytest.raises(KeyError):
        load_config(bad)


@pytest.mark.skipif(not (ROOT / "configs/t13_test_frozen.yaml").exists()
                    or not (ROOT / "results/t13/dev/versions.csv").exists(),
                    reason="frozen config or development versions missing")
def test_frozen_decision_with_whole_reader_input():
    """Regression: frozen S3 decisions carry reader_input=whole and hit 1/2/11/31."""
    from experiments.t13_score import decision

    cfg = load_config(ROOT / "configs/t13_test_frozen.yaml")
    check, limits = _effective_check(cfg)
    assert limits["reader_input"] == "whole"
    rows = list(csv.DictReader(open(ROOT / "results/t13/dev/versions.csv")))
    correct = [r for r in rows
               if str(r["correct"]).lower() == "true"
               and r["kind"] in ("zero", "little", "much")]
    assert len({(r["model"], r["clip"]) for r in correct}) == 39
    counts = {}
    for size in (0.0, 2.0, 5.0, 10.0):
        sub = [r for r in correct if float(r["size"]) == size]
        counts[size] = (sum(decision(r, check, limits) for r in sub), len(sub))
    assert counts == {0.0: (1, 39), 2.0: (2, 39), 5.0: (11, 39), 10.0: (31, 39)}
