# T14 video-only required tilt from the video alone

Rule: `configs/t14_video_only_prereg.yaml` and its amendment_1, committed before this rerun. The first run with the dropped-frame time bug is kept in `results/t14/video/run1_time_bug/`.

## Summary

Primary population (23 windows, 8 flights, measured rms angle at most 4 deg): **only at rung 3: the path from the video is good enough, the tilt reading is the weak part**. Rung passes: {'1': True, '2': False, '3': True, '4': False}.

All 25 windows: works for gross errors at rung 4. Rung passes: {'1': False, '2': False, '3': True, '4': True}. On all 25 windows rung 4 catches 21/25 none and 21/25 mirrored with 2/25 untouched rejected, so the rung 4 answer depends on two windows and on where the limit falls.

Step 4 made new limits for the check, not better tilt readings.

The amount level reaches 80% at no error size. A video-only mode is not offered.

V0 rung 4 passes on the primary population: True. V1 rung 4 passes: False. V0 needs one untouched reference of the same window to fix its scale, which a real user does not have, so every V0 number is an oracle reference, not a deployable check.

Amount extra result at exact V: rung 3 not reached at 10 deg; rung 4 not reached at 10 deg.

DPVO direction error against measured direction (primary): median 0.39 deg overall; <2 m/s 1.20, 2-5 m/s 0.40, >=5 m/s 0.35 deg.

Measured nose versus travel direction: median 30.76 deg. So V3, which uses only the nose yaw rate, is a weak variant on this footage.

Rung 2b, V1 with true poses against lean_req: median correlation 0.968, median gain 0.935, median angle error 1.99 deg.

The two full sections below show all 25 windows first and the primary 23 second. Every rate has k/n. Every result table shows the realized error in degrees and as a share of the required tilt.


---

# T14 video-only required tilt from the video alone: All 25 windows

Rule: `configs/t14_video_only_prereg.yaml` (initial rule and amendment committed before this rerun). Windows: 25 from 8 flights. Variants: V0 baseline, V1 primary, V2 ViPE, V3 nose yaw. Smoothing window: 0.35 s (chosen by leave one flight out on DPVO direction error).

The primary analysis excludes windows with measured `rms_angle_deg > 4`: outdoor_forward_1_000 (5.04 deg) and outdoor_forward_3_000 (4.45 deg). This filter uses measured data only. The full 25-window population is shown separately.

## Decision table (primary variant V1, direction level)

Rung passes: {'1': False, '2': False, '3': True, '4': True}. Result: works for gross errors at rung 4.
V0 rung 4 passes: True; V1 rung 4 passes: True. 

Amount extra result, exact V: rung 3 smallest error at 80% = not reached at 10 deg, rung 4 = not reached at 10 deg.

## One allowed speed-only change

Not triggered because rung 2 did not pass while rung 3 failed.

## Diagnostics before scoring

### DPVO direction of travel against measured direction

Median angular error in degrees; speed bands use the measured horizontal speed.

| Flight / set | Median error deg | <2 m/s | 2-5 m/s | >=5 m/s |
|---|---|---|---|---|
| indoor_forward_10_000 | 0.95 | 1.72 | 0.70 | nan |
| indoor_forward_10_081 | 0.66 | nan | 0.65 | 0.70 |
| indoor_forward_10_162 | 0.35 | nan | 0.35 | 0.34 |
| indoor_forward_10_243 | 0.60 | nan | 0.60 | 0.59 |
| indoor_forward_3_000 | 0.49 | 0.86 | 0.28 | 0.29 |
| indoor_forward_5_000 | 0.92 | 0.92 | 0.89 | nan |
| indoor_forward_5_081 | 0.39 | 1.25 | 0.36 | nan |
| indoor_forward_5_162 | 0.68 | 0.53 | 0.69 | nan |
| indoor_forward_7_486 | 0.68 | 2.41 | 0.80 | 0.35 |
| indoor_forward_7_567 | 0.26 | nan | 0.26 | nan |
| indoor_forward_9_000 | 0.72 | 1.32 | 0.62 | nan |
| indoor_forward_9_081 | 0.41 | nan | 0.38 | 0.64 |
| indoor_forward_9_162 | 0.51 | nan | 0.42 | 0.64 |
| outdoor_forward_1_000 | 1.04 | 1.43 | 0.22 | nan |
| outdoor_forward_1_081 | 0.30 | nan | 0.74 | 0.22 |
| outdoor_forward_1_162 | 0.74 | nan | nan | 0.74 |
| outdoor_forward_1_324 | 0.22 | nan | 0.31 | 0.20 |
| outdoor_forward_1_405 | 0.17 | nan | nan | 0.17 |
| outdoor_forward_1_486 | 0.26 | nan | 0.25 | 0.27 |
| outdoor_forward_3_000 | 0.46 | 0.92 | 0.23 | 0.86 |
| outdoor_forward_3_081 | 0.33 | nan | nan | 0.33 |
| outdoor_forward_3_162 | 0.36 | nan | nan | 0.36 |
| outdoor_forward_3_810 | 0.36 | nan | nan | 0.36 |
| outdoor_forward_3_972 | 0.33 | nan | 0.08 | 0.35 |
| outdoor_forward_5_000 | 0.29 | 1.14 | 0.27 | 0.18 |
| all | 0.41 | 1.20 | 0.37 | 0.35 |

### Nose follows direction of travel, measured data

