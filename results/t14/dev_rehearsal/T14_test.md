# T14 test results

Mode: rehearsal. Frozen rule: S3 gain with limits variant (c), alpha 0.025, reader input whole; centres per model and one shared width. Sizes: 0, 1, 2, 3, 5, 7.5, 10 degrees; share bins: 0, 7.5, 15, 22.5, 30, 45, 60, 80, 100 and above; group sizes: 3, 5, 10, 20.

Recommended reading rules (evaluated below):

- Lower wrong rejections but errors caught clearly less than the old check: new rejects 2 of 95 correct flights and reaches 80% at 66.7%; old rejects 14 of 95 and reaches 80% at 55.3%.

Correct flights: at least 24 frames, at least 2 degrees of required-tilt spread, not a still picture by the new rule (mad_median below 1.0), and heading error at most 15 degrees on the untouched clip. Eligible clips use the same conditions without the heading check. A clip with heading error over 15 degrees or a still picture gets the outcome path not followed; it is counted apart and is never a wrong rejection or a catch. Cells are caught / total; intervals are 95% from 5000 resamples of paths (seed 1).

Correct flights: 95 clips (66 solarwm, 29 sana); eligible clips: 109; path not followed clips: 17.

Size-0 or error versions with a missing reading: 0 of 646 (reader 0, camera 0). Missing readings are rejected at size 0 and missed at other sizes.

Versions that could not be made (re-tilt refused), not in the denominator: 0.

## Rehearsal notes

The frozen limits were fitted on all development clips, so the new-check numbers on these same clips are in-sample.

In-sample caught by size (new check): 0.0 deg 2/95, 1.0 deg 3/56, 2.0 deg 5/95, 3.0 deg 8/56, 5.0 deg 24/95, 7.5 deg 29/52, 10.0 deg 46/85.

Held out by path (refit for each left-out path, as in reports/T14_check_dev_v2.md): wrong rejections 3/95, unsure 0/95, smallest share at 80% 66.7%, smallest size over 10.

Old check on night 3 test A correct flights: 6 of 36 at size 0 and 24 of 29 at 10 degrees.

## A. Exact re-tilt errors

### Main table, correct flights

| Required tilt | Check | Wrong rejections at 0 deg | Unsure at 0 deg | Path not followed | Smallest size at 80% (deg) | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gentle | new check | 1/22 (0-14%) | 0/22 | 0 | 4.9 [4.5, 5.8] | 1/22 (0-14%) | 1/22 (0-14%) | 1/22 (0-14%) | 5/22 (4-54%) | 18/22 (71-94%) | 18/18 (100-100%) | 12/12 (100-100%) |
| gentle | old S3 | 4/22 (4-38%) | 0/22 | 0 | 3.6 [2.6, 4.6] | 4/22 (4-38%) | 5/22 (4-45%) | 10/22 (27-62%) | 16/22 (45-96%) | 21/22 (86-100%) | 18/18 (100-100%) | 12/12 (100-100%) |
| medium | new check | 1/46 (0-7%) | 0/46 | 0 | over 10 | 1/46 (0-7%) | 1/19 (0-18%) | 2/46 (0-11%) | 1/19 (0-18%) | 4/46 (0-20%) | 9/19 (15-80%) | 25/46 (38-70%) |
| medium | old S3 | 7/46 (4-28%) | 0/46 | 0 | 9.3 [2.8, 9.9] | 7/46 (4-28%) | 6/19 (7-60%) | 7/46 (4-28%) | 10/19 (18-90%) | 21/46 (30-60%) | 12/19 (33-92%) | 40/46 (77-96%) |
| steep | new check | 0/27 (0-0%) | 0/27 | 0 | over 10 | 0/27 (0-0%) | 1/15 (0-22%) | 2/27 (0-24%) | 2/15 (0-44%) | 2/27 (0-24%) | 2/15 (0-44%) | 9/27 (11-57%) |
| steep | old S3 | 3/27 (0-29%) | 0/27 | 0 | over 10 | 3/27 (0-29%) | 3/15 (0-56%) | 3/27 (0-30%) | 3/15 (0-56%) | 5/27 (4-38%) | 7/15 (17-83%) | 18/27 (43-88%) |
| all | new check | 2/95 (0-5%) | 0/95 | 0 | over 10 | 2/95 (0-5%) | 3/56 (0-12%) | 5/95 (1-11%) | 8/56 (3-29%) | 24/95 (14-38%) | 29/52 (34-77%) | 46/85 (41-67%) |
| all | old S3 | 14/95 (7-23%) | 0/95 | 0 | 9.5 [6.7, 10.0] | 14/95 (7-23%) | 14/56 (11-40%) | 20/95 (12-31%) | 29/56 (33-72%) | 47/95 (37-62%) | 37/52 (53-88%) | 70/85 (73-91%) |
| solarwm | new check | 2/66 (0-8%) | 0/66 | 0 | over 10 | 2/66 (0-8%) | 3/42 (0-15%) | 5/66 (1-16%) | 6/42 (2-29%) | 17/66 (13-39%) | 21/39 (32-75%) | 29/59 (33-64%) |
| solarwm | old S3 | 14/66 (10-33%) | 0/66 | 0 | over 10 | 14/66 (10-33%) | 13/42 (15-49%) | 16/66 (12-37%) | 23/42 (34-75%) | 30/66 (31-59%) | 26/39 (46-85%) | 46/59 (65-90%) |
| sana | new check | 0/29 (0-0%) | 0/29 | 0 | over 10 | 0/29 (0-0%) | 0/14 (0-0%) | 0/29 (0-0%) | 2/14 (0-36%) | 7/29 (10-41%) | 8/13 (33-88%) | 17/26 (46-83%) |
| sana | old S3 | 0/29 (0-0%) | 0/29 | 0 | 7.1 [5.6, 9.1] | 0/29 (0-0%) | 1/14 (0-24%) | 4/29 (3-28%) | 6/14 (17-69%) | 17/29 (41-76%) | 11/13 (62-100%) | 24/26 (81-100%) |

