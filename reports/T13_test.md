# T13 test results

Mode: test. Frozen check: **S3**; reader input: whole; sizes: 0, 1, 2, 3, 5, 7.5, 10 degrees; group sizes: 5, 10, 20.

Correct flights have at least 24 frames, at least 2 degrees of required-tilt spread, are not still pictures, and have heading error at most 15 degrees on the untouched clip from camera motion of level orig. Eligible clips use the same conditions without the heading check. Cells are caught / total; intervals are 95% from 5000 resamples of paths (seed 1).

Size-0 or error versions with a missing reading: 0 of 405 (reader 0, camera 0).

## A. Exact re-tilt errors

Correct flights: 36 clips; eligible clips: 48; old 10-degree subset: 17.

### Main table, correct flights

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 2/15 (0–31%) | 3/15 (6–38%) | 7/15 (27–67%) | 11/15 (47–94%) | 15/15 (100–100%) | 12/12 (100–100%) | 8/8 (100–100%) | 2/15 (0–31%) | 3.5 [2.5, 4.2] |
| medium | 3/11 (8–50%) | 3/11 (7–56%) | 2/11 (0–42%) | 5/11 (11–83%) | 7/11 (33–92%) | 7/11 (33–92%) | 10/11 (75–100%) | 3/11 (8–50%) | 9.0 [2.9, 10.0] |
| steep | 1/10 (0–38%) | 2/10 (0–56%) | 2/10 (0–56%) | 2/10 (0–56%) | 3/10 (8–62%) | 5/10 (25–78%) | 6/10 (27–91%) | 1/10 (0–38%) | over 10 |
| all | 6/36 (6–29%) | 8/36 (10–36%) | 11/36 (16–46%) | 18/36 (30–69%) | 25/36 (50–87%) | 24/33 (55–90%) | 24/29 (65–97%) | 6/36 (6–29%) | 9.3 [4.3, 10.0] |

### All eligible clips

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 3/16 (6–38%) | 3/16 (6–38%) | 8/16 (31–69%) | 12/16 (50–94%) | 16/16 (100–100%) | 12/12 (100–100%) | 8/8 (100–100%) | 3/16 (6–38%) | 3.4 [2.5, 4.2] |
| medium | 6/16 (19–50%) | 6/16 (19–62%) | 4/16 (6–44%) | 7/16 (19–69%) | 11/16 (38–94%) | 11/16 (44–94%) | 12/16 (56–94%) | 6/16 (19–50%) | over 10 |
| steep | 5/16 (6–56%) | 4/16 (6–50%) | 6/16 (12–69%) | 4/16 (6–50%) | 7/16 (19–69%) | 8/16 (25–75%) | 9/16 (31–81%) | 5/16 (6–56%) | over 10 |
| all | 14/48 (19–42%) | 13/48 (15–40%) | 18/48 (25–50%) | 23/48 (31–65%) | 34/48 (54–85%) | 31/44 (55–85%) | 29/40 (57–86%) | 14/48 (19–42%) | over 10 |

### Today's rule S0 on the same correct flights

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 3/15 (6–38%) | 3/15 (6–38%) | 3/15 (6–42%) | 5/15 (13–54%) | 12/15 (62–94%) | 12/12 (100–100%) | 8/8 (100–100%) | 3/15 (6–38%) | 5.0 [4.4, 6.2] |
| medium | 0/11 (0–0%) | 0/11 (0–0%) | 0/11 (0–0%) | 0/11 (0–0%) | 4/11 (11–62%) | 6/11 (27–80%) | 8/11 (44–93%) | 0/11 (0–0%) | over 10 |
| steep | 0/10 (0–0%) | 0/10 (0–0%) | 0/10 (0–0%) | 0/10 (0–0%) | 1/10 (0–38%) | 2/10 (0–45%) | 3/10 (0–67%) | 0/10 (0–0%) | over 10 |
| all | 3/36 (0–17%) | 3/36 (0–17%) | 3/36 (0–18%) | 5/36 (3–25%) | 17/36 (29–65%) | 20/33 (41–79%) | 19/29 (43–85%) | 3/36 (0–17%) | over 10 |

### Per model

**solarwm**

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 2/8 (0–62%) | 2/8 (0–62%) | 3/8 (12–75%) | 6/8 (38–100%) | 8/8 (100–100%) | 6/6 (100–100%) | 4/4 (100–100%) | 2/8 (0–62%) | 3.4 [2.4, 4.4] |
| medium | 3/7 (14–86%) | 3/7 (14–86%) | 2/7 (0–71%) | 4/7 (14–86%) | 4/7 (29–86%) | 4/7 (29–86%) | 6/7 (57–100%) | 3/7 (14–86%) | 9.5 [0.0, 9.8] |
| steep | 1/7 (0–43%) | 2/7 (0–57%) | 2/7 (0–57%) | 2/7 (0–57%) | 2/7 (0–57%) | 3/7 (14–86%) | 4/7 (29–86%) | 1/7 (0–43%) | over 10 |
| all | 6/22 (9–45%) | 7/22 (14–50%) | 7/22 (14–50%) | 12/22 (32–73%) | 14/22 (45–82%) | 13/20 (43–85%) | 14/18 (56–95%) | 6/22 (9–45%) | over 10 |

