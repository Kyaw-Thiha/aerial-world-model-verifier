# Errata: tilt statements superseded by the signal-weighted gain

Written 25 December 2026 during paper preparation. The older reports are left unchanged; this
file records which statements no longer hold and gives their replacements. Unless noted, the
corrected values are **as given in the handoff, corrected score** (`HANDOFF_cleanup_and_paper.md`
section 2.0); the T01 numbers are computed from `results/t01/tilt_gain.csv` (see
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

Corrected (25-path set, as given in the handoff, corrected score):

- SolarWM-5B: **0.27** (8 paths), not −0.09.
- SANA-WM: **0.76** (7 paths), not −0.28.
- ANWM remains not a measurement: its stored clips are black frames (see R2 and
  `reports/T1_generator_scaleup.md`), so +0.01 is arithmetic on black images.

## 2. R2: 16 of 19 accepted clips rejected by tilt

Quote (`reports/R2_generated_pass_fail.md:11-15`):

> The trajectory-adherence baseline **accepts 19 of the 21 measurable SolarWM/SANA clips, and 16 of
> those 19 have a tilt gain outside the pre-declared acceptance band [0.5, 1.5]** (median gains
> −0.09 and −0.28 against the 1 that a path-following generator would need); in no clip does the
> baseline reject a clip that the tilt criterion accepts, so the direction of disagreement is
> one-way.

Corrected (as given in the handoff, corrected score): **8 of 19** accepted SolarWM/SANA clips
have a corrected tilt gain outside [0.5, 1.5], not 16 of 19. The medians −0.09 and −0.28 quoted
in the same sentence are also superseded (item 1).

## 3. Q4: no generator distinguishable from its own null

Quote (`reports/Q4_anwm_null.md:111-113`):

> 2. **The generator table on the existing clips is a harness result, not an ordering.** No
>    generator's gain is distinguishable from its own same-estimator null, and Q3 says the design
>    resolves only changes of about 0.20 with 20 path clusters.

Corrected: on the same 25-path clips, the corrected gains are **0.76 for SANA-WM (7 paths) and
0.27 for SolarWM (8 paths)** (as given in the handoff, corrected score), so the statement that
both generators coincide with their own null no longer holds. On the T01 160-clip set both
models' roll-only intervals are above zero and above their mismatched-path nulls (SANA-WM 0.57
[0.45, 0.65] against −0.02; SolarWM 0.41 [0.30, 0.57] against −0.06), so under
`docs/scoring_rule_t01.md` both **respond to the path**; SolarWM **under-tilts** and SANA-WM's
amount is **unclear**. ANWM remains outside this statement because its clips are black.
