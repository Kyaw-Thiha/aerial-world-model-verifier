# T13 baselines: existing scores on the re-tilted correct flights

Rule: `configs/t13_baselines_rule.yaml` (including `amendment_2`, written after
the frozen test's own result was seen and before any baseline score was computed
on the test). Code: `experiments/t13_baselines.py`.

The `frozen_check` rows are descriptive and are not the frozen result; they show
our S3 check on the same clips, with the frozen two-sided band m +/- w under
`dev_calibrated` and the test-own median +/- smallest-width band under `test_own`.
`rotation_error_required` is dropped from the tables because it equals
`rot_error_command` on these correct flights.

`camera_runs` is 1, so seed 0 and the frozen-check camera runs are identical; each
score has one row (run mode `seed_0`; MUSIQ `n/a`). Tables are shown for all correct
versions, medium+steep together, and each model alone. Missing readings count as
rejected at size 0 and missed at error sizes. Rates have 95% path-bootstrap
intervals in `summary.json` (5000 resamples, seed 1).

## Development (complete run, dev_full) tables

Run: 156 correct versions, 39 clips, 25 paths; zero-size rows 39; sizes [0.0, 2.0, 5.0, 10.0]. Camera runs: camera_runs = 1 from t13_test_frozen.yaml.

**Limit source: `dev_calibrated`; population: `all`**

Missing readings: frozen check 0; MUSIQ 0 of 156; camera seed 0 0. Missing values count as rejected at size 0 and missed at error sizes.

| score | run mode | limit | 0 | 2 | 5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8105 +/- 0.2601 | 3% (1/39) | 5% (2/39) | 28% (11/39) | 79% (31/39) | over 10 |
| rot_error_command (closest rival) | seed_0 | 17.674 | 3% (1/39) | 3% (1/39) | 3% (1/39) | 5% (2/39) | over 10 |
| auc30 | seed_0 | 0.531 | 3% (1/39) | 3% (1/39) | 3% (1/39) | 5% (2/39) | over 10 |
| auc30_trans | seed_0 | 0.000 | 0% (0/39) | 0% (0/39) | 0% (0/39) | 0% (0/39) | over 10 |
| auc30_rot | seed_0 | 0.390 | 3% (1/39) | 0% (0/39) | 3% (1/39) | 5% (2/39) | over 10 |
| musiq | n/a | 38.732 | 3% (1/39) | 5% (2/39) | 8% (3/39) | 10% (4/39) | over 10 |

**Limit source: `dev_calibrated`; population: `medium_steep`**

| score | run mode | limit | 0 | 2 | 5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8105 +/- 0.2601 | 3% (1/39) | 5% (2/39) | 28% (11/39) | 79% (31/39) | over 10 |
| rot_error_command (closest rival) | seed_0 | 17.674 | 3% (1/39) | 3% (1/39) | 3% (1/39) | 5% (2/39) | over 10 |
| auc30 | seed_0 | 0.531 | 3% (1/39) | 3% (1/39) | 3% (1/39) | 5% (2/39) | over 10 |
| auc30_trans | seed_0 | 0.000 | 0% (0/39) | 0% (0/39) | 0% (0/39) | 0% (0/39) | over 10 |
| auc30_rot | seed_0 | 0.390 | 3% (1/39) | 0% (0/39) | 3% (1/39) | 5% (2/39) | over 10 |
| musiq | n/a | 38.732 | 3% (1/39) | 5% (2/39) | 8% (3/39) | 10% (4/39) | over 10 |

**Limit source: `dev_calibrated`; population: `solarwm`**

| score | run mode | limit | 0 | 2 | 5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8105 +/- 0.2601 | 4% (1/24) | 8% (2/24) | 21% (5/24) | 71% (17/24) | over 10 |
| rot_error_command (closest rival) | seed_0 | 17.674 | 0% (0/24) | 0% (0/24) | 0% (0/24) | 0% (0/24) | over 10 |
| auc30 | seed_0 | 0.531 | 0% (0/24) | 0% (0/24) | 0% (0/24) | 4% (1/24) | over 10 |
| auc30_trans | seed_0 | 0.000 | 0% (0/24) | 0% (0/24) | 0% (0/24) | 0% (0/24) | over 10 |
| auc30_rot | seed_0 | 0.390 | 0% (0/24) | 0% (0/24) | 0% (0/24) | 0% (0/24) | over 10 |
| musiq | n/a | 38.732 | 4% (1/24) | 8% (2/24) | 12% (3/24) | 17% (4/24) | over 10 |

