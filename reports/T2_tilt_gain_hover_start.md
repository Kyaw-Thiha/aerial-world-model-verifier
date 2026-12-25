# T2 — Tilt gain on the 160 hover-start clips

Track T, Task 1, 2026-12-25. Scoring rule written before scoring:
`docs/scoring_rule_t01.md`. Main script `experiments/t01_score_tilt_gain.py`; secondary script
`experiments/t01_secondary.py`. Main result `results/t01/tilt_gain.csv`; secondary results
`results/t01/tilt_gain_secondary.csv`; reader rows `results/t01/depicted/`; path table
`results/t01/paths_summary.json`. CPU only, no GPU.

## Decision

On the 32 designed hover-start paths, **both generators respond to the commanded path**, but
**SolarWM-5B under-tilts** and **SANA-WM's amount is unclear** by the pre-registered rule in
`docs/scoring_rule_t01.md`. SANA-WM's tilt gain is **0.67 [0.61, 0.80]** (35 clips, 32 paths;
32/35 clips fit 0.5-1.5); SolarWM-5B's is **0.62 [0.55, 0.69]** (67 clips, 32 paths; 48/67 clips
fit). Roll only is **0.57 [0.45, 0.65]** for SANA-WM (32 clips, 29 paths) and **0.41 [0.30, 0.57]**
for SolarWM-5B (61 clips, 29 paths). Both roll intervals are above zero and above their
mismatched-path roll nulls (SANA-WM −0.02, SolarWM-5B −0.06).

Adding the one eligible real UZH path, `real_uzh_of3`, leaves the picture unchanged at two
decimals: SANA-WM 36 clips, 33 paths, 0.67 [0.62, 0.81]; SolarWM-5B 69 clips, 33 paths, 0.62
[0.55, 0.68]. `real_uzh_of1` is not eligible under the rule.

The secondary results promised by the rule are reported whatever they show: old equal-weight
score, correlation between required and shown tilt, gain by manoeuvre and required peak tilt,
two-seed agreement for SolarWM-5B, results without scene swaps, and the paired model difference
on the same paths at seed 42.

## Question

Does the tilt shown in a generated flight fit the motion it was asked to fly? The score is the
signal-weighted tilt gain, pitch and roll pooled:

```
gain = sum over axes of cov(required, shown) / sum over axes of var(required)
```

One is the right amount of tilt, zero is none, below zero is tilt the wrong way. Each axis
counts by how much tilt the motion demands on it and has its own intercept removed. The main
score is pitch and roll together; roll only is reported beside it because every turning path in
this set shares one forward-tilt profile, so only roll shows that tilt follows the particular
path.

## Setup

**Population.** The 160 hover-start clips (55 SANA-WM, 105 SolarWM-5B, 81 frames each). The
main result is the 32 designed paths inside the design envelope that pass the pre-registered
clip eligibility rule: at least 24 frames, 2 degrees of spread in required tilt, and at least 12
frames and 20% of frames needing 10 degrees or more. The unit is the path; each table value is
the median over clips and the 95% interval is a path-clustered bootstrap (5,000 resamples, seed
1). A clip "fits" when its gain is in [0.5, 1.5].

**Verdict words.** Computed from the CSV by `experiments/t01_secondary.py`:

- **Responds to the path:** the roll-only interval is above 0 and above the roll score against
  mismatched paths. Both models qualify.
- **Under-tilts:** the upper end of the main both-axes interval is below 0.7. SolarWM-5B
  qualifies (0.69 < 0.7); SANA-WM does not (0.80).
- **About right:** the whole main interval lies within 0.7 to 1.3. Neither model qualifies.
- **Otherwise unclear:** SANA-WM's amount is unclear (0.61 to 0.80 spans 0.7).

**Mismatched-path null.** With the real path included, as printed by
`experiments/t01_score_tilt_gain.py`: SANA-WM both axes **0.24**, roll **−0.02**; SolarWM-5B
both axes **0.08**, roll **−0.06**. The combined null is not zero for SANA-WM: a wrong-path
match can still reach a positive combined gain.

## Results

### 1. Main result: 32 designed paths

| generator | clips | paths | gain, both axes [95%] | fits 0.5-1.5 | roll clips / paths | roll gain [95%] | roll null | responds | amount |
| --- | ---: | ---: | --- | ---: | ---: | --- | ---: | --- | --- |
| SANA-WM | 35 | 32 | 0.67 [0.61, 0.80] | 32/35 | 32 / 29 | 0.57 [0.45, 0.65] | −0.02 | responds to the path | unclear |
| SolarWM-5B | 67 | 32 | 0.62 [0.55, 0.69] | 48/67 | 61 / 29 | 0.41 [0.30, 0.57] | −0.06 | responds to the path | under-tilts |