**sana**

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 0/7 (0–0%) | 1/7 (0–43%) | 4/7 (14–86%) | 5/7 (43–100%) | 7/7 (100–100%) | 6/6 (100–100%) | 4/4 (100–100%) | 0/7 (0–0%) | 3.6 [1.9, 4.3] |
| medium | 0/4 (0–0%) | 0/4 (0–0%) | 0/4 (0–0%) | 1/4 (0–75%) | 3/4 (25–100%) | 3/4 (25–100%) | 4/4 (100–100%) | 0/4 (0–0%) | 8.0 [3.4, 9.3] |
| steep | 0/3 (0–0%) | 0/3 (0–0%) | 0/3 (0–0%) | 0/3 (0–0%) | 1/3 (0–100%) | 2/3 (0–100%) | 2/3 (0–100%) | 0/3 (0–0%) | over 10 |
| all | 0/14 (0–0%) | 1/14 (0–21%) | 4/14 (7–50%) | 6/14 (14–71%) | 11/14 (57–100%) | 11/13 (62–100%) | 10/11 (70–100%) | 0/14 (0–0%) | 5.6 [4.1, 9.1] |

### Too little and too much apart

**too little**

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 1/7 (0–38%) | 1/7 (0–38%) | 2/7 (0–50%) | 4/7 (14–100%) | 7/7 (100–100%) | 4/4 (100–100%) | — | 1/7 (0–38%) | 4.1 [2.7, 4.5] |
| medium | 2/7 (0–50%) | 1/7 (0–38%) | 1/7 (0–38%) | 2/7 (0–75%) | 4/7 (14–100%) | 4/7 (14–100%) | 6/7 (62–100%) | 2/7 (0–50%) | 9.5 [3.5, 9.8] |
| steep | 0/7 (0–0%) | 0/7 (0–0%) | 0/7 (0–0%) | 0/7 (0–0%) | 1/7 (0–38%) | 2/7 (0–50%) | 3/7 (0–86%) | 0/7 (0–0%) | over 10 |
| all | 3/21 (0–29%) | 2/21 (0–23%) | 3/21 (0–29%) | 6/21 (6–55%) | 12/21 (30–82%) | 10/18 (30–81%) | 9/14 (33–92%) | 3/21 (0–29%) | over 10 |

**too much**

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | 1/8 (0–38%) | 2/8 (0–50%) | 5/8 (50–88%) | 7/8 (62–100%) | 8/8 (100–100%) | 8/8 (100–100%) | 8/8 (100–100%) | 1/8 (0–38%) | 2.7 [1.9, 3.9] |
| medium | 1/4 (0–75%) | 2/4 (0–100%) | 1/4 (0–75%) | 3/4 (25–100%) | 3/4 (25–100%) | 3/4 (25–100%) | 4/4 (100–100%) | 1/4 (0–75%) | 8.0 [0.6, 9.3] |
| steep | 1/3 (0–100%) | 2/3 (0–100%) | 2/3 (0–100%) | 2/3 (0–100%) | 2/3 (0–100%) | 3/3 (100–100%) | 3/3 (100–100%) | 1/3 (0–100%) | 6.0 [0.0, 7.0] |
| all | 3/15 (0–43%) | 6/15 (19–67%) | 8/15 (31–75%) | 12/15 (57–100%) | 13/15 (67–100%) | 14/15 (77–100%) | 15/15 (100–100%) | 3/15 (0–43%) | 3.0 [2.3, 7.8] |

### Old 10-degree subset

| Required tilt | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|
| gentle | — | — | — | — | — | — | — | — | over 10 |
| medium | 2/7 (0–57%) | 2/7 (0–67%) | 1/7 (0–50%) | 3/7 (11–83%) | 4/7 (22–100%) | 4/7 (22–100%) | 6/7 (67–100%) | 2/7 (0–57%) | 9.5 [2.7, 9.8] |
| steep | 1/10 (0–38%) | 2/10 (0–56%) | 2/10 (0–56%) | 2/10 (0–56%) | 3/10 (8–62%) | 5/10 (25–78%) | 6/10 (27–91%) | 1/10 (0–38%) | over 10 |
| all | 3/17 (0–38%) | 4/17 (5–50%) | 3/17 (0–40%) | 5/17 (10–57%) | 7/17 (18–69%) | 9/17 (30–79%) | 12/17 (50–93%) | 3/17 (0–38%) | over 10 |

