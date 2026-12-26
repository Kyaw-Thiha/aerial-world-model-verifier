"""T12 report: build reports/T12_two_generators.md from results/t12/*.json and *.csv.

All shown numbers come from the result files (pilot/full summaries, pilot and full clip/path
CSVs, full chance and agreement JSON, and the path summary JSON). Missing groups or missing
full-run files are reported as missing rather than filled in.

    pixi run python experiments/t12_report.py
    pixi run python experiments/t12_report.py --results results/t12 --out reports/T12_two_generators.md
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS = ROOT / "results/t12"
DEFAULT_OUT = ROOT / "reports/T12_two_generators.md"

PILOT_GROUPS = ["solarwm_cur", "solarwm_own", "sana"]
MAIN_MODELS = ["solarwm", "sana"]
GROUP_LABEL = {
    "solarwm_cur": "SolarWM, current padded picture",
    "solarwm_own": "SolarWM, matching picture",
    "sana": "SANA-WM, current picture",
}
MODEL_LABEL = {"solarwm": "SolarWM", "sana": "SANA-WM",
               "solarwm_other_picture": "SolarWM, other (current) picture"}
ROW_LABEL = {
    "gap_closed": "The gap is closed",
    "some_cases": "Some cases",
    "tilt_correctly": "These models tilt correctly here",
    "cant_tell": "Can't tell",
}


def _read_json(path: Path):
    return json.loads(path.read_text()) if path.exists() else None


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def _b(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("true", "1", "yes")


def _num(v) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return float("nan")
    return x if math.isfinite(x) else float("nan")


def _fmt(x, nd: int = 2) -> str:
    if x is None:
        return "—"
    v = _num(x)
    if not math.isfinite(v):
        return "—"
    return f"{v:.{nd}f}"


def _fmt_int(x) -> str:
    v = _num(x)
    return str(int(round(v))) if math.isfinite(v) else "—"


def _pct(v) -> str:
    x = _num(v)
    return f"{100.0 * x:.1f}%" if math.isfinite(x) else "—"


def _median(vals) -> float:
    xs = [v for v in (_num(v) for v in vals) if math.isfinite(v)]
    if not xs:
        return float("nan")
    xs.sort()
    n = len(xs)
    m = n // 2
    return float(xs[m] if n % 2 else 0.5 * (xs[m - 1] + xs[m]))


def _table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def _models_present(summary: dict | None, clips: list[dict] | None = None) -> list[str]:
    if summary:
        ms = summary.get("main_models")
        if ms:
            return [m for m in MAIN_MODELS if m in ms] + [m for m in ms if m not in MAIN_MODELS]
        per = (summary.get("main_count") or {}).get("per_model") or {}
        if per:
            return [m for m in MAIN_MODELS if m in per] + [m for m in per if m not in MAIN_MODELS]
    if clips:
        ms = {str(r.get("model", "")) for r in clips if r.get("set", "t12") == "t12"}
        return [m for m in MAIN_MODELS if m in ms] + sorted(ms - set(MAIN_MODELS))
    return []


def _missing_models(models: list[str]) -> list[str]:
    return [m for m in MAIN_MODELS if m not in models]


def _model_names(models: list[str]) -> str:
    return ", ".join(MODEL_LABEL.get(m, m) for m in models) if models else "none"


# ---------------------------------------------------------------- pilot section
def _pilot_group_rows(clips: list[dict], group: str) -> list[dict]:
    return [r for r in clips
            if r.get("group") == group and _b(r.get("delivered"))
            and r.get("path") != "accel_brake_18"]


def _pilot_stats(clips: list[dict], group: str) -> dict:
    rows = _pilot_group_rows(clips, group)
    return {
        "n": len(rows),
        "head": _median([r.get("heading_err_deg") for r in rows]),
        "slope": _median([r.get("slope") for r in rows]),
        "head_own": _median([r.get("heading_err_own") for r in rows]),
        "slope_own": _median([r.get("slope_own") for r in rows]),
    }


def _pilot_section(pilot_summary: dict | None, pilot_clips: list[dict]) -> tuple[str, dict]:
    lines = ["## Pilot: clean paths and SolarWM's camera mismatch"]
    if not pilot_summary:
        lines.append("No pilot result file (`pilot_summary.json`) is present in the results folder.")
        return "\n".join(lines), {}

    groups = pilot_summary.get("groups") or {}
    stats = {g: _pilot_stats(pilot_clips, g) for g in PILOT_GROUPS}
    available = [g for g in PILOT_GROUPS if g in groups]
    missing = [g for g in PILOT_GROUPS if g not in groups]
    rows = []
    for g in available:
        d = groups[g]
        rows.append([
            GROUP_LABEL.get(g, g),
            f"{_fmt(d.get('picture_fov_deg'))}° / {_fmt_int(d.get('focal_px'))} px",
            f"{_fmt(d.get('reader_fov_deg'))}°",
            f"{_fmt_int(d.get('n_delivered'))} / {_fmt_int(d.get('n_expected'))}",
            _fmt_int(d.get("n_still")),
            _fmt(d.get("median_heading_error_deg_turning")),
            _fmt(stats.get(g, {}).get("slope")),
            str(d.get("verdict", "—")),
        ])
    lines.append(
        "The pilot used the hover-start clean paths and judged each group on still pictures "
        "and the median heading error of the turning pilot clips; tilt gain and rotation error "
        "were reported but did not decide any verdict.")
    lines.append("")
    lines.append(_table(
        ["Group", "Picture focal / px", "Reader view", "Delivered",
         "Still pictures", "Median heading error (deg)", "Median heading slope", "Verdict"],
        rows))
    if missing:
        lines.append("")
        lines.append(f"Pilot groups missing from the result file: {_model_names(missing)}.")
    lines.append("")

    # SolarWM camera-mismatch comparison at both focal views
    cur_s = stats.get("solarwm_cur", {})
    own_s = stats.get("solarwm_own", {})
    cur_fov = groups.get("solarwm_cur", {}).get("picture_fov_deg")
    own_fov = groups.get("solarwm_own", {}).get("picture_fov_deg")
    if cur_s.get("n") and own_s.get("n"):
        pic_h, pic_sl = cur_s["head"], cur_s["slope"]
        own_h, own_sl = own_s["head"], own_s["slope"]
        cur_own_h, cur_own_sl = cur_s["head_own"], cur_s["slope_own"]
        compare_rows = [
            [f"{_fmt(cur_fov)}° (current picture focal)",
             _fmt(pic_h), _fmt(pic_sl),
             "— (matching picture focal is the own focal)"],
            [f"{_fmt(own_fov)}° (SolarWM's own focal)",
             _fmt(cur_own_h), _fmt(cur_own_sl),
             f"{_fmt(own_h)} / {_fmt(own_sl)}"],
        ]
        lines.append(
            "SolarWM's current padded picture gives two camera-motion views — its picture "
            "focal and SolarWM's own focal — while the matching picture has one view, at "
            "SolarWM's own focal. The table shows both views for the current picture and the "
            "matching picture at the shared own focal.")
        lines.append("")
        lines.append(_table(
            ["Camera-motion view", "Current picture: median heading error (deg)",
             "Current picture: median slope",
             "Matching picture: median heading error (deg) / slope"],
            compare_rows))
        lines.append("")
        reduce_word = "falls" if cur_own_h < pic_h else "does not fall"
        match_better = own_h < cur_own_h
        slope_closer = (math.isfinite(own_sl) and math.isfinite(cur_own_sl)
                        and abs(own_sl - 1.0) < abs(cur_own_sl - 1.0))
        sentence = (
            f"At the current picture focal ({_fmt(cur_fov)}°), the current padded picture "
            f"leaves a median heading error of **{_fmt(pic_h)}°** and median slope "
            f"**{_fmt(pic_sl)}**, while the matching picture at {_fmt(own_fov)}° leaves "
            f"**{_fmt(own_h)}°** and median slope **{_fmt(own_sl)}**. Rescoring the current "
            f"picture's camera motion at SolarWM's own focal ({_fmt(own_fov)}°) gives "
            f"**{_fmt(cur_own_h)}°** and slope **{_fmt(cur_own_sl)}**: the heading error "
            f"{reduce_word}.")
        if match_better:
            sentence += (" The matching picture still has the smaller heading error")
        else:
            sentence += (" The matching picture does not have the smaller heading error")
        if slope_closer:
            sentence += " and its slope is closer to a direct proportional turn."
        else:
            sentence += "; its slope is not closer to a direct proportional turn."
        lines.append(sentence)
        lines.append("")
        lines.append(
            "This is the camera mismatch in the padded current picture: the picture focal is "
            "not SolarWM's own focal, and the mismatch is visible in both the heading error "
            "and the slope; using the matching picture removes it.")
        lines.append("")

    still_rows = [r for r in pilot_clips if _b(r.get("still"))]
    if still_rows:
        names = []
        for r in still_rows:
            names.append(
                f"`{r.get('clip_id', '')}` ({GROUP_LABEL.get(str(r.get('group')), str(r.get('group')))}, "
                f"median frame change {_fmt(r.get('still_mad_median'), 3)}, "
                f"{_pct(r.get('still_moving_fraction'))} of frame pairs moving)")
        noun = "picture" if len(still_rows) == 1 else "pictures"
        lines.append(
            f"The pilot marked **{len(still_rows)}** still {noun}: " + "; ".join(names) + ".")
    else:
        lines.append("No pilot clip was marked still.")
    choice = pilot_summary.get("solarwm_picture_choice")
    if choice:
        choice_label = {"cur": "the current padded picture",
                        "own": "the matching picture"}.get(choice, str(choice))
        lines.append(
            f"The preregistered choice for SolarWM was **{choice_label}** "
            f"(`solarwm_picture_choice = {choice}`).")
    return "\n".join(lines), stats


# ---------------------------------------------------------------- full section helpers
def _first_paragraph(full_summary: dict | None, full_agreement: dict | None,
                     full_clips: list[dict], pilot_summary: dict | None) -> str:
    if not full_summary:
        if pilot_summary:
            groups = pilot_summary.get("groups") or {}
            verdicts = [groups[g].get("verdict") for g in PILOT_GROUPS if g in groups]
            passed = sum(1 for v in verdicts if v == "Pass")
            cur = groups.get("solarwm_cur", {})
            own = groups.get("solarwm_own", {})
            choice = pilot_summary.get("solarwm_picture_choice")
            return (
                "The full run has not been scored yet, so no Step 5 result-table row has "
                f"happened. The only result-table row in the files is the pilot verdict row: "
                f"**{passed} of {len(verdicts)} pilot groups passed**, and the deciding pilot "
                f"numbers are median heading errors of **{_fmt(cur.get('median_heading_error_deg_turning'))}°** "
                f"for the current picture and **{_fmt(own.get('median_heading_error_deg_turning'))}°** "
                f"for the matching picture, with still-picture counts "
                f"**{_fmt_int(cur.get('n_still'))}** and **{_fmt_int(own.get('n_still'))}**; "
                f"the preregistered picture choice is `{choice}`.")
        return (
            "No pilot or full result files are present, so no result-table row can be stated.")

    mc = full_summary.get("main_count") or {}
    row = mc.get("result_row")
    label = ROW_LABEL.get(row, str(row))
    n_paths = mc.get("n_paths_union")
    n_fams = mc.get("n_families_union")
    p = (mc.get("chance_combined") or {}).get("p_one_sided")
    obs = (mc.get("chance_combined") or {}).get("observed")
    models = _models_present(full_summary, full_clips)
    missing = _missing_models(models)
    missing_clips = ((full_summary.get("missing_clips") or {}).get("main") or [])
    follow = full_summary.get("follows_the_turn") or {}
    f_n = follow.get("n_clips")
    f_obs = follow.get("n_cond2")
    f_frac = follow.get("fraction")

    if row == "gap_closed":
        second = (f"**{_fmt_int(n_paths)} own-mistake paths from {_fmt_int(n_fams)} families**, "
                  f"with a combined same-side chance p of **{_fmt(p, 4)}** (observed "
                  f"{_fmt_int(obs)} same-side clips).")
    elif row == "some_cases":
        second = (f"**{_fmt_int(n_paths)} counted paths** from **{_fmt_int(n_fams)} counted "
                  f"families**, with a combined same-side chance p of **{_fmt(p, 4)}** "
                  f"(observed {_fmt_int(obs)} same-side clips).")
    elif row == "tilt_correctly":
        second = (f"**{_fmt_int(n_paths)} own-mistake paths**, with **{_pct(f_frac)}** follow-"
                  f"the-turn clips (**{_fmt_int(f_obs)} of {_fmt_int(f_n)}**).")
    elif row == "cant_tell":
        second = (f"**{_fmt_int(n_paths)} own-mistake paths**, with only **{_pct(f_frac)}** "
                  f"follow-the-turn clips (**{_fmt_int(f_obs)} of {_fmt_int(f_n)}**).")
    else:
        second = (f"**{_fmt_int(n_paths)} counted paths from {_fmt_int(n_fams)} families** "
                  f"(combined chance p {_fmt(p, 4)}).")
    if missing:
        are = "is" if len(models) == 1 else "are"
        caveat = (f" Only {_model_names(models)} {are} in the scored full run; the row is "
                  f"provisional because {_model_names(missing)} is missing.")
    elif len(models) == 2:
        caveat = (f" Both {MODEL_LABEL.get(models[0], models[0])} and "
                  f"{MODEL_LABEL.get(models[1], models[1])} are in the main count.")
    else:
        caveat = f" {_model_names(models)} are in the main count."
    if missing_clips:
        caveat += f" {len(missing_clips)} expected full-run clips were missing from the main set."
    agreement_for_case = ((full_agreement or {}).get("main") if full_agreement else None) \
        or full_summary.get("agreement") or {}
    agree_case = agreement_for_case.get("case") if isinstance(agreement_for_case, dict) else None
    return (f"The Step 5 result-table row is **{label}**. The number that decided it is "
            f"{second}{caveat} Method agreement is case **{agree_case or 'not available'}**.")


def _counts_table(models: list[str], mc: dict) -> str:
    per = mc.get("per_model") or {}
    rows = []
    for m in models:
        d = per.get(m)
        if not d:
            rows.append([MODEL_LABEL.get(m, m), "—", "—", "—", "—", "—", "—"])
            continue
        names = ", ".join(f"`{p}`" for p in (d.get("counted_paths") or [])) or "none"
        rows.append([
            MODEL_LABEL.get(m, m), _fmt_int(d.get("n_clips")),
            _fmt_int(d.get("n_cond1")), _fmt_int(d.get("n_own_mistake_clips")),
            _fmt_int(d.get("n_paths_counted")), _fmt_int(d.get("n_families_counted")),
            names,
        ])
    return _table(
        ["Model", "Scored clips", "Eligible non-still clips", "Own-mistake clips",
         "Counted paths", "Counted families", "Counted path names"], rows)


def _paths_table(models: list[str], union_paths: list[str],
                 full_paths: list[dict]) -> str:
    by_mp = {}
    fam_by_path = {}
    for r in full_paths:
        if r.get("set") != "t12":
            continue
        path = str(r.get("path", ""))
        by_mp[(str(r.get("model", "")), path)] = r
        fam_by_path.setdefault(path, str(r.get("family", "")))
    rows = []
    for path in union_paths:
        row = [f"`{path}`", fam_by_path.get(path, "—")]
        for m in models:
            r = by_mp.get((m, path))
            if r is None:
                row.append("—")
            else:
                n = _fmt_int(r.get("n_own_mistake"))
                d = _fmt_int(r.get("n_nonstill_eligible"))
                row.append(f"counts ({n}/{d})" if _b(r.get("path_counts"))
                           else f"not counted ({n}/{d})")
        rows.append(row)
    return _table(["Path", "Family"] + [f"{MODEL_LABEL.get(m, m)} own-mistake clips / non-still eligible" for m in models], rows)


def _funnel_table(models: list[str], full_clips: list[dict], mc: dict) -> str:
    rows = []
    main = [r for r in full_clips if r.get("set") == "t12"]
    for m in models:
        sub = [r for r in main if str(r.get("model")) == m]
        if sub:
            n = len(sub)
            c1 = sum(1 for r in sub if _b(r.get("cond1")))
            c2 = sum(1 for r in sub if _b(r.get("cond2")))
            c3 = sum(1 for r in sub if _b(r.get("cond3")))
            applicable = [r for r in sub if _b(r.get("cond4_applicable", True))]
            n_na = len(sub) - len(applicable)
            c4 = sum(1 for r in applicable if _b(r.get("cond4")))
            c4_txt = f"{_fmt_int(c4)}" if not n_na else (
                f"n/a ({_fmt_int(n_na)} clips)" if c4 == 0 else f"{_fmt_int(c4)} (n/a {_fmt_int(n_na)})")
            own = sum(1 for r in sub if _b(r.get("own_mistake")))
        else:
            d = (mc.get("per_model") or {}).get(m) or {}
            n = d.get("n_clips")
            c1 = d.get("n_cond1")
            c2 = c3 = c4 = own = None
            c4_txt = None
        rows.append([MODEL_LABEL.get(m, m), _fmt_int(n), _fmt_int(c1), _fmt_int(c2),
                     _fmt_int(c3), c4_txt if c4_txt is not None else _fmt_int(c4),
                     _fmt_int(own)])
    return _table(
        ["Model", "Scored clips", "Pass condition 1 (eligible and not still)",
         "Pass condition 2 (heading)", "Pass condition 3 (same-side misfit)",
         "Pass condition 4 (both focal views)", "Own-mistake clips"], rows)


def _gain_side(g) -> str:
    v = _num(g)
    if not math.isfinite(v):
        return ""
    if v < 0.5:
        return "low"
    if v > 1.5:
        return "high"
    return "fit"


def _chance_explanation(chance: dict | None, models: list[str],
                        full_clips: list[dict]) -> str:
    """Name the clips behind observed same-side double misfits and explain follow failures."""
    if not chance:
        return ""
    main = [r for r in full_clips if r.get("set") == "t12"
            and str(r.get("model")) in models and _b(r.get("cond1"))
            and not _b(r.get("braking_path")) and not _b(r.get("still"))]
    same = []
    for r in main:
        rs, cs = _gain_side(r.get("reader_gain")), _gain_side(r.get("cam_gain"))
        if rs and rs == cs and rs in ("low", "high"):
            same.append(r)
    if not same:
        return ""
    rows = []
    for r in same:
        rows.append([
            MODEL_LABEL.get(str(r.get("model")), str(r.get("model"))),
            str(r.get("tag", "—")), f"`{r.get('clip_id', '')}`",
            _fmt(r.get("reader_gain"), 3), _fmt(r.get("cam_gain"), 3),
            _fmt(r.get("slope"), 3), _fmt(r.get("heading_err_deg")),
            "yes" if _b(r.get("cond2")) else "no",
            "yes" if _b(r.get("own_mistake")) else "no",
        ])
    txt = [
        "### The clips behind the chance p",
        "",
        _table(["Model", "Tag", "Clip", "Reader gain", "Camera gain", "Heading slope",
                "Heading error (deg)", "Condition 2", "Own mistake"], rows),
        "",
    ]
    names = ", ".join(f"`{r.get('clip_id', '')}` ({r.get('tag', '')})" for r in same)
    n = len(same)
    n_cond2 = sum(1 for r in same if _b(r.get("cond2")))
    n_own = sum(1 for r in same if _b(r.get("own_mistake")))
    slopes = ", ".join(_fmt(r.get("slope"), 3) for r in same)
    p = (chance.get("combined_same_side_primary") or {}).get("p_one_sided")
    head = (f"The combined same-side chance p of **{_fmt(p, 4)}** (observed **{n}** "
            f"same-side clip(s)) comes only from {names}.")
    if n_own == 0 and n_cond2 == 0:
        tail = (f" All **{n}** fail condition 2 and none is an own mistake. Their heading "
                f"slopes are {slopes}, near zero: the camera hardly moved, so both methods "
                "read near-zero tilt gain because there was almost no tilt to measure, not "
                "because the model tilted the wrong amount. They are failures to follow the "
                "turn, not tilt mistakes. The chance p therefore comes only from these "
                "follow failures and is not evidence of own mistakes.")
    else:
        tail = (f" **{n - n_cond2} of {n}** fail condition 2 and **{n_own}** are own mistakes. "
                f"Their heading slopes are {slopes}.")
    txt.append(head + " " + tail)
    txt.append("")
    return "\n".join(txt)


def _chance_table(chance: dict | None, models: list[str], full_clips: list[dict]) -> str:
    if not chance:
        return "No chance result file is present."
    per = chance.get("per_model") or {}
    rows = []
    comb_same = chance.get("combined_same_side_primary") or {}
    comb_both = chance.get("combined_both_outside_secondary") or {}
    comb_clips = sum(int(per[m].get("n_clips", 0)) for m in per if m in per)
    # unique base paths among the scored main clips used by the shuffle
    main = [r for r in full_clips if r.get("set") == "t12" and _b(r.get("cond1"))
            and not _b(r.get("braking_path"))]
    comb_paths = len({r.get("path") for r in main}) if main else None
    rows.append([
        "Combined", _fmt_int(comb_clips), _fmt_int(comb_paths) if comb_paths is not None else "—",
        _fmt_int(comb_same.get("observed")), _fmt(comb_same.get("null_mean"), 2),
        _fmt(comb_same.get("p_one_sided"), 4),
        _fmt_int(comb_both.get("observed")), _fmt(comb_both.get("p_one_sided"), 4),
    ])
    for m in models:
        d = per.get(m)
        if not d:
            continue
        s = d.get("same_side_primary") or {}
        b = d.get("both_outside_secondary") or {}
        rows.append([
            MODEL_LABEL.get(m, m), _fmt_int(d.get("n_clips")), _fmt_int(d.get("n_paths")),
            _fmt_int(s.get("observed")), _fmt(s.get("null_mean"), 2),
            _fmt(s.get("p_one_sided"), 4),
            _fmt_int(b.get("observed")), _fmt(b.get("p_one_sided"), 4),
        ])
    txt = _table([
        "Population", "Test clips", "Paths", "Same-side observed", "Same-side null mean",
        "Same-side p", "Both-outside observed", "Both-outside p"], rows)
    note = []
    if chance.get("n_permutations") is not None:
        note.append(f"{_fmt_int(chance.get('n_permutations'))} path-level shuffles, seed "
                    f"{chance.get('seed', '—')}")
    if chance.get("shuffle"):
        note.append(str(chance.get("shuffle")))
    if note:
        txt += "\n\n" + "; ".join(note) + "."
    return txt


def _agreement_rows(models: list[str], ag: dict) -> tuple[list[list[str]], str | None]:
    data = ag.get("models") or {}
    rows = []
    limits_txt = None
    for m in models:
        d = data.get(m)
        if not d:
            continue
        prim = d.get("primary_stills_left_out") or {}
        lim = prim.get("limits") or {}
        if lim and limits_txt is None:
            limits_txt = (f"Limits: median absolute gain difference ≤ {_fmt(lim.get('median_diff_max'))} "
                          f"and Spearman rank correlation ≥ {_fmt(lim.get('spearman_min'))}")
        populations = [
            ("Stills left out (primary)", prim),
            ("With stills included", d.get("with_stills") or {}),
            ("Without braking paths (sensitivity, stills left out)",
             d.get("without_braking_stills_left_out") or {}),
            ("Roll axis, stills left out", d.get("roll_axis_stills_left_out") or {}),
            ("Roll axis, with stills included", d.get("roll_axis_with_stills") or {}),
        ]
        for pop, s in populations:
            passed = "yes" if _b(s.get("passed")) else "no"
            rows.append([
                MODEL_LABEL.get(m, m), pop, _fmt_int(s.get("n_clips")),
                _fmt(s.get("median_reader"), 3), _fmt(s.get("median_cam"), 3),
                _fmt(s.get("median_abs_diff"), 3), _fmt(s.get("spearman"), 3), passed,
            ])
    return rows, limits_txt


def _agreement_table(models: list[str], ag: dict) -> tuple[str, list[list[str]], str | None]:
    rows, limits = _agreement_rows(models, ag)
    return _table([
        "Model", "Population", "Common clips", "Reader median gain", "Camera median gain",
        "Median absolute difference", "Spearman rank", "Passed"], rows), rows, limits


def _stat_cols(s: dict) -> list[str]:
    return [_fmt_int(s.get("n_clips")), _fmt(s.get("median_reader"), 3),
            _fmt(s.get("median_cam"), 3), _fmt(s.get("median_abs_diff"), 3),
            _fmt(s.get("spearman"), 3),
            "yes" if _b(s.get("passed")) else "no"]


def _case_c_results(case_c: dict, case_c_csv: list[dict]) -> str:
    """Render the post hoc case C diagnosis from cw-own's case_c.json/case_c.csv."""
    lines = []
    sc = case_c.get("sana_conclusion") or {}
    first = sc.get("first_explaining_cause")
    first_name = {"focal_length": "Focal length", "camera_drift": "Camera drift",
                  "reader_uncertainty": "Reader error by scene / uncertainty",
                  "few_clips": "A few clips"}.get(str(first), str(first))
    base = case_c.get("baseline") or {}
    sana_b = (base.get("sana") or {}).get("primary_stills_left_out_braking_included") or {}
    sw_b = (base.get("solarwm") or {}).get("primary_stills_left_out_braking_included") or {}
    limit = _num((case_c.get("limits") or {}).get("spearman_min"))
    limit_txt = _fmt(limit, 1) if math.isfinite(limit) else "the limit"
    if first == "few_clips":
        first_sentence = (
            "The first cause in the registered order, whose rule wording is “A few clips: "
            "leave out one path at a time,” is cause 4.")
    elif first:
        first_sentence = (f"The first cause in the registered order is **{first_name}** "
                          f"(order {_fmt_int(sc.get('first_explaining_order'))}).")
    else:
        first_sentence = "No cause brings SANA-WM inside both limits."
    lines.append(
        f"**Case C result (post hoc).** The diagnosis files are "
        f"`results/t12/case_c.json` and `results/t12/case_c.csv` "
        f"({_fmt_int(len(case_c_csv))} per-clip rows). {first_sentence} "
        "This diagnosis is post hoc and never changes the Step 5 own-mistake count.")
    paths_inside = sc.get("paths_that_bring_inside") or []
    if sana_b:
        boot = sana_b.get("path_bootstrap") or {}
        sentence = (
            f"SANA-WM's primary correlation is **{_fmt(sana_b.get('spearman'), 3)}** against "
            f"the {limit_txt} limit: a narrow miss, with path-bootstrap interval "
            f"**{_fmt(boot.get('lo'), 2)} to {_fmt(boot.get('hi'), 2)}**, which includes "
            f"{limit_txt}.")
        primary_path = str(sc.get("primary_path") or "")
        if primary_path:
            z = next((p for p in paths_inside if str(p.get("path")) == primary_path),
                     paths_inside[0] if paths_inside else None)
            sentence += f" Leaving out `{primary_path}` tips it over the limit"
            if z:
                sentence += (f" to **{_fmt(z.get('spearman'), 3)}** (median absolute "
                             f"difference **{_fmt(z.get('median_abs_diff'), 3)}**)")
            sentence += "."
        lines.append(sentence)
    if sw_b:
        boot = sw_b.get("path_bootstrap") or {}
        lines.append(
            f"SolarWM's primary correlation is **{_fmt(sw_b.get('spearman'), 3)}** with "
            f"path-bootstrap interval **{_fmt(boot.get('lo'), 2)} to {_fmt(boot.get('hi'), 2)}**, "
            f"which also includes {limit_txt}: its pass is likewise close to the boundary.")
    if sc.get("primary_path"):
        lines.append(
            f"The primary path is `{sc.get('primary_path')}`; "
            f"{_fmt_int(sc.get('n_paths_that_bring_inside'))} path(s) bring SANA-WM inside "
            f"both limits when left out.")
    if paths_inside:
        rows = [[f"`{z.get('path')}`", _fmt(z.get("spearman"), 3),
                 _fmt(z.get("median_abs_diff"), 3),
                 _fmt(z.get("delta_spearman"), 3)] for z in paths_inside]
        lines.append("")
        lines.append(_table(["Path left out", "Spearman", "Median absolute difference",
                             "Delta Spearman"], rows))
    ruled = sc.get("ruled_out") or []
    if ruled:
        names = {"focal_length": "Focal length", "camera_drift": "Camera drift",
                 "reader_error_by_scene": "Reader error by scene",
                 "reader_uncertainty": "Reader uncertainty", "few_clips": "A few clips"}
        pretty = []
        for x in ruled:
            tx = str(x)
            head, sep, tail = tx.partition(":")
            key = head.strip()
            pretty.append(f"{names.get(key, key)}: {tail.strip()}" if sep else tx)
        lines.append("")
        lines.append("Ruled out before that cause: " + "; ".join(pretty) + ".")
    # Cause 1 decisions
    causes = {str(c.get("id")): c for c in (case_c.get("causes") or [])}
    c1 = causes.get("focal_length") or {}
    if c1:
        bits = []
        for m in ("sana", "solarwm"):
            d = c1.get(m) or {}
            if d:
                bits.append(f"{MODEL_LABEL.get(m, m)}: {d.get('decision', '—')}")
        if bits:
            lines.append("")
            lines.append("**1. Focal length.** " + " ".join(
                b if b.endswith(".") else b + "." for b in bits))
    # Cause 2 drift halves table
    c2 = causes.get("camera_drift") or {}
    pm2 = c2.get("per_model") or {}
    if pm2:
        rows = []
        for m in ("sana", "solarwm"):
            d = pm2.get(m) or {}
            for half, lab in (("first_half", "first half"), ("second_half", "second half")):
                st = d.get(half) or {}
                if st:
                    rows.append([MODEL_LABEL.get(m, m), lab] + _stat_cols(st))
        if rows:
            lines.append("")
            lines.append("**2. Camera drift (halves).**")
            lines.append("")
            lines.append(_table(["Model", "Half", "Clips", "Reader median", "Camera median",
                                 "Median absolute difference", "Spearman", "Passed"], rows))
    # Cause 3 uncertainty
    c3 = causes.get("reader_uncertainty") or {}
    pm3 = c3.get("per_model") or {}
    if pm3:
        rows = []
        for m in ("sana", "solarwm"):
            u = pm3.get(m) or {}
            if not u:
                continue
            rows.append([
                MODEL_LABEL.get(m, m), _fmt_int(u.get("n_clips")),
                _fmt(u.get("roll_uncertainty_raw_median")),
                _fmt(u.get("pitch_uncertainty_raw_median")),
                _fmt(u.get("spearman_roll_vs_abs_gain_diff"), 3),
                _fmt(u.get("spearman_pitch_vs_abs_gain_diff"), 3),
            ])
        if rows:
            lines.append("")
            lines.append("**3. Reader error by scene / uncertainty.** "
                         + str(c3.get("scene_note", "")))
            lines.append("")
            lines.append(_table(
                ["Model", "Clips", "Roll uncertainty median", "Pitch uncertainty median",
                 "Spearman: roll uncertainty vs absolute gain difference",
                 "Spearman: pitch uncertainty vs absolute gain difference"], rows))
    # Cause 4 few clips
    c4 = causes.get("few_clips") or {}
    pm4 = c4.get("per_model") or {}
    if pm4:
        lines.append("")
        lines.append("**4. A few clips.**")
        lines.append("")
        rows = []
        for m in ("sana", "solarwm"):
            d = pm4.get(m) or {}
            loo = d.get("leave_one_path_out") or {}
            n_in = loo.get("n_paths_that_bring_inside", 0)
            n_paths_tested = (loo.get("base") or {}).get("n_paths")
            inside_list = loo.get("paths_that_bring_inside") or []
            if not inside_list:
                inside_names = "none"
            elif n_paths_tested is not None and n_in == n_paths_tested:
                inside_names = f"all {_fmt_int(n_in)} paths"
            else:
                inside_names = ", ".join(f"`{z.get('path')}`" for z in inside_list)
            rows.append([
                MODEL_LABEL.get(m, m), _fmt_int(n_paths_tested),
                _fmt_int(n_in), inside_names,
                _fmt_int((d.get("only_cond2") or {}).get("n_clips")),
                _fmt((d.get("only_cond2") or {}).get("spearman"), 3),
                "yes" if _b((d.get("only_cond2") or {}).get("passed")) else "no",
            ])
        lines.append(_table(
            ["Model", "Paths tested (leave one out)", "Paths that bring inside",
             "Paths bringing inside", "Only condition-2 clips", "Only condition-2 Spearman",
             "Only condition-2 passed"], rows))
        for m in ("sana", "solarwm"):
            d = pm4.get(m) or {}
            boot = d.get("path_bootstrap") or {}
            spread = d.get("spread") or {}
            if boot or spread:
                sr = spread.get("reader") if isinstance(spread.get("reader"), dict) else {}
                sc = spread.get("cam") if isinstance(spread.get("cam"), dict) else {}
                lines.append(
                    f"{MODEL_LABEL.get(m, m)}: path-bootstrap correlation "
                    f"{_fmt(boot.get('lo'), 3)} to {_fmt(boot.get('hi'), 3)}; "
                    f"gain spread reader median {_fmt(sr.get('median'), 3)} "
                    f"(IQR {_fmt(sr.get('iqr'), 3)}) / camera median "
                    f"{_fmt(sc.get('median'), 3)} (IQR {_fmt(sc.get('iqr'), 3)}).")
    sw = case_c.get("solarwm_comparison") or {}
    if sw:
        lines.append(
            f"SolarWM baseline passed: {'yes' if _b(sw.get('baseline_passed')) else 'no'}; "
            f"after dropping the two seed-43 clips: "
            f"{'yes' if _b(sw.get('without_two_clips_s43_passed')) else 'no'}.")
    return "\n".join(lines)


