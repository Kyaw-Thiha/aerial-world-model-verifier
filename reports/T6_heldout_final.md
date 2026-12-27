# T6 held-out final: the clip rule on the held-out simulated clips

Generated on 2026-12-26 by `experiments/t6_heldout_run.py` from the computed numbers in this run; pre-registration: `configs/t6_heldout_prereg.yaml` (amendment_1).

## Inputs

- Split file: `configs/sim_splits_frozen.json` (all 100 clips split `heldout`).
- Scores: `results/g07/scores`.
- Rule A: eligible and combined gain within [0.5, 1.5] inclusive.
- Disclosure: these 100 held-out clips were scored once before, on 23 November, in report G07, with an earlier evaluation.

## Primary rates over eligible clips

Rates: correct accepted (feasible accepted), tilt removed caught (rejected), mirrored caught (rejected). Intervals are descriptive scene-cluster bootstrap 95% intervals (5000 resamples, seed 1, 6 scenes).

| Group | Eligible | Count | Rate | 95% interval | Reading table |
|---|---|---|---|---|---|
| Feasible correct accepted | 12 | 12 | 1.0000 | [1.0000, 1.0000] | holds |
| Tilt removed caught | 5 | 5 | 1.0000 | [1.0000, 1.0000] | holds |
| Mirrored caught (primary, no-roll left out) | 3 | 3 | 1.0000 | [1.0000, 1.0000] | too few to say |
| Mirrored caught (with left-out included) | 4 | 3 | 0.7500 | [0.0000, 1.0000] | too few to say |

Mirrored clips left out of the primary set (required roll std under 2 deg, decided from required lean only): 1 of 4 eligible mirrored clips.

Reading (three primary rates on the mirrored primary set): **too few to say** - Too few to say; report counts only for that group.

## Other conditions (descriptive)

All eligible clips of the other conditions are reported; nothing here enters the three primary rates.

| Condition | Total | Eligible | Accepted | Accepted rate | 95% interval |
|---|---|---|---|---|---|
| tilt_scaled | 17 | 5 | 2 | 0.4000 | [0.0000, 1.0000] |
| partial | 10 | 2 | 1 | 0.5000 | [0.0000, 1.0000] |
| thrust_limit | 7 | 0 | 0 | n/a | [n/a, n/a] |

## Eligibility by condition

| Condition | Total | Eligible | Ineligible |
|---|---|---|---|
| feasible | 40 | 12 | 28 |
| tilt_removed | 13 | 5 | 8 |
| mirrored_roll | 13 | 4 | 9 |
| tilt_scaled | 17 | 5 | 12 |
| partial | 10 | 2 | 8 |
| thrust_limit | 7 | 0 | 7 |

## Balanced accuracy

- Primary (mirrored no-roll clips left out): 1.0000 [1.0000, 1.0000].
- With left-out mirrored clips included: 0.9167 [0.6667, 1.0000].

## By scene

Counts out of eligible per condition, population and scene seed.

