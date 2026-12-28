"""Tests for T14 check limits, unsure verdicts, held-out loops and tables."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from experiments.t14_check import (
    OLD_LIMITS, _cross, bootstrap_metrics, build_dev_tables, centre_for,
    choice_metrics, cross_model_eval, evaluate_variants, fit_limits,
    group_detection, held_out_limits, held_out_verdicts, is_zero, load_versions,
    new_model_clips, old_verdict, rate_by_share, rate_by_size, select_rule,
    share_pct, smallest_share_at_80, smallest_size_at_80, usable_frames,
    verdict, width_for)

ROOT = Path(__file__).resolve().parents[1]


def _row(path="p1", model="solarwm", tag="t", clip_id=None, kind="zero",
         size=0.0, gain=1.0, reader=None, camera=None, required_tilt=20.0,
         correct=True, eligible=True, still=False, frames=40,
         usable_frames=None, tilt_group="medium", heading_err_deg=0.0, **kw):
    row = {
        "model": model, "tag": tag, "path": path,
        "clip_id": clip_id or f"{path}__{tag}__{kind}_{size}",
        "level": kind if kind != "zero" else "zero_0",
        "kind": kind, "size": float(size), "required_tilt_deg": float(required_tilt),
        "correct": bool(correct), "eligible": bool(eligible), "still": bool(still),
        "frames": frames, "usable_frames": frames if usable_frames is None else usable_frames,
        "tilt_group": tilt_group, "heading_err_deg": heading_err_deg,
        "s3_gain_whole": float(gain),
        "reader_gain_whole": float(gain if reader is None else reader),
        "camera_gain": float(gain if camera is None else camera),
    }
    row.update(kw)
    return row


def _zero_rows(gains, prefix="p", model="solarwm", **kw):
    return [_row(path=f"{prefix}{i}", clip_id=f"{prefix}{i}__z", gain=g,
                 model=model, **kw) for i, g in enumerate(gains)]


def test_share_and_usable_frames():
    row = _row(kind="little", size=5.0, required_tilt=20.0)
    assert share_pct(row) == pytest.approx(25.0)
    assert share_pct(_row()) == 0.0
    assert usable_frames({"s3_gain_whole": 1.0, "usable_frames": 30}) == 30
    assert usable_frames({"s3_gain_whole": 1.0, "frames": 31}) == 31
    assert usable_frames({"s3_gain_whole": float("nan"), "usable_frames": 30}) == 0


def test_fit_limits_variants_and_alphas():
    rng = np.random.default_rng(4)
    rows = []
    for model, centre, scale in (("solarwm", 1.0, 0.08), ("sana", 0.8, 0.05)):
        for i in range(30):
            rows.append(_row(path=f"{model}{i % 5}", model=model,
                             clip_id=f"{model}_{i}", gain=centre + scale * rng.standard_normal()))
    fa = fit_limits(rows, "a", 0.05)
    assert centre_for(fa, "solarwm") == centre_for(fa, "sana")
    for r in rows:
        pass
    gains = np.array([r["s3_gain_whole"] for r in rows])
    assert fa["centre"] == pytest.approx(float(np.median(gains)))
    rejected = sum(abs(r["s3_gain_whole"] - fa["centre"]) > fa["width"] for r in rows)
    assert rejected <= int(np.floor(0.05 * len(rows)))

    for alpha in (0.05, 0.025, 0.0):
        fb = fit_limits(rows, "b", alpha)
        assert centre_for(fb, "solarwm") != pytest.approx(centre_for(fb, "sana"))
        for model in ("solarwm", "sana"):
            sub = [r for r in rows if r["model"] == model]
            c, w = centre_for(fb, model), width_for(fb, model)
            rej = sum(abs(r["s3_gain_whole"] - c) > w for r in sub)
            assert rej <= int(np.floor(alpha * len(sub)))
        fc = fit_limits(rows, "c", alpha)
        assert centre_for(fc, "solarwm") != pytest.approx(centre_for(fc, "sana"))
        cw = [abel for abel in (width_for(fc, "solarwm"), width_for(fc, "sana"))]
        assert cw[0] == pytest.approx(cw[1])
        total = sum(abs(r["s3_gain_whole"] - centre_for(fc, r["model"])) > width_for(fc, r["model"])
                    for r in rows)
        assert total <= int(np.floor(alpha * len(rows)))


def test_verdicts_and_unsure_conditions():
    lim = fit_limits(_zero_rows([1.0] * 10), "a", 0.0,
                     disagreement="p80", few_frames=True, hardly_moves=True)
    lim["disagreement_limit"] = 0.1
    lim["width"] = 0.2
    assert verdict(_row(gain=1.05), lim, "solarwm") == "pass"
    assert verdict(_row(gain=1.3), lim, "solarwm") == "fail"
    assert verdict(_row(gain=1.0, reader=1.0, camera=0.5), lim, "solarwm") == "unsure"
    assert verdict(_row(gain=1.0, usable_frames=10), lim, "solarwm") == "unsure"
    assert verdict(_row(gain=1.0, still=True), lim, "solarwm") == "unsure"
    assert verdict(_row(gain=float("nan")), lim, "solarwm") == "unsure"
    # variant a serves an unseen model with the shared limits
    assert verdict(_row(gain=1.3, model="new"), lim, "new") == "fail"


def test_old_verdict_and_night3_test_a_numbers():
    assert old_verdict(_row(gain=1.3)) == "fail"
    assert old_verdict(_row(gain=1.0)) == "pass"
    assert old_verdict(_row(gain=float("nan"), kind="zero")) == "fail"
    assert old_verdict(_row(gain=float("nan"), kind="little", size=5.0)) == "pass"
    assert OLD_LIMITS["m"] == pytest.approx(0.8104684988368249)
    rows = [r for r in load_versions(ROOT / "results/t13/test/versions.csv", "testA", "A")
            if r["correct"] and r["kind"] in ("zero", "little", "much")]
    vs = [old_verdict(r) for r in rows]
    zero = [i for i, r in enumerate(rows) if is_zero(r)]
    ten = [i for i, r in enumerate(rows) if r["kind"] in ("little", "much")
           and abs(r["size"] - 10.0) < 1e-9]
    assert len(zero) == 36 and sum(vs[i] == "fail" for i in zero) == 6
    assert len(ten) == 29 and sum(vs[i] == "fail" for i in ten) == 24


def test_held_out_leaves_full_path_out():
    rows = []
    for i in range(4):
        rows.append(_row(path=f"p{i}", model="solarwm", tag="a",
                         clip_id=f"p{i}a", gain=1.0 + 0.02 * i))
        rows.append(_row(path=f"p{i}", model="sana", tag="b",
                         clip_id=f"p{i}b", gain=0.8 + 0.02 * i))
    # make path p0 an outlier; its fit must exclude it
    rows[0]["s3_gain_whole"] = 3.0
    rows.append(_row(path="p0", model="sana", tag="a43", clip_id="p0seed",
                     gain=0.9))
    by_path = held_out_limits(rows, "a", 0.05)
    assert set(by_path) == {"p0", "p1", "p2", "p3"}
    expected = fit_limits([r for r in rows if r["path"] != "p0"], "a", 0.05)
    assert by_path["p0"]["centre"] == pytest.approx(expected["centre"])
    assert by_path["p0"]["width"] == pytest.approx(expected["width"])
    vs = held_out_verdicts(rows, "a", 0.05)
    assert len(vs) == len(rows)
    # the outlier p0 solarwm row is judged by the p0 fold, not by its own gain
    assert vs[0] == verdict(rows[0], by_path["p0"], "solarwm")


def test_rates_curves_and_unsure_not_caught():
    rows = [
        _row(kind="zero", size=0.0, path="p1", gain=1.0),
        _row(kind="little", size=5.0, required_tilt=20.0, path="p1", clip_id="a"),
        _row(kind="little", size=10.0, required_tilt=20.0, path="p1", clip_id="b"),
        _row(kind="zero", size=0.0, path="p2", gain=1.0),
    ]
    vs = ["pass", "unsure", "fail", "pass"]
    by_size = rate_by_size(rows, vs)
    assert [c["size"] for c in by_size] == [0.0, 5.0, 10.0]
    assert by_size[0]["unsure"] == 0 and by_size[1]["unsure"] == 1
    sm_size, _ = smallest_size_at_80(rows, vs)
    # points (0, 0), (5, 0), (10, 1): reaches 0.8 at 9.0
    assert sm_size == pytest.approx(9.0)
    bins = rate_by_share(rows, vs)
    assert bins[0]["n"] == 2 and bins[0]["caught"] == 0
    sm_share, _ = smallest_share_at_80(rows, vs)
    assert sm_share is not None
    assert _cross([(0.0, 0.0), (20.0, 1.0)]) == pytest.approx(16.0)
    met = choice_metrics(rows, vs)
    assert met["n_correct"] == 2 and met["rejected"] == 0 and met["unsure"] == 0
    # an unsure error does not count as caught
    met2 = choice_metrics(rows, ["fail", "unsure", "fail", "pass"])
    assert met2["smallest_share"] == pytest.approx(45.0)


def test_choice_constraints_and_simplicity():
    def cand(v, a, share, rej=0.0, uns=0.0, d="none", ff=False, hm=False):
        return {"config": {"variant": v, "alpha": a, "disagreement": d,
                           "few_frames": ff, "hardly_moves": hm},
                "n_correct": 100, "rejected": int(rej * 100),
                "rejected_rate": rej, "unsure": int(uns * 100),
                "unsure_rate": uns, "smallest_share": share,
                "smallest_size_deg": 5.0,
                "feasible": bool(rej <= 0.05 and uns <= 0.25 and share is not None)}
    cands = [cand("b", 0.05, 10.0), cand("a", 0.05, 10.2), cand("c", 0.05, 10.4),
             cand("a", 0.05, 8.0, rej=0.06),
             cand("a", 0.05, 30.0, uns=0.30)]
    chosen, fallback = select_rule(cands)
    assert not fallback and chosen["config"]["variant"] == "a"
    assert chosen["smallest_share"] == pytest.approx(10.2)
    chosen2, _ = select_rule([cand("c", 0.05, 10.4), cand("a", 0.05, 11.0)])
    assert chosen2["config"]["variant"] == "c"
    none, fb = select_rule([cand("a", 0.05, None, rej=0.2)])
    assert none is None and fb is True


def test_evaluate_variants_grid_and_held_out_verdicts():
    rows = []
    for i in range(6):
        rows.append(_row(path=f"p{i % 3}", clip_id=f"z{i}", gain=1.0 + 0.01 * i))
        rows.append(_row(path=f"p{i % 3}", clip_id=f"e{i}", kind="little",
                         size=5.0, gain=1.2))
    vs = held_out_verdicts(rows, "a", 0.05)
    assert len(vs) == len(rows)
    variants = evaluate_variants(rows)
    assert len(variants) == 3 * 3 * 4 * 2 * 2
    assert all("feasible" in v and "smallest_share" in v for v in variants)


def test_cross_model_and_group_and_new_model():
    rows = []
    for i in range(8):
        path = f"p{i}"
        rows.append(_row(path=path, model="solarwm", clip_id=f"sz{i}", gain=1.0 + 0.01 * i))
        rows.append(_row(path=path, model="sana", clip_id=f"na{i}", gain=0.8 + 0.01 * i))
        rows.append(_row(path=path, model="solarwm", clip_id=f"se{i}", kind="little",
                         size=5.0, gain=1.4 + 0.01 * i))
        rows.append(_row(path=path, model="sana", clip_id=f"ne{i}", kind="little",
                         size=5.0, gain=1.2 + 0.01 * i))
    cross = cross_model_eval(rows, 0.05)
    assert {(r["source"], r["target"]) for r in cross} == {
        ("solarwm", "sana"), ("sana", "solarwm")}
    assert all(r["rejected_rate"] >= 0 for r in cross)
    groups = group_detection(rows, group_sizes=(3,), n_draws=10, limit_draws=50, seed=1)
    assert groups
    assert all(0 <= g["caught"] <= g["n_draws"] for g in groups)
    assert any(g["kind"] == "little" for g in groups)
    new_sum, new_cells = new_model_clips(rows, counts=(3, 5), calibration_draws=5,
                                         alpha=0.05, seed=1)
    assert new_sum and new_cells
    assert {r["variant"] for r in new_sum} == {"b", "c"}


def test_bootstrap_metrics_and_tables_shape():
    rows = []
    for i in range(5):
        rows.append(_row(path=f"p{i}", clip_id=f"z{i}", gain=1.0 + 0.01 * i,
                         model="solarwm" if i % 2 == 0 else "sana"))
        rows.append(_row(path=f"p{i}", clip_id=f"e{i}", kind="little", size=5.0,
                         gain=1.3, model="solarwm" if i % 2 == 0 else "sana"))
    vs = ["pass", "fail"] * 5
    boot = bootstrap_metrics(rows, vs, n_boot=100, seed=1)
    assert boot["zero"]["n"] == 5
    assert boot["smallest_share"]["value"] is not None
    assert boot["by_share"][0]["lo"] == 0.0 and boot["by_share"][0]["hi"] == 7.5
    assert "ci_lo" in boot["by_share"][0]
    summary, cells, js = build_dev_tables(rows, vs)
    assert summary and cells and js
    assert any(r["check"] == "old" for r in summary)
    assert any(r["measure"] == "share" for r in cells)
