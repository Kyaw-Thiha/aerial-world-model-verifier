# T12 — Clean paths with two generators

The Step 5 result-table row is **These models tilt correctly here**. The number that decided it is **0 own-mistake paths**, with **78.7%** follow-the-turn clips (**48 of 61**). Both SolarWM and SANA-WM are in the main count. Method agreement is case **B**.

## Pilot: clean paths and SolarWM's camera mismatch
The pilot used the hover-start clean paths and judged each group on still pictures and the median heading error of the turning pilot clips; tilt gain and rotation error were reported but did not decide any verdict.

| Group | Picture focal / px | Reader view | Delivered | Still pictures | Median heading error (deg) | Median heading slope | Verdict |
|---|---|---|---|---|---|---|---|
| SolarWM, current padded picture | 121.89° / 240 px | 90.00° | 8 / 8 | 0 | 10.44 | 0.52 | Pass |
| SolarWM, matching picture | 90.00° / 432 px | 58.11° | 8 / 8 | 1 | 1.48 | 1.02 | Pass |
| SANA-WM, current picture | 122.38° / 352 px | 90.00° | 8 / 8 | 0 | 4.54 | 0.79 | Pass |

SolarWM's current padded picture gives two camera-motion views — its picture focal and SolarWM's own focal — while the matching picture has one view, at SolarWM's own focal. The table shows both views for the current picture and the matching picture at the shared own focal.

