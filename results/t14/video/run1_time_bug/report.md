# T14 video-only required tilt from the video alone

Rule: `configs/t14_video_only_prereg.yaml` (committed before any t14 window was scored). Windows: 25 from 8 flights. Variants: V0 baseline, V1 primary, V2 ViPE, V3 nose yaw. Smoothing window: 0.7 s (chosen by leave one flight out on DPVO direction error).

## Decision table (primary variant V1, direction level)

Rung passes: {'1': False, '2': False, '3': False, '4': False}. Result: fails at rung 1: statistic or pipeline bug; fix first.

Amount extra result, exact V: rung 3 smallest error at 80% = None, rung 4 = None degrees.

## Diagnostics before scoring

### DPVO direction of travel against measured direction

Median angular error in degrees; speed bands use the measured horizontal speed.

| Flight / set | Median error deg | <2 m/s | 2-5 m/s | >=5 m/s |
|---|---|---|---|---|
| indoor_forward_10_000 | 1.42 | 3.63 | 0.92 | nan |
| indoor_forward_10_081 | 1.10 | nan | 1.25 | 0.53 |
| indoor_forward_10_162 | 0.85 | nan | 1.09 | 0.57 |
| indoor_forward_10_243 | 1.38 | nan | 1.53 | 1.27 |
| indoor_forward_3_000 | 1.11 | 1.12 | 1.60 | 0.57 |
| indoor_forward_5_000 | 0.60 | 0.60 | 0.59 | nan |
| indoor_forward_5_081 | 0.46 | 0.68 | 0.44 | nan |
| indoor_forward_5_162 | 0.48 | 0.84 | 0.43 | nan |
| indoor_forward_7_486 | 1.19 | 4.55 | 1.18 | 1.40 |
| indoor_forward_7_567 | 1.09 | nan | 1.09 | nan |
| indoor_forward_9_000 | 1.23 | 1.23 | 1.24 | nan |
| indoor_forward_9_081 | 1.41 | nan | 1.85 | 0.57 |
| indoor_forward_9_162 | 0.77 | nan | 0.98 | 0.62 |
| outdoor_forward_1_000 | 0.88 | 1.08 | 0.53 | nan |
| outdoor_forward_1_081 | 0.19 | nan | 0.44 | 0.19 |
| outdoor_forward_1_162 | 0.36 | nan | nan | 0.36 |
| outdoor_forward_1_324 | 0.37 | nan | 0.48 | 0.32 |
| outdoor_forward_1_405 | 0.16 | nan | nan | 0.16 |
| outdoor_forward_1_486 | 0.30 | nan | 0.30 | 0.30 |
| outdoor_forward_3_000 | 0.83 | 1.19 | 0.50 | 0.37 |
| outdoor_forward_3_081 | 0.45 | nan | nan | 0.45 |
| outdoor_forward_3_162 | 0.68 | nan | nan | 0.68 |
| outdoor_forward_3_810 | 1.21 | nan | nan | 1.21 |
| outdoor_forward_3_972 | 0.98 | nan | 2.15 | 0.96 |
| outdoor_forward_5_000 | 0.50 | 2.03 | 0.41 | 0.25 |
| all | 0.83 | 1.16 | 0.95 | 0.55 |

### Nose follows direction of travel, measured data

Overall median angle between measured body nose heading and measured velocity heading: 30.76 deg. By speed: <2 m/s 42.89, 2-5 m/s 23.30, >=5 m/s 30.58 deg.

| Window | Measured nose vs velocity deg | DPVO nose vs travel deg |
|---|---|---|
| indoor_forward_10_000 | 41.10 | 40.13 |
| indoor_forward_10_081 | 30.14 | 28.87 |
| indoor_forward_10_162 | 34.28 | 32.76 |
| indoor_forward_10_243 | 16.13 | 15.14 |
| indoor_forward_3_000 | 27.82 | 21.88 |
| indoor_forward_5_000 | 31.66 | 21.82 |
| indoor_forward_5_081 | 9.55 | 8.96 |
| indoor_forward_5_162 | 20.64 | 19.81 |
| indoor_forward_7_486 | 52.29 | 48.60 |
| indoor_forward_7_567 | 77.89 | 74.11 |
| indoor_forward_9_000 | 26.63 | 17.75 |
| indoor_forward_9_081 | 35.24 | 33.03 |
| indoor_forward_9_162 | 43.24 | 41.07 |
| outdoor_forward_1_000 | 64.67 | 60.55 |
| outdoor_forward_1_081 | 26.43 | 25.11 |
| outdoor_forward_1_162 | 32.88 | 32.09 |
| outdoor_forward_1_324 | 30.76 | 29.45 |
| outdoor_forward_1_405 | 52.81 | 52.28 |
| outdoor_forward_1_486 | 20.70 | 19.96 |
| outdoor_forward_3_000 | 25.33 | 18.33 |
| outdoor_forward_3_081 | 27.46 | 26.66 |
| outdoor_forward_3_162 | 35.33 | 34.09 |
| outdoor_forward_3_810 | 30.63 | 29.48 |
| outdoor_forward_3_972 | 34.00 | 32.37 |
| outdoor_forward_5_000 | 20.52 | 19.24 |

