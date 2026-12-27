"""Tests for the night 3 film clip list, S3 series and page."""
from __future__ import annotations

import numpy as np

from experiments import film_t13
from experiments.t13_score import camera_lean, reader_leans
from experiments.t3_common import score
from pathlib import Path


def test_clip_entries_follow_the_chosen_rules():
    entries = film_t13.clip_entries()
    names = {e["name"]: e for e in entries}
    assert len(entries) == 24
    assert len(names) == 24

    ch3 = [e for e in entries if "chapter 3" in e["roles"]]
    assert len(ch3) == 6
    solar = [e for e in ch3 if e["model"] == "solarwm"]
    sana = [e for e in ch3 if e["model"] == "sana"]
    assert [e["level"] for e in sorted(solar, key=lambda e: e["size_deg"] if e["size_deg"] else 0)] == \
        ["zero_0", "little_2", "little_5", "little_10"]
    assert sorted(e["level"] for e in sana) == ["little_10", "zero_0"]
    assert {e["path"] for e in ch3} == {"m3"}

    ch4 = {e["name"]: e for e in entries if "chapter 4" in e["roles"]}
    assert len(ch4) == 4
    assert ch4["solarwm_testB_m1__p08__mirrored_zero_0"]["verdict"] == "missed"
    assert ch4["sana_testB_m1__p08__mirrored_zero_0"]["verdict"] == "caught"
    assert ch4["solarwm_testB_m1__p08__none_zero_0"]["verdict"] == "caught"
    assert ch4["sana_testB_m1__p08__none_zero_0"]["verdict"] == "caught"

    ch6 = {e["name"]: e for e in entries if "chapter 6" in e["roles"]}
    assert ch6["solarwm_testA_m7__p04__correct_little_10"]["verdict"] == "missed"
    assert ch6["solarwm_testA_g1__p03__correct_zero_0"]["verdict"] == "wrongly rejected"

    extras = [e for e in entries if e["roles"] == ["video page"]]
    assert len(extras) == 12
    assert {e["tilt_group"] for e in extras} <= {"medium", "steep"}
    assert {e["model"] for e in extras} == {"solarwm", "sana"}


def test_s3_series_matches_the_frozen_table_gain():
    n = 81
    series = film_t13._s3_series("solarwm", "testA", "m3__p12__correct", "little_5", n)
    assert series is not None and series.shape == (n, 2)
    paths = np.load(film_t13.PATHS)
    gain = score(paths["m3__lean_req"], series, paths["m3__tilt_req"]).get("gain")
    row = film_t13._version_rows()[("solarwm", "testA", "m3__p12__correct", "little_5", "correct")]
    assert gain == float(row["s3_gain_whole"])


def test_real_plan_length_and_credits():
    entries = film_t13.clip_entries()
    plan = film_t13.real_plan(entries)
    assert len(plan["chapters"]) == 6
    timing = plan["timing"]
    lengths = [timing["title_s"]]
    for chapter in plan["chapters"]:
        lengths += [timing["card_s"], float(chapter.get("duration") or
                                            sum(chapter.get("durations", [])) or
                                            chapter.get("main_chart", {}).get("seconds", 0))]
    total = sum(lengths) + timing["end_s"] - timing["fade"] * (len(lengths) + 1 - 1)
    assert 75.0 <= total <= 100.0
    # Chapter bodies that are not plain single clips must give the duration the plan states.
    assert plan["chapters"][1]["duration"] == 8.0
    assert plan["chapters"][2]["durations"] == [4.0, 4.0, 4.0, 4.0, 2.5, 2.5]
    assert len(plan["chapters"][2]["clips"]) == 6
    assert plan["chapters"][3]["durations"] == [4.0, 4.5, 4.0, 4.5]
    assert plan["chapters"][5]["durations"] == [4.5, 4.5]
    credits = "\n".join(plan["credits"])
    for pid in ("p03", "p04", "p08", "p12"):
        assert pid in credits
    for pid in ("p01", "p05", "p10", "p16", "p17"):
        assert pid not in credits
    assert "TEST DATA" not in str(plan)


def test_index_page_has_filters_and_every_clip(tmp_path):
    out = film_t13.build_index(out_dir=tmp_path, film_name="film_v2.mp4", gif_name="film_v2.gif")
    text = out.read_text()
    entries = film_t13.clip_entries()
    for entry in entries:
        assert f'src="clips/{entry["name"]}.mp4"' in text
    assert text.count("<article class=") == len(entries)
    assert 'id="tilt_filter"' in text and 'id="size_filter"' in text and 'id="verdict_filter"' in text
    assert 'href="film_v2.mp4"' in text and 'href="film_v2.gif"' in text
    assert 'href="../index.html"' in text
    assert "http://" not in text and "https://" not in text