**Limit source: `dev_calibrated`; population: `sana`**

| score | run mode | limit | 0 | 2 | 5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8105 +/- 0.2601 | 0% (0/15) | 0% (0/15) | 40% (6/15) | 93% (14/15) | 9.64 |
| rot_error_command (closest rival) | seed_0 | 17.674 | 7% (1/15) | 7% (1/15) | 7% (1/15) | 13% (2/15) | over 10 |
| auc30 | seed_0 | 0.531 | 7% (1/15) | 7% (1/15) | 7% (1/15) | 7% (1/15) | over 10 |
| auc30_trans | seed_0 | 0.000 | 0% (0/15) | 0% (0/15) | 0% (0/15) | 0% (0/15) | over 10 |
| auc30_rot | seed_0 | 0.390 | 7% (1/15) | 0% (0/15) | 7% (1/15) | 13% (2/15) | over 10 |
| musiq | n/a | 38.732 | 0% (0/15) | 0% (0/15) | 0% (0/15) | 0% (0/15) | over 10 |

The size 0 cell is the false-rejection rate for that population; the limits themselves are fitted on all zero-size correct flights of the fit set, as defined in the rule.

## Test tables

Run: 242 correct versions, 36 clips, 23 paths; zero-size rows 36; sizes [0.0, 1.0, 2.0, 3.0, 5.0, 7.5, 10.0]. Camera runs: camera_runs = 1 from t13_test_frozen.yaml.

**Limit source: `dev_calibrated`; population: `all`**

Missing readings: frozen check 0; MUSIQ 0 of 242; camera seed 0 0. Missing values count as rejected at size 0 and missed at error sizes.

| score | run mode | limit | 0 | 1 | 2 | 3 | 5 | 7.5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8105 +/- 0.2601 | 17% (6/36) | 22% (8/36) | 31% (11/36) | 50% (18/36) | 69% (25/36) | 73% (24/33) | 83% (24/29) | 9.31 |
| rot_error_command (closest rival) | seed_0 | 17.674 | 14% (5/36) | 17% (6/36) | 11% (4/36) | 19% (7/36) | 11% (4/36) | 15% (5/33) | 21% (6/29) | over 10 |
| auc30 | seed_0 | 0.531 | 3% (1/36) | 8% (3/36) | 17% (6/36) | 8% (3/36) | 6% (2/36) | 9% (3/33) | 21% (6/29) | over 10 |
| auc30_trans | seed_0 | 0.000 | 0% (0/36) | 0% (0/36) | 0% (0/36) | 0% (0/36) | 0% (0/36) | 0% (0/33) | 0% (0/29) | over 10 |
| auc30_rot | seed_0 | 0.390 | 11% (4/36) | 11% (4/36) | 14% (5/36) | 11% (4/36) | 8% (3/36) | 12% (4/33) | 21% (6/29) | over 10 |
| musiq | n/a | 38.732 | 53% (19/36) | 44% (16/36) | 53% (19/36) | 47% (17/36) | 50% (18/36) | 52% (17/33) | 55% (16/29) | over 10 |

**Limit source: `dev_calibrated`; population: `medium_steep`**