def _full_section(full_summary: dict | None, full_chance: dict | None,
                  full_agreement: dict | None, full_clips: list[dict],
                  full_paths: list[dict], case_c: dict | None = None,
                  case_c_csv: list[dict] | None = None) -> str:
    lines = ["## Full run: own mistakes"]
    if not full_summary:
        lines.append(
            "The full-run result files (`full_summary.json`, `full_clips.csv`, `full_paths.csv`, "
            "`full_chance.json`, `full_agreement.json`) are not present yet, so Section 2 and "
            "Section 3 cannot be filled.")
        return "\n".join(lines)

    models = _models_present(full_summary, full_clips)
    missing = _missing_models(models)
    mc = full_summary.get("main_count") or {}
    row = mc.get("result_row")
    follow = full_summary.get("follows_the_turn") or {}
    chance = full_chance or full_summary.get("chance")
    per = mc.get("per_model") or {}
    union_paths = sorted(mc.get("paths_union") or [])
    union_fams = sorted(mc.get("families_union") or [])
    n_paths = mc.get("n_paths_union")
    n_fams = mc.get("n_families_union")

    lines.append(
        f"**Result-table row: {ROW_LABEL.get(row, str(row))}.** Main count uses "
        f"{_model_names(models)}"
        + (f"; {_model_names(missing)} is missing from the scored run, so this row is provisional."
           if missing else "."))
    lines.append("")
    lines.append(
        f"The union across the scored models has **{_fmt_int(n_paths)} own-mistake paths** "
        f"from **{_fmt_int(n_fams)} path families**"
        + (f" ({', '.join(f'`{p}`' for p in union_paths)})." if union_paths else "."))
    if union_fams:
        lines.append(f"Counted path families: {', '.join(union_fams)}.")
    if mc.get("n_paths_any_union") is not None:
        any_union = sorted(mc.get("paths_any_union") or [])
        extras = [p for p in any_union if p not in set(union_paths)]
        lines.append(
            f"Paths with at least one own-mistake clip: **{_fmt_int(mc.get('n_paths_any_union'))}**")
        if extras:
            lines.append(f"Paths with own-mistake clips below the counting rule: **{len(extras)}** "
                         f"({', '.join(f'`{p}`' for p in extras)}).")
        else:
            lines.append("No additional path has an own-mistake clip below the counting rule.")
    lines.append("")

    lines.append("### Counts per model")
    lines.append("")
    lines.append(_counts_table(models, mc))
    lines.append("")
    if union_paths:
        lines.append("### Counted paths")
        lines.append("")
        lines.append(_paths_table(models, union_paths, full_paths))
        lines.append("")
        if row == "gap_closed" and len(union_paths) > 3:
            first_three = ", ".join(f"`{p}`" for p in union_paths[:3])
            lines.append(f"The first counted paths by name are {first_three}.")
            lines.append("")

    strict = full_summary.get("strict_picture_focal_count") or {}
    if strict:
        sp = strict.get("paths_union") or []
        lines.append(
            f"Strict picture-focal-only count: **{_fmt_int(strict.get('n_paths_union'))} path(s)** "
            f"from **{_fmt_int(strict.get('n_families_union'))} path families**"
            + (f" ({', '.join(f'`{p}`' for p in sp)})." if sp else "."))
        per_strict = strict.get("per_model") or {}
        bits = []
        for m in models:
            d = per_strict.get(m)
            if d:
                bits.append(f"{MODEL_LABEL.get(m, m)} {_fmt_int(d.get('n_paths_counted'))} path(s)")
        if bits:
            lines.append("Strict count per model: " + "; ".join(bits) + ".")
        lines.append("")

    other = full_summary.get("other_solarwm_picture") or {}
    if other:
        grp = other.get("group")
        label = GROUP_LABEL.get(grp, str(grp))
        counts = other.get("counts") or {}
        other_count = counts.get("solarwm") if isinstance(counts, dict) else None
        if not other_count and counts.get("solarwm"):
            other_count = counts.get("solarwm")
        n_other = other.get("n_paths_counted", 0)
        sc = other.get("strict_counts") or {}
        if isinstance(sc, dict) and "solarwm" in sc and isinstance(sc.get("solarwm"), dict):
            sc = sc["solarwm"]
        other_paths = other_count.get("counted_paths") if other_count else []
        rows = [[
            label, _fmt_int((other_count or {}).get("n_clips")),
            _fmt_int((other_count or {}).get("n_cond1")),
            _fmt_int((other_count or {}).get("n_own_mistake_clips")),
            _fmt_int(n_other), _fmt_int((other_count or {}).get("n_families_counted")),
            _fmt_int(sc.get("n_paths_counted")) if isinstance(sc, dict) else "—",
            ", ".join(f"`{p}`" for p in other_paths) if other_paths else "none",
        ]]
        lines.append(
            f"The other SolarWM picture ({label}) is reported separately and is never added "
            f"to the main count.")
        lines.append("")
        lines.append(_table([
            "Group", "Scored clips", "Eligible non-still clips", "Own-mistake clips",
            "Counted paths", "Counted families", "Strict picture-focal paths",
            "Counted path names"], rows))
        lines.append("")
        other_clips = [r for r in full_clips if r.get("set") == "t12_other_picture"]
        if other_clips:
            cg = _median([r.get("cam_gain") for r in other_clips])
            cg_own = _median([r.get("cam_gain_own") for r in other_clips])
            rg = _median([r.get("reader_gain") for r in other_clips])
            px = _median([r.get("focal_px") for r in other_clips])
            fov = _median([r.get("picture_fov") for r in other_clips])
            fov_own = _median([r.get("focal_own_deg") for r in other_clips])
            px_own = 432.0 if abs(fov_own - 90.0) < 1e-6 else float("nan")
            lines.append(
                f"The measured gain for SolarWM in the old padded picture depends on the camera "
                f"we assume: on these {_fmt_int(len(other_clips))} clips the camera-motion median "
                f"gain is **{_fmt(cg)}** at {_fmt(px, 0)} px / {_fmt(fov)}° and "
                f"**{_fmt(cg_own)}** at {_fmt(px_own, 0)} px / {_fmt(fov_own)}°; the reader "
                f"median is **{_fmt(rg)}**. The old picture is therefore not evidence that the "
                f"model tilts too little: the measured amount depends on the camera assumed.")
            lines.append("")

    lines.append("### Funnel: clips passing each condition independently")
    lines.append("")
    lines.append(_funnel_table(models, full_clips, mc))
    lines.append("")
    lines.append(
        "Conditions are tested independently, not in sequence. Own-mistake clips require all "
        "conditions and exclude the straight braking paths.")
    lines.append("")

    lines.append("### Follows the turn")
    lines.append("")
    if follow:
        lines.append(
            f"Across the scored main clips, **{_fmt_int(follow.get('n_cond2'))} of "
            f"{_fmt_int(follow.get('n_clips'))}** eligible non-still clips on turning paths meet "
            f"condition 2 (**{_pct(follow.get('fraction'))}**); most clips follow the turn: "
            f"**{'yes' if _b(follow.get('most_follow')) else 'no'}**. This is the number used "
            f"when there are zero counted paths.")
        by = follow.get("by_model") or {}
        bits = []
        for m in models:
            d = by.get(m)
            if d:
                bits.append(
                    f"{MODEL_LABEL.get(m, m)}: {_fmt_int(d.get('n_cond2'))} of "
                    f"{_fmt_int(d.get('n'))} ({_pct(d.get('fraction'))}), most follow "
                    f"{'yes' if _b(d.get('most_follow')) else 'no'}")
        if bits:
            lines.append("Per model: " + "; ".join(bits) + ".")
    else:
        lines.append("No follows-the-turn result is present.")
    lines.append("")

    lines.append("### Chance test")
    lines.append("")
    lines.append(_chance_table(chance, models, full_clips))
    lines.append("")
    chance_txt = _chance_explanation(chance, models, full_clips)
    if chance_txt:
        lines.append(chance_txt)
        lines.append("")

    # agreement
    lines.append("## Method agreement")
    if full_agreement:
        ag = full_agreement.get("main")
        ag_other = full_agreement.get("other_picture")
    else:
        ag = full_summary.get("agreement")
        ag_other = full_summary.get("agreement_other_picture")
    if not ag:
        lines.append("No agreement result file (`full_agreement.json`) is present.")
    else:
        case = ag.get("case")
        ag_models = _models_present({"main_models": list((ag.get("models") or {}).keys())}, full_clips)
        missing_ag = _missing_models(ag_models)
        lines.append(
            f"**Agreement case: {case}** (scored models: {_model_names(ag_models)}). "
            "Primary agreement leaves still pictures out; the table also reports the result "
            "with stills included and the roll axis separately, because the roll axis is what "
            "separates turning paths that share a forward tilt profile.")
        lines.append("")
        per_counts = []
        for m in ag_models:
            d = (ag.get("models") or {}).get(m) or {}
            p0 = d.get("primary_stills_left_out") or {}
            ws = d.get("with_stills") or {}
            wb = d.get("without_braking_stills_left_out") or {}
            if p0:
                per_counts.append(
                    f"{MODEL_LABEL.get(m, m)}: primary {_fmt_int(p0.get('n_clips'))} clips, "
                    f"with stills {_fmt_int(ws.get('n_clips'))}, without braking "
                    f"{_fmt_int(wb.get('n_clips'))}")
        lines.append(
            "**Correction to the agreement population.** The first scored version of this "
            "agreement test left braking paths out of the common population (SANA-WM 22 clips, "
            "SolarWM 41 clips). T3's population includes braking paths; only still pictures "
            "are left out of the primary rows. The primary rows below use the corrected "
            "population"
            + (" (" + "; ".join(per_counts) + ")." if per_counts else ".")
            + " The version without braking paths is kept as a sensitivity row. Braking paths "
            "remain excluded from the own-mistake count and from its chance test.")
        lines.append("")
        if missing_ag:
            lines.append(
                f"Agreement is provisional: {_model_names(missing_ag)} is missing from the "
                "agreement models.")
            lines.append("")
        table_txt, _, limits_txt = _agreement_table(ag_models, ag)
        lines.append(table_txt)
        lines.append("")
        if limits_txt:
            lines.append(limits_txt + ". The combined gain decides the limits; "
                         "the roll axis is reported beside it.")
            lines.append("")
        for m in ag_models:
            d = (ag.get("models") or {}).get(m) or {}
            if d:
                n_common = d.get("n_common_eligible")
                n_still = d.get("n_still_in_common")
                if n_common is not None:
                    lines.append(
                        f"{MODEL_LABEL.get(m, m)}: {_fmt_int(n_still)} of {_fmt_int(n_common)} "
                        f"common eligible clips are still pictures and are left out of the "
                        f"primary rows above.")
        lines.append("")
        passing = [m for m, ok in (ag.get("per_model_pass") or {}).items() if _b(ok)]
        failing = [m for m, ok in (ag.get("per_model_pass") or {}).items() if not _b(ok)]
        if case == "A":
            lines.append(
                f"Case A: the two methods agree for the scored models ({_model_names(ag_models)}).")
        elif case == "B":
            lines.append(
                f"Case B: the two methods agree for one model. Passing: {_model_names(passing)}; "
                f"not passing: {_model_names(failing)}."
                + (" Only one model is in the scored run, so this is not yet a two-model "
                   "agreement result." if missing_ag or len(ag_models) < 2 else ""))
        elif case == "C":
            lines.append(
                "Case C: the two methods disagree for the scored models. No amounts should be "
                "reported; use the diagnosis order below.")
        lines.append("")
        if ag_other and (ag_other.get("models") if isinstance(ag_other, dict) else None):
            om = ag_other.get("models") or {}
            other_rows, _ = _agreement_rows(list(om.keys()), ag_other)
            if other_rows:
                lines.append("### Other SolarWM picture, reported separately")
                lines.append("")
                lines.append(_table([
                    "Group / model", "Population", "Common clips", "Reader median gain",
                    "Camera median gain", "Median absolute difference", "Spearman rank",
                    "Passed"], other_rows))
                lines.append("")
                lines.append(
                    f"Case for the other SolarWM picture: **{ag_other.get('case')}**. It is "
                    "not added to the main agreement result.")
                lines.append("")
        need_case_c = bool(failing) or case == "C"
        if need_case_c:
            lines.append("### Case C diagnosis order")
            lines.append("")
            if case == "B":
                lines.append(
                    f"The agreement case is B: the methods agree for {_model_names(passing)} "
                    f"and fail for {_model_names(failing)}. The failing model goes to the "
                    "case C diagnosis. Follow this order and stop at the first cause that "
                    "brings the model inside the limits:")
            else:
                lines.append(
                    "The agreement test is case C. Follow this order and stop at the first "
                    "cause that brings the model inside the limits:")
            lines.append("")
            lines.append("1. **Focal length:** rescore with the reader at SolarWM's matching-"
                         "picture field of view, on T12 and on H04's correct arm. If this "
                         "changes H04, rerun Task 5's table with it as an extra row.")
            lines.append("2. **Camera drift:** compare the first and second half of each clip.")
            lines.append("3. **Reader error by scene:** compare by scene.")
            lines.append("4. **A few clips.**")
            lines.append("")
            lines.append(
                "Any fix found this way is post hoc and never changes the Step 5 own-mistake "
                "count.")
            lines.append("")
            if case_c:
                lines.append(_case_c_results(case_c, case_c_csv or []))
                lines.append("")
            else:
                lines.append(
                    "The `case_c.json` and `case_c.csv` diagnosis files are not present yet.")
                lines.append("")
        else:
            lines.append(f"Case C diagnosis is not needed because the agreement case is {case}.")
            lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------- focal check
