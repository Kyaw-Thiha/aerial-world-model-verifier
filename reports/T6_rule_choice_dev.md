# T6 — Choose the clip rule on development clips

Pre-registration `configs/t6_heldout_prereg.yaml` (selection section, written before any gain
was computed). Script `experiments/t6_clip_rule_dev.py`. Results under `results/t6/`. This
report covers the development choice only; the 100 held-out clips are not read or scored.

## Decision

**Rule A (combined gain within 0.5 to 1.5) is chosen, by the pre-registered tie rule.** On
the 58 eligible development clips both rules have the same balanced accuracy, **0.8333**
[0.6173, 0.9722 descriptive scene-cluster interval], because their decisions are identical on
all three primary conditions: feasible accepted 21/24 (3 wrongly rejected), tilt_removed
rejected 10/10 (0 missed), mirrored_roll rejected 5/8 (3 missed). Rule B differs only on one
descriptive `tilt_scaled` clip (accepts 8/10 vs A's 9/10), so an exact tie goes to A, the
simpler rule. Of 200 development clips, 58 are T01-eligible; `thrust_limit` has 0 eligible of
13, and among eligible clips 17 have one measured axis and 41 have two, none have zero, so
rule B's no-axis fallback never applied.

The selected held-out pre-registration is completed in `configs/t6_heldout_prereg.yaml`
(`status: "NOT RUN. Waits for Kevin."`): one run, rule A, exact inputs/outputs and the
disclosure that these held-out clips were scored once before on 23 November (report G07) with
an earlier version.

## Pre-registered question, rules and selection criterion

Written into `configs/t6_heldout_prereg.yaml` and this report before the committed run.

**Population and eligibility.** The 200 simulated development clips in `results/n05/clips.csv`,
every id asserted `split == "dev"` in `configs/sim_splits_frozen.json`. Each clip is scored whole
with `experiments/t3_common.py::score`: required lean is gt `lean_req` interpolated at
`t = frame / 30` from `data/n05/scores/<clip_id>.npz`; required tilt in degrees is gt
`tilt_req` interpolated at the same times; shown lean is the reader's `lean_est` in the same
file. T01 eligibility on the whole clip is `score()['eligible']`: at least 24 finite rows,
principal spread of required lean at least 2 deg, at least 12 rows and at least 20 % of rows
with required tilt at least 10 deg. Rules are evaluated on eligible clips only; ineligible
clips are counted and excluded from denominators.

**The two rules (exactly these; bounds inclusive on both ends):**

- **A:** combined gain within [0.5, 1.5].
- **B:** every axis whose required-lean standard deviation is at least 2 deg (`score()` gives a
  finite `pitch_gain` or `roll_gain`) has its own gain within [0.5, 1.5]. If no axis reaches
  the 2 deg threshold, rule B falls back to the combined gain test of rule A (gain within
  [0.5, 1.5]).

**Selection criterion.** Over eligible clips count correct (`feasible`) clips wrongly rejected
and `tilt_removed` and `mirrored_roll` clips missed; compute balanced accuracy as the mean of
three rates: feasible accepted / eligible feasible, tilt_removed rejected / eligible
tilt_removed, mirrored_roll rejected / eligible mirrored_roll. Choose the higher balanced
accuracy; exact tie goes to A, the simpler rule. Other development conditions (`tilt_scaled`,
`partial`, `thrust_limit`) are descriptive. Counts are reported out of eligible over all
conditions, per condition and per scene (scene seeds 101..106), with a scene-cluster bootstrap
(5000 resamples with replacement of the 6 scene seeds, numpy `default_rng(1)`, 2.5 / 97.5
percentiles), marked descriptive because there are only 6 scenes.

## Setup checks

- 200 development clips, 6 scene seeds 101..106; split assertion `split == "dev"` holds for
  every id and `condition == defect_family` for every clip. No held-out file was opened.
- Clip totals by condition (metadata): feasible 80, tilt_removed 27, mirrored_roll 27,
  tilt_scaled 33, partial 20, thrust_limit 13.
- Eligible counts after whole-clip T01 eligibility: **58/200** (feasible 24/80,
  tilt_removed 10/27, mirrored_roll 8/27, tilt_scaled 10/33, partial 6/20, thrust_limit 0/13).
- Eligible clips have finite combined gain (0 non-finite among 58; 8 of the 142 ineligible
  clips have zero required variance and non-finite gain; `score()` warns on the scalar divide
  for those ineligible clips only). Measured axes among eligible: 0 axes for 0 clips, 1 axis
  for 17, 2 axes for 41. `n_no_axis` is 0 in every condition.
- Rule A and B differ on exactly one eligible clip: `i02_dev_160` (`tilt_scaled`), combined
  gain 0.5176 (A accepts) with pitch_gain 0.4138 (B rejects); all three primary conditions
  are decision-for-decision identical.

## Results

### Primary conditions (eligible clips; scene-cluster intervals descriptive, 6 scenes)

| rule | condition | eligible | accepted | rejected / caught | wrong / missed | rate (95 % interval) |
| --- | --- | --- | --- | --- | --- | --- |
| A | feasible (correct) | 24 | 21 | 3 | 3 wrongly rejected | 0.875 accepted [0.815, 0.952] |
| A | tilt_removed | 10 | 0 | 10 | 0 missed | 1.000 rejected; 0.000 accepted [0.000, 0.000] |
| A | mirrored_roll | 8 | 3 | 5 | 3 missed | 0.625 rejected; 0.375 accepted [0.000, 1.000] |
| B | feasible (correct) | 24 | 21 | 3 | 3 wrongly rejected | 0.875 accepted [0.815, 0.952] |
| B | tilt_removed | 10 | 0 | 10 | 0 missed | 1.000 rejected; 0.000 accepted [0.000, 0.000] |
| B | mirrored_roll | 8 | 3 | 5 | 3 missed | 0.625 rejected; 0.375 accepted [0.000, 1.000] |

**Balanced accuracy:** A **0.833333** [0.617284, 0.972222]; B **0.833333** [0.617284,
0.972222]. Tie → **A**. Bootstrap count intervals are in `results/t6/rule_summary.csv`; rate
intervals are shown above (`accepted_rate`; for defects, rejected rate is 1 − accepted rate).

### Other conditions (descriptive)

| condition | total | eligible | accepted by A | accepted by B |
| --- | --- | --- | --- | --- |
| tilt_scaled | 33 | 10 | 9 | 8 |
| partial | 20 | 6 | 4 | 4 |
| thrust_limit | 13 | 0 | 0 | 0 (no eligible clip) |

### Per scene (eligible clips; rule A = rule B on primary conditions)

Counts are accepted/eligible for feasible and caught (rejected)/eligible for defects.

| scene_seed | feasible accepted/elig | tilt_removed caught/elig | mirrored_roll caught/elig |
| --- | --- | --- | --- |
| 101 | 3/3 | 0/0 | 2/2 |
| 102 | 5/6 | 3/3 | 3/3 |
| 103 | 3/3 | 0/0 | 0/0 |
| 104 | 5/6 | 3/3 | 0/0 |
| 105 | 2/2 | 4/4 | 0/3 |
| 106 | 3/4 | 0/0 | 0/0 |

All six scenes have eligible feasible clips; eligibility is uneven across scenes and defect
types (e.g. mirrored_roll has eligible clips only in scenes 101, 102 and 105). Per-scene
counts for all six conditions and both rules, with totals and eligibility, are in
`results/t6/by_scene.csv` (72 rows). With only 6 scene clusters the intervals are descriptive.

## Limits

- The choice compares exactly two rules on the 200 development clips; no held-out clip was
  read, counted or scored. The held-out run is `NOT RUN` and waits for Kevin.
- Only 58 of 200 dev clips are eligible; `thrust_limit` has none, and the `mirrored_roll`
  eligible set is 8 clips, all in 3 scenes, with 3 accepts in scene 105. Rule choice is
  therefore driven by few eligible defect clips.
- Rules A and B tie on balanced accuracy and differ on one clip; A is selected solely by the
  pre-registered tie rule, not because it outperforms B.
- Scene-cluster bootstrap intervals (5000 resamples, seed 1) are descriptive with 6 scenes.
- The three missed `mirrored_roll` clips (`i02_dev_112`, `_118`, `_130`) are straight
  accelerate-and-brake flights with no required roll, so mirroring roll leaves them correct. On
  the five mirrored clips that need roll, both rules catch five of five. The held-out
  pre-registration does not make this distinction. Kevin should decide, before the run, whether
  mirrored clips without required roll count as defects.
- Rule B's no-axis fallback was never exercised on eligible dev clips (0 eligible clips with
  no axis at least 2 deg).

## Exact commands

```bash
OMP_NUM_THREADS=4 PYTHONPATH=. pixi run python experiments/t6_clip_rule_dev.py
```

Outputs: `results/t6/clip_scores.csv` (200 rows), `results/t6/rule_summary.csv` (12 rows),
`results/t6/by_scene.csv` (72 rows), `results/t6/rule_choice.json`.