### All eligible clips

| Required tilt | Check | Wrong rejections at 0 deg | Unsure at 0 deg | Path not followed | Smallest size at 80% (deg) | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gentle | new check | 1/24 (0-12%) | 0/24 | 2 | 5.5 [4.7, 6.3] | 1/24 (0-12%) | 1/24 (0-12%) | 1/24 (0-12%) | 5/24 (4-46%) | 18/24 (58-88%) | 18/18 (100-100%) | 12/12 (100-100%) |
| gentle | old S3 | 4/24 (4-33%) | 0/24 | 2 | 4.3 [2.7, 5.8] | 4/24 (4-33%) | 5/24 (4-42%) | 10/24 (21-58%) | 16/24 (38-92%) | 21/24 (71-100%) | 18/18 (100-100%) | 12/12 (100-100%) |
| medium | new check | 1/51 (0-6%) | 0/51 | 5 | over 10 | 1/51 (0-6%) | 1/24 (0-13%) | 2/51 (0-10%) | 1/24 (0-13%) | 4/51 (0-17%) | 9/24 (12-63%) | 25/51 (35-62%) |
| medium | old S3 | 7/51 (4-25%) | 0/51 | 5 | over 10 | 7/51 (4-25%) | 6/24 (6-47%) | 7/51 (4-25%) | 10/24 (15-67%) | 21/51 (29-53%) | 12/24 (28-71%) | 40/51 (70-87%) |
| steep | new check | 0/34 (0-0%) | 0/34 | 7 | over 10 | 0/34 (0-0%) | 1/22 (0-14%) | 2/34 (0-18%) | 2/22 (0-29%) | 2/34 (0-18%) | 2/22 (0-29%) | 9/34 (8-46%) |
| steep | old S3 | 3/34 (0-22%) | 0/34 | 7 | over 10 | 3/34 (0-22%) | 3/22 (0-33%) | 3/34 (0-22%) | 3/22 (0-33%) | 5/34 (3-28%) | 7/22 (12-50%) | 18/34 (31-73%) |
| all | new check | 2/109 (0-5%) | 0/109 | 14 | over 10 | 2/109 (0-5%) | 3/70 (0-9%) | 5/109 (1-10%) | 8/70 (3-23%) | 24/109 (12-33%) | 29/64 (27-64%) | 46/97 (35-59%) |
| all | old S3 | 14/109 (6-20%) | 0/109 | 14 | over 10 | 14/109 (6-20%) | 14/70 (9-32%) | 20/109 (10-27%) | 29/70 (26-58%) | 47/109 (32-54%) | 37/64 (43-73%) | 70/97 (62-82%) |
| solarwm | new check | 2/70 (0-7%) | 0/70 | 4 | over 10 | 2/70 (0-7%) | 3/46 (0-14%) | 5/70 (1-15%) | 6/46 (2-26%) | 17/70 (12-37%) | 21/42 (29-71%) | 29/62 (31-62%) |
| solarwm | old S3 | 14/70 (9-31%) | 0/70 | 4 | over 10 | 14/70 (9-31%) | 13/46 (13-45%) | 16/70 (12-35%) | 23/46 (31-69%) | 30/70 (29-56%) | 26/42 (42-81%) | 46/62 (62-86%) |
| sana | new check | 0/39 (0-0%) | 0/39 | 10 | over 10 | 0/39 (0-0%) | 0/24 (0-0%) | 0/39 (0-0%) | 2/24 (0-22%) | 7/39 (8-31%) | 8/22 (17-58%) | 17/35 (32-66%) |
| sana | old S3 | 0/39 (0-0%) | 0/39 | 10 | over 10 | 0/39 (0-0%) | 1/24 (0-14%) | 4/39 (3-21%) | 6/24 (9-43%) | 17/39 (28-59%) | 11/22 (29-72%) | 24/35 (53-83%) |

