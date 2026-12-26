"""T12 scoring checks on synthetic data (CPU, no GPU, no Modal)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import experiments.t12_score as ts  # noqa: E402


def test_pilot_verdict_thresholds_and_worse_column():
    assert ts.pilot_verdict(0, 15.0)["verdict"] == "Pass"
    assert ts.pilot_verdict(1, 10.0)["verdict"] == "Pass"
    assert ts.pilot_verdict(1, 15.1)["verdict"] == "Partial"
    assert ts.pilot_verdict(2, 10.0)["verdict"] == "Partial"
    assert ts.pilot_verdict(3, 30.0)["verdict"] == "Partial"
    assert ts.pilot_verdict(3, 30.1)["verdict"] == "Fail"
    assert ts.pilot_verdict(4, 10.0)["verdict"] == "Fail"
    assert ts.pilot_verdict(0, float("nan"))["verdict"] == "Fail"


def _write_pose(path: Path, geom: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    R_cmd = geom["R_cmd"]
    R_rel = np.einsum("ji,njk->nik", R_cmd[0], R_cmd)
    c2w = np.tile(np.eye(4), (len(R_cmd), 1, 1))
    c2w[:, :3, :3] = R_rel
    c2w[:, :3, 3] = geom["pos"]
    np.savez_compressed(path, c2w=c2w, t=np.arange(len(R_cmd)) / 16.0,
                        n_input=len(R_cmd), n_pose=len(R_cmd), fps=16.0)


def _write_depicted(root: Path, model: str, tag: str, fov: float, clip_id: str,
                    geom: dict) -> None:
    d = root / f"{model}_{tag}_fov{ts.fov_tag(fov)}_s0"
    d.mkdir(parents=True, exist_ok=True)
    rows = []
    up = np.array([0.0, 0.0, 1.0])
    for i in range(len(geom["R_cmd"])):
        g = geom["R_cmd"][i].T @ up
        rows.append(json.dumps({
            "frame": f"{i:03d}.png", "clip_id": clip_id, "frame_std": 1.0,
            "orig_size": [864, 480], "model": model, "tag": tag, "fov_deg": fov,
            "gravity_up_cam": g.tolist(),
        }))
    (d / f"{clip_id}.jsonl").write_text("\n".join(rows) + "\n")


def _make_synthetic(tmp_path: Path, paths: list[str], tags_by_group: dict[str, list[str]]):
    pa, env, fam = ts.load_paths()
    clips = tmp_path / "clips"
    poses = tmp_path / "poses"
    depicted = tmp_path / "depicted"
    geoms = {p: ts._geometry(pa, p) for p in paths}
    for group, tags in tags_by_group.items():
        cfg = ts.GROUP_CFG[group]
        model = cfg["model"]
        for tag in tags:
            for path in paths:
                clip_id = f"{path}__S1"
                cp = clips / group / tag / f"{clip_id}.mp4"
                cp.parent.mkdir(parents=True, exist_ok=True)
                cp.write_bytes(b"")
                _write_pose(poses / f"fov{ts.fov_tag(cfg['picture_fov'])}" / group / tag
                            / f"{clip_id}.npz", geoms[path])
                if model == "solarwm" and abs(cfg["own_fov"] - cfg["picture_fov"]) > 1e-9:
                    _write_pose(poses / f"fov{ts.fov_tag(cfg['own_fov'])}" / group / tag
                                / f"{clip_id}.npz", geoms[path])
                _write_depicted(depicted, model, tag, cfg["reader_fov"], clip_id,
                                geoms[path])
    return clips, poses, depicted


def test_run_pilot_synthetic(tmp_path, monkeypatch):
    still_sets = {"solarwm_cur": set(), "solarwm_own": {"arc_12", "arcn_10"},
                  "sana": set()}
    clips, poses, depicted = _make_synthetic(
        tmp_path, ts.PILOT_PATHS, {g: [ts.PILOT_TAGS[g]] for g in ts.PILOT_GROUPS})
    monkeypatch.setattr(ts, "_motion_for_paths",
                        lambda ps: {p: {"still": Path(p).name.split("__")[0]
                                        in still_sets[next(g for g in still_sets
                                                           if f"/{g}/" in p)],
                                        "frames": 81,
                                        "mad_median": 0.2 if "arc_12" in p else 5.0,
                                        "moving_pair_fraction": 0.95} for p in ps})
    out = tmp_path / "out"
    summary = ts.run_pilot(clips, poses, depicted, out)
    g = summary["groups"]
    assert g["solarwm_cur"]["verdict"] == "Pass"
    assert g["solarwm_own"]["n_still"] == 2
    assert g["solarwm_own"]["verdict"] == "Partial"
    assert g["sana"]["verdict"] == "Pass"
    assert summary["solarwm_picture_choice"] == "cur"
    for key in ("solarwm_cur", "solarwm_own", "sana"):
        assert g[key]["n_delivered"] == 8 and g[key]["n_missing"] == 0
        assert abs(g[key]["median_heading_error_deg_turning"]) < 1e-6
        assert np.isfinite(g[key]["median_reader_gain"])
        assert np.isfinite(g[key]["median_cam_gain"])
        assert np.isfinite(g[key]["median_rotation_error_deg"])
    assert (out / "pilot_clips.csv").exists()
    assert (out / "pilot_summary.json").exists()
    rows = list(ts.csv.DictReader(open(out / "pilot_clips.csv")))
    assert len(rows) == 24


def test_follows_the_turn_and_path_counts():
    rows = [
        {"model": "solarwm", "path": "a", "family": "arc", "cond1": True,
         "cond2": True, "turn_deg": 30.0, "braking_path": False, "path_counts": True,
         "path_any": True, "path_counts_strict": True, "path_any_strict": True},
        {"model": "solarwm", "path": "a", "family": "arc", "cond1": True,
         "cond2": True, "turn_deg": 30.0, "braking_path": False, "path_counts": True,
         "path_any": True, "path_counts_strict": False, "path_any_strict": True},
        {"model": "solarwm", "path": "b", "family": "s", "cond1": True,
         "cond2": False, "turn_deg": 40.0, "braking_path": False, "path_counts": False,
         "path_any": False, "path_counts_strict": False, "path_any_strict": False},
        {"model": "solarwm", "path": "c", "family": "s", "cond1": True,
         "cond2": True, "turn_deg": 40.0, "braking_path": False, "path_counts": False,
         "path_any": True, "path_counts_strict": False, "path_any_strict": True},
    ]
    ft = ts.follows_the_turn(rows)
    assert ft["n_clips"] == 4 and ft["n_cond2"] == 3 and ft["most_follow"]
    assert ft["by_model"]["solarwm"]["fraction"] == 0.75
    cnt = ts._count_paths(rows, "solarwm")
    assert cnt["counted_paths"] == ["a"] and cnt["counted_families"] == ["arc"]
    assert cnt["any_mistake_paths"] == ["a", "c"]
    strict = ts._count_paths(rows, "solarwm", strict=True)
    assert strict["counted_paths"] == ["a"] and strict["any_mistake_paths"] == ["a", "c"]


def test_agreement_stills_and_roll_axis():
    base = [
        ("c1", False, 1.0, 1.02, 1.0, 1.01),
        ("c2", False, 1.1, 1.07, 1.1, 1.08),
        ("c3", False, 1.2, 1.25, 1.2, 1.22),
        ("c4", False, 0.9, 0.88, 0.9, 0.87),
        ("s1", True, 0.1, 2.0, 0.1, 2.0),
        ("s2", True, 0.9, 0.2, 0.9, 0.2),
    ]
    rows = []
    for cid, still, rg, cg, rr, cr in base:
        rows.append({"clip_id": cid, "path": cid, "still": still,
                     "reader_eligible": True, "cam_score_eligible": True,
                     "braking_path": False, "reader_gain": rg, "cam_gain": cg,
                     "reader_roll_gain": rr, "cam_roll_gain": cr})
    res = ts.agreement_models({"solarwm": rows, "sana": rows})
    assert res["case"] == "A"
    m = res["models"]["solarwm"]
    assert m["primary_stills_left_out"]["n_clips"] == 4
    assert m["with_stills"]["n_clips"] == 6
    assert m["primary_stills_left_out"]["passed"] is True
    assert m["n_still_in_common"] == 2
    assert m["roll_axis_stills_left_out"]["n_clips"] == 4
    fail_rows = [dict(r, cam_gain=2.0 if i % 2 else 0.1)
                 for i, r in enumerate(rows)]
    res2 = ts.agreement_models({"solarwm": rows, "sana": fail_rows})
    assert res2["case"] == "B"


def test_chance_two_models_combined_and_single_p():
    def row(path, cid, reader, cam, model="solarwm"):
        return {"model": model, "path": path, "clip_id": cid, "tag": "t",
                "cond1": True, "braking_path": False, "reader_gain": reader,
                "cam_gain": cam}
    m1 = [row("p1", "p1__S1", 0.2, 0.3), row("p1", "p1__S2", 0.3, 0.4),
          row("p2", "p2__S1", 1.0, 1.0), row("p2", "p2__S2", 1.1, 1.1),
          row("p3", "p3__S1", 0.2, 0.9)]
    m2 = [row("q1", "q1__S1", 2.0, 1.9, "sana"), row("q1", "q1__S2", 1.0, 1.0, "sana"),
          row("q2", "q2__S1", 1.0, 1.1, "sana"), row("q2", "q2__S2", 0.2, 2.2, "sana")]
    out = ts.chance_two_models({"solarwm": m1, "sana": m2}, n_perm=200)
    assert out["combined_same_side_primary"]["observed"] == 3
    assert out["per_model"]["solarwm"]["same_side_primary"]["observed"] == 2
    assert out["per_model"]["sana"]["same_side_primary"]["observed"] == 1
    assert 0.0 < out["combined_same_side_primary"]["p_one_sided"] <= 1.0
    assert out["n_permutations"] == 200
    out2 = ts.chance_two_models({"solarwm": m1, "sana": m2}, n_perm=200)
    assert out2 == out


def test_run_full_synthetic(tmp_path, monkeypatch):
    tags = {"solarwm_cur": ["t12f_cur_s42"], "sana": ["t12f_sana_s42"]}
    clips, poses, depicted = _make_synthetic(
        tmp_path, ["arc_12", "s_20"], tags)
    monkeypatch.setattr(ts, "_motion_for_paths",
                        lambda ps: {p: {"still": False, "frames": 81,
                                        "mad_median": 5.0,
                                        "moving_pair_fraction": 0.95} for p in ps})
    out = tmp_path / "out"
    summary = ts.run_full(clips, poses, depicted, out, chosen="cur", n_perm=50)
    for name in ("full_clips.csv", "full_paths.csv", "full_chance.json",
                 "full_agreement.json", "full_summary.json"):
        assert (out / name).exists(), name
    assert summary["chosen_solarwm_picture"] == "cur"
    assert summary["main_count"]["n_paths_union"]>= 0
    assert "agreement" in summary and "case" in summary["agreement"]
    assert summary["main_count"]["result_row"] in (
        "gap_closed", "some_cases", "tilt_correctly", "cant_tell")


def test_agreement_includes_braking_and_has_without_braking_sensitivity():
    base = [
        ("c1", False, False, 1.0, 1.02, 1.0, 1.01),
        ("c2", False, False, 1.1, 1.07, 1.1, 1.08),
        ("c3", False, False, 1.2, 1.25, 1.2, 1.22),
        ("c4", False, False, 0.9, 0.88, 0.9, 0.87),
        ("b1", False, True, 0.7, 0.72, 0.7, 0.69),
        ("s1", True, False, 0.1, 2.0, 0.1, 2.0),
    ]
    rows = []
    for cid, still, braking, rg, cg, rr, cr in base:
        rows.append({"clip_id": cid, "path": cid, "still": still,
                     "braking_path": braking, "reader_eligible": True,
                     "cam_score_eligible": True, "reader_gain": rg, "cam_gain": cg,
                     "reader_roll_gain": rr, "cam_roll_gain": cr})
    m = ts.agreement_models({"solarwm": rows})["models"]["solarwm"]
    # 4 turning clips and 1 braking clip in primary; the still clip is left out
    assert m["primary_stills_left_out"]["n_clips"] == 5
    assert m["with_stills"]["n_clips"] == 6
    assert m["without_braking_stills_left_out"]["n_clips"] == 4
    assert m["n_braking_in_common"] == 1
    assert m["n_still_in_common"] == 1
    assert m["roll_axis_stills_left_out"]["n_clips"] == 5