The both-axes intervals exclude zero for both models; the roll-only intervals exclude zero and
sit above the mismatched-path roll nulls, so the response to the particular turning path is
present. SolarWM-5B's both-axes interval ends below 0.7, hence **under-tilts**; SANA-WM's
interval runs from 0.61 to 0.80, so its amount is **unclear**.

### 2. Real UZH path `real_uzh_of3` (one path, reported on its own line)

| path / row | generator | tag | clips | paths | gain, both axes | roll gain |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `real_uzh_of3` | SANA-WM | s42 | 1 | 1 | 1.03 | 0.69 |
| `real_uzh_of3` | SolarWM-5B | s42 | 1 | 1 | −0.07 | 0.07 |
| `real_uzh_of3` | SolarWM-5B | s43 | 1 | 1 | 0.62 | −0.84 |

With `real_uzh_of3` added to the main set:

| set | generator | clips | paths | gain, both axes [95%] |
| --- | --- | ---: | ---: | --- |
| 32 designed + `real_uzh_of3` | SANA-WM | 36 | 33 | 0.67 [0.62, 0.81] |
| 32 designed + `real_uzh_of3` | SolarWM-5B | 69 | 33 | 0.62 [0.55, 0.68] |

`real_uzh_of1` is in the CSV but fails the eligibility rule, so it is not included.

### 3. Secondary results promised by the rule (32 designed paths)

| secondary result | SANA-WM | SolarWM-5B |
| --- | --- | --- |
| Old equal-weight score, median [95%] | 0.65 [0.60, 0.69] | 0.68 [0.57, 0.78] |
| Correlation, required vs shown tilt magnitude, median [95%] | 0.60 [0.52, 0.65] | 0.33 [0.22, 0.46] |
| Without scene swaps, both axes [95%] | 0.68 [0.62, 0.82] | 0.62 [0.55, 0.68] |
| Without scene swaps, roll only [95%] | 0.60 [0.47, 0.67] | 0.40 [0.28, 0.55] |

- **Old equal-weight score.** Both axis slopes fitted ungated and averaged equally, as in X1,
  Q4 and R2. Overall medians (0.65 and 0.68) are close to the main score here, but the equal
  average still penalises a pitch-only manoeuvre: on `accel_brake` it gives 0.47 for SANA-WM
  against a main gain of 0.93, because the roll slope is near zero (full by-manoeuvre old-score
  rows are in `results/t01/tilt_gain_secondary.csv`).
- **Correlation.** Per-clip Pearson correlation between required and shown tilt magnitude
  (degrees), median over clips with path bootstrap. SANA-WM 0.60, SolarWM-5B 0.33.
- **Without scene swaps.** Excluding clips whose id ends `__S2` changes no median by more than
  0.03 (32 clips SANA-WM, 64 clips SolarWM-5B).
- **SolarWM-5B two-seed agreement** (seed 43 minus seed 42, same 32 S1 paths):
  - Both axes: median paired difference **−0.07 [−0.14, −0.00]**, median absolute difference
    0.18, Spearman rank correlation **0.31**.
  - Roll only (29 paths): median paired difference **−0.02 [−0.10, 0.10]**, median absolute
    difference 0.14, Spearman rank correlation **0.67**.
  - The two seeds agree less on the ordering of combined gain than on roll gain; the paired
    difference interval just excludes zero.
- **Paired model difference on the same paths, seed 42 only** (SolarWM-5B minus SANA-WM,
  per-path medians):
  - Both axes, 32 paths: **−0.045 [−0.233, 0.024]**, interval covers zero.
  - Roll only, 29 paths: **−0.164 [−0.279, −0.019]**, SANA-WM's roll gain is higher.

### 4. Gain by manoeuvre (both axes, median [95%], clips/paths)

| manoeuvre | SANA-WM | SolarWM-5B |
| --- | --- | --- |
| arc | 0.63 [0.59, 0.75] (11/10) | 0.62 [0.54, 0.78] (21/10) |
| arc_neg | 0.83 [0.54, 0.89] (4/4) | 0.78 [0.65, 0.80] (8/4) |
| s | 0.68 [0.62, 0.97] (5/4) | 0.75 [0.63, 0.89] (9/4) |
| slalom | 0.64 [0.60, 0.75] (4/3) | 0.62 [0.60, 0.67] (7/3) |
| fig8 | 0.61 [0.58, 0.80] (4/4) | 0.51 [0.38, 0.62] (8/4) |
| climb_turn | 0.71 [0.58, 0.99] (4/4) | 0.51 [0.28, 0.64] (8/4) |
| accel_brake | 0.93 [0.83, 0.95] (3/3) | −0.02 [−0.03, 0.25] (6/3) |