### Shares of required tilt, correct flights

**new check**

| Check | 0-7.5% | 7.5-15% | 15-22.5% | 22.5-30% | 30-45% | 45-60% | 60-80% | 80-100% | 100+% | Smallest share at 80% |
|---|---|---|---|---|---|---|---|---|---|---|
| new | 4/125 (1-7%) | 6/100 (0-15%) | 2/46 (0-11%) | 3/68 (0-11%) | 13/67 (8-32%) | 31/63 (35-63%) | 23/27 (68-100%) | 17/20 (64-100%) | 18/18 (100-100%) | 66.7% [61.7, 104.4] |

**old S3**

| Check | 0-7.5% | 7.5-15% | 15-22.5% | 22.5-30% | 30-45% | 45-60% | 60-80% | 80-100% | 100+% | Smallest share at 80% |
|---|---|---|---|---|---|---|---|---|---|---|
| new | 20/125 (8-25%) | 14/100 (5-25%) | 17/46 (21-53%) | 25/68 (24-51%) | 44/67 (51-79%) | 49/63 (66-89%) | 25/27 (76-100%) | 19/20 (83-100%) | 18/18 (100-100%) | 55.3% [42.3, 73.0] |

### Too little and too much apart

**too little**

| Required tilt | Check | Wrong rejections at 0 deg | Unsure at 0 deg | Path not followed | Smallest size at 80% (deg) | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gentle | new check | 1/10 (0-25%) | 0/10 | 0 | 5.0 [4.5, 6.0] | 1/10 (0-25%) | 0/10 (0-0%) | 0/10 (0-0%) | 2/10 (0-50%) | 8/10 (67-100%) | 6/6 (100-100%) | — |
| gentle | old S3 | 2/10 (0-50%) | 0/10 | 0 | 4.5 [2.7, 5.5] | 2/10 (0-50%) | 2/10 (0-50%) | 3/10 (0-58%) | 5/10 (10-100%) | 9/10 (75-100%) | 6/6 (100-100%) | — |
| medium | new check | 0/23 (0-0%) | 0/23 | 0 | over 10 | 0/23 (0-0%) | 0/11 (0-0%) | 1/23 (0-14%) | 0/11 (0-0%) | 2/23 (0-19%) | 4/11 (0-100%) | 14/23 (36-85%) |
| medium | old S3 | 3/23 (0-29%) | 0/23 | 0 | 9.2 [2.9, 9.7] | 3/23 (0-29%) | 2/11 (0-57%) | 3/23 (0-30%) | 3/11 (0-86%) | 8/23 (15-54%) | 5/11 (8-100%) | 22/23 (88-100%) |
| steep | new check | 0/17 (0-0%) | 0/17 | 0 | over 10 | 0/17 (0-0%) | 0/10 (0-0%) | 0/17 (0-0%) | 0/10 (0-0%) | 0/17 (0-0%) | 0/10 (0-0%) | 6/17 (9-67%) |
| steep | old S3 | 1/17 (0-19%) | 0/17 | 0 | over 10 | 1/17 (0-19%) | 0/10 (0-0%) | 0/17 (0-0%) | 0/10 (0-0%) | 2/17 (0-25%) | 2/10 (0-44%) | 9/17 (21-83%) |
| all | new check | 1/50 (0-6%) | 0/50 | 0 | over 10 | 1/50 (0-6%) | 0/31 (0-0%) | 1/50 (0-7%) | 2/31 (0-18%) | 10/50 (6-35%) | 10/27 (6-68%) | 20/40 (31-70%) |
| all | old S3 | 6/50 (2-23%) | 0/50 | 0 | over 10 | 6/50 (2-23%) | 4/31 (0-31%) | 6/50 (2-23%) | 8/31 (4-54%) | 19/50 (22-53%) | 13/27 (21-75%) | 31/40 (60-93%) |

