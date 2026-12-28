# T14 extra: four descriptive analyses

These analyses are exploratory and descriptive. Nothing here changes the check. Code: `experiments/t14_extra.py`; results: `results/t14/extra/`.

## 1. Existing scores on tonight's test clips

We used the 39 correct flights of tonight's test (part A, arm correct) and their error versions: 186 rows at sizes 0, 2, 5, 7.5 and 10 degrees, with DPVO poses in `data/t14/motion/testA`. Each score gets a limit fitted in-sample on the 39 zero-size correct flights, so at most 1 of 39 is rejected. S3 is shown at an in-sample band and at its frozen limits (centres 0.934 SolarWM and 0.786 SANA-WM, width 0.460). No other limit variants were tried. `rot_error_required` equals `rot_error_command` on correct flights and was dropped. Skipped: MUSIQ picture quality, which needs new GPU features on tonight's frames.

Limits: rotation error 28.21 deg; AUC30 0.351; AUC30 translation 0.0129; AUC30 rotation 0.179; S3 in-sample centre 0.906, width 0.441. Cells are caught / total. Share bins are lower-edge inclusive. No score reaches 80% caught in degrees at the tested sizes.

| Score | 0 deg | 2 deg | 5 deg | 7.5 deg | 10 deg | Smallest size at 80% |
|---|---|---|---|---|---|---|
| rotation error | 1/39 | 1/39 | 3/39 | 0/37 | 1/32 | over 10 deg |
| AUC30 | 1/39 | 0/39 | 1/39 | 1/37 | 2/32 | over 10 deg |
| AUC30 translation | 1/39 | 0/39 | 0/39 | 0/37 | 0/32 | over 10 deg |
| AUC30 rotation | 1/39 | 1/39 | 3/39 | 1/37 | 1/32 | over 10 deg |
| S3, in-sample | 1/39 | 4/39 | 17/39 | 21/37 | 23/32 | over 10 deg |
| S3, frozen | 1/39 | 4/39 | 14/39 | 19/37 | 24/32 | over 10 deg |

| Score | 0-7.5% | 7.5-15% | 15-22.5% | 22.5-30% | 30-45% | 45-60% | 60-80% | 80-100% | 100%+ | Smallest share at 80% |
|---|---|---|---|---|---|---|---|---|---|---|
| rotation error | 2/42 | 0/17 | 1/17 | 1/20 | 2/28 | 0/19 | 0/18 | 0/15 | 0/10 | over 100% |
| AUC30 | 1/42 | 0/17 | 1/17 | 1/20 | 1/28 | 0/19 | 0/18 | 1/15 | 0/10 | over 100% |
| AUC30 translation | 1/42 | 0/17 | 0/17 | 0/20 | 0/28 | 0/19 | 0/18 | 0/15 | 0/10 | over 100% |
| AUC30 rotation | 2/42 | 0/17 | 1/17 | 2/20 | 2/28 | 0/19 | 0/18 | 0/15 | 0/10 | over 100% |
| S3, in-sample | 1/42 | 1/17 | 2/17 | 3/20 | 7/28 | 12/19 | 16/18 | 14/15 | 10/10 | 62.0% |
| S3, frozen | 1/42 | 1/17 | 2/17 | 3/20 | 6/28 | 10/19 | 15/18 | 14/15 | 10/10 | 65.5% |

At 10 deg the existing scores catch 0 to 2 of 32 clips (0 to 6.2%): rotation 1/32, AUC30 2/32, AUC30 translation 0/32, AUC30 rotation 1/32. S3 catches 24/32 (75%) frozen and 23/32 (72%) in-sample. Per-model tables and intervals are in `task1_degrees.csv`, `task1_shares.csv` and `task1.json`.

## 2. Night 3 test and 8 real windows by share of required tilt, old check

