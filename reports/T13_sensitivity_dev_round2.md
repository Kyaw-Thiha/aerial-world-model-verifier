# T13 development round 2: S3m against S3

Development comparison on 40 re-tilted T12 clips (39 correct flights, 39 eligible clips). Rule: `configs/t13_sensitivity_prereg.yaml` with amendment 2.

S3m is S3 with the camera series replaced by the per-frame median over 9 runs (seed 0 plus r1 to r8); a run needs at least 90% of the frames and at least 5 usable runs are needed. Limits are fitted on all paths but one for the rates and refitted once on all paths for the frozen limits. Intervals are 95% from 5000 resamples of paths (seed 1).

## S3 and S3m

### S3: combined series gain, seed-0 camera series

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 2/27 (7.4%) | 10/27 (37.0%) | 22/27 (81.5%) | 9.8 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 9/12 (75.0%) | Over 10 |
| all | 2/39 (5.1%) | 2/39 (5.1%) | 11/39 (28.2%) | 31/39 (79.5%) | Over 10 |

All eligible clips:

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 2/27 (7.4%) | 10/27 (37.0%) | 22/27 (81.5%) | 9.8 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 9/12 (75.0%) | Over 10 |
| all | 2/39 (5.1%) | 2/39 (5.1%) | 11/39 (28.2%) | 31/39 (79.5%) | Over 10 |

Each model alone (correct flights, all required tilts):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| SolarWM | 2/24 (8.3%) | 2/24 (8.3%) | 5/24 (20.8%) | 17/24 (70.8%) | Over 10 |
| SANA-WM | 0/15 (0.0%) | 0/15 (0.0%) | 6/15 (40.0%) | 14/15 (93.3%) | 8.8 [7.5, 10.0] |

### S3m: combined series gain, median camera series over 9 runs

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 3/27 (11.1%) | 9/27 (33.3%) | 22/27 (81.5%) | 9.8 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 7/12 (58.3%) | Over 10 |
| all | 2/39 (5.1%) | 3/39 (7.7%) | 10/39 (25.6%) | 29/39 (74.4%) | Over 10 |

All eligible clips:

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 3/27 (11.1%) | 9/27 (33.3%) | 22/27 (81.5%) | 9.8 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 7/12 (58.3%) | Over 10 |
| all | 2/39 (5.1%) | 3/39 (7.7%) | 10/39 (25.6%) | 29/39 (74.4%) | Over 10 |

Each model alone (correct flights, all required tilts):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| SolarWM | 2/24 (8.3%) | 3/24 (12.5%) | 4/24 (16.7%) | 14/24 (58.3%) | Over 10 |
| SANA-WM | 0/15 (0.0%) | 0/15 (0.0%) | 6/15 (40.0%) | 15/15 (100.0%) | 8.3 [7.0, 8.8] |

## Other checks with the median camera series (information only)

These checks cannot be chosen in round 2.

### S0: today's rule: centre reader gain within 0.5 to 1.5, fixed limits

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 6/27 (22.2%) | 6/27 (22.2%) | 5/27 (18.5%) | 12/27 (44.4%) | Over 10 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 4/12 (33.3%) | Over 10 |
| all | 6/39 (15.4%) | 6/39 (15.4%) | 6/39 (15.4%) | 16/39 (41.0%) | Over 10 |

All eligible clips:

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 6/27 (22.2%) | 6/27 (22.2%) | 5/27 (18.5%) | 12/27 (44.4%) | Over 10 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 4/12 (33.3%) | Over 10 |
| all | 6/39 (15.4%) | 6/39 (15.4%) | 6/39 (15.4%) | 16/39 (41.0%) | Over 10 |

### S1: camera-motion gain with the median camera series

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 1/27 (3.7%) | 1/27 (3.7%) | 2/27 (7.4%) | 21/27 (77.8%) | Over 10 |
| steep | 1/12 (8.3%) | 1/12 (8.3%) | 0/12 (0.0%) | 6/12 (50.0%) | Over 10 |
| all | 2/39 (5.1%) | 2/39 (5.1%) | 2/39 (5.1%) | 27/39 (69.2%) | Over 10 |

All eligible clips:

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 1/27 (3.7%) | 1/27 (3.7%) | 2/27 (7.4%) | 21/27 (77.8%) | Over 10 |
| steep | 1/12 (8.3%) | 1/12 (8.3%) | 0/12 (0.0%) | 6/12 (50.0%) | Over 10 |
| all | 2/39 (5.1%) | 2/39 (5.1%) | 2/39 (5.1%) | 27/39 (69.2%) | Over 10 |

### S2: reader gain and median camera gain, blended by their variance weight

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 3/27 (11.1%) | 2/27 (7.4%) | 5/27 (18.5%) | 21/27 (77.8%) | Over 10 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 6/12 (50.0%) | Over 10 |
| all | 3/39 (7.7%) | 2/39 (5.1%) | 6/39 (15.4%) | 27/39 (69.2%) | Over 10 |