| score | run mode | limit | 0 | 1 | 2 | 3 | 5 | 7.5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8105 +/- 0.2601 | 19% (4/21) | 24% (5/21) | 19% (4/21) | 33% (7/21) | 48% (10/21) | 57% (12/21) | 76% (16/21) | over 10 |
| rot_error_command (closest rival) | seed_0 | 17.674 | 14% (3/21) | 14% (3/21) | 10% (2/21) | 19% (4/21) | 14% (3/21) | 24% (5/21) | 19% (4/21) | over 10 |
| auc30 | seed_0 | 0.531 | 5% (1/21) | 0% (0/21) | 14% (3/21) | 5% (1/21) | 5% (1/21) | 14% (3/21) | 19% (4/21) | over 10 |
| auc30_trans | seed_0 | 0.000 | 0% (0/21) | 0% (0/21) | 0% (0/21) | 0% (0/21) | 0% (0/21) | 0% (0/21) | 0% (0/21) | over 10 |
| auc30_rot | seed_0 | 0.390 | 14% (3/21) | 5% (1/21) | 10% (2/21) | 10% (2/21) | 10% (2/21) | 19% (4/21) | 19% (4/21) | over 10 |
| musiq | n/a | 38.732 | 57% (12/21) | 48% (10/21) | 57% (12/21) | 48% (10/21) | 52% (11/21) | 57% (12/21) | 52% (11/21) | over 10 |

**Limit source: `dev_calibrated`; population: `solarwm`**

| score | run mode | limit | 0 | 1 | 2 | 3 | 5 | 7.5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8105 +/- 0.2601 | 27% (6/22) | 32% (7/22) | 32% (7/22) | 55% (12/22) | 64% (14/22) | 65% (13/20) | 78% (14/18) | over 10 |
| rot_error_command (closest rival) | seed_0 | 17.674 | 9% (2/22) | 5% (1/22) | 0% (0/22) | 14% (3/22) | 5% (1/22) | 5% (1/20) | 17% (3/18) | over 10 |
| auc30 | seed_0 | 0.531 | 0% (0/22) | 5% (1/22) | 5% (1/22) | 5% (1/22) | 5% (1/22) | 5% (1/20) | 17% (3/18) | over 10 |
| auc30_trans | seed_0 | 0.000 | 0% (0/22) | 0% (0/22) | 0% (0/22) | 0% (0/22) | 0% (0/22) | 0% (0/20) | 0% (0/18) | over 10 |
| auc30_rot | seed_0 | 0.390 | 9% (2/22) | 9% (2/22) | 5% (1/22) | 5% (1/22) | 0% (0/22) | 5% (1/20) | 17% (3/18) | over 10 |
| musiq | n/a | 38.732 | 68% (15/22) | 59% (13/22) | 68% (15/22) | 59% (13/22) | 64% (14/22) | 65% (13/20) | 67% (12/18) | over 10 |

**Limit source: `dev_calibrated`; population: `sana`**

| score | run mode | limit | 0 | 1 | 2 | 3 | 5 | 7.5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8105 +/- 0.2601 | 0% (0/14) | 7% (1/14) | 29% (4/14) | 43% (6/14) | 79% (11/14) | 85% (11/13) | 91% (10/11) | 5.59 |
| rot_error_command (closest rival) | seed_0 | 17.674 | 21% (3/14) | 36% (5/14) | 29% (4/14) | 29% (4/14) | 21% (3/14) | 31% (4/13) | 27% (3/11) | over 10 |
| auc30 | seed_0 | 0.531 | 7% (1/14) | 14% (2/14) | 36% (5/14) | 14% (2/14) | 7% (1/14) | 15% (2/13) | 27% (3/11) | over 10 |
| auc30_trans | seed_0 | 0.000 | 0% (0/14) | 0% (0/14) | 0% (0/14) | 0% (0/14) | 0% (0/14) | 0% (0/13) | 0% (0/11) | over 10 |
| auc30_rot | seed_0 | 0.390 | 14% (2/14) | 14% (2/14) | 29% (4/14) | 21% (3/14) | 21% (3/14) | 23% (3/13) | 27% (3/11) | over 10 |
| musiq | n/a | 38.732 | 29% (4/14) | 21% (3/14) | 29% (4/14) | 29% (4/14) | 29% (4/14) | 31% (4/13) | 36% (4/11) | over 10 |

**Limit source: `test_own`; population: `all`**

Missing readings: frozen check 0; MUSIQ 0 of 242; camera seed 0 0. Missing values count as rejected at size 0 and missed at error sizes.