| Camera-motion view | Current picture: median heading error (deg) | Current picture: median slope | Matching picture: median heading error (deg) / slope |
|---|---|---|---|
| 121.89° (current picture focal) | 10.44 | 0.52 | — (matching picture focal is the own focal) |
| 90.00° (SolarWM's own focal) | 2.49 | 0.79 | 1.48 / 1.02 |

At the current picture focal (121.89°), the current padded picture leaves a median heading error of **10.44°** and median slope **0.52**, while the matching picture at 90.00° leaves **1.48°** and median slope **1.02**. Rescoring the current picture's camera motion at SolarWM's own focal (90.00°) gives **2.49°** and slope **0.79**: the heading error falls. The matching picture still has the smaller heading error and its slope is closer to a direct proportional turn.

This is the camera mismatch in the padded current picture: the picture focal is not SolarWM's own focal, and the mismatch is visible in both the heading error and the slope; using the matching picture removes it.

The pilot marked **1** still picture: `accel_brake_18__S1` (SolarWM, matching picture, median frame change 0.391, 2.5% of frame pairs moving).
The preregistered choice for SolarWM was **the matching picture** (`solarwm_picture_choice = own`).

## Full run: own mistakes
**Result-table row: These models tilt correctly here.** Main count uses SolarWM, SANA-WM.

The union across the scored models has **0 own-mistake paths** from **0 path families**.
Paths with at least one own-mistake clip: **0**
No additional path has an own-mistake clip below the counting rule.

### Counts per model

| Model | Scored clips | Eligible non-still clips | Own-mistake clips | Counted paths | Counted families | Counted path names |
|---|---|---|---|---|---|---|
| SolarWM | 50 | 47 | 0 | 0 | 0 | none |
| SANA-WM | 25 | 25 | 0 | 0 | 0 | none |

Strict picture-focal-only count: **0 path(s)** from **0 path families**.
Strict count per model: SolarWM 0 path(s); SANA-WM 0 path(s).

The other SolarWM picture (SolarWM, current padded picture) is reported separately and is never added to the main count.

| Group | Scored clips | Eligible non-still clips | Own-mistake clips | Counted paths | Counted families | Strict picture-focal paths | Counted path names |
|---|---|---|---|---|---|---|---|
| SolarWM, current padded picture | 25 | 25 | 0 | 0 | 0 | 0 | none |

The measured gain for SolarWM in the old padded picture depends on the camera we assume: on these 25 clips the camera-motion median gain is **0.65** at 240 px / 121.89° and **0.92** at 432 px / 90.00°; the reader median is **0.56**. The old picture is therefore not evidence that the model tilts too little: the measured amount depends on the camera assumed.

### Funnel: clips passing each condition independently

| Model | Scored clips | Pass condition 1 (eligible and not still) | Pass condition 2 (heading) | Pass condition 3 (same-side misfit) | Pass condition 4 (both focal views) | Own-mistake clips |
|---|---|---|---|---|---|---|
| SolarWM | 50 | 47 | 35 | 5 | 5 | 0 |
| SANA-WM | 25 | 25 | 13 | 0 | n/a (25 clips) | 0 |

Conditions are tested independently, not in sequence. Own-mistake clips require all conditions and exclude the straight braking paths.

### Follows the turn

Across the scored main clips, **48 of 61** eligible non-still clips on turning paths meet condition 2 (**78.7%**); most clips follow the turn: **yes**. This is the number used when there are zero counted paths.
Per model: SolarWM: 35 of 40 (87.5%), most follow yes; SANA-WM: 13 of 21 (61.9%), most follow yes.

### Chance test

| Population | Test clips | Paths | Same-side observed | Same-side null mean | Same-side p | Both-outside observed | Both-outside p |
|---|---|---|---|---|---|---|---|
| Combined | 63 | 22 | 2 | 0.19 | 0.0048 | 2 | 0.0048 |
| SolarWM | 41 | 22 | 2 | 0.19 | 0.0048 | 2 | 0.0048 |
| SANA-WM | 22 | 22 | 0 | 0.00 | 1.0000 | 0 | 1.0000 |

5000 path-level shuffles, seed 1; camera-motion gain sides shuffled between base paths within each model, both models permuted in the same shuffle iteration.

### The clips behind the chance p

| Model | Tag | Clip | Reader gain | Camera gain | Heading slope | Heading error (deg) | Condition 2 | Own mistake |
|---|---|---|---|---|---|---|---|---|
| SolarWM | t12f_own_s43 | `fig8_10__S1` | 0.137 | 0.054 | 0.110 | 15.66 | no | no |
| SolarWM | t12f_own_s43 | `slalom_16__S1` | 0.027 | 0.006 | -0.036 | 13.50 | no | no |

The combined same-side chance p of **0.0048** (observed **2** same-side clip(s)) comes only from `fig8_10__S1` (t12f_own_s43), `slalom_16__S1` (t12f_own_s43).  All **2** fail condition 2 and none is an own mistake. Their heading slopes are 0.110, -0.036, near zero: the camera hardly moved, so both methods read near-zero tilt gain because there was almost no tilt to measure, not because the model tilted the wrong amount. They are failures to follow the turn, not tilt mistakes. The chance p therefore comes only from these follow failures and is not evidence of own mistakes.


## Method agreement
**Agreement case: B** (scored models: SolarWM, SANA-WM). Primary agreement leaves still pictures out; the table also reports the result with stills included and the roll axis separately, because the roll axis is what separates turning paths that share a forward tilt profile.

**Correction to the agreement population.** The first scored version of this agreement test left braking paths out of the common population (SANA-WM 22 clips, SolarWM 41 clips). T3's population includes braking paths; only still pictures are left out of the primary rows. The primary rows below use the corrected population (SolarWM: primary 47 clips, with stills 50, without braking 41; SANA-WM: primary 25 clips, with stills 25, without braking 22). The version without braking paths is kept as a sensitivity row. Braking paths remain excluded from the own-mistake count and from its chance test.

| Model | Population | Common clips | Reader median gain | Camera median gain | Median absolute difference | Spearman rank | Passed |
|---|---|---|---|---|---|---|---|
| SolarWM | Stills left out (primary) | 47 | 0.922 | 0.990 | 0.068 | 0.640 | yes |
| SolarWM | With stills included | 50 | 0.919 | 0.985 | 0.066 | 0.701 | yes |
| SolarWM | Without braking paths (sensitivity, stills left out) | 41 | 0.922 | 0.984 | 0.062 | 0.747 | yes |
| SolarWM | Roll axis, stills left out | 41 | 0.707 | 0.840 | 0.134 | 0.794 | yes |
| SolarWM | Roll axis, with stills included | 44 | 0.704 | 0.812 | 0.108 | 0.833 | yes |
| SANA-WM | Stills left out (primary) | 25 | 0.792 | 0.886 | 0.094 | 0.478 | no |
| SANA-WM | With stills included | 25 | 0.792 | 0.886 | 0.094 | 0.478 | no |
| SANA-WM | Without braking paths (sensitivity, stills left out) | 22 | 0.870 | 0.917 | 0.047 | 0.350 | no |
| SANA-WM | Roll axis, stills left out | 22 | 0.640 | 0.803 | 0.162 | -0.178 | no |
| SANA-WM | Roll axis, with stills included | 22 | 0.640 | 0.803 | 0.162 | -0.178 | no |

Limits: median absolute gain difference ≤ 0.15 and Spearman rank correlation ≥ 0.50. The combined gain decides the limits; the roll axis is reported beside it.

SolarWM: 3 of 50 common eligible clips are still pictures and are left out of the primary rows above.
SANA-WM: 0 of 25 common eligible clips are still pictures and are left out of the primary rows above.

Case B: the two methods agree for one model. Passing: SolarWM; not passing: SANA-WM.

### Other SolarWM picture, reported separately

| Group / model | Population | Common clips | Reader median gain | Camera median gain | Median absolute difference | Spearman rank | Passed |
|---|---|---|---|---|---|---|---|
| SolarWM, other (current) picture | Stills left out (primary) | 25 | 0.561 | 0.651 | 0.090 | 0.435 | no |
| SolarWM, other (current) picture | With stills included | 25 | 0.561 | 0.651 | 0.090 | 0.435 | no |
| SolarWM, other (current) picture | Without braking paths (sensitivity, stills left out) | 22 | 0.553 | 0.669 | 0.116 | 0.525 | yes |
| SolarWM, other (current) picture | Roll axis, stills left out | 22 | 0.471 | 0.518 | 0.047 | 0.396 | no |
| SolarWM, other (current) picture | Roll axis, with stills included | 22 | 0.471 | 0.518 | 0.047 | 0.396 | no |

Case for the other SolarWM picture: **C**. It is not added to the main agreement result.

### Case C diagnosis order

The agreement case is B: the methods agree for SolarWM and fail for SANA-WM. The failing model goes to the case C diagnosis. Follow this order and stop at the first cause that brings the model inside the limits:

1. **Focal length:** rescore with the reader at SolarWM's matching-picture field of view, on T12 and on H04's correct arm. If this changes H04, rerun Task 5's table with it as an extra row.
2. **Camera drift:** compare the first and second half of each clip.
3. **Reader error by scene:** compare by scene.
4. **A few clips.**

Any fix found this way is post hoc and never changes the Step 5 own-mistake count.

**Case C result (post hoc).** The diagnosis files are `results/t12/case_c.json` and `results/t12/case_c.csv` (75 per-clip rows). The first cause in the registered order, whose rule wording is “A few clips: leave out one path at a time,” is cause 4. This diagnosis is post hoc and never changes the Step 5 own-mistake count.
SANA-WM's primary correlation is **0.478** against the 0.5 limit: a narrow miss, with path-bootstrap interval **0.06 to 0.75**, which includes 0.5. Leaving out `slalom_16` tips it over the limit to **0.542** (median absolute difference **0.100**).
SolarWM's primary correlation is **0.640** with path-bootstrap interval **0.35 to 0.83**, which also includes 0.5: its pass is likewise close to the boundary.
The primary path is `slalom_16`; 6 path(s) bring SANA-WM inside both limits when left out.

| Path left out | Spearman | Median absolute difference | Delta Spearman |
|---|---|---|---|
| `slalom_16` | 0.542 | 0.100 | 0.064 |
| `s_20` | 0.522 | 0.043 | 0.044 |
| `arc_10` | 0.517 | 0.043 | 0.040 |
| `arc_16` | 0.517 | 0.043 | 0.040 |
| `arcn_15` | 0.510 | 0.043 | 0.033 |
| `climb_turn_10` | 0.505 | 0.043 | 0.028 |

Ruled out before that cause: Focal length: SANA uses its own 352 px / 122.38 deg picture focal already; Camera drift: neither half meets both limits (first diff 0.1944, rho 0.2308; second diff 0.0750, rho 0.4631); Reader error by scene: single scene; uncertainty links are weak (roll rho 0.009, pitch rho 0.341 against |gain difference|).

**1. Focal length.** SANA-WM: not applicable: SANA-WM is told the picture's own focal (352 px, picture fov 122.38 deg); no focal rescore is called for. SolarWM: already at the matching picture: reader at 58.11 deg, camera at the picture's own focal (90 deg, 432 px); passed.

**2. Camera drift (halves).**

| Model | Half | Clips | Reader median | Camera median | Median absolute difference | Spearman | Passed |
|---|---|---|---|---|---|---|---|
| SANA-WM | first half | 25 | 0.981 | 0.786 | 0.194 | 0.231 | no |
| SANA-WM | second half | 25 | 0.741 | 0.816 | 0.075 | 0.463 | no |
| SolarWM | first half | 47 | 1.080 | 1.050 | 0.030 | 0.802 | yes |
| SolarWM | second half | 47 | 0.939 | 1.015 | 0.076 | 0.656 | yes |

**3. Reader error by scene / uncertainty.** T12 has one scene (S1) per model; a between-scene comparison cannot be run. The reader's raw roll and pitch uncertainty per clip is reported against the per-clip difference between the methods.

| Model | Clips | Roll uncertainty median | Pitch uncertainty median | Spearman: roll uncertainty vs absolute gain difference | Spearman: pitch uncertainty vs absolute gain difference |
|---|---|---|---|---|---|
| SANA-WM | 25 | 0.05 | 0.07 | 0.009 | 0.341 |
| SolarWM | 47 | 0.03 | 0.06 | -0.188 | -0.202 |

**4. A few clips.**

| Model | Paths tested (leave one out) | Paths that bring inside | Paths bringing inside | Only condition-2 clips | Only condition-2 Spearman | Only condition-2 passed |
|---|---|---|---|---|---|---|
| SANA-WM | 25 | 6 | `slalom_16`, `s_20`, `arc_10`, `arc_16`, `arcn_15`, `climb_turn_10` | 13 | -0.176 | no |
| SolarWM | 25 | 25 | all 25 paths | 35 | 0.684 | yes |
SANA-WM: path-bootstrap correlation 0.061 to 0.753; gain spread reader median 0.792 (IQR 0.197) / camera median 0.886 (IQR 0.308).
SolarWM: path-bootstrap correlation 0.355 to 0.826; gain spread reader median 0.922 (IQR 0.240) / camera median 0.990 (IQR 0.207).
SolarWM baseline passed: yes; after dropping the two seed-43 clips: yes.


## Focal check (post hoc)
The focal check comes from `results/t12/focal_check.json` and `results/t12/focal_check.csv` (130 rows). It is post hoc and never changes the Step 5 own-mistake count or the registered agreement test.

| Condition | Reader view (deg) | Camera field (deg) | Clips | Reader median gain | Camera median gain | Median absolute difference | Spearman | Inside limits |
|---|---|---|---|---|---|---|---|---|
| T12, old picture, picture focal | 90.00 | 121.89 | 25 | 0.561 | 0.651 | 0.090 | 0.435 | no |
| T12, old picture, model's own focal | 58.11 | 90.00 | 25 | 0.757 | 0.921 | 0.164 | 0.794 | no |
| T12, matching picture (reference) | 58.11 | 90.00 | 25 | 0.947 | 0.986 | 0.038 | 0.755 | yes |
| H04, correct arm, picture focal | 90.00 | 121.89 | 72 | 0.870 | 0.889 | 0.018 | 0.661 | yes |
| H04, correct arm, model's own focal | 58.11 | 90.00 | 72 | 0.832 | 0.878 | 0.046 | 0.425 | no |

**H04.** H04 barely changes with the focal length: the reader median moves **0.87 to 0.83** and the camera median **0.89 to 0.88**. The rank correlation is 0.661 at the picture focal and 0.425 at the own focal; because the gains themselves barely move, Task 5 is not rerun.

**T12, old picture.** On T12 with the old picture the gain depends on the camera we assume. At the picture focal the reader median is **0.56** and the camera median is **0.65**; at the model's own focal the reader median is **0.76** and the camera median is **0.92**. The matching picture gives **0.95** (reader) and **0.99** (camera). The reader gap to the matching picture shrinks from **0.39** to **0.19** (**49.2%** remains), so this suggests that about half of the reader's gap is measurement, not a change in the model.
While the combined gain rises at the model's own focal, the roll axis stays low there: reader **0.39** and camera **0.52** (picture focal: 0.47 and 0.52; matching picture: 0.70 and 0.81).


## Limits
- **Path set.** T12 has **25** clean hover-start turning/braking paths, selected to stay inside the design envelope and to keep heading changes gentle: the largest heading step is **7.00°/frame** and the largest total heading change is **171.30°**. These are synthetic paths, not real flights, and results outside this envelope are not covered.
- **Pilot.** The pilot used **8 of 8** clips per group and decided verdicts only from still pictures and heading error; tilt gain and rotation error were reported, not deciding.
- **Full run.** The main count covers SolarWM, SANA-WM. Scored tags: SolarWM 2 tag(s), SANA-WM 1 tag(s).
- **Own-mistake count.** The rule is the unchanged T10 rule applied to the chosen SolarWM picture and SANA-WM; the other SolarWM picture is a separate row and is not added to the main count. Chance is a path-level shuffle, so it tests whether mistakes cluster on paths rather than treating clips as independent.
- **Positive check only.** Under the tilt-correctly row, the check's use still has to be shown on flights made wrong on purpose.
- **Agreement.** Primary agreement leaves still pictures out and uses T3's population including braking paths; the without-braking sensitivity row, the with-stills result and the roll axis are reported beside it. A case C diagnosis is post hoc and cannot change the Step 5 own-mistake count.
- **Scope.** The result is about the two generators and the selected clean paths only; it does not establish a single-clip tilt amount or generalise to other paths, scenes, or generators.

- Source files: `results/t12/{pilot_summary.json,pilot_clips.csv,full_summary.json,full_clips.csv,full_paths.csv,full_chance.json,full_agreement.json,paths_summary.json,case_c.json,case_c.csv,focal_check.json,focal_check.csv}`.