Old frozen S3 check, limits 0.810 plus/minus 0.260, re-binned with T14 share edges (lower inclusive). Wrong at 0 deg counts only zero-size versions; the 0-7.5% column also includes error versions under 7.5%. Cells are caught / total. No T13 files were changed.

Night 3 test correct flights (36 clips; zero-size wrong rejections 6/36, 17%):

| Required tilt | Wrong at 0 deg | 0-7.5% | 7.5-15% | 15-22.5% | 22.5-30% | 30-45% | 45-60% | 60-80% | 80-100% | 100%+ | Smallest share at 80% |
|---|---|---|---|---|---|---|---|---|---|---|---|
| gentle | 2/15 | 2/15 | 1/11 | 3/6 | 3/9 | 11/15 | 7/8 | 9/9 | 10/10 | 12/12 | 44.2% |
| medium | 3/11 | 4/17 | 2/11 | 4/11 | 4/9 | 6/9 | 8/10 | 6/7 | 3/3 | 0/0 | 53.0% |
| steep | 1/10 | 4/23 | 3/17 | 2/8 | 3/7 | 8/13 | 1/2 | 0/0 | 0/0 | 0/0 | over 100% |
| all | 6/36 | 10/55 | 6/39 | 9/25 | 10/25 | 25/37 | 16/20 | 15/16 | 13/13 | 12/12 | 52.4% |

8 real windows from 6 flights (zero-size wrong rejections 1/8, 12.5%; no gentle windows):

| Required tilt | Wrong at 0 deg | 0-7.5% | 7.5-15% | 15-22.5% | 22.5-30% | 30-45% | 45-60% | 60-80% | 80-100% | 100%+ | Smallest share at 80% |
|---|---|---|---|---|---|---|---|---|---|---|---|
| medium | 0/4 | 0/4 | 1/4 | 0/0 | 2/3 | 1/1 | 3/3 | 1/1 | 0/0 | 0/0 | 29.4% |
| steep | 1/4 | 1/6 | 1/2 | 0/3 | 0/1 | 2/3 | 0/1 | 0/0 | 0/0 | 0/0 | over 100% |
| all | 1/8 | 1/10 | 2/6 | 0/3 | 2/4 | 3/4 | 3/4 | 1/1 | 0/0 | 0/0 | 54.8% |

## 3. What SolarWM and SANA-WM do by themselves

Population: all 147 correct-command clips on night 3 and tonight, all seeds, at their zero-size judged version (night 3: 75 clips; tonight: 72; 48 paths). Sources: `results/t13/test`, `results/t13/test_seed43`, `results/t14/test` (main and second seed), and `results/t14/read/seed44` (3 SolarWM clips). Intervals resample paths (5000 draws, seed 1). Spread is the 10th to 90th percentile across clips. No alternate population was tried.

Near-still clips (`mad_median < 1.0`) by path family:

| Family | Still clips / total | Still paths / total |
|---|---|---|
| arc | 0/19 | 0/6 |
| arc_neg | 0/19 | 0/6 |
| s | 0/36 | 0/12 |
| slalom | 1/27 | 1/9 |
| accel_brake | 4/28 | 3/9 |
| climb_turn | 0/18 | 0/6 |
| all | 5/147 (3.4%) | 4/48 (8.3%) |

All 5 nearly still clips are SolarWM (5/99 clips, 5.1%; 4/48 paths, 8.3%); SANA-WM has 0/48 clips. Four are in accel_brake (3 of 9 paths) and 1 in slalom (1 of 9 paths).

Gains by family and model. Cells show clips/paths, median (10th to 90th percentile) [95% path interval].