**too much**

| Required tilt | Check | Wrong rejections at 0 deg | Unsure at 0 deg | Path not followed | Smallest size at 80% (deg) | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gentle | new check | 0/12 (0-0%) | 0/12 | 0 | 4.9 [3.6, 6.0] | 0/12 (0-0%) | 1/12 (0-25%) | 1/12 (0-25%) | 3/12 (0-75%) | 10/12 (67-100%) | 12/12 (100-100%) | 12/12 (100-100%) |
| gentle | old S3 | 2/12 (0-33%) | 0/12 | 0 | 2.7 [2.4, 3.4] | 2/12 (0-33%) | 3/12 (0-50%) | 7/12 (42-67%) | 11/12 (75-100%) | 12/12 (100-100%) | 12/12 (100-100%) | 12/12 (100-100%) |
| medium | new check | 1/23 (0-14%) | 0/23 | 0 | over 10 | 1/23 (0-14%) | 1/8 (0-50%) | 1/23 (0-14%) | 1/8 (0-50%) | 2/23 (0-27%) | 5/8 (0-100%) | 11/23 (26-67%) |
| medium | old S3 | 4/23 (0-36%) | 0/23 | 0 | 2.9 [0.8, 9.6] | 4/23 (0-36%) | 4/8 (0-90%) | 4/23 (0-36%) | 7/8 (50-100%) | 13/23 (33-77%) | 7/8 (50-100%) | 18/23 (62-92%) |
| steep | new check | 0/10 (0-0%) | 0/10 | 0 | over 10 | 0/10 (0-0%) | 1/5 (0-50%) | 2/10 (0-60%) | 2/5 (0-100%) | 2/10 (0-60%) | 2/5 (0-100%) | 3/10 (0-67%) |
| steep | old S3 | 2/10 (0-60%) | 0/10 | 0 | 6.8 [0.6, 7.0] | 2/10 (0-60%) | 3/5 (0-100%) | 3/10 (0-73%) | 3/5 (0-100%) | 3/10 (0-73%) | 5/5 (100-100%) | 9/10 (62-100%) |
| all | new check | 1/45 (0-7%) | 0/45 | 0 | over 10 | 1/45 (0-7%) | 3/25 (0-25%) | 4/45 (0-20%) | 6/25 (0-50%) | 14/45 (11-50%) | 19/25 (48-96%) | 26/45 (38-74%) |
| all | old S3 | 8/45 (6-31%) | 0/45 | 0 | 2.9 [2.7, 7.0] | 8/45 (6-31%) | 10/25 (18-64%) | 14/45 (16-46%) | 21/25 (65-100%) | 28/45 (42-79%) | 24/25 (86-100%) | 39/45 (76-96%) |

### Variants shown, not the claim

All on the correct flights, same clips.

| Check | Wrong rejections at 0 deg | Unsure at 0 deg | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg | Smallest size at 80% (deg) | Smallest share at 80% |
|---|---|---|---|---|---|---|---|---|---|---|---|
| old S3 | 14/95 (7-23%) | 0/95 | 14/95 (7-23%) | 14/56 (11-40%) | 20/95 (12-31%) | 29/56 (33-72%) | 47/95 (37-62%) | 37/52 (53-88%) | 70/85 (73-91%) | 9.5 [6.7, 10.0] | 55.3% [42.3, 73.0] |
| S0 reader only | 29/95 (23-37%) | 0/95 | 29/95 (23-37%) | 3/56 (0-11%) | 9/95 (4-16%) | 5/56 (2-16%) | 23/95 (16-33%) | 20/52 (26-50%) | 35/85 (31-51%) | over 10 | over 100% |
| limits (b), alpha 0.05 | 4/95 (1-8%) | 0/95 | 4/95 (1-8%) | 7/56 (3-24%) | 16/95 (10-24%) | 16/56 (17-42%) | 40/95 (31-53%) | 33/52 (45-81%) | 57/85 (56-78%) | over 10 | 63.7% [58.0, 85.6] |
| limits (a), alpha 0.025 | 2/95 (0-5%) | 0/95 | 2/95 (0-5%) | 4/56 (0-16%) | 4/95 (0-10%) | 6/56 (2-22%) | 19/95 (9-32%) | 28/52 (34-74%) | 39/85 (33-59%) | over 10 | 75.1% [64.5, 105.2] |
| new check | 2/95 (0-5%) | 0/95 | 2/95 (0-5%) | 3/56 (0-12%) | 5/95 (1-11%) | 8/56 (3-29%) | 24/95 (14-38%) | 29/52 (34-77%) | 46/85 (41-67%) | over 10 | 66.7% [61.7, 104.4] |