| score | run mode | limit | 0 | 1 | 2 | 3 | 5 | 7.5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8776 +/- 0.4675 | 3% (1/36) | 6% (2/36) | 8% (3/36) | 17% (6/36) | 42% (15/36) | 58% (19/33) | 59% (17/29) | over 10 |
| rot_error_command (closest rival) | seed_0 | 19.865 | 3% (1/36) | 6% (2/36) | 6% (2/36) | 11% (4/36) | 8% (3/36) | 9% (3/33) | 17% (5/29) | over 10 |
| auc30 | seed_0 | 0.535 | 3% (1/36) | 8% (3/36) | 17% (6/36) | 8% (3/36) | 6% (2/36) | 9% (3/33) | 21% (6/29) | over 10 |
| auc30_trans | seed_0 | 0.057 | 3% (1/36) | 6% (2/36) | 11% (4/36) | 0% (0/36) | 11% (4/36) | 6% (2/33) | 0% (0/29) | over 10 |
| auc30_rot | seed_0 | 0.353 | 3% (1/36) | 6% (2/36) | 6% (2/36) | 11% (4/36) | 3% (1/36) | 9% (3/33) | 21% (6/29) | over 10 |
| musiq | n/a | 25.508 | 3% (1/36) | 0% (0/36) | 0% (0/36) | 0% (0/36) | 0% (0/36) | 0% (0/33) | 0% (0/29) | over 10 |

**Limit source: `test_own`; population: `medium_steep`**

| score | run mode | limit | 0 | 1 | 2 | 3 | 5 | 7.5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8776 +/- 0.4675 | 0% (0/21) | 5% (1/21) | 5% (1/21) | 10% (2/21) | 14% (3/21) | 33% (7/21) | 43% (9/21) | over 10 |
| rot_error_command (closest rival) | seed_0 | 19.865 | 0% (0/21) | 0% (0/21) | 5% (1/21) | 10% (2/21) | 10% (2/21) | 14% (3/21) | 19% (4/21) | over 10 |
| auc30 | seed_0 | 0.535 | 5% (1/21) | 0% (0/21) | 14% (3/21) | 5% (1/21) | 5% (1/21) | 14% (3/21) | 19% (4/21) | over 10 |
| auc30_trans | seed_0 | 0.057 | 5% (1/21) | 5% (1/21) | 5% (1/21) | 0% (0/21) | 10% (2/21) | 5% (1/21) | 0% (0/21) | over 10 |
| auc30_rot | seed_0 | 0.353 | 0% (0/21) | 0% (0/21) | 10% (2/21) | 10% (2/21) | 0% (0/21) | 14% (3/21) | 19% (4/21) | over 10 |
| musiq | n/a | 25.508 | 0% (0/21) | 0% (0/21) | 0% (0/21) | 0% (0/21) | 0% (0/21) | 0% (0/21) | 0% (0/21) | over 10 |

**Limit source: `test_own`; population: `solarwm`**

| score | run mode | limit | 0 | 1 | 2 | 3 | 5 | 7.5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8776 +/- 0.4675 | 5% (1/22) | 9% (2/22) | 9% (2/22) | 23% (5/22) | 41% (9/22) | 50% (10/20) | 50% (9/18) | over 10 |
| rot_error_command (closest rival) | seed_0 | 19.865 | 0% (0/22) | 0% (0/22) | 0% (0/22) | 0% (0/22) | 0% (0/22) | 5% (1/20) | 11% (2/18) | over 10 |
| auc30 | seed_0 | 0.535 | 0% (0/22) | 5% (1/22) | 5% (1/22) | 5% (1/22) | 5% (1/22) | 5% (1/20) | 17% (3/18) | over 10 |
| auc30_trans | seed_0 | 0.057 | 0% (0/22) | 0% (0/22) | 5% (1/22) | 0% (0/22) | 14% (3/22) | 10% (2/20) | 0% (0/18) | over 10 |
| auc30_rot | seed_0 | 0.353 | 5% (1/22) | 0% (0/22) | 0% (0/22) | 5% (1/22) | 0% (0/22) | 5% (1/20) | 17% (3/18) | over 10 |
| musiq | n/a | 25.508 | 5% (1/22) | 0% (0/22) | 0% (0/22) | 0% (0/22) | 0% (0/22) | 0% (0/20) | 0% (0/18) | over 10 |