Families with three or four paths are descriptive only. SolarWM-5B's clearest low cell is
`accel_brake`, where its gain is about zero; SANA-WM follows the pitch manoeuvre there.

### 5. Gain by required peak tilt (both axes, median [95%], clips/paths)

Bins are defined on `peak_tilt_deg` in `results/t01/paths_summary.json`; the bin edges were
chosen for this report (the rule promised the breakdown, not its edges).

| required peak tilt | SANA-WM | SolarWM-5B |
| --- | --- | --- |
| below 15 deg | 0.81 [0.62, 0.99] (8/8) | 0.56 [0.36, 0.60] (16/8) |
| 15 to 22 deg | 0.62 [0.58, 0.79] (18/15) | 0.69 [0.56, 0.78] (33/15) |
| 22 deg and above | 0.67 [0.60, 0.89] (9/9) | 0.62 [0.45, 0.68] (18/9) |

## What it supports

1. **Both generators respond to the commanded path on the designed set.** The roll-only
   intervals are above zero and above their mismatched-path roll nulls on 32 paths.
2. **SolarWM-5B under-tilts by the pre-registered amount rule; SANA-WM's amount is unclear.**
   SolarWM-5B's upper bound is 0.69; SANA-WM's interval covers both the under-tilt and
   near-correct ranges.
3. **Per-clip acceptance is lenient.** 48 of 67 SolarWM-5B clips (72%) and 32 of 35 SANA-WM
   clips (91%) lie in [0.5, 1.5], despite a combined model median below 0.7 for SolarWM-5B. The
   mismatched-path combined null is 0.24 for SANA-WM, so a wrong-path pairing can pass the clip
   band.
4. **Secondary sensitivities are reported.** Scene swaps do not change the medians; the paired
   model difference is not resolved on both axes (−0.045 [−0.233, 0.024]) and favours SANA-WM
   on roll (−0.164 [−0.279, −0.019]); SolarWM-5B's two seeds agree on roll ordering (rho 0.67)
   less on combined ordering (rho 0.31).

## What it does not show

1. **It is not a claim that aerial world models break physics.** It measures whether depicted
   tilt fits the commanded motion under a pre-registered score.
2. **Required tilt comes from the requested path, not from motion recovered from the video.** A
   low gain can mean the tilt is wrong or that the video did not follow its path. The independent
   camera-motion check is Task 3 and is not scored here.
3. **The reader is not validated on generated-looking video here.** The rule notes that the
   reader reads about 0.86 on correct simulated flights, so 0.86 rather than 1 is what a correct
   model would score. Reader-after-compression is Task 4 and is not included.
4. **Only two generators are measured.** ANWM's clips are black frames and are not a
   measurement. The designed set is not an exhaustive flight population; the real-path evidence
   is one eligible path (`real_uzh_of3`).
5. **SolarWM's camera mismatch is not tested as a cause.** SolarWM conditions on a fixed camera
   of about 436 px horizontal focal length while its input picture is 240 px (1.8× mismatch; see
   `docs/decisions.md`, Task 2 section). This could affect its tilt; this report does not claim
   it does.
6. **No existing-metric comparison is made here.** Task 5 is separate.

## Caveats

- The combined [0.5, 1.5] clip band is wide; the model-level verdict uses the path-clustered
  interval and the roll-only null, not the clip band alone.
- SolarWM-5B has two seeds (42 on all clips, 43 on the 32 S1 designed paths); SANA-WM has one
  (seed 42). The paired model difference uses seed 42 on 32 shared paths.
- The equal-weight score is computed with both per-axis slopes ungated, matching X1/Q4/R2; the
  main gain gates the roll slope at 2 degrees of roll spread and weights by required variance.
- The tilt-magnitude correlation is between scalar tilt magnitudes, per clip, then median; it
  does not test directional (signed pitch/roll) correlation.
- Secondary intervals are path-clustered bootstrap with 5,000 resamples, seed 1; cells with
  fewer than 10 paths are descriptive.
- Bin edges for the peak-tilt breakdown were chosen after scoring for presentation; they were
  not fixed in `docs/scoring_rule_t01.md`.

## Provenance

- Rule: `docs/scoring_rule_t01.md` (written 25 December 2026 before scoring).
- Main script: `experiments/t01_score_tilt_gain.py` → `results/t01/tilt_gain.csv` from
  `results/t01/depicted/`.
- Secondary script: `experiments/t01_secondary.py` → `results/t01/tilt_gain_secondary.csv`.
- Paths: `results/t01/paths_summary.json`; clip manifest `results/t01/manifest/clips.json`.
- No GPU used; no held-out simulated clips opened.