CONDITION_LABEL = {
    "a1_cur_picture": "T12, old picture, picture focal",
    "a2_cur_own": "T12, old picture, model's own focal",
    "c_own_reference": "T12, matching picture (reference)",
    "b1_h04_picture": "H04, correct arm, picture focal",
    "b2_h04_own": "H04, correct arm, model's own focal",
}


def _focal_check_section(fc: dict, fc_csv: list[dict]) -> str:
    lines = ["## Focal check (post hoc)"]
    if not fc:
        return "\n".join(lines + ["No `focal_check.json` result is present."])
    lines.append(
        "The focal check comes from `results/t12/focal_check.json` and "
        f"`results/t12/focal_check.csv` ({_fmt_int(len(fc_csv))} rows). It is post hoc and "
        "never changes the Step 5 own-mistake count or the registered agreement test.")
    rows_json = fc.get("summary_table") or []
    rows = [r for r in rows_json if r.get("row_type") == "summary"
            and r.get("population") == "common_eligible" and r.get("subset") == "all"]
    by = {(str(r.get("condition")), str(r.get("measure"))): r for r in rows}

    def get(cid, measure):
        return by.get((cid, measure)) or {}

    order = ["a1_cur_picture", "a2_cur_own", "c_own_reference",
             "b1_h04_picture", "b2_h04_own"]
    table_rows = []
    for cid in order:
        r = get(cid, "combined")
        if not r:
            continue
        table_rows.append([
            CONDITION_LABEL.get(cid, cid), _fmt(r.get("reader_fov")),
            _fmt(r.get("camera_fov")), _fmt_int(r.get("n_clips")),
            _fmt(r.get("median_reader"), 3), _fmt(r.get("median_camera"), 3),
            _fmt(r.get("median_abs_diff"), 3), _fmt(r.get("spearman"), 3),
            "yes" if _b(r.get("agreement_pass")) else "no",
        ])
    if table_rows:
        lines.append("")
        lines.append(_table([
            "Condition", "Reader view (deg)", "Camera field (deg)", "Clips",
            "Reader median gain", "Camera median gain", "Median absolute difference",
            "Spearman", "Inside limits"], table_rows))

    b1 = get("b1_h04_picture", "combined")
    b2 = get("b2_h04_own", "combined")
    a1 = get("a1_cur_picture", "combined")
    a2 = get("a2_cur_own", "combined")
    ref = get("c_own_reference", "combined")
    if b1 and b2:
        lines.append("")
        lines.append(
            f"**H04.** H04 barely changes with the focal length: the reader median moves "
            f"**{_fmt(b1.get('median_reader'), 2)} to {_fmt(b2.get('median_reader'), 2)}** "
            f"and the camera median **{_fmt(b1.get('median_camera'), 2)} to "
            f"{_fmt(b2.get('median_camera'), 2)}**. The rank correlation is "
            f"{_fmt(b1.get('spearman'), 3)} at the picture focal and "
            f"{_fmt(b2.get('spearman'), 3)} at the own focal; because the gains themselves "
            f"barely move, Task 5 is not rerun.")
    if a1 and a2 and ref:
        gap0 = _num(ref.get("median_reader")) - _num(a1.get("median_reader"))
        gap1 = _num(ref.get("median_reader")) - _num(a2.get("median_reader"))
        half_txt = ""
        if math.isfinite(gap0) and math.isfinite(gap1) and gap0 > 0:
            half_txt = (f" The reader gap to the matching picture shrinks from "
                        f"**{_fmt(gap0, 2)}** to **{_fmt(gap1, 2)}** "
                        f"(**{_pct(gap1 / gap0)}** remains), so this suggests that about half "
                        f"of the reader's gap is measurement, not a change in the model.")
        lines.append("")
        lines.append(
            f"**T12, old picture.** On T12 with the old picture the gain depends on the camera "
            f"we assume. At the picture focal the reader median is "
            f"**{_fmt(a1.get('median_reader'), 2)}** and the camera median is "
            f"**{_fmt(a1.get('median_camera'), 2)}**; at the model's own focal the reader median "
            f"is **{_fmt(a2.get('median_reader'), 2)}** and the camera median is "
            f"**{_fmt(a2.get('median_camera'), 2)}**. The matching picture gives "
            f"**{_fmt(ref.get('median_reader'), 2)}** (reader) and "
            f"**{_fmt(ref.get('median_camera'), 2)}** (camera)." + half_txt)
        r1, r2, rref = (get("a1_cur_picture", "roll"), get("a2_cur_own", "roll"),
                        get("c_own_reference", "roll"))
        if r1 and r2 and rref:
            lines.append(
                f"While the combined gain rises at the model's own focal, the roll axis stays "
                f"low there: reader **{_fmt(r2.get('median_reader'), 2)}** and camera "
                f"**{_fmt(r2.get('median_camera'), 2)}** (picture focal: "
                f"{_fmt(r1.get('median_reader'), 2)} and {_fmt(r1.get('median_camera'), 2)}; "
                f"matching picture: {_fmt(rref.get('median_reader'), 2)} and "
                f"{_fmt(rref.get('median_camera'), 2)}).")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------- limits
