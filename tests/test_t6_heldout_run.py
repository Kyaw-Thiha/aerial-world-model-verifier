"""T6 held-out run: refusals and rule arithmetic on synthetic g07-layout files."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

import experiments.t6_heldout_run as t6_heldout_run
from experiments.t6_heldout_run import ROLL_STD_MIN_DEG, run


def _record(cid: str, condition: str, split: str = "dev", scene: int = 1) -> dict:
    return {"clip_id": cid, "split": split, "family": "synthetic",
            "scene_seed": scene, "defect_family": condition}


def _split(tmp_path: Path, records: list[dict]) -> Path:
    p = tmp_path / "split.json"
    p.write_text(json.dumps({"clips": records}))
    return p


def _leans(n: int = 60, pitch: float = 0.30, roll: float = 0.25,
           gain: float = 1.0, roll_sign: float = 1.0):
    phase = 2 * np.pi * np.arange(n) / n
    x = np.column_stack([pitch * np.sin(phase), roll * np.cos(phase)])
    y = np.column_stack([gain * x[:, 0], gain * roll_sign * x[:, 1]])
    return x, y


def _write_score(scores_dir: Path, cid: str, x: np.ndarray, y: np.ndarray) -> None:
    scores_dir.mkdir(parents=True, exist_ok=True)
    rows = [{"frame": i, "lean_est_x": float(y[i, 0]), "lean_est_y": float(y[i, 1]),
             "lean_req_x": float(x[i, 0]), "lean_req_y": float(x[i, 1])}
            for i in range(len(x))]
    payload = {"clip_id": cid, "stride": 1, "n_frames": len(rows), "rows": rows}
    (scores_dir / f"{cid}_score.json").write_text(json.dumps(payload))


def _straight_mirrored(n: int = 60):
    phase = 2 * np.pi * np.arange(n) / n
    x = np.column_stack([0.30 * np.sin(phase), 0.008 * np.cos(phase)])
    y = np.column_stack([x[:, 0], -x[:, 1]])
    return x, y


def _level(n: int = 60):
    z = np.zeros((n, 2))
    return z, z


def _basic_set(tmp_path: Path):
    scores = tmp_path / "scores"
    records = []
    for i in range(5):
        cid = f"feas_{i}"
        _write_score(scores, cid, *_leans(gain=1.0))
        records.append(_record(cid, "feasible", scene=1 + i % 2))
    for i in range(5):
        cid = f"tilt_{i}"
        _write_score(scores, cid, *_leans(gain=0.0))
        records.append(_record(cid, "tilt_removed", scene=1 + i % 2))
    for i in range(5):
        cid = f"mir_{i}"
        _write_score(scores, cid, *_leans(roll_sign=-1.0))
        records.append(_record(cid, "mirrored_roll", scene=1 + i % 2))
    _write_score(scores, "mir_straight", *_straight_mirrored())
    records.append(_record("mir_straight", "mirrored_roll", scene=2))
    _write_score(scores, "thrust_level", *_level())
    records.append(_record("thrust_level", "thrust_limit", scene=1))
    return scores, _split(tmp_path, records), records


def test_wrong_split_refused(tmp_path):
    scores = tmp_path / "scores"
    _write_score(scores, "dev_a", *_leans(gain=1.0))
    _write_score(scores, "held_b", *_leans(gain=1.0))
    split = _split(tmp_path, [_record("dev_a", "feasible", split="dev"),
                              _record("held_b", "feasible", split="heldout")])
    with pytest.raises(ValueError, match="held_b: split 'heldout'"):
        run(scores, split, tmp_path / "out", tmp_path / "report.md", "dev")


def test_existing_output_refused(tmp_path):
    scores, split, _ = _basic_set(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "heldout_clip_scores.csv").write_text("old\n")
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run(scores, split, out, tmp_path / "report.md", "dev")
    assert not (out / "heldout_rule_choice.json").exists()
    assert not (tmp_path / "report.md").exists()


def test_refuse_glob_refuses_any_heldout_output(tmp_path):
    scores, split, _ = _basic_set(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "heldout_scratch.txt").write_text("x\n")
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run(scores, split, out, tmp_path / "report.md", "dev", refuse_glob="heldout_*")


def test_missing_file_refused(tmp_path):
    scores = tmp_path / "scores"
    _write_score(scores, "dev_a", *_leans(gain=1.0))
    split = _split(tmp_path, [_record("dev_a", "feasible"),
                              _record("dev_missing", "feasible")])
    with pytest.raises(FileNotFoundError, match="missing 1 clip"):
        run(scores, split, tmp_path / "out", tmp_path / "report.md", "dev")


def test_malformed_file_refused(tmp_path):
    scores = tmp_path / "scores"
    scores.mkdir()
    (scores / "dev_a_score.json").write_text(json.dumps(
        {"clip_id": "dev_a", "rows": [{"frame": 0, "lean_est_x": 0.0}]}))
    split = _split(tmp_path, [_record("dev_a", "feasible")])
    with pytest.raises(ValueError, match="field lean_est_y is not a number"):
        run(scores, split, tmp_path / "out", tmp_path / "report.md", "dev")


def test_straight_mirrored_clip_left_out_and_rates_right(tmp_path):
    scores, split, _ = _basic_set(tmp_path)
    out = tmp_path / "out"
    res = run(scores, split, out, tmp_path / "report.md", "dev")
    rows = {r["clip_id"]: r for r in res["rows"]}

    assert rows["mir_straight"]["mirrored_left_out"] is True
    assert rows["mir_straight"]["eligible"] is True
    assert rows["mir_straight"]["roll_std_deg"] < ROLL_STD_MIN_DEG
    assert all(rows[f"mir_{i}"]["mirrored_left_out"] is False for i in range(5))
    assert rows["thrust_level"]["eligible"] is False

    rates = res["choice"]["rates"]
    assert rates["feasible_correct_accepted"]["n_eligible"] == 5
    assert rates["feasible_correct_accepted"]["n_hit"] == 5
    assert rates["feasible_correct_accepted"]["rate"] == 1.0
    assert rates["tilt_removed_caught"]["n_eligible"] == 5
    assert rates["tilt_removed_caught"]["n_hit"] == 5
    assert rates["tilt_removed_caught"]["rate"] == 1.0
    assert rates["mirrored_caught_primary"]["n_eligible"] == 5
    assert rates["mirrored_caught_primary"]["n_hit"] == 5
    assert rates["mirrored_caught_primary"]["rate"] == 1.0
    assert rates["mirrored_caught_with_left_out"]["n_eligible"] == 6
    assert rates["mirrored_caught_with_left_out"]["n_hit"] == 5
    assert rates["mirrored_caught_with_left_out"]["rate"] == pytest.approx(5 / 6)
    assert res["choice"]["mirrored_left_out"]["n_eligible_left_out"] == 1
    assert res["choice"]["mirrored_left_out"]["clip_ids"] == ["mir_straight"]
    assert res["choice"]["eligibility"]["thrust_limit"] == {
        "n_total": 1, "n_eligible": 0, "n_ineligible": 1}
    assert res["choice"]["eligibility"]["feasible"] == {
        "n_total": 5, "n_eligible": 5, "n_ineligible": 0}
    assert res["choice"]["reading"]["overall"] == "holds"

    for name in ("heldout_clip_scores.csv", "heldout_rule_summary.csv",
                 "heldout_by_scene.csv", "heldout_rule_choice.json"):
        assert (out / name).is_file(), name
    summary_text = (out / "heldout_rule_summary.csv").read_text()
    assert "n_ineligible" in summary_text.splitlines()[0]
    assert "mirrored_roll,primary_no_roll,6,5,0,0,5" in summary_text
    report = (tmp_path / "report.md").read_text()
    assert "| thrust_limit | 1 | 0 | 1 |" in report
    assert "Mirrored caught (primary, no-roll left out) | 5 | 5 | 1.0000" in report
    assert "mir_straight" in (out / "heldout_clip_scores.csv").read_text()


def test_cli_requires_out_for_rehearse_and_refuses_it_for_heldout():
    with pytest.raises(SystemExit) as exc:
        t6_heldout_run.main(["--rehearse", "/tmp/rehearsal_in"])
    assert exc.value.code == 2
    with pytest.raises(SystemExit) as exc:
        t6_heldout_run.main(["--heldout", "--out", "/tmp/rehearsal_out"])
    assert exc.value.code == 2


def test_cli_rehearse_writes_to_out(tmp_path, monkeypatch):
    scores, split, _ = _basic_set(tmp_path)
    monkeypatch.setattr(t6_heldout_run, "SPLIT_FILE", split)
    out = tmp_path / "out"
    assert t6_heldout_run.main(["--rehearse", str(scores), "--out", str(out)]) == 0
    assert (out / "heldout_clip_scores.csv").is_file()
    assert (out / "T6_heldout_final.md").is_file()


def test_readings_from_counts(tmp_path):
    from experiments.t6_heldout_run import reading_of

    assert reading_of(4, 1.0) == "too few to say"
    assert reading_of(5, 0.8) == "holds"
    assert reading_of(5, 0.6) == "holds in part"
    assert reading_of(5, 0.59) == "fails"