Overall median angle between measured body nose heading and measured velocity heading: 30.76 deg. By speed: <2 m/s 42.89, 2-5 m/s 23.30, >=5 m/s 30.58 deg.

| Window | Measured nose vs velocity deg | DPVO nose vs travel deg |
|---|---|---|
| indoor_forward_10_000 | 41.10 | 41.77 |
| indoor_forward_10_081 | 30.14 | 30.46 |
| indoor_forward_10_162 | 34.28 | 34.50 |
| indoor_forward_10_243 | 16.13 | 14.95 |
| indoor_forward_3_000 | 27.82 | 23.96 |
| indoor_forward_5_000 | 31.66 | 24.08 |
| indoor_forward_5_081 | 9.55 | 9.20 |
| indoor_forward_5_162 | 20.64 | 20.63 |
| indoor_forward_7_486 | 52.29 | 53.79 |
| indoor_forward_7_567 | 77.89 | 77.68 |
| indoor_forward_9_000 | 26.63 | 19.15 |
| indoor_forward_9_081 | 35.24 | 35.58 |
| indoor_forward_9_162 | 43.24 | 42.49 |
| outdoor_forward_1_000 | 64.67 | 60.87 |
| outdoor_forward_1_081 | 26.43 | 26.22 |
| outdoor_forward_1_162 | 32.88 | 32.43 |
| outdoor_forward_1_324 | 30.76 | 31.14 |
| outdoor_forward_1_405 | 52.81 | 52.80 |
| outdoor_forward_1_486 | 20.70 | 20.98 |
| outdoor_forward_3_000 | 25.33 | 17.89 |
| outdoor_forward_3_081 | 27.46 | 27.42 |
| outdoor_forward_3_162 | 35.33 | 35.13 |
| outdoor_forward_3_810 | 30.63 | 30.31 |
| outdoor_forward_3_972 | 34.00 | 33.50 |
| outdoor_forward_5_000 | 20.52 | 19.99 |

## Direction level (no scale): D = min(C, R, H)

Cells are caught / total with rough 95% intervals from resampling flights. Errors are shown in degrees (median realized error) and as a share of the required tilt (%).