| Family | SolarWM | SANA-WM |
|---|---|---|
| arc | 13/6 1.30 (0.95-1.47) [0.98, 1.35] | 6/6 0.74 (0.62-0.88) [0.62, 0.88] |
| arc_neg | 13/6 1.24 (0.90-1.39) [1.15, 1.35] | 6/6 0.81 (0.73-0.97) [0.73, 0.97] |
| s | 24/12 0.81 (0.62-0.97) [0.76, 0.88] | 12/12 0.79 (0.42-0.90) [0.59, 0.85] |
| slalom | 18/9 0.87 (0.46-0.94) [0.74, 0.89] | 9/9 0.76 (0.50-0.84) [0.54, 0.83] |
| accel_brake | 19/9 0.94 (0.01-1.35) [0.43, 1.05] | 9/9 0.94 (0.78-1.02) [0.80, 1.02] |
| climb_turn | 12/6 1.02 (0.71-1.22) [0.96, 1.04] | 6/6 0.37 (0.08-0.72) [0.08, 0.72] |

Reader gain (whole):

| Family | SolarWM | SANA-WM |
|---|---|---|
| arc | 13/6 1.25 (0.96-1.48) [0.99, 1.36] | 6/6 0.76 (0.64-0.96) [0.64, 0.96] |
| arc_neg | 13/6 1.20 (0.71-1.43) [1.10, 1.40] | 6/6 0.94 (0.72-1.04) [0.72, 1.04] |
| s | 24/12 0.72 (0.33-0.87) [0.61, 0.80] | 12/12 0.75 (0.52-0.91) [0.64, 0.86] |
| slalom | 18/9 0.68 (0.36-0.82) [0.58, 0.78] | 9/9 0.68 (0.45-0.94) [0.50, 0.92] |
| accel_brake | 19/9 0.88 (-0.10-1.21) [0.02, 0.97] | 9/9 0.90 (0.78-1.03) [0.78, 1.00] |
| climb_turn | 12/6 0.98 (0.71-1.12) [0.73, 1.07] | 6/6 0.40 (0.08-0.58) [0.08, 0.58] |

Camera gain:

| Family | SolarWM | SANA-WM |
|---|---|---|
| arc | 13/6 1.24 (0.79-1.37) [0.87, 1.34] | 6/6 0.69 (0.25-1.02) [0.25, 1.02] |
| arc_neg | 13/6 1.28 (0.99-1.39) [1.11, 1.32] | 6/6 0.65 (0.61-0.88) [0.61, 0.88] |
| s | 24/12 0.91 (0.66-1.15) [0.83, 1.06] | 12/12 0.72 (0.45-0.87) [0.56, 0.81] |
| slalom | 18/9 0.95 (0.33-1.06) [0.75, 0.98] | 9/9 0.75 (0.47-0.98) [0.49, 0.96] |
| accel_brake | 19/9 1.06 (0.01-1.40) [0.92, 1.18] | 9/9 0.88 (0.69-1.13) [0.72, 1.02] |
| climb_turn | 12/6 0.92 (0.64-1.45) [0.78, 1.05] | 6/6 0.44 (0.05-0.98) [0.05, 0.98] |

Do arcs tilt more than the path requires in both readings? For SolarWM, yes: pooled over both arc directions (26 clips, 12 paths) medians are S3 1.25 [1.12, 1.35], reader 1.22 [1.06, 1.36], camera 1.26 [1.11, 1.33]. Each direction alone is 1.20 to 1.30; arc_neg intervals stay above 1, while arc alone includes 1 (reader 0.99 to 1.36, camera 0.87 to 1.34, 6 paths). SANA-WM does not: pooled medians are S3 0.79 [0.70, 0.89], reader 0.80 [0.72, 0.99], camera 0.65 [0.58, 0.88] (12 clips, 12 paths). Full table: `task3_gains.csv`.

## 4. Calibration sample size plot

`results/t14/extra/calibration.png` plots number of calibration clips (paths) against wrong rejections (left) and caught error versions over all sizes (right), for both models and limit variants b and c, from `results/t14/check_v2/new_model_clips*.csv`. Wrong rejections fall from 0.32 to 0.38 at 3 paths to 0.04 to 0.06 at 20 paths. Caught errors fall more slowly for SANA-WM than SolarWM; variants b and c are close.