Limits: old S3 m 0.810468 w 0.260051; S0 reader gain center between 0.5 and 1.5; variant (b) alpha 0.05 centres sana 0.786441, solarwm 0.934448 widths sana 0.172245, solarwm 0.448890; variant (a) alpha 0.025 centre 0.873393 width 0.509946.

### Late level apart

| Model | Group | n | Mean error (deg) | Median error (deg) | Mean share | New caught | Old caught | Path not followed | Unsure | Note late caught |
|---|---|---|---|---|---|---|---|---|---|---|
| solarwm | medium | 2 | 6.20 | 6.20 | 34.3% | 0/2 | 0/2 | 0 | 0 | 2/2 |
| solarwm | steep | 1 | 10.16 | 10.16 | 44.7% | 0/1 | 0/1 | 0 | 0 | 1/1 |
| solarwm | all | 3 | 7.52 | 7.16 | 37.8% | 0/3 | 0/3 | 0 | 0 | 3/3 |
| sana | medium | 2 | 6.20 | 6.20 | 34.3% | 0/2 | 0/2 | 0 | 0 | 2/2 |
| sana | steep | 1 | 10.16 | 10.16 | 44.7% | 0/1 | 0/1 | 0 | 0 | 0/1 |
| sana | all | 3 | 7.52 | 7.16 | 37.8% | 0/3 | 0/3 | 0 | 0 | 2/3 |
| all | medium | 4 | 6.20 | 6.20 | 34.3% | 0/4 | 0/4 | 0 | 0 | 4/4 |
| all | steep | 2 | 10.16 | 10.16 | 44.7% | 0/2 | 0/2 | 0 | 0 | 1/2 |
| all | all | 6 | 7.52 | 7.16 | 37.8% | 0/6 | 0/6 | 0 | 0 | 5/6 |

### Constant offset level apart

| Model | Group | n | Mean error (deg) | Median error (deg) | Mean share | New caught | Old caught | Path not followed | Unsure |
|---|---|---|---|---|---|---|---|---|---|
| solarwm | medium | 4 | 5.00 | 5.00 | 27.5% | 0/4 | 0/4 | 0 | 0 |
| solarwm | steep | 2 | 5.00 | 5.00 | 22.0% | 0/2 | 0/2 | 0 | 0 |
| solarwm | all | 6 | 5.00 | 5.00 | 25.7% | 0/6 | 0/6 | 0 | 0 |
| sana | medium | 4 | 5.00 | 5.00 | 27.5% | 0/4 | 0/4 | 0 | 0 |
| sana | steep | 2 | 5.00 | 5.00 | 22.0% | 0/2 | 0/2 | 0 | 0 |
| sana | all | 6 | 5.00 | 5.00 | 25.7% | 0/6 | 0/6 | 0 | 0 |
| all | medium | 8 | 5.00 | 5.00 | 27.5% | 0/8 | 0/8 | 0 | 0 |
| all | steep | 4 | 5.00 | 5.00 | 22.0% | 0/4 | 0/4 | 0 | 0 |
| all | all | 12 | 5.00 | 5.00 | 25.7% | 0/12 | 0/12 | 0 | 0 |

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
- solarwm g3 (g3__p05__correct): heading error 20.1 deg above 15 deg
- solarwm m5 (m5__p17__correct): heading error 38.3 deg above 15 deg
- solarwm s6 (s6__p05__correct): heading error 29.7 deg above 15 deg
- solarwm s6 (s6__p05__correct): still picture (mad_median 0.71 below 1.0); heading error 17.1 deg above 15 deg
- solarwm s7 (s7__p08__correct): still picture (mad_median 0.71 below 1.0)
- solarwm s8 (s8__p10__correct): heading error 24.2 deg above 15 deg
- solarwm slalom_8 (slalom_8__S1): still picture (mad_median 0.40 below 1.0)

## B. Commanded errors (level zero_0)