All eligible clips:

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 3/27 (11.1%) | 2/27 (7.4%) | 5/27 (18.5%) | 21/27 (77.8%) | Over 10 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 6/12 (50.0%) | Over 10 |
| all | 3/39 (7.7%) | 2/39 (5.1%) | 6/39 (15.4%) | 27/39 (69.2%) | Over 10 |

### S4: combined series RMS lean difference, median camera series (deg)

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 1/27 (3.7%) | 1/27 (3.7%) | 2/27 (7.4%) | 4/27 (14.8%) | Over 10 |
| steep | 1/12 (8.3%) | 1/12 (8.3%) | 1/12 (8.3%) | 6/12 (50.0%) | Over 10 |
| all | 2/39 (5.1%) | 2/39 (5.1%) | 3/39 (7.7%) | 10/39 (25.6%) | Over 10 |

All eligible clips:

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 1/27 (3.7%) | 1/27 (3.7%) | 2/27 (7.4%) | 4/27 (14.8%) | Over 10 |
| steep | 1/12 (8.3%) | 1/12 (8.3%) | 1/12 (8.3%) | 6/12 (50.0%) | Over 10 |
| all | 2/39 (5.1%) | 2/39 (5.1%) | 3/39 (7.7%) | 10/39 (25.6%) | Over 10 |

### S5: combined series worst scaled gain/RMS, median camera series

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 3/27 (11.1%) | 9/27 (33.3%) | 22/27 (81.5%) | 9.8 |
| steep | 0/12 (0.0%) | 1/12 (8.3%) | 1/12 (8.3%) | 7/12 (58.3%) | Over 10 |
| all | 2/39 (5.1%) | 4/39 (10.3%) | 10/39 (25.6%) | 29/39 (74.4%) | Over 10 |

All eligible clips:

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 3/27 (11.1%) | 9/27 (33.3%) | 22/27 (81.5%) | 9.8 |
| steep | 0/12 (0.0%) | 1/12 (8.3%) | 1/12 (8.3%) | 7/12 (58.3%) | Over 10 |
| all | 2/39 (5.1%) | 4/39 (10.3%) | 10/39 (25.6%) | 29/39 (74.4%) | Over 10 |

## Zero-size camera gain spread: one run against the median of 9

| Model | n | std, one run | std, median 9 | ratio | median one run | median 9 |
|---|---|---|---|---|---|---|
| all | 39 | 0.183 | 0.171 | 0.935 | 0.970 | 0.967 |
| solarwm | 24 | 0.194 | 0.206 | 1.061 | 0.980 | 0.954 |
| sana | 15 | 0.161 | 0.088 | 0.546 | 0.958 | 0.972 |

## Late and constant errors (6 clips, correct flights)

| Check | late_4 | constp_5 | constr_5 |
|---|---|---|---|
| S3 | 0/6 | 0/6 | 0/6 |
| S3m | 0/6 | 0/6 | 0/6 |
| S0 | 1/6 | 3/6 | 0/6 |
| S1 | 0/6 | 0/6 | 0/6 |
| S2 | 0/6 | 0/6 | 0/6 |
| S4 | 0/6 | 0/6 | 0/6 |
| S5 | 0/6 | 0/6 | 0/6 |

## H04 control (90 degree view, draw 0, 9 camera runs, roll peak at least 5 degrees)

| Check | B_level | C_mirrored_roll | Both arms | Passes 95% |
|---|---|---|---|---|
| S3 | 34/34 (100.0%) | 28/32 (87.5%) | 62/66 (93.9%) | False |
| S3m | 34/34 (100.0%) | 24/32 (75.0%) | 58/66 (87.9%) | False |
| S0 | 33/34 (97.1%) | 19/32 (59.4%) | 52/66 (78.8%) | False |
| S1 | 34/34 (100.0%) | 26/32 (81.2%) | 60/66 (90.9%) | False |
| S2 | 34/34 (100.0%) | 22/32 (68.8%) | 56/66 (84.8%) | False |
| S4 | 24/34 (70.6%) | 22/32 (68.8%) | 46/66 (69.7%) | False |
| S5 | 34/34 (100.0%) | 25/32 (78.1%) | 59/66 (89.4%) | False |

S3m H04 condition: FAIL; the amendment says the check is still frozen if this fails.

## Choice

Winner: **S3** (combined series gain, seed-0 camera series).
Reason: neither reaches 80% at 10 degrees; higher share caught at 10 degrees.
S3 smallest error at 80%: Over 10 degrees; share at 10 degrees 79.5%.
S3m smallest error at 80%: Over 10 degrees; share at 10 degrees 74.4%.

Frozen limits (fit on all paths) are in `choice.json`.