**Limit source: `test_own`; population: `sana`**

| score | run mode | limit | 0 | 1 | 2 | 3 | 5 | 7.5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| frozen_check (descriptive, not the frozen result) | seed_0 | 0.8776 +/- 0.4675 | 0% (0/14) | 0% (0/14) | 7% (1/14) | 7% (1/14) | 43% (6/14) | 69% (9/13) | 73% (8/11) | over 10 |
| rot_error_command (closest rival) | seed_0 | 19.865 | 7% (1/14) | 14% (2/14) | 14% (2/14) | 29% (4/14) | 21% (3/14) | 15% (2/13) | 27% (3/11) | over 10 |
| auc30 | seed_0 | 0.535 | 7% (1/14) | 14% (2/14) | 36% (5/14) | 14% (2/14) | 7% (1/14) | 15% (2/13) | 27% (3/11) | over 10 |
| auc30_trans | seed_0 | 0.057 | 7% (1/14) | 14% (2/14) | 21% (3/14) | 0% (0/14) | 7% (1/14) | 0% (0/13) | 0% (0/11) | over 10 |
| auc30_rot | seed_0 | 0.353 | 0% (0/14) | 14% (2/14) | 14% (2/14) | 21% (3/14) | 7% (1/14) | 15% (2/13) | 27% (3/11) | over 10 |
| musiq | n/a | 25.508 | 0% (0/14) | 0% (0/14) | 0% (0/14) | 0% (0/14) | 0% (0/14) | 0% (0/13) | 0% (0/11) | over 10 |

The size 0 cell is the false-rejection rate for that population; the limits themselves are fitted on all zero-size correct flights of the fit set, as defined in the rule.

## Closest rival: rotation error against the command

- dev_full, dev_calibrated: seed_0: over 10. It does not reach 80% caught at any error up to 10 deg within the false-rejection budget: its spread over zero-size clips (including yaw drift and DPVO run-to-run noise) is larger than the 1-10 deg tilt error it would need to detect.
- test, dev_calibrated: seed_0: over 10. It does not reach 80% caught at any error up to 10 deg within the false-rejection budget: its spread over zero-size clips (including yaw drift and DPVO run-to-run noise) is larger than the 1-10 deg tilt error it would need to detect.
- test, test_own: seed_0: over 10. It does not reach 80% caught at any error up to 10 deg within the false-rejection budget: its spread over zero-size clips (including yaw drift and DPVO run-to-run noise) is larger than the 1-10 deg tilt error it would need to detect.

## MUSIQ on the re-tilted frames

`remote/t13_quality.py` scores whole clips only, so `remote/t13_vquality.py`
re-tilts inside the job with the same `src/depicted/retilt.py` frames and
scores MUSIQ on 16 evenly spaced frames per version. The readings used here
were pulled from `/r/t13/quality_v/<job>/` to `results/t13/quality_v/<job>/`.

- dev: `data/t13/jobs/vquality_dev.json` (39 clips, 156 versions, 2496 images; ~25.2 CPU-min, ~$0.26).
  `set -a; . ./.env; set +a; pixi run modal run --detach remote/t13_vquality.py::main --jobs data/t13/jobs/vquality_dev.json --shards 4`
- test: `data/t13/jobs/vquality_testA.json` (48 clips, 324 versions, 5184 images; ~52.1 CPU-min, ~$0.53).
  `set -a; . ./.env; set +a; pixi run modal run --detach remote/t13_vquality.py::main --jobs data/t13/jobs/vquality_testA.json --shards 4`

The volume path is `/r/t13/quality_v/<job>/`; `--shards 4` runs four
containers in parallel (each loads MUSIQ once), so wall time is about one
quarter of the CPU estimate plus startup.