## Direction level (no scale): D = min(C, R, H)

Cells are caught / total with rough 95% intervals from resampling flights. Errors are shown in degrees (median realized error) and as a share of the required tilt (%).

| Rung | Variant | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg | Error none deg (%) | Error mirrored deg (%) | Error 5 deg (%) | Error 10 deg (%) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | measured | 3/25 (12%, 0-24%) | 25/25 (100%, 100-100%) | 25/25 (100%, 100-100%) | 3/25 (12%, 0-24%) | 4/21 (19%, 5-38%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 2 | measured | 4/25 (16%, 0-40%) | 23/25 (92%, 80-100%) | 25/25 (100%, 100-100%) | 3/25 (12%, 0-30%) | 4/21 (19%, 0-44%) | 21.7 (107%) | 17.6 (137%) | 5.4 (31%) | 7.4 (48%) |
| 3 | V1 | 2/25 (8%, 0-18%) | 19/25 (76%, 40-100%) | 17/25 (68%, 32-96%) | 2/25 (8%, 0-18%) | 2/21 (10%, 0-24%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V2 | 1/7 (14%, 0-43%) | 7/7 (100%, 100-100%) | 7/7 (100%, 100-100%) | 0/7 (0%, 0-0%) | 0/6 (0%, 0-0%) | 9.1 (100%) | 5.7 (128%) | 3.2 (36%) | 6.1 (46%) |
| 3 | V3 | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/21 (0%, 0-0%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 4 | V1 | 2/25 (8%, 0-18%) | 16/25 (64%, 32-93%) | 18/25 (72%, 35-100%) | 2/25 (8%, 0-18%) | 1/21 (5%, 0-16%) | 21.7 (107%) | 17.6 (137%) | 5.4 (31%) | 7.4 (48%) |
| 4 | V2 | 1/7 (14%, 0-43%) | 7/7 (100%, 100-100%) | 7/7 (100%, 100-100%) | 0/7 (0%, 0-0%) | 0/6 (0%, 0-0%) | 11.9 (108%) | 5.6 (131%) | 4.3 (35%) | 5.4 (54%) |
| 4 | V3 | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/25 (0%, 0-0%) | 0/21 (0%, 0-0%) | 21.7 (107%) | 17.6 (137%) | 5.4 (31%) | 7.4 (48%) |

## Amount level: gain with V exact, +10% and -10%

Limits are fitted held out on untouched windows at 5 % rejection. Cells are caught / total; the first cell is untouched wrongly rejected.

| Rung | Variant | Speed setting | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg | Error none deg (%) | Error mirrored deg (%) | Error 5 deg (%) | Error 10 deg (%) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | measured | exact | 2/25 (8%, 0-20%) | 25/25 (100%, 100-100%) | 25/25 (100%, 100-100%) | 15/25 (60%, 46-76%) | 20/21 (95%, 84-100%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 2 | measured | exact | 4/25 (16%, 0-40%) | 25/25 (100%, 100-100%) | 18/25 (72%, 62-81%) | 3/25 (12%, 0-30%) | 4/21 (19%, 0-44%) | 21.7 (107%) | 17.6 (137%) | 5.4 (31%) | 7.4 (48%) |
| 3 | V1 | exact | 2/25 (8%, 0-22%) | 0/25 (0%, 0-0%) | 11/25 (44%, 20-67%) | 2/25 (8%, 0-17%) | 3/21 (14%, 5-24%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V1 | plus | 2/25 (8%, 0-22%) | 0/25 (0%, 0-0%) | 11/25 (44%, 20-67%) | 1/25 (4%, 0-13%) | 2/21 (10%, 0-19%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V1 | minus | 2/25 (8%, 0-22%) | 0/25 (0%, 0-0%) | 11/25 (44%, 20-67%) | 2/25 (8%, 0-17%) | 3/21 (14%, 5-24%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V2 | exact | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/0 | 0/0 | 9.1 (100%) | 5.7 (128%) | 3.2 (36%) | 6.1 (46%) |
| 3 | V2 | plus | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/0 | 0/0 | 9.1 (100%) | 5.7 (128%) | 3.2 (36%) | 6.1 (46%) |
| 3 | V2 | minus | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/0 | 0/0 | 9.1 (100%) | 5.7 (128%) | 3.2 (36%) | 6.1 (46%) |
| 3 | V3 | exact | 2/25 (8%, 0-20%) | 0/25 (0%, 0-0%) | 10/25 (40%, 23-60%) | 2/25 (8%, 0-20%) | 2/21 (10%, 0-22%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V3 | plus | 2/25 (8%, 0-20%) | 0/25 (0%, 0-0%) | 10/25 (40%, 23-60%) | 2/25 (8%, 0-20%) | 2/21 (10%, 0-22%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 3 | V3 | minus | 2/25 (8%, 0-20%) | 0/25 (0%, 0-0%) | 10/25 (40%, 23-60%) | 2/25 (8%, 0-20%) | 2/21 (10%, 0-22%) | 20.5 (100%) | 14.1 (128%) | 3.8 (21%) | 7.4 (36%) |
| 4 | V1 | exact | 2/25 (8%, 0-22%) | 3/25 (12%, 0-33%) | 10/25 (40%, 15-65%) | 2/25 (8%, 0-22%) | 2/21 (10%, 0-19%) | 21.7 (107%) | 17.6 (137%) | 5.4 (31%) | 7.4 (48%) |
| 4 | V1 | plus | 2/25 (8%, 0-22%) | 2/25 (8%, 0-22%) | 10/25 (40%, 15-65%) | 2/25 (8%, 0-22%) | 2/21 (10%, 0-19%) | 21.7 (107%) | 17.6 (137%) | 5.4 (31%) | 7.4 (48%) |
| 4 | V1 | minus | 2/25 (8%, 0-22%) | 3/25 (12%, 0-33%) | 11/25 (44%, 20-67%) | 2/25 (8%, 0-17%) | 3/21 (14%, 5-24%) | 21.7 (107%) | 17.6 (137%) | 5.4 (31%) | 7.4 (48%) |
| 4 | V2 | exact | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/0 | 0/0 | 11.9 (108%) | 5.6 (131%) | 4.3 (35%) | 5.4 (54%) |
| 4 | V2 | plus | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/0 | 0/0 | 11.9 (108%) | 5.6 (131%) | 4.3 (35%) | 5.4 (54%) |
| 4 | V2 | minus | 1/7 (14%, 0-43%) | 0/7 (0%, 0-0%) | 0/7 (0%, 0-0%) | 0/0 | 0/0 | 11.9 (108%) | 5.6 (131%) | 4.3 (35%) | 5.4 (54%) |
| 4 | V3 | exact | 3/25 (12%, 3-24%) | 1/25 (4%, 0-10%) | 16/25 (64%, 40-87%) | 5/25 (20%, 3-38%) | 5/21 (24%, 5-41%) | 21.7 (107%) | 17.6 (137%) | 5.4 (31%) | 7.4 (48%) |
| 4 | V3 | plus | 3/25 (12%, 3-24%) | 1/25 (4%, 0-10%) | 16/25 (64%, 40-87%) | 3/25 (12%, 0-26%) | 5/21 (24%, 5-41%) | 21.7 (107%) | 17.6 (137%) | 5.4 (31%) | 7.4 (48%) |
| 4 | V3 | minus | 3/25 (12%, 3-24%) | 1/25 (4%, 0-10%) | 15/25 (60%, 37-81%) | 5/25 (20%, 3-38%) | 5/21 (24%, 5-41%) | 21.7 (107%) | 17.6 (137%) | 5.4 (31%) | 7.4 (48%) |

## V0 baseline: F01 shooting statistic rho (upper held-out limit)

| Rung | Untouched rejected | None | Mirrored | Size 5 deg | Size 10 deg |
|---|---|---|---|---|---|
| 1 | 2/25 (8%, 0-25%) | 25/25 (100%, 100-100%) | 24/25 (96%, 90-100%) | 8/25 (32%, 14-59%) | 16/21 (76%, 62-94%) |
| 2 | 2/25 (8%, 0-20%) | 25/25 (100%, 100-100%) | 24/25 (96%, 90-100%) | 8/25 (32%, 14-56%) | 14/21 (67%, 50-86%) |
| 3 | 2/25 (8%, 0-25%) | 25/25 (100%, 100-100%) | 24/25 (96%, 90-100%) | 6/25 (24%, 8-53%) | 10/21 (48%, 28-81%) |
| 4 | 2/25 (8%, 0-14%) | 25/25 (100%, 100-100%) | 24/25 (96%, 90-100%) | 6/25 (24%, 7-47%) | 10/21 (48%, 30-73%) |

## Notes

- Missing readings at an error level count as missed; windows with no untouched reading for a variant are excluded from that variant and its counts are lower (V2 uses the stored first 150 ViPE frames and is missing at re-tilted levels).
- The frozen S3 amount limits 0.550 to 1.071 were not used as the video amount limits; the amount limits here are fitted held out as the rule specifies.
- No modal job was launched from this worker.