| Arm | Model | n | Old caught | New caught | New unsure | Missed, change shown | Missed, command ignored | Path not followed | Camera gain median | Reader gain median |
|---|---|---|---|---|---|---|---|---|---|---|
| none | solarwm | 12 | 12/12 | 12/12 | 0/12 | 0 | 0 | 0 | 1.06 | 0.98 |
| none | sana | 8 | 8/8 | 8/8 | 0/8 | 0 | 0 | 0 | 0.56 | 0.80 |
| none | all | 20 | 20/20 | 20/20 | 0/20 | 0 | 0 | 0 | 0.86 | 0.87 |
| mirrored | solarwm | 10 | 8/10 | 8/10 | 0/10 | 2 | 0 | 0 | 0.73 | 0.29 |
| mirrored | sana | 7 | 7/7 | 6/7 | 0/7 | 1 | 0 | 0 | 0.62 | 0.39 |
| mirrored | all | 17 | 15/17 | 14/17 | 0/17 | 3 | 0 | 0 | 0.62 | 0.33 |
| half | solarwm | 12 | 4/12 | 3/12 | 0/12 | 7 | 2 | 0 | 0.93 | 0.87 |
| half | sana | 8 | 8/8 | 4/8 | 0/8 | 2 | 2 | 0 | 0.46 | 0.86 |
| half | all | 20 | 12/20 | 7/20 | 0/20 | 9 | 4 | 0 | 0.81 | 0.86 |
| little5 | solarwm | 12 | 3/12 | 2/12 | 0/12 | 8 | 2 | 0 | 1.25 | 1.17 |
| little5 | all | 12 | 3/12 | 2/12 | 0/12 | 8 | 2 | 0 | 1.25 | 1.17 |
| onehalf | solarwm | 12 | 10/12 | 5/12 | 0/12 | 3 | 4 | 0 | 0.54 | 0.41 |
| onehalf | all | 12 | 10/12 | 5/12 | 0/12 | 3 | 4 | 0 | 0.54 | 0.41 |

Missed, change shown (real misses): m1__p08__mirrored, m1__p08__half, m1__p08__little5, m2__p10__mirrored, m2__p10__half, m2__p10__little5, m4__p16__onehalf, m4__p16__little5, m5__p17__onehalf, m7__p04__half, m7__p04__little5, s1__p12__half, s1__p12__little5, s2__p16__half, s2__p16__little5, s3__p17__little5, s7__p08__half, s7__p08__onehalf, s7__p08__little5, s8__p10__half, m1__p08__half, s2__p16__mirrored, s2__p16__half.
Missed, command ignored (camera change shows less than half): m5__p17__half, m5__p17__little5, m8__p05__half, s1__p12__onehalf, s2__p16__onehalf, s3__p17__onehalf, s8__p10__onehalf, s8__p10__little5, s3__p17__half, s7__p08__half.
Path not followed (heading error over 15 degrees or still): none.

## C. Second seed (level zero_0 only)

| Model | Group | n | Old rejected | New rejected | Unsure | Path not followed |
|---|---|---|---|---|---|---|
| solarwm | gentle | 7 | 2/7 | 1/7 | 0/7 | 0 |
| solarwm | medium | 8 | 3/8 | 0/8 | 0/8 | 0 |
| solarwm | steep | 5 | 2/5 | 0/5 | 0/5 | 0 |
| solarwm | all | 20 | 7/20 | 1/20 | 0/20 | 0 |
| all | gentle | 7 | 2/7 | 1/7 | 0/7 | 0 |
| all | medium | 8 | 3/8 | 0/8 | 0/8 | 0 |
| all | steep | 5 | 2/5 | 0/5 | 0/5 | 0 |
| all | all | 20 | 7/20 | 1/20 | 0/20 | 0 |

## Several clips

Groups of 3, 5, 10 and 20 paths of one model with a shared error. The centre and limit are frozen from development clips; the limit is the 95th percentile of the absolute mean deviation when the centre is fitted on one random half of the model's development paths and the draws come from the other half.

Statement: 5 paths catch a shared error of 5 degrees or less in at least 80% of draws. Result: does not hold.

### solarwm, degrees

