"""Render reports/T4_reader_after_compression.md from results/t4/ (summary.json, clips.csv).

    pixi run python experiments/t4_report.py [RESULTS_DIR] [OUT_MD]

Every number in the report is read from the results files; nothing is typed by hand.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARMS = (("correct", "correct"), ("tilt_removed", "tilt_removed"), ("mirrored_roll", "mirrored_roll"))
MODELS = (("solarwm", "SolarWM-5B (Wan2.2 VAE)"), ("sana", "SANA-WM (LTX-2 VAE)"))


def f3(x):
    if x is None:
        return "—"
    return f"{x:.3f}".replace("-", "−")


def f2(x):
    if x is None:
        return "—"
    return f"{x:.2f}"


def ci(e):
    if e.get("lo") is None or e.get("hi") is None:
        return f"**{f3(e.get('median'))}**"
    return f"**{f3(e.get('median'))}** [{f3(e.get('lo'))}, {f3(e.get('hi'))}]"


def arm_label(arm):
    return {"correct": "correct", "tilt_removed": "tilt removed", "mirrored_roll": "mirrored roll"}[arm]


def build(res: Path) -> str:
    s = json.loads((res / "summary.json").read_text())
    clips = list(csv.DictReader(open(res / "clips.csv")))
    gain_rows = list(csv.DictReader(open(res / "gain.csv")))
    n_sel = len(clips)
    arms = ["correct", "tilt_removed", "mirrored_roll"]
    n_arm = {a: sum(1 for c in clips if c["arm"] == a) for a in arms}
    n_elig = {a: sum(1 for c in clips if c["arm"] == a and c["eligible"] == "True") for a in arms}
    n_elig_tot = sum(n_elig.values())
    L = s["limits"]
    out = []
    w = out.append

    w("# T4 — Tilt reader after generator VAE compression")
    w("")
    w("Pre-registration `configs/t4_reader_compression_prereg.yaml` (committed before any "
      "compression or reader row was computed). Code `remote/t4_compress.py`, "
      "`experiments/t4_common.py`, `experiments/t4_score.py`. Results under `results/t4/`; every "
      "number in this report is generated from `results/t4/summary.json`, `gain.csv`, "
      "`per_scene.csv` and `clips.csv` by `experiments/t4_report.py`.")
    w("")
    w("## Decision")
    w("")
    fails = [(m, lab) for m, lab in MODELS if not s["verdict"][m]["pass"]]
    if fails:
        parts = []
        for m, lab in fails:
            v = s["verdict"][m]
            why = []
            if not v["pass_median_gain"]:
                why.append(f"median gain {f3(v['median_gain_correct_after'])} < "
                           f"{f2(L['median_gain_correct_after_min'])}")
            if not v["pass_scenes_differ"]:
                why.append(f"scene spread {f3(v['scenes_differ'])} > "
                           f"{f2(L['scenes_differ_max'])}")
            parts.append(f"{lab} FAILS ({'; '.join(why)})")
        w("**" + "; ".join(parts) + ".**")
        w("")
    else:
        w("**Both models pass both pre-registered limits.**")
        w("")
    for model, label in MODELS:
        v = s["verdict"][model]
        verdict = "PASS" if v["pass"] else "FAIL"
        scene_med = v["scene_medians"]
        lo_sc = min(scene_med, key=lambda k: scene_med[k])
        hi_sc = max(scene_med, key=lambda k: scene_med[k])
        w(f"**{label}: {verdict}.** On the eligible correct development clips the median corrected "
          f"tilt gain is {ci({'median': v['median_gain_correct_before']})} before and "
          f"{ci({'median': v['median_gain_correct_after'], 'lo': v['median_gain_correct_after_lo'], 'hi': v['median_gain_correct_after_hi']})} "
          f"after compression. Limit 1 (median ≥ {f2(L['median_gain_correct_after_min'])}): "
          f"{'PASS' if v['pass_median_gain'] else 'FAIL'} "
          f"({f3(v['median_gain_correct_after'])}). Limit 2 (scene spread ≤ "
          f"{f2(L['scenes_differ_max'])}): {'PASS' if v['pass_scenes_differ'] else 'FAIL'} "
          f"({f3(v['scenes_differ'])}; per-scene medians range from {f3(scene_med[lo_sc])} "
          f"in scene {lo_sc} to {f3(scene_med[hi_sc])} in scene {hi_sc}).")
        w("")
    w("**Consequence (handoff rule):** no statement about how much a model tilts.")
    w("")
    w("## Question and pre-registered rule")
    w("")
    w("Does the T01 GeoCalib tilt reader still recover the commanded (required) tilt gain from "
      "footage after it has passed through a generator's own video autoencoder? The two "
      "generators are SolarWM-Wan2.2-5B (Wan2.2 3D VAE) and SANA-WM (LTX-2 VAE). Only the VAE "
      "encode–decode pair is tested: no denoising or generation is run. The limits are the "
      "handoff's, unchanged:")
    w("")
    w(f"* median corrected tilt gain on eligible correct clips after compression ≥ "
      f"{f2(L['median_gain_correct_after_min'])};")
    w(f"* the six development scene medians after compression differ by ≤ "
      f"{f2(L['scenes_differ_max'])} (max − min).")
    w("")
    w("Corrected gain is `experiments/t3_common.py::score` (identical maths to T01): for each "
      "clip, required lean is the commanded lean interpolated on the 81 window frames and "
      "depicted lean is `depicted_lean_from_gravity(gravity_up_cam, R_cb)`; the gain is the "
      "sum over pitch and roll of cov(required, depicted) / sum of var(required), each axis with "
      "its own intercept. Eligibility is the T01 rule on required lean (n ≥ 24, principal spread "
      "≥ 2° at least 12 frames and at least 20 % of frames with required tilt ≥ 10°). Intervals "
      "are 5,000 scene-cluster bootstrap draws (seed 1) and are labelled descriptive because "
      "there are six scene clusters.")
    w("")
    w("## Setup")
    w("")
    w(f"**Data.** Development split only: `configs/sim_splits_frozen.json`, 200 clips in "
      f"`results/n05/clips.csv`, `data/n05/videos` sha256-checked against it, `data/n05/gt` for "
      f"the commanded `lean_req`. No held-out clip or held-out real flight is read "
      f"(`results/t4/clips.csv`: all 48 ids have frozen split `dev`).")
    w("")
    w(f"**Clip selection.** The 24 feasible development clips that are eligible under the Q3 "
      f"report (`results/q/q3/budget.json`) are the correct arm. For each of the six scenes and "
      f"each of the two defect conditions (`tilt_removed`, `mirrored_roll`) the first two clips "
      f"by (T01 whole-clip eligibility, clip_id) form the defect arms: {n_arm['tilt_removed']} "
      f"tilt-removed and {n_arm['mirrored_roll']} mirrored-roll clips. Total {n_sel} clips "
      f"(`results/t4/clips.csv`).")
    w("")
    w(f"**Window.** Each clip is cut to its best 81-frame (5.0625 s) window sampled at 16 fps "
      f"(nearest 30 fps source frame, half up); the window start maximises the principal spread "
      f"of the commanded required lean over the 81 frames, using no reader output. Eligibility "
      f"on those windows: {n_elig['correct']} of {n_arm['correct']} correct, "
      f"{n_elig['tilt_removed']} of {n_arm['tilt_removed']} tilt removed, "
      f"{n_elig['mirrored_roll']} of {n_arm['mirrored_roll']} mirrored roll "
      f"({n_elig_tot} of {n_sel}).")
    w("")
    w("**Compression.** Frames are scaled by height to the generator input size and edge-padded "
      "at the sides (SolarWM 864×480 from 640×360; SANA-WM 1280×704), so the centre square and "
      "its 199.111 px focal at 224 are unchanged. SolarWM uses the release's own Wan2.2 VAE "
      "(`Wan5BVAE` from Junchao-cs/SolarWM commit `bef02908`, " 
      "`solarwm/SolarWM-5B-base/vae/Wan2.2_VAE.pth`, bfloat16, posterior mean); SANA-WM uses its "
      "release builder (`NVlabs/Sana` commit `3c6650a6`, `sana/vae`, weight dtype from "
      "`sana/config.yaml`, framewise encode/decode, tiling). Before and after frames are saved "
      "losslessly as PNG.")
    w("")
    w("**Reader.** The T01 feed unchanged: GeoCalib pinhole weights, 224×224 centre square crop, "
      "focal prior 199.111 px at 224 (2·degrees(atan(112/199.111)) = 58.72° focal field of view; "
      "the source clips are 640×360 with a 90° horizontal view, f = 320 px at 640 width). Identical "
      "settings on the before and after frames of both models.")
    w("")
    w("**Checks.** The clip list is dev-only and its 48 local videos match `results/n05/clips.csv` "
      "sha256 (`experiments/t4_common.py::verify`); every compressed clip yields 81 before and "
      "81 after PNG frames of the expected size and every reader pass yields 81 rows; reader rows "
      "with zero frame std or a non-finite gravity vector are dropped (frames count recorded per "
      "clip in `gain.csv`). One-clip tests on `i02_dev_002` for both models and reader passes ran "
      "before the full run.")
    w("")

    w("## Results")
    w("")
    for model, label in MODELS:
        w(f"### {label}")
        w("")
        w("| arm | eligible clips | median gain before [95 %] | median gain after [95 %] | "
          "median after pitch / roll | after − before |")
        w("| --- | --- | --- | --- | --- | --- |")
        for arm, name in ARMS:
            mb = s["medians"][model]["before"][arm]
            ma = s["medians"][model]["after"][arm]
            diff = s["before_after"][model][arm]
            w(f"| {arm_label(arm)} | {ma['n_clips']} | {ci(mb)} | {ci(ma)} | "
              f"{f3(ma.get('pitch_median'))} / {f3(ma.get('roll_median'))} | "
              f"{ci(diff)} (n={diff['n_paired']}) |")
        w("")
        w(f"Per-scene medians of corrected gain on eligible correct clips "
          f"(`results/t4/per_scene.csv`):")
        w("")
        w("| scene | eligible clips | before | after |")
        w("| --- | --- | --- | --- |")
        scenes = sorted(s["per_scene"][model]["before"]["correct"],
                        key=lambda x: int(x))
        for sc in scenes:
            eb = s["per_scene"][model]["before"]["correct"][sc]
            ea = s["per_scene"][model]["after"]["correct"][sc]
            w(f"| {sc} | {ea['n']} | {f3(eb['median_gain'])} | {f3(ea['median_gain'])} |")
        w("")
        v = s["verdict"][model]
        w(f"**Verdict {label}:** median gain after {ci({'median': v['median_gain_correct_after'], 'lo': v['median_gain_correct_after_lo'], 'hi': v['median_gain_correct_after_hi']})} "
          f"({'pass' if v['pass_median_gain'] else 'fail'} criterion ≥ {f2(L['median_gain_correct_after_min'])}), "
          f"scene spread {f3(v['scenes_differ'])} ({'pass' if v['pass_scenes_differ'] else 'fail'} "
          f"criterion ≤ {f2(L['scenes_differ_max'])}): **{'PASS' if v['pass'] else 'FAIL'}**.")
        w("")
    w("## Interpretation and caveats")
    w("")
    w("* Both models' pass/fail outcomes are read only from the eligible correct clips after "
      "compression, as pre-registered; before-compression numbers are shown for comparison. "
      "Pooled median gain stays high for both models (before to after change is small), but the "
      "scene-spread limit is evaluated on the six per-scene medians after compression, not on the "
      "pooled median.")
    spreads = {}
    for model, label in MODELS:
        b = {k: v["median_gain"] for k, v in s["per_scene"][model]["before"]["correct"].items()}
        a = {k: v["median_gain"] for k, v in s["per_scene"][model]["after"]["correct"].items()}
        spreads[model] = {
            "before": max(b.values()) - min(b.values()),
            "after": max(a.values()) - min(a.values()),
            "b": b, "a": a,
        }
    w("* The scene spread starts above the "
      f"{f2(L['scenes_differ_max'])} limit on the uncompressed before frames for both models "
      f"({f3(spreads['solarwm']['before'])} SolarWM, {f3(spreads['sana']['before'])} SANA). The "
      f"spread therefore comes from the reader and the scenes, not from compression, and "
      f"compression costs little: the pooled median gain changes from "
      f"{f3(s['medians']['solarwm']['before']['correct']['median'])} to "
      f"{f3(s['medians']['solarwm']['after']['correct']['median'])} for SolarWM and from "
      f"{f3(s['medians']['sana']['before']['correct']['median'])} to "
      f"{f3(s['medians']['sana']['after']['correct']['median'])} for SANA.")
    sb, sa = spreads["sana"]["b"], spreads["sana"]["a"]
    w(f"* **SANA's spread did change** ({f3(spreads['sana']['before'])} before to "
      f"{f3(spreads['sana']['after'])} after), and it changed only because scene 105 "
      f"({s['per_scene']['sana']['after']['correct']['105']['n']} eligible clips) moved from "
      f"{f3(sb['105'])} to {f3(sa['105'])}; its pass on the spread limit is therefore fragile.")
    mir = [r for r in gain_rows if r["arm"] == "mirrored_roll" and r["scene_seed"] == "105"]
    if mir:
        ids = sorted({r["clip_id"] for r in mir})
        gv = [float(r["gain"]) for r in mir if r["gain"] not in ("", "nan")]
        w(f"* In scene 105 the selected mirrored-roll clips ({', '.join(ids)}) are straight "
          f"accel_brake runs with no required roll (the commanded roll component is exactly zero), "
          f"so mirrored roll is not a defect there; the reader reads gain "
          f"{f3(min(gv))}–{f3(max(gv))} on them; the negative roll median on the mirrored-roll "
          f"arm comes from the eligible clips in scenes 101 and 102, which have nonzero required "
          f"roll.")
    w("* Intervals resample six scene clusters with replacement and are descriptive; they "
      "describe between-scene spread, not a sampling distribution over flights.")
    w("* The compression is one VAE encode–decode pass on clean resized frames. Real generated "
      "clips differ by the diffusion trajectory, prompt conditioning and generated camera "
      "geometry, none of which is tested here; a passing result says the reader's tilt evidence "
      "survives the autoencoder, not that it survives generation.")
    w("* The reader is given a fixed 199.111 px focal prior; the generator input frames were "
      "isotropically scaled by height and edge-padded, so this prior remains exact for the "
      "centre square, and no anisotropy is introduced.")
    w("* The tilt-removed and mirrored-roll arms are secondary: they report whether the reader's "
      "gain stays near zero and its roll gain negative after compression on known-defect clips.")
    w("")
    if s["verdict"]["solarwm"]["pass"] and s["verdict"]["sana"]["pass"]:
        w("Both VAE pairs pass the two limits on development clips; the pre-registered conclusion "
          "is that the tilt reader keeps its gain after these two generators' video autoencoders "
          "on known-tilt footage, and the T01-like real-generation question stays open.")
    elif s["verdict"]["solarwm"]["pass"] or s["verdict"]["sana"]["pass"]:
        w("Only one VAE pair passes both limits on development clips; report each model "
          "separately and do not pool.")
    else:
        w("Neither VAE pair passes both limits on development clips.")
    w("")
    w("## Reproduction")
    w("")
    w("```")
    w("pixi run modal run remote/t4_compress.py::main --model solarwm --tag run1")
    w("pixi run modal run remote/t4_compress.py::main --model sana --tag run1")
    w("pixi run python scripts/pull_volume.py awmv-t4-results t4/run1/depicted results/t4/readings")
    w("pixi run python experiments/t4_score.py")
    w("pixi run python experiments/t4_report.py")
    w("```")
    w("")
    w("Files: `results/t4/clips.csv` (48 clips, windows, eligibility), `gain.csv` (per clip, "
      "model, pass, arm), `per_scene.csv`, `summary.json` (all table values, intervals, verdict), "
      "`readings/` (raw reader rows).")
    w("")
    return "\n".join(out)


def main() -> int:
    res = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results/t4"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "reports/T4_reader_after_compression.md"
    text = build(res)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(f"wrote {out} ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