Clips left out of the correct flights and why:

- sana g3 (g3__p05__correct): heading error 17.4 deg above 15 deg
- sana m2 (m2__p10__correct): heading error 17.5 deg above 15 deg
- sana m4 (m4__p16__correct): heading error 35.8 deg above 15 deg
- sana m6 (m6__p03__correct): heading error 17.0 deg above 15 deg
- sana m8 (m8__p05__correct): heading error 46.9 deg above 15 deg
- sana s1 (s1__p12__correct): heading error 52.6 deg above 15 deg
- sana s2 (s2__p16__correct): heading error 17.8 deg above 15 deg
- sana s4 (s4__p03__correct): heading error 31.2 deg above 15 deg
- sana s6 (s6__p05__correct): heading error 16.9 deg above 15 deg
- sana s8 (s8__p10__correct): heading error 31.7 deg above 15 deg
- solarwm m5 (m5__p17__correct): heading error 38.3 deg above 15 deg
- solarwm s6 (s6__p05__correct): heading error 29.7 deg above 15 deg

## B. Commanded errors

| Arm | Model | Caught / total | S0 caught / total | Camera change gain (median, shown) | Reader change gain (median) | Missed, change shown | Missed, ignored |
|---|---|---|---|---|---|---|---|
| none | solarwm | 12/12 [100–100%] | 12/12 | 1.06 (83%) | 0.98 (92%) | 0 | 0 |
| none | sana | 8/8 [100–100%] | 8/8 | 0.56 (62%) | 0.80 (62%) | 0 | 0 |
| mirrored | solarwm | 8/10 [50–100%] | 8/10 | 0.73 (60%) | 0.29 (40%) | 2 | 0 |
| mirrored | sana | 7/7 [100–100%] | 6/7 | 0.62 (71%) | 0.39 (29%) | 0 | 0 |
| half | solarwm | 4/12 [8–58%] | 2/12 | 0.93 (75%) | 0.87 (75%) | 7 | 1 |
| half | sana | 8/8 [100–100%] | 7/8 | 0.46 (50%) | 0.86 (88%) | 0 | 0 |
| onehalf | solarwm | 10/12 [58–100%] | 6/12 | 0.54 (50%) | 0.41 (50%) | 0 | 2 |
| little5 | solarwm | 3/12 [0–50%] | 3/12 | 1.25 (83%) | 1.17 (92%) | 8 | 1 |

Missed, change shown (real misses): m1__p08__mirrored, m1__p08__half, m1__p08__little5, m2__p10__mirrored, m2__p10__half, m2__p10__little5, m4__p16__little5, m7__p04__half, m7__p04__little5, s1__p12__half, s1__p12__little5, s2__p16__half, s2__p16__little5, s3__p17__little5, s7__p08__half, s7__p08__little5, s8__p10__half.
Missed, change not shown (command ignored, counted apart): m8__p05__half, s2__p16__onehalf, s8__p10__onehalf, s8__p10__little5.

## C. Real flights (UZH windows)

Real-flight readings are not available (no real-flight readings); this table is skipped.

## Groups of clips

This table judges a set of clips together, not one clip.

| Model | Group size | Limit at 0 deg | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Smallest shared error at 80% (deg) |
|---|---|---|---|---|---|---|---|---|---|---|
| both | 5 | 0.13 | 0.05 | 0.27 | 0.61 | 0.91 | 0.98 | 1.00 | 1.00 | 2.6 |
| both | 10 | 0.09 | 0.05 | 0.48 | 0.88 | 1.00 | 1.00 | 1.00 | 1.00 | 1.8 |
| both | 20 | 0.06 | 0.05 | 0.74 | 0.99 | 1.00 | 1.00 | 1.00 | 1.00 | 1.2 |
| solarwm | 5 | 0.20 | 0.05 | 0.16 | 0.37 | 0.60 | 0.89 | 0.98 | 1.00 | 4.4 |
| solarwm | 10 | 0.14 | 0.05 | 0.24 | 0.59 | 0.86 | 1.00 | 1.00 | 1.00 | 2.8 |
| solarwm | 20 | 0.10 | 0.05 | 0.40 | 0.85 | 0.99 | 1.00 | 1.00 | 1.00 | 1.9 |
| sana | 5 | 0.06 | 0.05 | 0.74 | 0.97 | 1.00 | 1.00 | 1.00 | 1.00 | 1.3 |
| sana | 10 | 0.04 | 0.05 | 0.92 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.9 |
| sana | 20 | 0.03 | 0.05 | 0.99 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.8 |
