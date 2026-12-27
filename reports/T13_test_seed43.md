# T13 second seed (43), SolarWM only

Same check, limits, paths and pictures as the test (`reports/T13_test.md`); rule in `configs/t13_seed43.yaml`. **Ignore every S0 number below:** the centre crop that S0 needs was not read for this seed, to save money, so the table shows "missing", not a result.

Mode: test. Frozen check: **S3**; reader input: whole; sizes: 0, 1, 2, 3, 5, 7.5, 10 degrees; group sizes: 5, 10, 20.

Correct flights have at least 24 frames, at least 2 degrees of required-tilt spread, are not still pictures, and have heading error at most 15 degrees on the untouched clip from camera motion of level orig. Eligible clips use the same conditions without the heading check. Cells are caught / total; intervals are 95% from 5000 resamples of paths (seed 1).

Size-0 or error versions with a missing reading: 0 of 162 (reader 0, camera 0).

## A. Exact re-tilt errors

Correct flights: 21 clips; eligible clips: 24; old 10-degree subset: 12.

### Main table, correct flights

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 2/7 (0–57%) | 2/7 (0–57%) | 3/7 (14–71%) | 5/7 (43–100%) | 6/7 (57–100%) | 6/6 (100–100%) | 4/4 (100–100%) | 2/7 (0–57%) | 4.2 [2.3, 6.3] |
| medium | 3/8 (12–75%) | 3/8 (12–75%) | 3/8 (12–75%) | 5/8 (25–88%) | 4/8 (12–88%) | 5/8 (25–88%) | 8/8 (100–100%) | 3/8 (12–75%) | 8.7 [2.4, 9.3] |
| steep | 3/6 (17–83%) | 2/6 (0–67%) | 2/6 (0–67%) | 2/6 (0–67%) | 2/6 (0–67%) | 3/6 (17–83%) | 4/6 (33–100%) | 3/6 (17–83%) | over 10 |
| all | 8/21 (19–57%) | 7/21 (14–52%) | 8/21 (19–57%) | 12/21 (38–76%) | 12/21 (38–76%) | 14/20 (50–90%) | 16/18 (72–100%) | 8/21 (19–57%) | 8.8 [4.6, 9.9] |

### All eligible clips

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 3/8 (12–75%) | 3/8 (12–75%) | 3/8 (12–75%) | 5/8 (25–88%) | 6/8 (38–100%) | 6/6 (100–100%) | 4/4 (100–100%) | 3/8 (12–75%) | 5.5 [2.7, 6.7] |
| medium | 3/8 (12–75%) | 3/8 (12–75%) | 3/8 (12–75%) | 5/8 (25–88%) | 4/8 (12–88%) | 5/8 (25–88%) | 8/8 (100–100%) | 3/8 (12–75%) | 8.7 [2.4, 9.3] |
| steep | 4/8 (12–88%) | 3/8 (12–75%) | 3/8 (12–75%) | 3/8 (12–75%) | 3/8 (12–75%) | 4/8 (12–88%) | 5/8 (25–88%) | 4/8 (12–88%) | over 10 |
| all | 10/24 (21–62%) | 9/24 (21–58%) | 9/24 (21–58%) | 13/24 (33–75%) | 13/24 (33–75%) | 15/22 (48–87%) | 17/20 (68–100%) | 10/24 (21–62%) | 9.3 [6.1, 10.0] |

### Today's rule S0 on the same correct flights

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 7/7 (100–100%) | 0/7 (0–0%) | 0/7 (0–0%) | 0/7 (0–0%) | 0/7 (0–0%) | 0/6 (0–0%) | 0/4 (0–0%) | 7/7 (100–100%) | 0.0 [0.0, 0.0] |
| medium | 8/8 (100–100%) | 0/8 (0–0%) | 0/8 (0–0%) | 0/8 (0–0%) | 0/8 (0–0%) | 0/8 (0–0%) | 0/8 (0–0%) | 8/8 (100–100%) | 0.0 [0.0, 0.0] |
| steep | 6/6 (100–100%) | 0/6 (0–0%) | 0/6 (0–0%) | 0/6 (0–0%) | 0/6 (0–0%) | 0/6 (0–0%) | 0/6 (0–0%) | 6/6 (100–100%) | 0.0 [0.0, 0.0] |
| all | 21/21 (100–100%) | 0/21 (0–0%) | 0/21 (0–0%) | 0/21 (0–0%) | 0/21 (0–0%) | 0/20 (0–0%) | 0/18 (0–0%) | 21/21 (100–100%) | 0.0 [0.0, 0.0] |

### Per model

**solarwm**

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 2/7 (0–57%) | 2/7 (0–57%) | 3/7 (14–71%) | 5/7 (43–100%) | 6/7 (57–100%) | 6/6 (100–100%) | 4/4 (100–100%) | 2/7 (0–57%) | 4.2 [2.3, 6.3] |
| medium | 3/8 (12–75%) | 3/8 (12–75%) | 3/8 (12–75%) | 5/8 (25–88%) | 4/8 (12–88%) | 5/8 (25–88%) | 8/8 (100–100%) | 3/8 (12–75%) | 8.7 [2.4, 9.3] |
| steep | 3/6 (17–83%) | 2/6 (0–67%) | 2/6 (0–67%) | 2/6 (0–67%) | 2/6 (0–67%) | 3/6 (17–83%) | 4/6 (33–100%) | 3/6 (17–83%) | over 10 |
| all | 8/21 (19–57%) | 7/21 (14–52%) | 8/21 (19–57%) | 12/21 (38–76%) | 12/21 (38–76%) | 14/20 (50–90%) | 16/18 (72–100%) | 8/21 (19–57%) | 8.8 [4.6, 9.9] |