| Group size | Limit | Kind | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg |
|---|---|---|---|---|---|---|---|---|---|
| 3 | 0.234 | zero | 137/5000 (3%) | — | — | — | — | — | — |
| 3 | 0.234 | little | — | 57/5000 (1%) | 422/5000 (8%) | 1007/5000 (20%) | 3425/5000 (68%) | 4396/5000 (88%) | 4999/5000 (100%) |
| 3 | 0.234 | much | — | 1067/5000 (21%) | 772/5000 (15%) | 3854/5000 (77%) | 2844/5000 (57%) | 4934/5000 (99%) | 4237/5000 (85%) |
| 5 | 0.196 | zero | 135/5000 (3%) | — | — | — | — | — | — |
| 5 | 0.196 | little | — | 44/5000 (1%) | 484/5000 (10%) | 1428/5000 (29%) | 4338/5000 (87%) | 4942/5000 (99%) | 5000/5000 (100%) |
| 5 | 0.196 | much | — | 1471/5000 (29%) | 978/5000 (20%) | 4674/5000 (93%) | 3756/5000 (75%) | 4999/5000 (100%) | 4767/5000 (95%) |
| 10 | 0.158 | zero | 62/5000 (1%) | — | — | — | — | — | — |
| 10 | 0.158 | little | — | 21/5000 (0%) | 750/5000 (15%) | 2157/5000 (43%) | 4949/5000 (99%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 10 | 0.158 | much | — | 2576/5000 (52%) | 1284/5000 (26%) | 4991/5000 (100%) | 4593/5000 (92%) | 5000/5000 (100%) | 4991/5000 (100%) |
| 20 | 0.134 | zero | 27/5000 (1%) | — | — | — | — | — | — |
| 20 | 0.134 | little | — | 9/5000 (0%) | 935/5000 (19%) | 3211/5000 (64%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 20 | 0.134 | much | — | 3884/5000 (78%) | 1688/5000 (34%) | 5000/5000 (100%) | 4969/5000 (99%) | 5000/5000 (100%) | 5000/5000 (100%) |

### solarwm, shares of required tilt

| Group size | Limit | Kind | 0-7.5% | 7.5-15% | 15-22.5% | 22.5-30% | 30-45% | 45-60% | 60-80% | 80-100% | 100+% |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | 0.234 | zero | 153/5000 (3%) | — | — | — | — | — | — | — | — |
| 3 | 0.234 | little | 0/5000 (0%) | 238/5000 (5%) | 783/5000 (16%) | 1864/5000 (37%) | 4068/5000 (81%) | 4560/5000 (91%) | 5000/5000 (100%) | 5000/5000 (100%) | — |
| 3 | 0.234 | much | 1737/5000 (35%) | 692/5000 (14%) | 1902/5000 (38%) | 1370/5000 (27%) | 4548/5000 (91%) | 4019/5000 (80%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 5 | 0.196 | zero | 116/5000 (2%) | — | — | — | — | — | — | — | — |
| 5 | 0.196 | little | 0/5000 (0%) | 260/5000 (5%) | 949/5000 (19%) | 2607/5000 (52%) | 4654/5000 (93%) | 4921/5000 (98%) | 5000/5000 (100%) | 5000/5000 (100%) | — |
| 5 | 0.196 | much | 2259/5000 (45%) | 897/5000 (18%) | 3136/5000 (63%) | 1884/5000 (38%) | 4983/5000 (100%) | 4685/5000 (94%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 10 | 0.158 | zero | 59/5000 (1%) | — | — | — | — | — | — | — | — |
| 10 | 0.158 | little | 0/5000 (0%) | 375/5000 (8%) | 969/5000 (19%) | 3789/5000 (76%) | 4982/5000 (100%) | 4999/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | — |
| 10 | 0.158 | much | 3455/5000 (69%) | 1075/5000 (22%) | 4672/5000 (93%) | 3011/5000 (60%) | 5000/5000 (100%) | 4981/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 20 | 0.134 | zero | 14/5000 (0%) | — | — | — | — | — | — | — | — |
| 20 | 0.134 | little | 0/5000 (0%) | 445/5000 (9%) | 1067/5000 (21%) | 4678/5000 (94%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | — |
| 20 | 0.134 | much | 4627/5000 (93%) | 1212/5000 (24%) | 4998/5000 (100%) | 4184/5000 (84%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |

### sana, degrees

| Group size | Limit | Kind | 0 deg | 1 deg | 2 deg | 3 deg | 5 deg | 7.5 deg | 10 deg |
|---|---|---|---|---|---|---|---|---|---|
| 3 | 0.120 | zero | 101/5000 (2%) | — | — | — | — | — | — |
| 3 | 0.120 | little | — | 1252/5000 (25%) | 1919/5000 (38%) | 4843/5000 (97%) | 4767/5000 (95%) | 4989/5000 (100%) | 5000/5000 (100%) |
| 3 | 0.120 | much | — | 1797/5000 (36%) | 3487/5000 (70%) | 5000/5000 (100%) | 4809/5000 (96%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 5 | 0.103 | zero | 49/5000 (1%) | — | — | — | — | — | — |
| 5 | 0.103 | little | — | 1383/5000 (28%) | 2461/5000 (49%) | 4986/5000 (100%) | 4967/5000 (99%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 5 | 0.103 | much | — | 2205/5000 (44%) | 4205/5000 (84%) | 5000/5000 (100%) | 4983/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 10 | 0.087 | zero | 14/5000 (0%) | — | — | — | — | — | — |
| 10 | 0.087 | little | — | 1790/5000 (36%) | 3434/5000 (69%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 10 | 0.087 | much | — | 2882/5000 (58%) | 4822/5000 (96%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 20 | 0.078 | zero | 2/5000 (0%) | — | — | — | — | — | — |
| 20 | 0.078 | little | — | 2197/5000 (44%) | 4398/5000 (88%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 20 | 0.078 | much | — | 3747/5000 (75%) | 4997/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |

### sana, shares of required tilt

| Group size | Limit | Kind | 0-7.5% | 7.5-15% | 15-22.5% | 22.5-30% | 30-45% | 45-60% | 60-80% | 80-100% | 100+% |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | 0.120 | zero | 108/5000 (2%) | — | — | — | — | — | — | — | — |
| 3 | 0.120 | little | 43/5000 (1%) | 1236/5000 (25%) | 4167/5000 (83%) | 4378/5000 (88%) | 4997/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | — |
| 3 | 0.120 | much | — | 1641/5000 (33%) | 5000/5000 (100%) | 4537/5000 (91%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 5 | 0.103 | zero | 46/5000 (1%) | — | — | — | — | — | — | — | — |
| 5 | 0.103 | little | 25/5000 (0%) | 1692/5000 (34%) | 4765/5000 (95%) | 4769/5000 (95%) | 4999/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | — |
| 5 | 0.103 | much | — | 2121/5000 (42%) | 5000/5000 (100%) | 4916/5000 (98%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 10 | 0.087 | zero | 15/5000 (0%) | — | — | — | — | — | — | — | — |
| 10 | 0.087 | little | 7/5000 (0%) | 2808/5000 (56%) | 4994/5000 (100%) | 4976/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | — |
| 10 | 0.087 | much | — | 2916/5000 (58%) | 5000/5000 (100%) | 4998/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |
| 20 | 0.078 | zero | 1/5000 (0%) | — | — | — | — | — | — | — | — |
| 20 | 0.078 | little | 1/5000 (0%) | 4050/5000 (81%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | — |
| 20 | 0.078 | much | — | 3817/5000 (76%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) | 5000/5000 (100%) |

### False alarm on development in a held-out way

Centre fitted on one random half of development paths, draws from the other half, judged by the frozen limit.

| Model | Group size | Limit | Flagged / draws | Share |
|---|---|---|---|---|
| solarwm | 3 | 0.234 | 111/2000 | 5.5% |
| solarwm | 5 | 0.196 | 101/2000 | 5.1% |
| solarwm | 10 | 0.158 | 118/2000 | 5.9% |
| solarwm | 20 | 0.134 | 103/2000 | 5.1% |
| sana | 3 | 0.120 | 99/2000 | 5.0% |
| sana | 5 | 0.103 | 113/2000 | 5.7% |
| sana | 10 | 0.087 | 101/2000 | 5.1% |
| sana | 20 | 0.078 | 95/2000 | 4.8% |

## Reading rules applied

- Lower wrong rejections but errors caught clearly less than the old check: new rejects 2 of 95 correct flights and reaches 80% at 66.7%; old rejects 14 of 95 and reaches 80% at 55.3%.
- Commanded errors: none or mirrored caught under 90%.
- - mirrored: 14 of 17 caught; real misses m1__p08__mirrored, m2__p10__mirrored, s2__p16__mirrored; ignored none; path not followed none.
- 24 correct clips per model cannot prove a 5% rate.

Limits of the frozen claim:

- S3 gain: centres sana 0.786441, solarwm 0.934448, shared width 0.459994.
- Constant offset: off, a limit of the method (80% at no tested size in development).
- Late tilt: note only, not in the verdict. Camera delay limits (centres sana -0.02 s, solarwm -0.01 s, shared width 0.20 s); 80% reached at 0.5 s in development.