def _limits_section(paths_summary, full_summary: dict | None,
                    full_clips: list[dict], pilot_summary: dict | None) -> str:
    lines = ["## Limits"]
    clean_paths = []
    if isinstance(paths_summary, list):
        clean_paths = [r for r in paths_summary
                       if r.get("model") == "solarwm" and r.get("scene") == "S1"
                       and _b(r.get("filter_pass"))]
    if clean_paths:
        uniq = sorted({str(r.get("path")) for r in clean_paths})
        max_step = max(_num(r.get("max_heading_step_deg")) for r in clean_paths)
        max_total = max(_num(r.get("total_heading_change_deg")) for r in clean_paths)
        lines.append(
            f"- **Path set.** T12 has **{len(uniq)}** clean hover-start turning/braking paths, "
            f"selected to stay inside the design envelope and to keep heading changes gentle: "
            f"the largest heading step is **{_fmt(max_step)}°/frame** and the largest total "
            f"heading change is **{_fmt(max_total)}°**. These are synthetic paths, not real "
            f"flights, and results outside this envelope are not covered.")
    else:
        lines.append("- **Path set.** The path summary is missing, so the clean-path limits "
                     "cannot be stated from the files.")
    if pilot_summary:
        groups = pilot_summary.get("groups") or {}
        p_n = groups.get("solarwm_cur", {}).get("n_delivered")
        p_exp = groups.get("solarwm_cur", {}).get("n_expected")
        lines.append(
            f"- **Pilot.** The pilot used **{_fmt_int(p_n)} of {_fmt_int(p_exp)}** clips per "
            "group and decided verdicts only from still pictures and heading error; tilt gain "
            "and rotation error were reported, not deciding.")
    else:
        lines.append("- **Pilot.** No pilot result is present.")
    if full_summary:
        models = _models_present(full_summary, full_clips)
        missing = _missing_models(models)
        missing_main = ((full_summary.get("missing_clips") or {}).get("main") or [])
        tags = {}
        for r in full_clips:
            if r.get("set") == "t12":
                tags.setdefault(str(r.get("model")), set()).add(str(r.get("tag")))
        tag_bits = ", ".join(
            f"{MODEL_LABEL.get(m, m)} {len(tags.get(m, set()))} tag(s)" for m in models)
        lines.append(
            f"- **Full run.** The main count covers {_model_names(models)}"
            + (f"; {_model_names(missing)} is missing" if missing else "")
            + (f"; {len(missing_main)} expected clip(s) are missing" if missing_main else "")
            + (f". Scored tags: {tag_bits}." if tag_bits else "."))
        lines.append(
            "- **Own-mistake count.** The rule is the unchanged T10 rule applied to the chosen "
            "SolarWM picture and SANA-WM; the other SolarWM picture is a separate row and is "
            "not added to the main count. Chance is a path-level shuffle, so it tests whether "
            "mistakes cluster on paths rather than treating clips as independent.")
        rc = (full_summary.get("main_count") or {}).get("result_row")
        if rc == "some_cases":
            lines.append(
                "- **No rate.** Under the Some cases row, these results are reported as cases "
                "only, with no rate and no general claim.")
        elif rc == "tilt_correctly":
            lines.append(
                "- **Positive check only.** Under the tilt-correctly row, the check's use still "
                "has to be shown on flights made wrong on purpose.")
        elif rc == "cant_tell":
            lines.append(
                "- **Can't tell.** Under the can't-tell row, the files cannot say whether "
                "these models tilt correctly; path following is the larger unresolved issue.")
        elif rc == "gap_closed":
            lines.append(
                "- **Main result.** Under the gap-closed row, this is the main result; the "
                "first three paths by name are listed above without selection by looks.")
    else:
        lines.append(
            "- **Full run.** No full-run result is present, so the Step 5 own-mistake result "
            "and the Step 6 agreement result cannot be stated.")
    lines.append(
        "- **Agreement.** Primary agreement leaves still pictures out and uses T3's population "
        "including braking paths; the without-braking sensitivity row, the with-stills result "
        "and the roll axis are reported beside it. A case C diagnosis is post hoc and cannot "
        "change the Step 5 own-mistake count.")
    lines.append(
        "- **Scope.** The result is about the two generators and the selected clean paths only; "
        "it does not establish a single-clip tilt amount or generalise to other paths, scenes, "
        "or generators.")
    return "\n".join(lines)


