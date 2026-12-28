# Errata: tilt statements superseded by the signal-weighted gain

Written 25 December 2026 during paper preparation. The older reports are left unchanged; this
file records which statements no longer hold and gives their replacements. The corrected
25-path scores are in `results/x01/tilt_gain.csv`, made by
`experiments/t01_score_tilt_gain.py . x01 results/x01/depicted results/x01/tilt_gain.csv`;
the R2 recount uses that file together with `results/r/r2_clips.csv`. ANWM is not in the
corrected CSV, by design. The T01 numbers are computed from `results/t01/tilt_gain.csv` (see
`reports/T2_tilt_gain_hover_start.md`).

The cause is the older score in X1, Q4 and R2, which averaged the pitch and roll slopes equally.
That average is unstable when one axis barely moves and produced a false "no tilt response"
result. The signal-weighted tilt gain is
`sum_axes cov(required, shown) / sum_axes var(required)`, with each axis weighted by its
required variance and its own intercept removed.

## 1. X1: SANA-WM −0.28 and SolarWM −0.09

Quote (`reports/X1_generator_breadth.md:15-18`):

> On the tilt gain the three sit within about 0.3 of zero — SolarWM -0.09 (9
> testable in-envelope paths, null 0.00), SANA-WM -0.28 (8, null 0.50), ANWM +0.01 (8, null 1.53) —
> so the campaign's honest output is a **null-shaped gain plus a working harness**, not a
> demonstration that a generator follows the path.

Corrected (`results/x01/tilt_gain.csv`, eligible and in-envelope clips):

- SANA-WM: **0.76 [0.66, 0.83]** (8 clips, 7 paths), not −0.28.
- SolarWM-5B: **0.27** at seed 42 alone (9 clips, 8 paths), not −0.09; with the second seed
  (tag `d43`) included, **0.20 [0.05, 0.57]** (11 clips, 8 paths).
- ANWM is not in that CSV, by design, and remains not a measurement: its stored clips are black
  frames (see R2 and `reports/T1_generator_scaleup.md`), so +0.01 is arithmetic on black images.

## 2. R2: 16 of 19 accepted clips rejected by tilt

Quote (`reports/R2_generated_pass_fail.md:11-15`):

> The trajectory-adherence baseline **accepts 19 of the 21 measurable SolarWM/SANA clips, and 16 of
> those 19 have a tilt gain outside the pre-declared acceptance band [0.5, 1.5]** (median gains
> −0.09 and −0.28 against the 1 that a path-following generator would need); in no clip does the
> baseline reject a clip that the tilt criterion accepts, so the direction of disagreement is
> one-way.

Recount from `results/x01/tilt_gain.csv` joined to `results/r/r2_clips.csv` on model and
`clip_id`: R2's measurable SolarWM/SANA clips are the 21 with `testable == true` (SANA-WM 10,
SolarWM-5B 11). The trajectory baseline's like-for-like acceptance is `B1_pass`: 19 of those 21
accepted (SANA-WM 9, SolarWM-5B 10); `B1_pass_published` accepts all 21 and is not the 19. The
corrected gains are joined using SANA-WM tag `full` (seed 42) and SolarWM-5B tag `d42` (seed 42,
draw 42); `d43` is not in `results/r/r2_clips.csv`. Of the 19 accepted clips, **8 of 19** have a
corrected gain outside [0.5, 1.5], not 16 of 19:

- SANA-WM, 1: `arc_20__S2`.
- SolarWM-5B, 7: `arc_15__S1`, `arc_20__S1`, `arc_25__S1`, `climb_turn_20__S1`,
  `climb_turn_30__S1`, `real_uzh_of1__S1`, `slalom_25_fast__S1`.

The medians −0.09 and −0.28 quoted in the same sentence are also superseded (item 1).

## 3. Q4: no generator distinguishable from its own null

Quote (`reports/Q4_anwm_null.md:111-113`):

> 2. **The generator table on the existing clips is a harness result, not an ordering.** No
>    generator's gain is distinguishable from its own same-estimator null, and Q3 says the design
>    resolves only changes of about 0.20 with 20 path clusters.

Corrected (`results/x01/tilt_gain.csv`): on the same 25-path clips SANA-WM is **0.76 [0.66, 0.83]**
(8 clips, 7 paths) and SolarWM-5B is **0.27** at seed 42 (9 clips, 8 paths), or **0.20 [0.05, 0.57]**
with the second seed `d43` included (11 clips, 8 paths). The statement that both generators
coincide with their own null no longer holds. On the T01 160-clip set both models' roll-only
intervals are above zero and above their mismatched-path nulls (SANA-WM 0.57 [0.45, 0.65]
against −0.02; SolarWM-5B 0.41 [0.30, 0.57] against −0.06), so under `docs/scoring_rule_t01.md`
both **respond to the path**; SolarWM-5B **under-tilts** and SANA-WM's amount is **unclear**.
ANWM remains outside this statement because its clips are black.

## 4. X01: two SolarWM paths also had a false heading jump

`results/x01/paths.npz` holds the same fault as the T01 set, in its two real-flight paths for
SolarWM. Between frames 0 and 1 the commanded heading jumps by **135.09 degrees** on `real_uzh_of1`
and by **147.33 degrees** on `real_uzh_of3`. The first velocity is almost zero, so its direction is
noise. The two clips made from these paths followed a faulty command and must not be read as
model mistakes. The new option `hold_heading` in `experiments/x01_common_paths.py` prevents this.
It is off by default, so the old sets still rebuild exactly as they were generated.

## 5. F01 to F06: dropped video frames were read as evenly spaced

The UZH frames are not evenly spaced in time. In tonight's windows 8 to 29 of 80 steps are 133 ms instead of 66 ms,
because the recording dropped frames. `experiments/f01_stage0.py` (line 221) and `src/pathrec/pathverdict.py` (lines 257 and 314) use the
median time step for every frame, and F02, F05 and F06 pass `1/fps`. So the speed of a recovered path jumps by a factor of 2 at each gap.
This may explain part of the November result ("the path is the weak part"). How much was not measured. With real frame times the path from DPVO is good enough on
25 new windows (`reports/T14_video_only.md`). The F reports are not changed.

## 6. T13: one of the 21 correct flights of the second seed hardly moves

SolarWM path `s7`, seed 43, was counted as a correct flight. Its scene hardly moves (median frame change 0.71), and the still rule of night 3 missed it.
By the new rule (median frame change below 1.0) it is a "path not followed" clip. The second seed of night 3 then has 20 correct flights, and last night's check rejects 7 of 20
instead of 8 of 21. The main test of night 3 (36 flights, 6 rejected) does not change. `reports/T13_test_seed43.md` is left as it was reported.
