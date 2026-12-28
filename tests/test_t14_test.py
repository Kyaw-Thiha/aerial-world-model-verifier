"""Tests for the frozen T14 test script: verdicts, tables, reading rules and rehearsal fixture."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest
import yaml

from experiments.t14_test import (
    _annotate_verdicts, _group_statement, _old_night3_set_tables, _table_a_lines,
    build_late_offset_tables, build_rows, check_frozen_git_clean, evaluate,
    load_config, main as cli_main, reading_statements, render_report, run,
    summarise_b, table_for, verify_paths_sha)
from src.depicted.retilt import target_lean
from src.generation.attitude import body_rotation
from src.perception.frames import camera_to_body_pitched
from src.verdict.lean import lean_to_roll_pitch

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


def _c2w(yaw: np.ndarray, pitch: np.ndarray, roll: np.ndarray) -> np.ndarray:
    c2w = np.tile(np.eye(4), (len(yaw), 1, 1))
    c2w[:, :3, :3] = body_rotation(yaw, pitch, roll) @ R_CB[None]
    return c2w


def _pose_from_lean(lean: np.ndarray, yaw: np.ndarray) -> np.ndarray:
    roll, pitch = lean_to_roll_pitch(lean)
    return _c2w(yaw, pitch, roll)


def _synthetic_path(peak: float, name: str) -> dict[str, np.ndarray]:
    n = 81
    t = np.arange(n) / 16.0
    u = np.linspace(0.0, 1.0, n)
    tilt = np.radians(peak * np.sin(np.pi * u) ** 2)
    az = np.radians(25.0)
    lean = np.column_stack([np.sin(tilt) * np.cos(az), np.sin(tilt) * np.sin(az)])
    lean[:3] = 0.0
    lean[-1] = 0.0
    return {
        "pos": np.zeros((n, 3)),
        "vel": np.column_stack([np.ones(n), np.zeros(n), np.zeros(n)]),
        "acc": np.zeros((n, 3)), "yaw": np.full(n, 0.0),
        "roll": lean_to_roll_pitch(lean)[0], "pitch": lean_to_roll_pitch(lean)[1],
        "tilt_deg": np.degrees(np.arcsin(np.hypot(lean[:, 0], lean[:, 1]))),
        "lean_req": lean,
        "tilt_req": np.degrees(np.arcsin(np.clip(np.hypot(lean[:, 0], lean[:, 1]), 0, 1))),
        "t": t,
    }


def _write_read(path: Path, lean: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    g = _gravity_from_lean(lean).tolist()
    path.write_text(json.dumps({"frames": len(lean), "whole": g, "center": g}))


def _write_motion(path: Path, c2w: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = len(c2w)
    rel = np.tile(np.eye(4), (n, 1, 1))
    rel[:, :3, :3] = np.einsum("ij,njk->nik", c2w[0, :3, :3].T, c2w[:, :3, :3])
    np.savez(path, c2w=rel, t=np.arange(n) / 16.0, n_input=n, n_pose=n, fps=16.0)


def _fixture(tmp_path: Path):
    paths = {"g1": _synthetic_path(8.0, "g1"), "m1": _synthetic_path(15.0, "m1"),
             "s1": _synthetic_path(26.0, "s1"), "m2": _synthetic_path(15.0, "m2")}
    npz = {}
    for name, a in paths.items():
        for k, v in a.items():
            npz[f"{name}__{k}"] = v
    paths_npz = tmp_path / "paths.npz"
    np.savez_compressed(paths_npz, **npz)
    read_a = tmp_path / "read_A"
    motion_a = tmp_path / "motion_A"
    read_b = tmp_path / "read_B"
    motion_b = tmp_path / "motion_B"
    for p in (read_a, motion_a, read_b, motion_b):
        p.mkdir(exist_ok=True)
    factor = {"solarwm": 0.93, "sana": 0.79}
    tag = "synA"
    records_a = []
    for model in ("solarwm", "sana"):
        for name, levels in (
            ("g1", ["orig", "zero_0", "little_2", "little_5", "little_10"]),
            ("m1", ["orig", "zero_0", "little_2", "little_5", "much_5"]),
            ("s1", ["orig", "zero_0", "much_5", "much_10"]),
        ):
            rec = {"model": model, "tag": tag, "path": name, "picture": "p1",
                   "arm": "correct", "clip_id": f"{name}__p1__correct",
                   "levels": levels, "mad_median": 5.0}
            if model == "solarwm" and name == "m2":
                pass
            records_a.append(rec)
            a = paths[name]
            for level in levels:
                if level == "orig":
                    continue
                k = 1.0
                if level.startswith("little_"):
                    size = float(level.split("_")[1])
                    peak = float(np.degrees(np.arcsin(np.hypot(a["lean_req"][:, 0],
                                                               a["lean_req"][:, 1]).max())))
                    k = 1.0 - size / peak
                elif level.startswith("much_"):
                    size = float(level.split("_")[1])
                    peak = float(np.degrees(np.arcsin(np.hypot(a["lean_req"][:, 0],
                                                               a["lean_req"][:, 1]).max())))
                    k = 1.0 + size / peak
                shown = factor[model] * k * a["lean_req"]
                _write_read(read_a / f"{model}__{tag}__{rec['clip_id']}__{level}.json", shown)
                _write_motion(motion_a / f"{model}__{tag}__{rec['clip_id']}__{level}.npz",
                              _pose_from_lean(shown, a["yaw"]))
            _write_motion(motion_a / f"{model}__{tag}__{rec['clip_id']}__orig.npz",
                          _pose_from_lean(a["lean_req"], a["yaw"]))
    # a still clip (solarwm m2) and a heading-error clip (sana m2)
    for model, extra in (("solarwm", 0.0), ("sana", 1.2)):
        name = "m2"
        a = paths[name]
        clip = f"{name}__p1__correct"
        levels = ["orig", "zero_0", "little_5"]
        rec = {"model": model, "tag": tag, "path": name, "picture": "p1",
               "arm": "correct", "clip_id": clip, "levels": levels,
               "mad_median": 0.4 if model == "solarwm" else 5.0}
        records_a.append(rec)
        for level in levels:
            if level == "orig":
                continue
            k = 1.0
            if level.startswith("little_"):
                peak = float(np.degrees(np.arcsin(np.hypot(a["lean_req"][:, 0],
                                                           a["lean_req"][:, 1]).max())))
                k = 1.0 - float(level.split("_")[1]) / peak
            shown = factor[model] * k * a["lean_req"]
            _write_read(read_a / f"{model}__{tag}__{clip}__{level}.json", shown)
            _write_motion(motion_a / f"{model}__{tag}__{clip}__{level}.npz",
                          _pose_from_lean(shown, a["yaw"]))
        yaw_shown = a["yaw"] + extra * np.sin(2 * np.pi * np.linspace(0.0, 1.0, len(a["yaw"])))
        _write_motion(motion_a / f"{model}__{tag}__{clip}__orig.npz",
                      _pose_from_lean(a["lean_req"], yaw_shown))
    # B commanded errors on m1 for solarwm: none caught, mirrored ignored
    tag_b = "synB"
    b_records = []
    m = paths["m1"]
    correct_lean = factor["solarwm"] * m["lean_req"]
    cases = {"none": (np.zeros_like(m["lean_req"]), "caught"),
             "mirrored": (correct_lean.copy(), "ignored")}
    for arm, (shown, _want) in cases.items():
        clip = f"m1__p1__{arm}"
        b_records.append({"model": "solarwm", "tag": tag_b, "path": "m1", "picture": "p1",
                          "arm": arm, "clip_id": clip, "levels": ["orig", "zero_0"],
                          "mad_median": 5.0})
        _write_read(read_b / f"solarwm__{tag_b}__{clip}__zero_0.json", shown)
        _write_motion(motion_b / f"solarwm__{tag_b}__{clip}__zero_0.npz",
                      _pose_from_lean(shown, m["yaw"]))
        _write_motion(motion_b / f"solarwm__{tag_b}__{clip}__orig.npz",
                      _pose_from_lean(m["lean_req"], m["yaw"]))
    cfg = {
        "version": 1, "date": "2026-12-28",
        "members": {
            "s3_gain": {"on": True, "statistic": "s3_gain_whole",
                        "limits": {"variant": "c", "alpha": 0.025,
                                   "centres": {"solarwm": 0.93, "sana": 0.79},
                                   "width": 0.15}},
            "late": {"on": False, "role": "note", "statistic": "delay_camera",
                     "limits": {"variant": "centre_per_model", "alpha": 0.05,
                                "centres": {"solarwm": -0.01, "sana": -0.02},
                                "width": 0.2}},
            "offset": {"on": False, "role": "limit"},
            "still": {"on": True, "rule": {"name": "mad_median", "below": 1.0}},
            "path_not_followed": {"on": True, "rule": "heading over 15 or still"},
        },
        "variants_shown": {
            "old_s3": {"m": 0.8104684988368249, "w": 0.2600507310152309},
            "s0": {"lo": 0.5, "hi": 1.5},
            "limits_b_alpha_0_05": {"centres": {"solarwm": 0.93, "sana": 0.79},
                                    "widths": {"solarwm": 0.15, "sana": 0.15}},
            "limits_a_alpha_0_025": {"centre": 0.86, "width": 0.3},
        },
        "reader_input": "whole", "camera_runs": 1,
        "sizes": [0, 2, 5, 10],
        "share_edges": [0, 7.5, 15, 22.5, 30, 45, 60, 80, 100, ".inf"],
        "groups": [3, 5], "group_limits": {"solarwm": {3: 0.05, 5: 0.05},
                                           "sana": {3: 0.05, 5: 0.05}},
        "bootstrap_draws": 60, "group_draws": 60, "seed": 1,
        "models": ["solarwm", "sana"],
        "eligibility": {"min_frames": 24, "min_spread_deg": 2.0,
                        "max_heading_err_deg": 15.0},
        "paths_npz": str(paths_npz), "paths_npz_sha256": "0" * 64,
        "clip_root": str(tmp_path / "clips"),
        "read_root": {"A": str(read_a), "B": str(read_b)},
        "motion_root": {"A": str(motion_a), "B": str(motion_b)},
        "reading_rules": {
            "improved": "improved", "same_sensitivity": "same",
            "no_carry_over": "no carry over", "several_clips": "recommended",
            "commanded_under_90": "list misses", "less_sensitive": "say both",
            "small_sample": "24 correct clips per model cannot prove a 5% rate.",
            "thresholds": {"about_same_relative": 0.10},
        },
        "clips": {"A": records_a, "B": b_records},
    }
    cfg_path = tmp_path / "frozen.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False))
    return cfg_path


def test_config_missing_key_raises_keyerror(tmp_path):
    cfg_path = _fixture(tmp_path)
    raw = yaml.safe_load(cfg_path.read_text())
    del raw["sizes"]
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump(raw, sort_keys=False))
    with pytest.raises(KeyError):
        load_config(bad)


def test_fixture_rows_verdicts_refusal_still_and_heading(tmp_path):
    cfg_path = _fixture(tmp_path)
    cfg = load_config(cfg_path)
    from experiments.t13_test import load_path_arrays

    arrays = load_path_arrays(cfg["paths_npz"])
    records = cfg["clips"]["A"]
    mad = {(r["model"], r["tag"], r["clip_id"]): r["mad_median"] for r in records}
    rows, info, refused, cache = build_rows(records, cfg, "A", arrays, mad,
                                            cfg["read_root"]["A"],
                                            cfg["motion_root"]["A"])
    for r in rows:
        _annotate_verdicts(r, cfg)
    # one refused level: little_10 on gentle path g1 (peak 8 deg)
    assert len(refused) == 2 and all(x["level"] == "little_10" for x in refused)
    assert not any(r["level"] == "little_10" for r in rows)
    # still clip and heading clip get path not followed, not a wrong rejection
    still_rows = [r for r in rows if r["model"] == "solarwm"
                  and r["clip_id"] == "m2__p1__correct" and r["kind"] == "zero"]
    assert still_rows and all(r["new_verdict"] == "path not followed" for r in still_rows)
    assert not info[("solarwm", "synA", "m2__p1__correct")]["correct"]
    heading_rows = [r for r in rows if r["model"] == "sana"
                    and r["clip_id"] == "m2__p1__correct" and r["kind"] == "zero"]
    assert heading_rows and all(r["new_verdict"] == "path not followed" for r in heading_rows)
    # a normal correct zero passes, and a shared 5-degree error is caught
    z = next(r for r in rows if r["model"] == "solarwm"
             and r["clip_id"] == "m1__p1__correct" and r["kind"] == "zero")
    assert z["correct"] and z["new_verdict"] == "pass"
    err = next(r for r in rows if r["model"] == "solarwm"
               and r["clip_id"] == "m1__p1__correct" and r["level"] == "little_5")
    assert err["new_verdict"] == "fail"
    assert err["share_pct"] == pytest.approx(100.0 * 5.0 / err["required_tilt_deg"])


def test_missing_reading_rule_and_annotate(tmp_path):
    cfg_path = _fixture(tmp_path)
    cfg = load_config(cfg_path)
    base = {"model": "solarwm", "path": "m1", "kind": "zero", "size": 0.0,
            "tilt_group": "medium", "s3_gain_whole": float("nan"),
            "reader_gain_center": float("nan"), "path_not_followed": False,
            "s3_limits": cfg["s3_limits"]}
    row = dict(base)
    _annotate_verdicts(row, cfg)
    assert row["missing_reading"] and row["new_verdict"] == "fail"
    row = dict(base, kind="little", size=5.0)
    _annotate_verdicts(row, cfg)
    assert row["new_verdict"] == "pass"
    row = dict(base, s3_gain_whole=1.0)
    _annotate_verdicts(row, cfg)
    assert row["new_verdict"] == "pass"
    row = dict(base, s3_gain_whole=1.2)
    _annotate_verdicts(row, cfg)
    assert row["new_verdict"] == "fail"
    # late note is a note only and does not change the verdict
    row = dict(base, s3_gain_whole=0.93, delay_camera=1.0, path_not_followed=False)
    _annotate_verdicts(row, cfg)
    assert row["new_verdict"] == "pass" and row["note_late_verdict"] == "fail"
    # path not followed overrides any member fail
    row = dict(base, s3_gain_whole=9.0, path_not_followed=True)
    _annotate_verdicts(row, cfg)
    assert row["new_verdict"] == "path not followed"
    assert row["old_verdict"] == "path not followed"


def test_table_for_counts_and_intervals(tmp_path):
    cfg_path = _fixture(tmp_path)
    cfg = load_config(cfg_path)
    rows = []
    for i in range(4):
        for model in ("solarwm", "sana"):
            path = f"p{i}"
            rows.append({"model": model, "path": path, "clip_id": f"{path}{model}z",
                         "kind": "zero", "size": 0.0, "required_tilt_deg": 20.0,
                         "correct": True, "eligible": True,
                         "new_verdict": "fail" if i == 0 else "pass"})
            rows.append({"model": model, "path": path, "clip_id": f"{path}{model}e",
                         "kind": "little", "size": 5.0, "required_tilt_deg": 20.0,
                         "correct": True, "eligible": True,
                         "new_verdict": "fail" if i < 3 else "unsure"})
    t = table_for(rows, "new_verdict", [0.0, 5.0], cfg)
    assert t["zero"]["n"] == 8 and t["zero"]["caught"] == 2
    assert t["cells"][1]["n"] == 8 and t["cells"][1]["caught"] == 6
    assert t["cells"][1]["unsure"] == 2
    assert t["cells"][1]["lo"] is not None and t["cells"][1]["hi"] is not None


def test_group_statement_and_false_alarm_data(tmp_path):
    groups = [
        {"model": "solarwm", "group_size": 5, "measure": "size", "kind": "little",
         "size": 5.0, "caught": 45, "n_draws": 50, "caught_share": 0.9},
        {"model": "sana", "group_size": 5, "measure": "size", "kind": "much",
         "size": 5.0, "caught": 30, "n_draws": 50, "caught_share": 0.6},
    ]
    st = _group_statement(groups, load_config(_fixture(tmp_path)))
    assert st["holds"] is False
    groups[1]["caught"], groups[1]["caught_share"] = 45, 0.9
    assert _group_statement(groups, load_config(_fixture(tmp_path)))["holds"] is True


def _summary_for_rules(new_rej, old_rej, n, new_share, old_share, cmd_rows=None):
    return {
        "A": {"populations": {"correct": {"all": {
            "new": {"zero": {"n": n, "caught": new_rej}, "smallest_share": {"value": new_share}},
            "old": {"zero": {"n": n, "caught": old_rej}, "smallest_share": {"value": old_share}},
        }}}},
        "B": {"rows": cmd_rows or []},
        "groups": [{"model": "solarwm", "group_size": 5, "measure": "size",
                    "kind": "little", "size": 5.0, "caught": 45, "n_draws": 50,
                    "caught_share": 0.9}],
    }


def test_reading_rules_branches(tmp_path):
    cfg = load_config(_fixture(tmp_path))
    # improved: few wrong rejections and smaller share than old
    s = reading_statements(_summary_for_rules(1, 10, 40, 40.0, 60.0), cfg)
    assert any("Improved" in x for x in s["statements"])
    # over 10% wrong rejections: no carry over
    s = reading_statements(_summary_for_rules(6, 10, 40, 40.0, 60.0), cfg)
    assert any("do not carry over" in x for x in s["statements"])
    # clearly less sensitive: say both, no improved
    s = reading_statements(_summary_for_rules(1, 10, 40, 90.0, 50.0), cfg)
    assert any("clearly less" in x for x in s["statements"])
    assert not any("Improved" in x for x in s["statements"])
    # same sensitivity
    s = reading_statements(_summary_for_rules(1, 10, 40, 51.0, 50.0), cfg)
    assert any("same sensitivity" in x for x in s["statements"])
    # commanded error under 90% lists misses
    cmd = [{"arm": "mirrored", "model": "all", "n": 10, "new_caught": 7,
            "missed_shown_ids": ["c1", "c2"], "missed_ignored_ids": ["c3"],
            "path_nf_ids": []}]
    s = reading_statements(_summary_for_rules(1, 10, 40, 40.0, 60.0, cmd), cfg)
    assert any("mirrored: 7 of 10" in x for x in s["statements"])
    assert any("24 correct clips per model cannot prove a 5% rate." in x
               for x in s["statements"])


def test_end_to_end_fixture_rehearsal_and_refusals(tmp_path):
    cfg_path = _fixture(tmp_path)
    out = tmp_path / "out"
    report = tmp_path / "report.md"
    argv = ["--rehearsal", "--config", str(cfg_path), "--out", str(out),
            "--report", str(report)]
    assert cli_main(argv) == 0
    for name in ("versions.csv", "summary.json"):
        assert (out / name).exists()
    summary = json.loads((out / "summary.json").read_text())
    assert summary["mode"] == "rehearsal"
    assert summary["counts"]["correct"] > 0
    assert summary["refused"]
    assert summary["excluded"]
    assert summary["A"]["populations"]["correct"]
    assert summary["late_offset"]["late"] == []
    b = summary["B"]
    assert b["rows"]
    arms = {r["arm"]: r for r in b["rows"] if r["model"] == "solarwm"}
    assert arms["none"]["new_caught"] >= 1
    assert arms["mirrored"]["missed_ignored"] >= 1
    text = report.read_text()
    assert "Path not followed" in text
    assert "Variants shown, not the claim" in text
    assert "Several clips" in text
    # refuse to overwrite
    before = {p.name: p.read_bytes() for p in (out / "summary.json", report)}
    with pytest.raises(SystemExit):
        cli_main(argv)
    assert {p.name: p.read_bytes() for p in (out / "summary.json", report)} == before


def test_commanded_errors_outcomes(tmp_path):
    cfg_path = _fixture(tmp_path)
    cfg = load_config(cfg_path)
    from experiments.t13_test import load_path_arrays
    from experiments.t14_test import add_command_stats, _pair_correct

    arrays = load_path_arrays(cfg["paths_npz"])
    records = cfg["clips"]["A"] + cfg["clips"]["B"]
    mad = {(r["model"], r["tag"], r["clip_id"]): r["mad_median"] for r in records}
    a_rows, _, _, a_cache = build_rows(cfg["clips"]["A"], cfg, "A", arrays, mad,
                                       cfg["read_root"]["A"], cfg["motion_root"]["A"])
    b_rows, _, _, _b_cache = build_rows(cfg["clips"]["B"], cfg, "B", arrays, mad,
                                        cfg["read_root"]["B"], cfg["motion_root"]["B"])
    for row in a_rows:
        _annotate_verdicts(row, cfg)
    for row in b_rows:
        rec = {"model": row["model"], "path": row["path"], "clip_id": row["clip_id"],
               "picture": ""}
        pair = _pair_correct(rec, cfg["clips"]["A"])
        if pair is not None:
            row["_pair"] = ("A", pair["model"], pair["tag"], pair["clip_id"], "zero_0")
        _annotate_verdicts(row, cfg)
    add_command_stats(b_rows, cfg["clips"]["A"], arrays, {**a_cache, **_b_cache})
    by_arm = {r["arm"]: r for r in b_rows}
    assert by_arm["none"]["new_verdict"] == "fail"
    assert by_arm["none"]["b_outcome"] == "caught"
    assert by_arm["mirrored"]["new_verdict"] == "pass"
    assert by_arm["mirrored"]["b_outcome"] == "missed_ignored"
    for r in b_rows:
        assert math.isfinite(r["commanded_change_gain_cam"])
        assert math.isfinite(r["commanded_change_gain_reader"])
        assert r["camera_shows_change"] in (True, False)
    assert by_arm["none"]["camera_shows_change"] is True
    assert by_arm["mirrored"]["camera_shows_change"] is False


def test_refuses_pending_and_paths_sha_mismatch(tmp_path):
    cfg_path = _fixture(tmp_path)
    cfg = load_config(cfg_path)
    cfg["pending_members"] = ["still"]
    with pytest.raises(SystemExit):
        run(cfg, tmp_path / "o_pending", tmp_path / "r_pending", rehearsal=False)
    cfg2 = load_config(cfg_path)
    cfg2["paths_npz_sha256"] = "1" * 64
    with pytest.raises(SystemExit):
        verify_paths_sha(cfg2)


def test_frozen_git_clean_refuses_modified_or_untracked(tmp_path):
    files = ["configs/t14_test_frozen.yaml", "experiments/t14_test.py",
             "experiments/t14_check.py", "experiments/t14_blind.py",
             "experiments/t13_test.py", "experiments/t13_score.py",
             "experiments/t13_inputs.py", "experiments/t14_inputs.py",
             "experiments/t3_common.py", "src/depicted/retilt.py"]
    for rel in files:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x\n")
    with pytest.raises(SystemExit):
        check_frozen_git_clean(tmp_path)
    import subprocess

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "a@b.c"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "a"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", *files], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "x"], cwd=tmp_path, check=True)
    check_frozen_git_clean(tmp_path)
    (tmp_path / files[0]).write_text("changed\n")
    with pytest.raises(SystemExit):
        check_frozen_git_clean(tmp_path)


def test_run_merges_b_cache_for_command_stats(tmp_path):
    cfg_path = _fixture(tmp_path)
    out = tmp_path / "out_cache"
    assert cli_main(["--rehearsal", "--config", str(cfg_path), "--out", str(out),
                     "--report", str(tmp_path / "report_cache.md")]) == 0
    summary = json.loads((out / "summary.json").read_text())
    rows = [r for r in summary["B"]["rows"] if r["model"] == "solarwm"]
    assert {r["arm"] for r in rows} == {"none", "mirrored"}
    for r in rows:
        assert r["camera_gain_median"] is not None
        assert r["reader_gain_median"] is not None
    by_arm = {r["arm"]: r for r in rows}
    assert by_arm["none"]["camera_gain_median"] > 0.5
    assert by_arm["mirrored"]["camera_gain_median"] == pytest.approx(0.0)


def test_command_stats_missed_shown_with_cache(tmp_path):
    from experiments.t13_test import load_path_arrays
    from experiments.t14_test import _command_lean, add_command_stats

    cfg = load_config(_fixture(tmp_path))
    arrays = load_path_arrays(cfg["paths_npz"])
    path_m1 = arrays["m1"]
    lean = np.asarray(path_m1["lean_req"], float)
    n = len(lean)
    cmd_diff = _command_lean(path_m1, "none")[:n] - lean[:n]
    zeros = np.zeros((n, 2))
    row = {"part": "B", "model": "solarwm", "tag": "synB", "path": "m1",
           "picture": "p1", "clip_id": "wrongpass", "arm": "none", "kind": "zero",
           "size": 0.0, "level": "zero_0", "tilt_group": "medium",
           "required_tilt_deg": 15.0, "path_not_followed": False,
           "s3_gain_whole": 0.93, "_pair": ("A", "solarwm", "synA", "corr", "zero_0")}
    _annotate_verdicts(row, cfg)
    assert row["new_verdict"] == "pass"
    cache = {
        ("B", "solarwm", "synB", "wrongpass", "zero_0"):
            ({"whole": cmd_diff}, cmd_diff, 16.0),
        ("A", "solarwm", "synA", "corr", "zero_0"):
            ({"whole": zeros}, zeros, 16.0),
    }
    add_command_stats([row], cfg["clips"]["A"], arrays, cache)
    assert row["camera_shows_change"] is True
    assert row["reader_shows_change"] is True
    assert row["commanded_change_gain_cam"] >= 0.5
    assert row["b_outcome"] == "missed_shown"


def test_second_seed_rows_stay_out_of_main_tables(tmp_path):
    cfg_path = _fixture(tmp_path)
    cfg = load_config(cfg_path)
    from experiments.t13_test import load_path_arrays

    arrays = load_path_arrays(cfg["paths_npz"])
    mad = {(r["model"], r["tag"], r["clip_id"]): r["mad_median"] for r in cfg["clips"]["A"]}
    a_rows, info, refused, _ = build_rows(cfg["clips"]["A"], cfg, "A", arrays, mad,
                                          cfg["read_root"]["A"], cfg["motion_root"]["A"])
    for r in a_rows:
        _annotate_verdicts(r, cfg)
    zero_main = [r for r in a_rows if r["kind"] == "zero" and r["correct"] is True]
    ss_row = dict(zero_main[0])
    ss_row.update({"part": "second_seed", "tag": "t14A43", "clip_id": "ss__p1__correct",
                   "path": "zz_second", "new_verdict": "fail", "old_verdict": "fail",
                   "old_rejected": True, "correct": True, "night3_correct": True})
    all_rows = a_rows + [ss_row]
    summary = evaluate(a_rows + [ss_row], cfg, info, refused, "test",
                       {"rows": []}, [], all_rows=all_rows)
    rate_a = [r for r in a_rows if r["kind"] in ("zero", "little", "much")]
    expected_correct = len({(r["model"], r["tag"], r["clip_id"]) for r in rate_a
                            if r.get("correct") is True})
    assert summary["counts"]["correct"] == expected_correct
    assert summary["missing_readings"]["versions"] == len(rate_a)
    correct_table = summary["A"]["populations"]["correct"]["all"]["new"]
    assert correct_table["zero"]["n"] == len(zero_main)
    assert summary["second_seed"]["available"] is True
    assert any(r["model"] == "solarwm" for r in summary["second_seed"]["rows"])


def test_path_not_followed_counted_apart(tmp_path):
    cfg = load_config(_fixture(tmp_path))
    rows = []
    for i in range(4):
        rows.append({"model": "solarwm", "path": f"p{i}", "clip_id": f"clip{i}",
                     "kind": "zero", "size": 0.0, "required_tilt_deg": 20.0,
                     "correct": True, "eligible": True,
                     "new_verdict": "path not followed" if i == 0 else ("fail" if i == 1 else "pass")})
        rows.append({"model": "solarwm", "path": f"p{i}", "clip_id": f"clip{i}e",
                     "kind": "little", "size": 5.0, "required_tilt_deg": 20.0,
                     "correct": True, "eligible": True,
                     "new_verdict": "path not followed" if i == 0 else ("fail" if i < 3 else "pass")})
    t = table_for(rows, "new_verdict", [0.0, 5.0], cfg)
    assert t["zero"]["n"] == 3 and t["zero"]["caught"] == 1
    assert t["zero"]["path_not_followed"] == 1
    assert t["cells"][0]["n"] == 3 and t["cells"][0]["path_not_followed"] == 1
    assert t["cells"][1]["n"] == 3 and t["cells"][1]["caught"] == 2
    assert t["cells"][1]["path_not_followed"] == 1


def test_empty_correct_set_renders_without_crash(tmp_path):
    cfg = load_config(_fixture(tmp_path))
    summary = {
        "mode": "test",
        "counts": {"correct": 0, "correct_solarwm": 0, "correct_sana": 0,
                   "eligible": 0, "path_not_followed": 0},
        "missing_readings": {"versions": 0, "missing": 0, "reader_missing": 0,
                             "camera_missing": 0},
        "refused": [], "excluded": [],
        "A": {"sizes": [0.0, 2.0, 5.0, 10.0],
              "populations": {"correct": {}, "eligible": {}},
              "by_kind": {"little": {"subsets": {}, "n": 0},
                          "much": {"subsets": {}, "n": 0}},
              "variants": {"new": {"empty": True}, "old": {"empty": True}}},
        "old_night3_correct": {"differs": False},
        "late_offset": {"late": [], "offset": []},
        "B": {"rows": [], "missed_shown": [], "missed_ignored": [],
              "path_not_followed": [], "unsure": []},
        "second_seed": {"available": False, "reason": "none"},
        "groups": [], "config": cfg,
    }
    rs = reading_statements(summary, cfg)
    assert rs["several_clips"]["holds"] is False
    summary["reading"] = rs
    text = render_report(summary, cfg)
    assert "No correct flights in this run." in text


def test_reading_rule_relative_threshold_and_truthful_wording(tmp_path):
    cfg = load_config(_fixture(tmp_path))
    # new share only 2% smaller relative: about the same, not improved
    s = reading_statements(_summary_for_rules(2, 5, 40, 49.0, 50.0), cfg)
    text = " ".join(s["statements"])
    assert "Improved" not in text
    assert "Fewer wrong rejections at the same sensitivity" in text
    # new share 12% smaller relative: improved
    s = reading_statements(_summary_for_rules(2, 5, 40, 44.0, 50.0), cfg)
    assert any("Improved" in x for x in s["statements"])
    # new rejects more correct flights than old: never say fewer
    s = reading_statements(_summary_for_rules(3, 1, 40, 51.0, 50.0), cfg)
    text = " ".join(s["statements"])
    assert "fewer" not in text.lower()
    assert "new rejects 3 of 40" in text and "old 1 of 40" in text
    # clearly less sensitive and new rejects more: no "Lower wrong rejections"
    s = reading_statements(_summary_for_rules(3, 1, 40, 90.0, 50.0), cfg)
    text = " ".join(s["statements"])
    assert "Lower wrong rejections" not in text
    assert "More wrong rejections" in text and "clearly less" in text
    assert "fewer" not in text.lower()


def test_old_night3_correct_set_only_when_it_differs(tmp_path):
    cfg = load_config(_fixture(tmp_path))
    base = {"part": "A", "model": "solarwm", "tag": "t", "kind": "zero", "size": 0.0,
            "required_tilt_deg": 20.0, "eligible": True, "correct": True,
            "s3_gain_whole": 0.93, "path_not_followed": False}
    r1 = dict(base, clip_id="c1", path="p1", night3_correct=True)
    r2 = dict(base, clip_id="c2", path="p2", night3_correct=False)
    n3 = _old_night3_set_tables([r1, r2], cfg)
    assert n3["differs"] is True and n3["n_night3_correct"] == 1
    assert n3["only_new_correct"] == ["solarwm__t__c2"]
    assert n3["table"]["zero"]["n"] == 1 and n3["table"]["zero"]["caught"] == 0
    r2["night3_correct"] = True
    assert _old_night3_set_tables([r1, r2], cfg)["differs"] is False


def test_only_path_not_followed_subset_renders_without_crash(tmp_path):
    cfg = load_config(_fixture(tmp_path))
    row = {"part": "A", "model": "solarwm", "tag": "t", "path": "p1",
           "clip_id": "c1", "kind": "zero", "size": 0.0,
           "required_tilt_deg": 20.0, "correct": False, "eligible": True,
           "new_verdict": "path not followed", "old_verdict": "path not followed",
           "s0_verdict": "path not followed",
           "variant_a_verdict": "path not followed",
           "variant_b_verdict": "path not followed"}
    t = table_for([row], "new_verdict", [0.0], cfg)
    assert t["empty"] is True and t["path_not_followed"] == 1
    pop = {"gentle": {"new": t, "old": t}}
    lines = _table_a_lines(pop, [0.0], "only path not followed")
    assert len(lines) == 2  # header and rule only, no crash
    summary = {
        "mode": "test",
        "counts": {"correct": 0, "correct_solarwm": 0, "correct_sana": 0,
                   "eligible": 1, "path_not_followed": 1},
        "missing_readings": {"versions": 0, "missing": 0, "reader_missing": 0,
                             "camera_missing": 0},
        "refused": [], "excluded": [],
        "A": {"sizes": [0.0], "populations": {"correct": {}, "eligible": pop},
              "by_kind": {"little": {"subsets": {}, "n": 0},
                          "much": {"subsets": {}, "n": 0}},
              "variants": {"new": t, "old": t}},
        "old_night3_correct": {"differs": False},
        "late_offset": {"late": [], "offset": []},
        "B": {"rows": [], "missed_shown": [], "missed_ignored": [],
              "path_not_followed": [], "unsure": []},
        "second_seed": {"available": False, "reason": "none"},
        "groups": [], "config": cfg,
    }
    summary["reading"] = reading_statements(summary, cfg)
    text = render_report(summary, cfg)
    assert "Path-not-followed clips are not in the main" in text


def test_b_summary_counts_path_not_followed_apart(tmp_path):
    cfg = load_config(_fixture(tmp_path))
    rows = [
        {"arm": "none", "model": "solarwm", "clip_id": "a",
         "new_verdict": "fail", "old_rejected": True, "b_outcome": "caught",
         "commanded_change_gain_cam": 0.9, "commanded_change_gain_reader": 0.9},
        {"arm": "none", "model": "solarwm", "clip_id": "b",
         "new_verdict": "path not followed", "old_rejected": True,
         "b_outcome": "path_not_followed",
         "commanded_change_gain_cam": float("nan"),
         "commanded_change_gain_reader": float("nan")},
    ]
    out = summarise_b(rows, cfg)
    row = next(r for r in out["rows"] if r["arm"] == "none" and r["model"] == "all")
    assert row["n"] == 1 and row["new_caught"] == 1 and row["new_rate"] == 1.0
    assert row["new_path_not_followed"] == 1 and row["path_nf_ids"] == ["b"]
    assert out["path_not_followed"] == ["b"]
    # a group with only path-not-followed clips is reported apart with n=0
    only_pnf = summarise_b([rows[1]], cfg)
    row = next(r for r in only_pnf["rows"]
               if r["arm"] == "none" and r["model"] == "all")
    assert row["n"] == 0 and row["new_rate"] is None
    assert row["new_path_not_followed"] == 1


def test_late_offset_counts_path_not_followed_apart(tmp_path):
    cfg = load_config(_fixture(tmp_path))
    base = {"part": "A", "model": "solarwm", "tilt_group": "medium", "kind": "late",
            "eligible": True, "realized_error_deg": 4.0, "share_pct": 20.0}
    rows = [
        {**base, "clip_id": "a", "new_verdict": "fail", "old_rejected": True,
         "note_late_verdict": "fail"},
        {**base, "clip_id": "b", "new_verdict": "path not followed",
         "old_rejected": True, "note_late_verdict": "path not followed"},
    ]
    out = build_late_offset_tables(rows, cfg)
    row = next(r for r in out["late"] if r["model"] == "all" and r["group"] == "all")
    assert row["n"] == 1 and row["new_caught"] == 1 and row["mean_deg"] == 4.0
    assert row["path_not_followed"] == 1 and row["old_caught"] == 1
    only_pnf = build_late_offset_tables([rows[1]], cfg)
    row = next(r for r in only_pnf["late"] if r["model"] == "all" and r["group"] == "all")
    assert row["n"] == 0 and row["new_caught"] == 0 and row["path_not_followed"] == 1
    assert row["mean_deg"] is None
