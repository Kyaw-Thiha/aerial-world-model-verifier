# R2 — Do the generators pass the baselines while failing the tilt check?

Track R, 2026-11-29. Branch `track-r-baselines`. Pre-registration
`configs/r01_baselines_prereg.yaml` (`dc791e68…`) §`r2_acceptance`; results
`results/r/r2_clips.csv`, `results/r/r2_table.csv`, `results/r/r2_summary.json`. Code
`experiments/r04_tables.py`. The tilt gains are read from `results/x01/score.json` (X1's frozen
statistic); nothing here recomputes them.

## Decision

The trajectory-adherence baseline **accepts 19 of the 21 measurable SolarWM/SANA clips, and 16 of
those 19 have a tilt gain outside the pre-declared acceptance band [0.5, 1.5]** (median gains
−0.09 and −0.28 against the 1 that a path-following generator would need); in no clip does the
baseline reject a clip that the tilt criterion accepts, so the direction of disagreement is
one-way. The visual-quality rules do not repair this — MUSIQ accepts 11/11 SolarWM and 10/10
SANA clips while the gains stay out of band. ANWM cannot be judged: its stored clips are black
frames (defect note below), so its 8 "near-zero gains" and its pass columns are arithmetic on
black images and are not a measurement of ANWM's dynamics.

## Question

Do the "pass/fail" answers of the published baselines agree with Check A on the same generated
clips? Specifically, is there a population of clips that a baseline accepts and whose tilt gain
says the generator ignores or attenuates the path?

## Setup

* **Clips**: the X01 common path set, three generators — SolarWM-5B draw 42 (26 clips), SANA-WM
  (24), ANWM (26) — at their native frame grids. Scene-swapped variants (`__S2`) share the path
  and are separate clips. Draw 43 is excluded (it duplicates 8 of draw 42's clip ids and has no
  gain rows in `score.json`).
* **Tilt gain**: X01's two-parameter per-axis slope of depicted on required lean, in-envelope
  paths only. Acceptance band declared in the pre-registration: **in band** = gain ∈ [0.5, 1.5];
  **near zero** = |gain| < 0.2; **out of band** = measured but neither. Clips with no measurable
  gain (no excitation or no signal window) are excluded and counted.
* **B1 acceptance**: the baseline's own deployed rule, calibrated on the real feasible flights —
  a clip is accepted when its `1 − AUC@30` is no worse than the 10th percentile of the real
  feasible clips' translation-channel `1 − AUC@30` (0.29). The real flights support the
  translation channel only, so the like-for-like rule uses the generated clips'
  translation-only AUC@30, and the published `min(RRA, RTA)` AUC@30 is tabulated beside it.
* **B3 acceptance**: MUSIQ ≥ the 5th percentile of the real feasible TII clips (58.0); LPIPS
  adjacent ≤ the 95th percentile (0.63).