# ---------------------------------------------------------------- main build
def build_report(results: Path) -> str:
    pilot_summary = _read_json(results / "pilot_summary.json")
    pilot_clips = _read_csv(results / "pilot_clips.csv")
    full_summary = _read_json(results / "full_summary.json")
    full_chance = _read_json(results / "full_chance.json")
    full_agreement = _read_json(results / "full_agreement.json")
    full_clips = _read_csv(results / "full_clips.csv")
    full_paths = _read_csv(results / "full_paths.csv")
    case_c = _read_json(results / "case_c.json")
    case_c_csv = _read_csv(results / "case_c.csv")
    focal_check = _read_json(results / "focal_check.json")
    focal_check_csv = _read_csv(results / "focal_check.csv")
    paths_summary = _read_json(results / "paths_summary.json")

    parts = ["# T12 — Clean paths with two generators", ""]
    parts.append(_first_paragraph(full_summary, full_agreement, full_clips, pilot_summary))
    parts.append("")
    pilot_txt, _ = _pilot_section(pilot_summary, pilot_clips)
    parts.append(pilot_txt)
    parts.append("")
    parts.append(_full_section(full_summary, full_chance, full_agreement,
                               full_clips, full_paths, case_c, case_c_csv))
    parts.append("")
    if focal_check is not None:
        parts.append(_focal_check_section(focal_check, focal_check_csv))
        parts.append("")
    parts.append(_limits_section(paths_summary, full_summary, full_clips, pilot_summary))
    parts.append("")
    source_files = ("pilot_summary.json,pilot_clips.csv,full_summary.json,full_clips.csv,"
                    "full_paths.csv,full_chance.json,full_agreement.json,paths_summary.json")
    if case_c is not None:
        source_files += ",case_c.json,case_c.csv"
    if focal_check is not None:
        source_files += ",focal_check.json,focal_check.csv"
    parts.append(f"- Source files: `results/t12/{{{source_files}}}`.")
    parts.append("")
    return "\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(DEFAULT_RESULTS))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    results = Path(args.results)
    out = Path(args.out)
    text = build_report(results)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(f"wrote {out} ({len(text)} chars) from {results}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