| Rung | Variant | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg | Error none deg (%) | Error mirrored deg (%) | Error 5 deg (%) | Error 10 deg (%) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | measured | 3/25 (12%, 0-24%) | 25/25 (100%, 100-100%) | 25/25 (100%, 100-100%) | 3/25 (12%, 0-24%) | 4/21 (19%, 5-38%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 2 | measured | 4/25 (16%, 0-40%) | 23/25 (92%, 80-100%) | 25/25 (100%, 100-100%) | 3/25 (12%, 0-30%) | 3/21 (14%, 0-33%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |
| 3 | V1 | 2/25 (8%, 0-19%) | 25/25 (100%, 100-100%) | 23/25 (92%, 80-100%) | 4/25 (16%, 4-27%) | 4/21 (19%, 5-29%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V2 | 1/7 (14%, 0-43%) | 7/7 (100%, 100-100%) | 4/7 (57%, 29-86%) | 0/7 (0%, 0-0%) | 0/6 (0%, 0-0%) | 9.1 (100%) | 5.7 (128%) | 3.2 (36%) | 6.1 (46%) |
| 3 | V3 | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/21 (0%, 0-0%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 4 | V1 | 2/25 (8%, 0-20%) | 21/25 (84%, 72-96%) | 21/25 (84%, 64-100%) | 2/25 (8%, 0-20%) | 3/21 (14%, 0-33%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |
| 4 | V2 | 1/7 (14%, 0-43%) | 7/7 (100%, 100-100%) | 6/7 (86%, 57-100%) | 0/7 (0%, 0-0%) | 0/6 (0%, 0-0%) | 12.0 (110%) | 5.7 (131%) | 4.3 (35%) | 5.3 (53%) |
| 4 | V3 | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/21 (0%, 0-0%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |

## Amount level: gain with V exact, +10% and -10%

Limits are fitted held out on untouched windows at 5 % rejection. Cells are caught / total; the first cell is untouched wrongly rejected.

| Rung | Variant | Speed setting | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg | Error none deg (%) | Error mirrored deg (%) | Error 5 deg (%) | Error 10 deg (%) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | measured | exact | 2/25 (8%, 0-20%) | 25/25 (100%, 100-100%) | 25/25 (100%, 100-100%) | 15/25 (60%, 46-76%) | 20/21 (95%, 84-100%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 2 | measured | exact | 4/25 (16%, 0-40%) | 25/25 (100%, 100-100%) | 18/25 (72%, 62-81%) | 2/25 (8%, 0-20%) | 3/21 (14%, 0-33%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |
| 3 | V1 | exact | 1/25 (4%, 0-14%) | 25/25 (100%, 100-100%) | 19/25 (76%, 58-93%) | 2/25 (8%, 0-17%) | 4/21 (19%, 0-38%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V1 | plus | 1/25 (4%, 0-14%) | 25/25 (100%, 100-100%) | 19/25 (76%, 58-93%) | 2/25 (8%, 0-17%) | 4/21 (19%, 0-38%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V1 | minus | 1/25 (4%, 0-14%) | 25/25 (100%, 100-100%) | 19/25 (76%, 58-93%) | 2/25 (8%, 0-17%) | 5/21 (24%, 5-40%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V2 | exact | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/6 (0%, 0-0%) | 9.1 (100%) | 5.7 (128%) | 3.2 (36%) | 6.1 (46%) |
| 3 | V2 | plus | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/6 (0%, 0-0%) | 9.1 (100%) | 5.7 (128%) | 3.2 (36%) | 6.1 (46%) |
| 3 | V2 | minus | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/6 (0%, 0-0%) | 9.1 (100%) | 5.7 (128%) | 3.2 (36%) | 6.1 (46%) |
| 3 | V3 | exact | 2/25 (8%, 0-20%) | 0/25 (0%, 0-0%) | 10/25 (40%, 17-62%) | 2/25 (8%, 0-20%) | 3/21 (14%, 0-33%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V3 | plus | 2/25 (8%, 0-20%) | 0/25 (0%, 0-0%) | 9/25 (36%, 16-55%) | 2/25 (8%, 0-20%) | 3/21 (14%, 0-33%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V3 | minus | 2/25 (8%, 0-20%) | 0/25 (0%, 0-0%) | 10/25 (40%, 17-62%) | 2/25 (8%, 0-20%) | 2/21 (10%, 0-22%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 4 | V1 | exact | 2/25 (8%, 0-20%) | 21/25 (84%, 72-96%) | 17/25 (68%, 55-81%) | 2/25 (8%, 0-20%) | 5/21 (24%, 5-41%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |
| 4 | V1 | plus | 2/25 (8%, 0-20%) | 21/25 (84%, 72-96%) | 17/25 (68%, 55-81%) | 2/25 (8%, 0-20%) | 5/21 (24%, 5-41%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |
| 4 | V1 | minus | 2/25 (8%, 0-20%) | 21/25 (84%, 72-96%) | 17/25 (68%, 55-81%) | 2/25 (8%, 0-20%) | 5/21 (24%, 5-41%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |
| 4 | V2 | exact | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/6 (0%, 0-0%) | 12.0 (110%) | 5.7 (131%) | 4.3 (35%) | 5.3 (53%) |
| 4 | V2 | plus | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/6 (0%, 0-0%) | 12.0 (110%) | 5.7 (131%) | 4.3 (35%) | 5.3 (53%) |
| 4 | V2 | minus | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/6 (0%, 0-0%) | 12.0 (110%) | 5.7 (131%) | 4.3 (35%) | 5.3 (53%) |
| 4 | V3 | exact | 5/25 (20%, 0-44%) | 2/25 (8%, 0-20%) | 16/25 (64%, 40-87%) | 3/25 (12%, 0-30%) | 4/21 (19%, 0-36%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |
| 4 | V3 | plus | 5/25 (20%, 0-44%) | 2/25 (8%, 0-20%) | 16/25 (64%, 40-87%) | 3/25 (12%, 0-30%) | 4/21 (19%, 0-36%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |
| 4 | V3 | minus | 5/25 (20%, 0-44%) | 2/25 (8%, 0-20%) | 15/25 (60%, 37-81%) | 3/25 (12%, 0-30%) | 4/21 (19%, 0-36%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |

## V0 baseline: F01 shooting statistic rho (upper held-out limit)

V0 fits scale on this window's untouched version and holds it for edits. A real user does not have that untouched reference, so V0 is not deployable. This limitation applies to every V0 number below.

| Rung | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg | Error none deg (%) | Error mirrored deg (%) | Error 5 deg (%) | Error 10 deg (%) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1/25 (4%, 0-15%) | 25/25 (100%, 100-100%) | 24/25 (96%, 90-100%) | 8/25 (32%, 11-62%) | 17/21 (81%, 68-95%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 2 | 1/25 (4%, 0-11%) | 25/25 (100%, 100-100%) | 24/25 (96%, 90-100%) | 7/25 (28%, 12-46%) | 14/21 (67%, 50-86%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |
| 3 | 1/25 (4%, 0-15%) | 25/25 (100%, 100-100%) | 25/25 (100%, 100-100%) | 9/25 (36%, 19-64%) | 14/21 (67%, 48-94%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 4 | 2/25 (8%, 0-14%) | 25/25 (100%, 100-100%) | 24/25 (96%, 90-100%) | 5/25 (20%, 7-33%) | 10/21 (48%, 29-75%) | 21.8 (107%) | 17.7 (137%) | 5.3 (32%) | 7.3 (48%) |

## Exploratory limit-free view: AUC of D against none and mirrored

AUC 1 means untouched always has a higher D than the wrong flight; 0.5 is chance. V0 uses minus rho so higher means more correct.

| Rung | Variant | Untouched vs none | n | Untouched vs mirrored | n |
|---|---|---|---|---|---|
| 1 | measured | 1.000 | 25/25 | 1.000 | 25/25 |
| 2 | measured | 0.964 | 25/25 | 0.967 | 25/25 |
| 3 | V1 | 1.000 | 25/25 | 0.994 | 25/25 |
| 4 | V1 | 0.945 | 25/25 | 0.954 | 25/25 |
| 3 | V2 | 1.000 | 7/7 | 0.898 | 7/7 |
| 4 | V2 | 1.000 | 7/7 | 0.980 | 7/7 |
| 3 | V3 | 0.900 | 25/25 | 0.861 | 25/25 |
| 4 | V3 | 0.794 | 25/25 | 0.822 | 25/25 |
| 1 | V0 | 1.000 | 25/25 | 0.997 | 25/25 |
| 2 | V0 | 1.000 | 25/25 | 0.992 | 25/25 |
| 3 | V0 | 1.000 | 25/25 | 1.000 | 25/25 |
| 4 | V0 | 1.000 | 25/25 | 0.994 | 25/25 |

## Rung 2b: V1 with true poses

Median centered complex correlation: 0.965. Median gain: 0.935. Median angular error: 1.95 deg.

| Window | Correlation | Gain | Median angle error deg | Max angle error deg |
|---|---|---|---|---|
| indoor_forward_10_000 | 0.976 | 1.015 | 1.99 | 11.85 |
| indoor_forward_10_081 | 0.970 | 0.936 | 2.36 | 9.65 |
| indoor_forward_10_162 | 0.977 | 0.962 | 1.94 | 12.40 |
| indoor_forward_10_243 | 0.968 | 0.944 | 2.20 | 16.17 |
| indoor_forward_3_000 | 0.987 | 0.981 | 1.53 | 11.74 |
| indoor_forward_5_000 | 0.984 | 1.076 | 1.22 | 4.39 |
| indoor_forward_5_081 | 0.901 | 0.812 | 1.17 | 4.48 |
| indoor_forward_5_162 | 0.905 | 0.859 | 1.57 | 13.84 |
| indoor_forward_7_486 | 0.970 | 0.935 | 1.67 | 9.68 |
| indoor_forward_7_567 | 0.974 | 0.914 | 1.64 | 5.73 |
| indoor_forward_9_000 | 0.984 | 1.031 | 1.00 | 4.98 |
| indoor_forward_9_081 | 0.989 | 0.968 | 1.01 | 8.54 |
| indoor_forward_9_162 | 0.965 | 0.947 | 1.95 | 14.29 |
| outdoor_forward_1_000 | 0.934 | 0.952 | 0.57 | 13.33 |
| outdoor_forward_1_081 | 0.836 | 0.672 | 3.12 | 19.79 |
| outdoor_forward_1_162 | 0.772 | 0.641 | 2.71 | 19.73 |
| outdoor_forward_1_324 | 0.877 | 0.775 | 2.22 | 6.45 |
| outdoor_forward_1_405 | 0.703 | 0.472 | 2.27 | 10.22 |
| outdoor_forward_1_486 | 0.738 | 0.483 | 2.48 | 21.66 |
| outdoor_forward_3_000 | 0.943 | 0.904 | 1.17 | 14.91 |
| outdoor_forward_3_081 | 0.929 | 0.873 | 3.37 | 7.92 |
| outdoor_forward_3_162 | 0.572 | 0.360 | 3.95 | 32.37 |
| outdoor_forward_3_810 | 0.975 | 0.968 | 2.57 | 19.72 |
| outdoor_forward_3_972 | 0.965 | 0.922 | 2.89 | 20.47 |
| outdoor_forward_5_000 | 0.972 | 0.947 | 0.74 | 13.06 |

## Time audit of F01 to F06

- `experiments/f01_stage0.py` line 131 reads the real `truth["t"]`, but line 221 stores only its median diff as `dt`; `src/pathrec/pathverdict.py::shooting_fit` line 257 and `preintegration_fit` line 314 reduce `t` to median dt, and `drag_response` lines 134-158 integrate on a uniform grid, so dropped-frame gaps are not represented. `smooth_derivative` receives the median `dt` too.
- `experiments/f04_spline_fit.py` line 107 reads the real `truth["t"]` and line 191 passes it to `src/pathrec/spline_fit.py::fit_spline_path`; that function uses the real timestamps in `u = (t - t0) / span` at line 102 and the derivatives at lines 114-115. But its knot count uses median dt at lines 97-99 and `drag_velocity` uses median dt at line 134, so the spline geometry uses real times while knots and drag dynamics do not.
- `src/pathrec/evaluate.py::score_clip` line 71 takes a scalar `dt` and lines 108-109 pass it to `src/pathrec/lean.py::differentiate`; line 46 documents `t = arange(N) * dt` and lines 61-63 implement it, so callers treat frames as evenly spaced. `remote/c_dpvo.py` line 73 loads frames in index order, line 97 feeds frame index `t` to DPVO with no video timestamps, and line 110 calls `score_clip` with `dt = 1.0 / float(meta["fps"])`. `data/pathrec/poses/dpvo/*.npz` stores only `c2w`, with no timestamps.
- `experiments/f02_stage1.py` line 41, `experiments/f05_lean_error.py::bakeoff_direction` line 137 and `experiments/f06_score_extractors.py` line 86 pass `dt = 1/fps` to `score_clip`. `experiments/f05_lean_error.py::path_leans` line 93 uses real `truth["t"]` for the spline but line 115 uses median dt for its window size. `experiments/f03_anwm.py` line 59 uses `dt = 1.0`, matching the generated 1 s frame step.
- One sentence on November's result: as far as the code shows, every UZH acceleration or verdict path in F01 to F06 either assumed uniform frame spacing or reduced real timestamps to median dt, so the dropped-frame gaps were not represented and may have contributed to the November failure; the code alone does not quantify how much.


## Notes

- Missing readings at an error level count as missed. Windows with no untouched reading for a variant are excluded from that variant and listed. V2 uses stored ViPE poses for windows inside the first 150 frames; it has no new ViPE run on re-tilted frames.
- Missing little_10 re-tilt frames are excluded, not counted as misses: indoor_forward_3_000, indoor_forward_9_162, outdoor_forward_3_081, outdoor_forward_3_810
- The frozen S3 amount limits 0.550 to 1.071 were not used as the video amount limits; the amount limits here are fitted held out as the rule specifies.
- No modal job was launched from this worker.


---

# T14 video-only required tilt from the video alone: Primary 23 windows, measured rms angle at most 4 degrees

Rule: `configs/t14_video_only_prereg.yaml` (initial rule and amendment committed before this rerun). Windows: 23 from 8 flights. Variants: V0 baseline, V1 primary, V2 ViPE, V3 nose yaw. Smoothing window: 0.35 s (chosen by leave one flight out on DPVO direction error).

The primary analysis excludes windows with measured `rms_angle_deg > 4`: outdoor_forward_1_000 (5.04 deg) and outdoor_forward_3_000 (4.45 deg). This filter uses measured data only. The full 25-window population is shown separately.

## Decision table (primary variant V1, direction level)

Rung passes: {'1': True, '2': False, '3': True, '4': False}. Result: only at rung 3: the path from the video is good enough, the tilt reading is the weak part.
V0 rung 4 passes: True; V1 rung 4 passes: False. V0 passes but V1 does not; this is only an oracle-reference result, not deployable.

Amount extra result, exact V: rung 3 smallest error at 80% = not reached at 10 deg, rung 4 = not reached at 10 deg.

## One allowed speed-only change

Not triggered because rung 2 did not pass while rung 3 failed.

## Diagnostics before scoring

### DPVO direction of travel against measured direction

Median angular error in degrees; speed bands use the measured horizontal speed.

| Flight / set | Median error deg | <2 m/s | 2-5 m/s | >=5 m/s |
|---|---|---|---|---|
| indoor_forward_10_000 | 0.95 | 1.72 | 0.70 | nan |
| indoor_forward_10_081 | 0.66 | nan | 0.65 | 0.70 |
| indoor_forward_10_162 | 0.35 | nan | 0.35 | 0.34 |
| indoor_forward_10_243 | 0.60 | nan | 0.60 | 0.59 |
| indoor_forward_3_000 | 0.49 | 0.86 | 0.28 | 0.29 |
| indoor_forward_5_000 | 0.92 | 0.92 | 0.89 | nan |
| indoor_forward_5_081 | 0.39 | 1.25 | 0.36 | nan |
| indoor_forward_5_162 | 0.68 | 0.53 | 0.69 | nan |
| indoor_forward_7_486 | 0.68 | 2.41 | 0.80 | 0.35 |
| indoor_forward_7_567 | 0.26 | nan | 0.26 | nan |
| indoor_forward_9_000 | 0.72 | 1.32 | 0.62 | nan |
| indoor_forward_9_081 | 0.41 | nan | 0.38 | 0.64 |
| indoor_forward_9_162 | 0.51 | nan | 0.42 | 0.64 |
| outdoor_forward_1_081 | 0.30 | nan | 0.74 | 0.22 |
| outdoor_forward_1_162 | 0.74 | nan | nan | 0.74 |
| outdoor_forward_1_324 | 0.22 | nan | 0.31 | 0.20 |
| outdoor_forward_1_405 | 0.17 | nan | nan | 0.17 |
| outdoor_forward_1_486 | 0.26 | nan | 0.25 | 0.27 |
| outdoor_forward_3_081 | 0.33 | nan | nan | 0.33 |
| outdoor_forward_3_162 | 0.36 | nan | nan | 0.36 |
| outdoor_forward_3_810 | 0.36 | nan | nan | 0.36 |
| outdoor_forward_3_972 | 0.33 | nan | 0.08 | 0.35 |
| outdoor_forward_5_000 | 0.29 | 1.14 | 0.27 | 0.18 |
| all | 0.39 | 1.20 | 0.40 | 0.35 |

### Nose follows direction of travel, measured data

Overall median angle between measured body nose heading and measured velocity heading: 30.76 deg. By speed: <2 m/s 41.27, 2-5 m/s 27.36, >=5 m/s 30.63 deg.

| Window | Measured nose vs velocity deg | DPVO nose vs travel deg |
|---|---|---|
| indoor_forward_10_000 | 41.10 | 41.77 |
| indoor_forward_10_081 | 30.14 | 30.46 |
| indoor_forward_10_162 | 34.28 | 34.50 |
| indoor_forward_10_243 | 16.13 | 14.95 |
| indoor_forward_3_000 | 27.82 | 23.96 |
| indoor_forward_5_000 | 31.66 | 24.08 |
| indoor_forward_5_081 | 9.55 | 9.20 |
| indoor_forward_5_162 | 20.64 | 20.63 |
| indoor_forward_7_486 | 52.29 | 53.79 |
| indoor_forward_7_567 | 77.89 | 77.68 |
| indoor_forward_9_000 | 26.63 | 19.15 |
| indoor_forward_9_081 | 35.24 | 35.58 |
| indoor_forward_9_162 | 43.24 | 42.49 |
| outdoor_forward_1_081 | 26.43 | 26.22 |
| outdoor_forward_1_162 | 32.88 | 32.43 |
| outdoor_forward_1_324 | 30.76 | 31.14 |
| outdoor_forward_1_405 | 52.81 | 52.80 |
| outdoor_forward_1_486 | 20.70 | 20.98 |
| outdoor_forward_3_081 | 27.46 | 27.42 |
| outdoor_forward_3_162 | 35.33 | 35.13 |
| outdoor_forward_3_810 | 30.63 | 30.31 |
| outdoor_forward_3_972 | 34.00 | 33.50 |
| outdoor_forward_5_000 | 20.52 | 19.99 |

## Direction level (no scale): D = min(C, R, H)

Cells are caught / total with rough 95% intervals from resampling flights. Errors are shown in degrees (median realized error) and as a share of the required tilt (%).

| Rung | Variant | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg | Error none deg (%) | Error mirrored deg (%) | Error 5 deg (%) | Error 10 deg (%) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | measured | 1/23 (4%, 0-12%) | 23/23 (100%, 100-100%) | 23/23 (100%, 100-100%) | 3/23 (13%, 3-29%) | 4/19 (21%, 7-43%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 2 | measured | 3/23 (13%, 0-35%) | 14/23 (61%, 26-100%) | 15/23 (65%, 29-100%) | 3/23 (13%, 0-35%) | 3/19 (16%, 0-39%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |
| 3 | V1 | 2/23 (9%, 0-20%) | 23/23 (100%, 100-100%) | 22/23 (96%, 88-100%) | 4/23 (17%, 4-30%) | 4/19 (21%, 6-32%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 3 | V2 | 1/5 (20%, 0-60%) | 5/5 (100%, 100-100%) | 2/5 (40%, 0-80%) | 0/5 (0%, 0-0%) | 0/4 (0%, 0-0%) | 10.9 (100%) | 5.2 (128%) | 2.9 (25%) | 5.0 (46%) |
| 3 | V3 | 0/23 (0%, 0-0%) | 0/23 (0%, 0-0%) | 0/23 (0%, 0-0%) | 0/23 (0%, 0-0%) | 0/19 (0%, 0-0%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 4 | V1 | 2/23 (9%, 0-23%) | 12/23 (52%, 24-88%) | 12/23 (52%, 21-85%) | 2/23 (9%, 0-23%) | 3/19 (16%, 0-39%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |
| 4 | V2 | 1/5 (20%, 0-60%) | 5/5 (100%, 100-100%) | 4/5 (80%, 40-100%) | 0/5 (0%, 0-0%) | 0/4 (0%, 0-0%) | 12.0 (107%) | 5.6 (130%) | 2.8 (27%) | 4.6 (44%) |
| 4 | V3 | 0/23 (0%, 0-0%) | 0/23 (0%, 0-0%) | 0/23 (0%, 0-0%) | 0/23 (0%, 0-0%) | 0/19 (0%, 0-0%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |

## Amount level: gain with V exact, +10% and -10%

Limits are fitted held out on untouched windows at 5 % rejection. Cells are caught / total; the first cell is untouched wrongly rejected.

| Rung | Variant | Speed setting | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg | Error none deg (%) | Error mirrored deg (%) | Error 5 deg (%) | Error 10 deg (%) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | measured | exact | 1/23 (4%, 0-12%) | 23/23 (100%, 100-100%) | 23/23 (100%, 100-100%) | 12/23 (52%, 37-71%) | 18/19 (95%, 81-100%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 2 | measured | exact | 4/23 (17%, 0-46%) | 18/23 (78%, 54-100%) | 17/23 (74%, 60-88%) | 2/23 (9%, 0-23%) | 3/19 (16%, 0-39%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |
| 3 | V1 | exact | 1/23 (4%, 0-14%) | 23/23 (100%, 100-100%) | 18/23 (78%, 62-93%) | 2/23 (9%, 0-18%) | 4/19 (21%, 0-40%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 3 | V1 | plus | 1/23 (4%, 0-14%) | 23/23 (100%, 100-100%) | 18/23 (78%, 62-93%) | 2/23 (9%, 0-18%) | 4/19 (21%, 0-40%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 3 | V1 | minus | 1/23 (4%, 0-14%) | 23/23 (100%, 100-100%) | 18/23 (78%, 62-93%) | 2/23 (9%, 0-18%) | 4/19 (21%, 0-40%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 3 | V2 | exact | 1/5 (20%, 0-60%) | 0/5 (0%, 0-0%) | 0/5 (0%, 0-0%) | 0/5 (0%, 0-0%) | 0/4 (0%, 0-0%) | 10.9 (100%) | 5.2 (128%) | 2.9 (25%) | 5.0 (46%) |
| 3 | V2 | plus | 1/5 (20%, 0-60%) | 2/5 (40%, 0-80%) | 0/5 (0%, 0-0%) | 0/5 (0%, 0-0%) | 0/4 (0%, 0-0%) | 10.9 (100%) | 5.2 (128%) | 2.9 (25%) | 5.0 (46%) |
| 3 | V2 | minus | 1/5 (20%, 0-60%) | 0/5 (0%, 0-0%) | 0/5 (0%, 0-0%) | 0/5 (0%, 0-0%) | 0/4 (0%, 0-0%) | 10.9 (100%) | 5.2 (128%) | 2.9 (25%) | 5.0 (46%) |
| 3 | V3 | exact | 2/23 (9%, 0-19%) | 0/23 (0%, 0-0%) | 12/23 (52%, 22-81%) | 2/23 (9%, 0-18%) | 3/19 (16%, 0-29%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 3 | V3 | plus | 2/23 (9%, 0-19%) | 0/23 (0%, 0-0%) | 11/23 (48%, 20-76%) | 2/23 (9%, 0-18%) | 3/19 (16%, 0-29%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 3 | V3 | minus | 2/23 (9%, 0-19%) | 0/23 (0%, 0-0%) | 12/23 (52%, 22-81%) | 2/23 (9%, 0-18%) | 2/19 (11%, 0-20%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 4 | V1 | exact | 2/23 (9%, 0-23%) | 15/23 (65%, 48-89%) | 17/23 (74%, 60-88%) | 2/23 (9%, 0-23%) | 3/19 (16%, 0-29%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |
| 4 | V1 | plus | 2/23 (9%, 0-23%) | 15/23 (65%, 48-89%) | 17/23 (74%, 60-88%) | 2/23 (9%, 0-23%) | 3/19 (16%, 0-29%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |
| 4 | V1 | minus | 2/23 (9%, 0-23%) | 15/23 (65%, 48-89%) | 17/23 (74%, 60-88%) | 2/23 (9%, 0-23%) | 3/19 (16%, 0-29%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |
| 4 | V2 | exact | 1/5 (20%, 0-60%) | 0/5 (0%, 0-0%) | 0/5 (0%, 0-0%) | 0/5 (0%, 0-0%) | 0/4 (0%, 0-0%) | 12.0 (107%) | 5.6 (130%) | 2.8 (27%) | 4.6 (44%) |
| 4 | V2 | plus | 1/5 (20%, 0-60%) | 1/5 (20%, 0-60%) | 0/5 (0%, 0-0%) | 0/5 (0%, 0-0%) | 0/4 (0%, 0-0%) | 12.0 (107%) | 5.6 (130%) | 2.8 (27%) | 4.6 (44%) |
| 4 | V2 | minus | 1/5 (20%, 0-60%) | 0/5 (0%, 0-0%) | 0/5 (0%, 0-0%) | 0/5 (0%, 0-0%) | 0/4 (0%, 0-0%) | 12.0 (107%) | 5.6 (130%) | 2.8 (27%) | 4.6 (44%) |
| 4 | V3 | exact | 5/23 (22%, 4-44%) | 1/23 (4%, 0-12%) | 14/23 (61%, 33-86%) | 3/23 (13%, 0-27%) | 3/19 (16%, 0-29%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |
| 4 | V3 | plus | 4/23 (17%, 0-38%) | 1/23 (4%, 0-12%) | 14/23 (61%, 33-86%) | 3/23 (13%, 0-27%) | 3/19 (16%, 0-29%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |
| 4 | V3 | minus | 5/23 (22%, 4-44%) | 1/23 (4%, 0-12%) | 14/23 (61%, 33-86%) | 3/23 (13%, 0-27%) | 3/19 (16%, 0-29%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |

## V0 baseline: F01 shooting statistic rho (upper held-out limit)

V0 fits scale on this window's untouched version and holds it for edits. A real user does not have that untouched reference, so V0 is not deployable. This limitation applies to every V0 number below.

| Rung | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg | Error none deg (%) | Error mirrored deg (%) | Error 5 deg (%) | Error 10 deg (%) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2/23 (9%, 0-32%) | 23/23 (100%, 100-100%) | 22/23 (96%, 88-100%) | 8/23 (35%, 10-73%) | 14/19 (74%, 59-94%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 2 | 2/23 (9%, 0-28%) | 23/23 (100%, 100-100%) | 22/23 (96%, 88-100%) | 8/23 (35%, 11-67%) | 13/19 (68%, 46-88%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |
| 3 | 2/23 (9%, 0-32%) | 23/23 (100%, 100-100%) | 23/23 (100%, 100-100%) | 9/23 (39%, 21-67%) | 12/19 (63%, 42-94%) | 20.6 (100%) | 14.3 (128%) | 3.7 (20%) | 7.2 (36%) |
| 4 | 1/23 (4%, 0-19%) | 23/23 (100%, 100-100%) | 22/23 (96%, 88-100%) | 7/23 (30%, 15-50%) | 13/19 (68%, 46-94%) | 23.1 (106%) | 17.7 (136%) | 4.9 (31%) | 7.9 (47%) |

## Exploratory limit-free view: AUC of D against none and mirrored

AUC 1 means untouched always has a higher D than the wrong flight; 0.5 is chance. V0 uses minus rho so higher means more correct.

| Rung | Variant | Untouched vs none | n | Untouched vs mirrored | n |
|---|---|---|---|---|---|
| 1 | measured | 1.000 | 23/23 | 1.000 | 23/23 |
| 2 | measured | 0.961 | 23/23 | 0.967 | 23/23 |
| 3 | V1 | 1.000 | 23/23 | 0.996 | 23/23 |
| 4 | V1 | 0.940 | 23/23 | 0.954 | 23/23 |
| 3 | V2 | 1.000 | 5/5 | 0.880 | 5/5 |
| 4 | V2 | 1.000 | 5/5 | 0.960 | 5/5 |
| 3 | V3 | 0.913 | 23/23 | 0.885 | 23/23 |
| 4 | V3 | 0.806 | 23/23 | 0.848 | 23/23 |
| 1 | V0 | 1.000 | 23/23 | 0.998 | 23/23 |
| 2 | V0 | 1.000 | 23/23 | 0.994 | 23/23 |
| 3 | V0 | 1.000 | 23/23 | 1.000 | 23/23 |
| 4 | V0 | 1.000 | 23/23 | 0.996 | 23/23 |

## Rung 2b: V1 with true poses

Median centered complex correlation: 0.968. Median gain: 0.935. Median angular error: 1.99 deg.

| Window | Correlation | Gain | Median angle error deg | Max angle error deg |
|---|---|---|---|---|
| indoor_forward_10_000 | 0.976 | 1.015 | 1.99 | 11.85 |
| indoor_forward_10_081 | 0.970 | 0.936 | 2.36 | 9.65 |
| indoor_forward_10_162 | 0.977 | 0.962 | 1.94 | 12.40 |
| indoor_forward_10_243 | 0.968 | 0.944 | 2.20 | 16.17 |
| indoor_forward_3_000 | 0.987 | 0.981 | 1.53 | 11.74 |
| indoor_forward_5_000 | 0.984 | 1.076 | 1.22 | 4.39 |
| indoor_forward_5_081 | 0.901 | 0.812 | 1.17 | 4.48 |
| indoor_forward_5_162 | 0.905 | 0.859 | 1.57 | 13.84 |
| indoor_forward_7_486 | 0.970 | 0.935 | 1.67 | 9.68 |
| indoor_forward_7_567 | 0.974 | 0.914 | 1.64 | 5.73 |
| indoor_forward_9_000 | 0.984 | 1.031 | 1.00 | 4.98 |
| indoor_forward_9_081 | 0.989 | 0.968 | 1.01 | 8.54 |
| indoor_forward_9_162 | 0.965 | 0.947 | 1.95 | 14.29 |
| outdoor_forward_1_081 | 0.836 | 0.672 | 3.12 | 19.79 |
| outdoor_forward_1_162 | 0.772 | 0.641 | 2.71 | 19.73 |
| outdoor_forward_1_324 | 0.877 | 0.775 | 2.22 | 6.45 |
| outdoor_forward_1_405 | 0.703 | 0.472 | 2.27 | 10.22 |
| outdoor_forward_1_486 | 0.738 | 0.483 | 2.48 | 21.66 |
| outdoor_forward_3_081 | 0.929 | 0.873 | 3.37 | 7.92 |
| outdoor_forward_3_162 | 0.572 | 0.360 | 3.95 | 32.37 |
| outdoor_forward_3_810 | 0.975 | 0.968 | 2.57 | 19.72 |
| outdoor_forward_3_972 | 0.965 | 0.922 | 2.89 | 20.47 |
| outdoor_forward_5_000 | 0.972 | 0.947 | 0.74 | 13.06 |

## Time audit of F01 to F06

- `experiments/f01_stage0.py` line 131 reads the real `truth["t"]`, but line 221 stores only its median diff as `dt`; `src/pathrec/pathverdict.py::shooting_fit` line 257 and `preintegration_fit` line 314 reduce `t` to median dt, and `drag_response` lines 134-158 integrate on a uniform grid, so dropped-frame gaps are not represented. `smooth_derivative` receives the median `dt` too.
- `experiments/f04_spline_fit.py` line 107 reads the real `truth["t"]` and line 191 passes it to `src/pathrec/spline_fit.py::fit_spline_path`; that function uses the real timestamps in `u = (t - t0) / span` at line 102 and the derivatives at lines 114-115. But its knot count uses median dt at lines 97-99 and `drag_velocity` uses median dt at line 134, so the spline geometry uses real times while knots and drag dynamics do not.
- `src/pathrec/evaluate.py::score_clip` line 71 takes a scalar `dt` and lines 108-109 pass it to `src/pathrec/lean.py::differentiate`; line 46 documents `t = arange(N) * dt` and lines 61-63 implement it, so callers treat frames as evenly spaced. `remote/c_dpvo.py` line 73 loads frames in index order, line 97 feeds frame index `t` to DPVO with no video timestamps, and line 110 calls `score_clip` with `dt = 1.0 / float(meta["fps"])`. `data/pathrec/poses/dpvo/*.npz` stores only `c2w`, with no timestamps.
- `experiments/f02_stage1.py` line 41, `experiments/f05_lean_error.py::bakeoff_direction` line 137 and `experiments/f06_score_extractors.py` line 86 pass `dt = 1/fps` to `score_clip`. `experiments/f05_lean_error.py::path_leans` line 93 uses real `truth["t"]` for the spline but line 115 uses median dt for its window size. `experiments/f03_anwm.py` line 59 uses `dt = 1.0`, matching the generated 1 s frame step.
- One sentence on November's result: as far as the code shows, every UZH acceleration or verdict path in F01 to F06 either assumed uniform frame spacing or reduced real timestamps to median dt, so the dropped-frame gaps were not represented and may have contributed to the November failure; the code alone does not quantify how much.


## Notes

- Missing readings at an error level count as missed. Windows with no untouched reading for a variant are excluded from that variant and listed. V2 uses stored ViPE poses for windows inside the first 150 frames; it has no new ViPE run on re-tilted frames.
- Missing little_10 re-tilt frames are excluded, not counted as misses: indoor_forward_3_000, indoor_forward_9_162, outdoor_forward_3_081, outdoor_forward_3_810
- The frozen S3 amount limits 0.550 to 1.071 were not used as the video amount limits; the amount limits here are fitted held out as the rule specifies.
- No modal job was launched from this worker.