### Too little and too much apart

**too little**

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 1/3 (0–100%) | 1/3 (0–100%) | 1/3 (0–100%) | 1/3 (0–100%) | 2/3 (0–100%) | 2/2 (100–100%) | — | 1/3 (0–100%) | 6.0 [0.0, 6.8] |
| medium | 1/4 (0–75%) | 1/4 (0–75%) | 1/4 (0–75%) | 1/4 (0–75%) | 0/4 (0–0%) | 1/4 (0–75%) | 4/4 (100–100%) | 1/4 (0–75%) | 9.3 [8.0, 9.5] |
| steep | 2/4 (0–100%) | 1/4 (0–75%) | 1/4 (0–75%) | 1/4 (0–75%) | 1/4 (0–75%) | 1/4 (0–75%) | 2/4 (0–100%) | 2/4 (0–100%) | over 10 |
| all | 4/11 (9–64%) | 3/11 (9–55%) | 3/11 (9–55%) | 3/11 (0–55%) | 3/11 (0–55%) | 4/10 (10–71%) | 6/8 (43–100%) | 4/11 (9–64%) | over 10 |

**too much**

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 1/4 (0–75%) | 1/4 (0–75%) | 2/4 (0–100%) | 4/4 (100–100%) | 4/4 (100–100%) | 4/4 (100–100%) | 4/4 (100–100%) | 1/4 (0–75%) | 2.6 [1.6, 2.8] |
| medium | 2/4 (0–100%) | 2/4 (0–100%) | 2/4 (0–100%) | 4/4 (100–100%) | 4/4 (100–100%) | 4/4 (100–100%) | 4/4 (100–100%) | 2/4 (0–100%) | 2.6 [0.0, 2.8] |
| steep | 1/2 (0–100%) | 1/2 (0–100%) | 1/2 (0–100%) | 1/2 (0–100%) | 1/2 (0–100%) | 2/2 (100–100%) | 2/2 (100–100%) | 1/2 (0–100%) | 6.5 [0.0, 7.0] |
| all | 4/10 (10–70%) | 4/10 (10–70%) | 5/10 (20–80%) | 9/10 (70–100%) | 9/10 (70–100%) | 10/10 (100–100%) | 10/10 (100–100%) | 4/10 (10–70%) | 2.8 [2.0, 5.8] |

### Old 10-degree subset

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | — | — | — | — | — | — | — | — | over 10 |
| medium | 2/6 (0–67%) | 2/6 (0–67%) | 2/6 (0–67%) | 4/6 (33–100%) | 4/6 (33–100%) | 4/6 (33–100%) | 6/6 (100–100%) | 2/6 (0–67%) | 8.5 [2.4, 9.2] |
| steep | 3/6 (17–83%) | 2/6 (0–67%) | 2/6 (0–67%) | 2/6 (0–67%) | 2/6 (0–67%) | 3/6 (17–83%) | 4/6 (33–100%) | 3/6 (17–83%) | over 10 |
| all | 5/12 (17–67%) | 4/12 (8–58%) | 4/12 (8–58%) | 6/12 (25–75%) | 6/12 (25–75%) | 7/12 (33–83%) | 10/12 (58–100%) | 5/12 (17–67%) | 9.7 [2.9, 9.8] |

Clips left out of the correct flights and why:

- solarwm g3 (g3__p05__correct): heading error 20.1 deg above 15 deg
- solarwm s6 (s6__p05__correct): heading error 17.1 deg above 15 deg
- solarwm s8 (s8__p10__correct): heading error 24.2 deg above 15 deg

## B. Commanded errors

No commanded-error clips were present in this run.

## C. Real flights (UZH windows)

Real-flight readings are not available (no real-flight readings); this table is skipped.

## Groups of clips

This table judges a set of clips together, not one clip.

| Model | Group size | Limit at 0 deg | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Smallest shared error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|---|
| both | 5 | 0.29 | 0.05 | 0.12 | 0.15 | 0.42 | 0.73 | 0.96 | 0.99 | 5.7 |
| both | 10 | 0.21 | 0.05 | 0.15 | 0.24 | 0.69 | 0.96 | 1.00 | 1.00 | 3.8 |
| both | 20 | 0.15 | 0.05 | 0.23 | 0.40 | 0.93 | 1.00 | 1.00 | 1.00 | 2.8 |
| solarwm | 5 | 0.29 | 0.05 | 0.12 | 0.15 | 0.42 | 0.73 | 0.96 | 0.99 | 5.7 |
| solarwm | 10 | 0.21 | 0.05 | 0.15 | 0.24 | 0.69 | 0.96 | 1.00 | 1.00 | 3.8 |
| solarwm | 20 | 0.15 | 0.05 | 0.23 | 0.40 | 0.93 | 1.00 | 1.00 | 1.00 | 2.8 |