* **Estimator**: DPVO on every generated clip (Track A/N's build, 90 deg assumed FOV), Modal app
  `awmv-r-dpvo`; poses on `awmv-r-data:/r/poses/gen2`.

## Results

### Per generator (confirmatory for the rule, descriptive for the intervals)

| generator | clips | meas. gain | median gain | in band | near zero | out of band | B1 accepted (like-for-like) | B1 accepted (published) | MUSIQ accepted | LPIPS-t accepted |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SolarWM-5B (d42) | 26 | 11 | −0.09 | 2/11 | 2/11 | 7/11 | 10/11 | 11/11 | 11/11 | 10/11 |
| SANA-WM | 24 | 10 | −0.28 | 1/10 | 0/10 | 9/10 | 9/10 | 10/10 | 10/10 | 10/10 |
| ANWM | 26 | 8 | +0.01 | 0/8 | 8/8 | 0/8 | 6/8 **(blank frames)** | 7/8 **(blank frames)** | 0/8 | 8/8 |

### The pre-registered contingency table

| generator | baseline | pass baseline & fail tilt | fail baseline & fail tilt | pass both | fail baseline & pass tilt | n |
| --- | --- | --- | --- | --- | --- | --- |
| SolarWM-5B | B1 pose adherence | **1** near-zero | 1 near-zero | 2 | 0 | 11 |
| SANA-WM | B1 pose adherence | 0 | 0 | 1 | 0 | 10 |
| ANWM (blank) | B1 pose adherence | 6 | 2 | 0 | 0 | 8 |
| SolarWM-5B | B1 published AUC@30 | **2** near-zero | 0 | 2 | 0 | 11 |
| SANA-WM | B1 published AUC@30 | 0 | 0 | 1 | 0 | 10 |
| ANWM (blank) | B1 published AUC@30 | 7 | 1 | 0 | 0 | 8 |
| SolarWM-5B | B3 MUSIQ | 2 | 0 | 2 | 0 | 11 |
| SANA-WM | B3 MUSIQ | 0 | 0 | 1 | 0 | 10 |
| ANWM (blank) | B3 MUSIQ | 0 | 8 | 0 | 0 | 8 |
| SolarWM-5B | B3 LPIPS adjacent | 2 | 0 | 1 | 1 | 11 |
| SANA-WM | B3 LPIPS adjacent | 0 | 0 | 1 | 0 | 10 |
| ANWM (blank) | B3 LPIPS adjacent | 8 | 0 | 0 | 0 | 8 |

The table counts only clips that are in band or near zero; "out of band" clips (7 + 9) appear in
the per-generator table and in the decision's 16/19 but not in this contingency, because the
pre-registration defined the tilt outcome by those two bands.

### The wider comparison the bands do not show

Counting *every* measurable clip rather than only the two bands: B1 accepts 19/21 SolarWM+SANA
clips, of which **16 have a gain outside [0.5, 1.5]**, 2 of them near zero. The tilt criterion
accepts 3/21. The one-way direction is exact: no clip is rejected by B1 and accepted by the gain
criterion.

### What the baselines report on the same clips

| generator | median 1 − AUC@30 (published) | median 1 − AUC@30 (translation) | median ATE / path | median rotation error | median MUSIQ | median LPIPS-t |
| --- | --- | --- | --- | --- | --- | --- |
| SolarWM-5B | 0.172 | 0.377 | 0.132 | 5.7 deg | 65.2 | 0.255 |
| SANA-WM | 0.142 | 0.420 | 0.105 | 5.8 deg | 61.0 | 0.373 |
| ANWM (blank) | 0.247 | 0.419 | 0.139 | 11.0 deg | 19.7 | 0.000 |

By the published metric these are ordinary trajectories (1 − AUC@30 of 0.14-0.25 against 0.0 for
a perfect path and the 0.29 acceptance line). By the tilt criterion all but three clips are
outside the band.

### Defect: the ANWM clips on the X01 volume are black

Every ANWM frame under `awmv-x-results:/x01/anwm/C/<clip>/frames/` is a 224×224 black PNG
(226 bytes on the volume, pixel mean 0, std 0). The frozen reader's own rows record
`frame_std = 0.0` on them. So:

* ANWM's tilt gain in X1 (+0.01, R² 0.05) is the reader's output on black images and **is not a
  measurement of ANWM's dynamics** — it should not be cited as "ANWM ignores the path" until the
  clips are regenerated;
* ANWM's pose-adherence and quality rows here are arithmetic on black images (MUSIQ 19.7,
  LPIPS-adjacent exactly 0.000) and are labelled not measurable;
* the DPVO run on those frames cost 0.01 USD for nothing.

This is an upstream Track-X data defect, logged in `docs/decisions.md` [R] and not repaired
here. SolarWM's and SANA-WM's frames are ordinary (313 KB per frame; reader `frame_std` 60-70),
so every non-ANWM number in this report stands.

## What it supports

1. **The two verdicts disagree in a specific direction**: accepted by the trajectory baseline,
   out of band by the tilt criterion — 16 of 19 accepted SolarWM/SANA clips — and never the
   reverse. A verifier that only compares trajectories will certify these generators.
2. **This is not a threshold artefact**: the near-zero band (|gain| < 0.2) and the acceptance
   band ([0.5, 1.5]) were fixed in the pre-registration, and the baselines' thresholds come from
   real flights, not from the generated clips.
3. **The estimator is not the excuse for SolarWM/SANA**: B1's DPVO tracks these clips well
   (rotation error 5.7-5.8 deg, the same order as N04's 3.5 deg on the H04 campaign), so the
   baseline is being *given* a fair measurement of a trajectory that is close to the command.

## What it does not show

1. **No intervals that deserve the name.** 8-11 path clusters per generator: every cell is
   descriptive. No claim is made that the generators differ from one another.
2. **ANWM is not evidence in either direction** (blank frames).
3. **The visual-quality columns test a different proposition** (appearance, not dynamics); R3
   reports whether quality rank-orders tilt fidelity.
4. **LingBot-World is absent** (X1 produced no clip); no row is invented for it.
5. **A generator that passes both** is not shown: 3/21 clips are in band, so the overlap is three
   clips, and the contingency has one "fail baseline & pass tilt" cell (SolarWM, LPIPS-adjacent).

## Caveats

* Gain denominators are 8-11 clips per generator because only in-envelope, excited paths are
  testable; the baselines score all 26/24/26.
* Draw 43 of SolarWM is excluded (clip-id collision with draw 42, no gain rows).
* The B1 acceptance line is the 10th percentile of the real *translation* channel, because the
  real flights support nothing else; the published `min(RRA,RTA)` column is reported beside it
  and gives one more accepted clip per generator.
* MUSIQ's acceptance line (58.0) is the 5th percentile of 82 real TII clips — a small,
  autonomous-and-piloted mixture; it is not a calibrated quality bar.
