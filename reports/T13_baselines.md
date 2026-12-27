# T13 baselines: existing scores on the re-tilted correct flights

Rule: `configs/t13_baselines_rule.yaml` (written before any score was computed).
Code: `experiments/t13_baselines.py`. The table lists what Task 5 camera-path
scores and MUSIQ catch on the correct flights with 0 to 10 degrees of tilt error.
Two limits are used: `dev_calibrated` fitted on the zero-size correct development
flights (at most floor(5%) rejected), and `test_own` fitted on the test's own
zero-size correct flights (most generous to the existing scores, test only).
Rates have 95% path-bootstrap intervals (5000 resamples, seed 1); the smallest error
caught in 80% is read by straight lines between sizes. LPIPS is not in Task 5 and
is not scored.

## dev results

Rows: 156 correct versions, 39 clips, 25 paths; zero-size rows 39. Camera runs: camera_runs = 1 from t13_test_frozen.yaml.

### Dev tables

Limit source: `dev_calibrated`

Missing readings: MUSIQ 156 of 156; camera seed 0 0; camera frozen runs 0. Missing values count as rejected at size 0 and missed at error sizes.

| score | run mode | limit | 0 | 2 | 5 | 10 | smallest error caught in 80% (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| rot_error_command (closest rival) | seed_0 | 17.674 | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 5% (2/39) [0, 12] | over 10 |
| rot_error_command (closest rival) | frozen_runs | 17.674 | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 5% (2/39) [0, 12] | over 10 |
| rot_error_required | seed_0 | 17.674 | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 5% (2/39) [0, 12] | over 10 |
| rot_error_required | frozen_runs | 17.674 | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 5% (2/39) [0, 12] | over 10 |
| auc30 | seed_0 | 0.531 | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 5% (2/39) [0, 13] | over 10 |
| auc30 | frozen_runs | 0.531 | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 3% (1/39) [0, 8] | 5% (2/39) [0, 13] | over 10 |
| auc30_trans | seed_0 | 0.000 | 0% (0/39) [0, 0] | 0% (0/39) [0, 0] | 0% (0/39) [0, 0] | 0% (0/39) [0, 0] | over 10 |
| auc30_trans | frozen_runs | 0.000 | 0% (0/39) [0, 0] | 0% (0/39) [0, 0] | 0% (0/39) [0, 0] | 0% (0/39) [0, 0] | over 10 |
| auc30_rot | seed_0 | 0.390 | 3% (1/39) [0, 8] | 0% (0/39) [0, 0] | 3% (1/39) [0, 8] | 5% (2/39) [0, 12] | over 10 |
| auc30_rot | frozen_runs | 0.390 | 3% (1/39) [0, 8] | 0% (0/39) [0, 0] | 3% (1/39) [0, 8] | 5% (2/39) [0, 12] | over 10 |
| musiq | n/a | — | 100% (39/39) [100, 100] | 0% (0/39) [0, 0] | 0% (0/39) [0, 0] | 0% (0/39) [0, 0] | 0.00 [0.00, 0.00] |

False rejections at size 0: rot_error_command seed_0 dev_calibrated: 1/39; rot_error_required seed_0 dev_calibrated: 1/39; auc30 seed_0 dev_calibrated: 1/39; auc30_trans seed_0 dev_calibrated: 0/39; auc30_rot seed_0 dev_calibrated: 1/39; musiq n/a dev_calibrated: 39/39.

### Closest rival: rotation error against the command

- dev, dev_calibrated: seed_0: over 10; frozen_runs: over 10. It does not reach 80% caught at any error up to 10 deg within the false-rejection budget: its spread over zero-size clips (including yaw drift and DPVO run-to-run noise) is larger than the 1-10 deg tilt error it would need to detect.

The test table is not present until `results/t13/test/versions.csv` and the test DPVO runs exist; rerun `--test` after they do.

## MUSIQ on the re-tilted frames

`remote/t13_quality.py` scores whole clips only, so `remote/t13_vquality.py`
re-tilts inside the job with the same `src/depicted/retilt.py` frames and
scores MUSIQ on 16 evenly spaced frames per version. It is not launched by
this unit.

- dev: `data/t13/jobs/vquality_dev.json` (39 clips, 156 versions, 2496 images; ~25.2 CPU-min, ~$0.26).
  `set -a; . ./.env; set +a; pixi run modal run --detach remote/t13_vquality.py::main --jobs data/t13/jobs/vquality_dev.json --shards 4`
- test: job list `data/t13/jobs/vquality_testA.json` not written yet.

The volume path is `/r/t13/quality_v/<job>/`; `--shards 4` runs four
containers in parallel (each loads MUSIQ once), so wall time is about one
quarter of the CPU estimate plus startup.