| Condition | Population | Scene | Total | Eligible | Accepted | Rejected | Accepted rate |
|---|---|---|---|---|---|---|---|
| feasible | all_eligible | 201 | 7 | 1 | 1 | 0 | 1.0000 |
| feasible | all_eligible | 202 | 7 | 2 | 2 | 0 | 1.0000 |
| feasible | all_eligible | 203 | 7 | 2 | 2 | 0 | 1.0000 |
| feasible | all_eligible | 204 | 7 | 4 | 4 | 0 | 1.0000 |
| feasible | all_eligible | 205 | 6 | 1 | 1 | 0 | 1.0000 |
| feasible | all_eligible | 206 | 6 | 2 | 2 | 0 | 1.0000 |
| tilt_removed | all_eligible | 201 | 2 | 2 | 0 | 2 | 0.0000 |
| tilt_removed | all_eligible | 202 | 2 | 0 | 0 | 0 | n/a |
| tilt_removed | all_eligible | 203 | 2 | 0 | 0 | 0 | n/a |
| tilt_removed | all_eligible | 204 | 2 | 2 | 0 | 2 | 0.0000 |
| tilt_removed | all_eligible | 205 | 3 | 0 | 0 | 0 | n/a |
| tilt_removed | all_eligible | 206 | 2 | 1 | 0 | 1 | 0.0000 |
| mirrored_roll | primary_no_roll | 201 | 2 | 2 | 0 | 2 | 0.0000 |
| mirrored_roll | primary_no_roll | 202 | 2 | 1 | 0 | 1 | 0.0000 |
| mirrored_roll | primary_no_roll | 203 | 2 | 0 | 0 | 0 | n/a |
| mirrored_roll | primary_no_roll | 204 | 2 | 0 | 0 | 0 | n/a |
| mirrored_roll | primary_no_roll | 205 | 1 | 0 | 0 | 0 | n/a |
| mirrored_roll | primary_no_roll | 206 | 3 | 0 | 0 | 0 | n/a |
| mirrored_roll | with_left_out | 201 | 2 | 2 | 0 | 2 | 0.0000 |
| mirrored_roll | with_left_out | 202 | 2 | 1 | 0 | 1 | 0.0000 |
| mirrored_roll | with_left_out | 203 | 2 | 0 | 0 | 0 | n/a |
| mirrored_roll | with_left_out | 204 | 2 | 0 | 0 | 0 | n/a |
| mirrored_roll | with_left_out | 205 | 2 | 1 | 1 | 0 | 1.0000 |
| mirrored_roll | with_left_out | 206 | 3 | 0 | 0 | 0 | n/a |
| tilt_scaled | all_eligible | 201 | 3 | 0 | 0 | 0 | n/a |
| tilt_scaled | all_eligible | 202 | 3 | 1 | 1 | 0 | 1.0000 |
| tilt_scaled | all_eligible | 203 | 3 | 3 | 0 | 3 | 0.0000 |
| tilt_scaled | all_eligible | 204 | 3 | 0 | 0 | 0 | n/a |
| tilt_scaled | all_eligible | 205 | 3 | 0 | 0 | 0 | n/a |
| tilt_scaled | all_eligible | 206 | 2 | 1 | 1 | 0 | 1.0000 |
| partial | all_eligible | 201 | 2 | 0 | 0 | 0 | n/a |
| partial | all_eligible | 202 | 2 | 1 | 0 | 1 | 0.0000 |
| partial | all_eligible | 203 | 2 | 1 | 1 | 0 | 1.0000 |
| partial | all_eligible | 204 | 2 | 0 | 0 | 0 | n/a |
| partial | all_eligible | 205 | 1 | 0 | 0 | 0 | n/a |
| partial | all_eligible | 206 | 1 | 0 | 0 | 0 | n/a |
| thrust_limit | all_eligible | 201 | 1 | 0 | 0 | 0 | n/a |
| thrust_limit | all_eligible | 202 | 1 | 0 | 0 | 0 | n/a |
| thrust_limit | all_eligible | 203 | 1 | 0 | 0 | 0 | n/a |
| thrust_limit | all_eligible | 204 | 1 | 0 | 0 | 0 | n/a |
| thrust_limit | all_eligible | 205 | 1 | 0 | 0 | 0 | n/a |
| thrust_limit | all_eligible | 206 | 2 | 0 | 0 | 0 | n/a |

## Outputs written

- `results/t6/heldout_clip_scores.csv`
- `results/t6/heldout_rule_summary.csv`
- `results/t6/heldout_by_scene.csv`
- `results/t6/heldout_rule_choice.json`
- `reports/T6_heldout_final.md`

## All 28 eligible clips by type (added 27 December 2026)

Counted from `results/t6/heldout_clip_scores.csv`; nothing was scored again. The summary of 26 December named only 20 of the 28 clips (12 + 5 + 3).

| Type | Eligible | Accepted | Rejected |
|---|---|---|---|
| Correct | 12 | 12 | 0 |
| Tilt removed | 5 | 0 | 5 |
| Mirrored roll, path needs roll | 3 | 0 | 3 |
| Mirrored roll, path needs no roll (left out by rule) | 1 | 1 | 0 |
| Tilt scaled | 5 | 2 | 3 |
| Partial | 2 | 1 | 1 |
| Thrust limit | 0 | 0 | 0 |
| **All** | **28** | **16** | **12** |
