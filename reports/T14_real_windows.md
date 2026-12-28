# T14 real UZH-FPV windows from the full flights

Rule: `configs/t14_real_rule.yaml`, committed before any window was counted.
Full flight truth: `/t14/uzh_full/<sequence>/` on `awmv-t-results`, pulled to
`data/t14/real/uzh_full/`. Windows were cut at stride 2 with no 450 frame cap.

## Summary

25 windows from 8 flights are eligible. The reading case is **counts only** (15 to 29
windows), so no rates or limits will be reported from these windows.
No window was left out by the measured gain rule. All 25 windows have measured gain
inside 0.8 to 1.2, so the rule to keep only windows inside that range did not apply.

Indoor forward 6 has 0 eligible windows because all its window peaks are above 45
degrees (50.52 to 83.05 degrees). All 9 flights were checked.

## Windows per flight

Eligibility: peak required tilt 5 to 45 degrees, lean spread at least 2 degrees, and all
lean values finite. All eligible windows are kept, no cap per flight. All starts are
multiples of 81 frames.

| Flight | Raw windows | Eligible windows | Kept |
|---|---|---|---|
| indoor_forward_3 | 8 | 1 | 1 |
| indoor_forward_5 | 3 | 3 | 3 |
| indoor_forward_6 | 5 | 0 | 0 |
| indoor_forward_7 | 10 | 2 | 2 |
| indoor_forward_9 | 4 | 3 | 3 |
| indoor_forward_10 | 5 | 4 | 4 |
| outdoor_forward_1 | 7 | 6 | 6 |
| outdoor_forward_3 | 13 | 5 | 5 |
| outdoor_forward_5 | 2 | 1 | 1 |
| all | 57 | 25 | 25 |

## Measured gain distribution

Measured gain is the gain of measured lean on required lean from
`experiments/t3_common.py::score`. The RMS angle is the root mean square angle between
the thrust axes of the measured and required lean.

| Quantity | Min | Q25 | Median | Q75 | Max |
|---|---|---|---|---|---|
| Measured gain | 0.822 | 0.917 | 0.957 | 0.993 | 1.104 |
| RMS angle (deg) | 1.38 | 1.64 | 2.07 | 2.32 | 5.04 |
| Peak required tilt (deg) | 13.37 | 20.05 | 30.57 | 35.37 | 44.45 |
| Required lean spread (deg) | 2.81 | 5.13 | 8.85 | 11.60 | 17.39 |

Counts by measured gain range:

- Inside 0.8 to 1.2 inclusive: 25 of 25.
- Outside 0.8 to 1.2: 0 of 25.
- Left out by the measured gain rule: 0.

The mean measured gain is 0.951.

## Reading case

The non-overlap list has 25 windows from 8 flights. The rule gives:

- At least 30 windows from at least 7 flights: use all.
- 15 to 29 windows: counts only.
- Under 15 windows: allow half overlap and count flights.

This list has 25 windows, so the case is **counts only**. The half overlap fallback did
not run. The measured gain filter was checked and did not run because 0 of 25 windows
were outside 0.8 to 1.2, which is not more than one quarter.

## Window table

Levels are `zero_0` plus the alternating kind at 5 and 10 degrees. The sorted window list
uses (flight, start).

| Window | Start | Peak tilt (deg) | Spread (deg) | Measured gain | RMS angle (deg) | Gain ok | Median speed (m/s) | Min speed (m/s) | Kind |
|---|---|---|---|---|---|---|---|---|---|
| indoor_forward_10_000 | 0 | 27.33 | 9.69 | 0.938 | 2.03 | yes | 1.19 | 0.00 | little |
| indoor_forward_10_081 | 81 | 30.97 | 11.29 | 0.959 | 2.21 | yes | 3.99 | 3.01 | much |
| indoor_forward_10_162 | 162 | 30.57 | 12.45 | 0.991 | 2.18 | yes | 4.41 | 3.32 | little |
| indoor_forward_10_243 | 243 | 39.24 | 11.69 | 0.993 | 2.57 | yes | 5.07 | 3.72 | much |
| indoor_forward_3_000 | 0 | 44.45 | 12.55 | 0.957 | 1.64 | yes | 1.75 | 0.01 | little |
| indoor_forward_5_000 | 0 | 17.91 | 5.61 | 0.944 | 1.60 | yes | 1.10 | 0.00 | much |
| indoor_forward_5_081 | 81 | 13.37 | 3.48 | 0.917 | 2.20 | yes | 3.46 | 1.83 | little |
| indoor_forward_5_162 | 162 | 18.37 | 5.98 | 0.944 | 1.90 | yes | 3.21 | 1.78 | much |
| indoor_forward_7_486 | 486 | 41.35 | 9.66 | 0.908 | 3.02 | yes | 3.04 | 1.54 | little |
| indoor_forward_7_567 | 567 | 32.94 | 7.26 | 0.878 | 2.98 | yes | 3.32 | 2.00 | much |
| indoor_forward_9_000 | 0 | 29.98 | 8.85 | 0.952 | 1.85 | yes | 0.68 | 0.01 | little |
| indoor_forward_9_081 | 81 | 35.27 | 13.91 | 0.965 | 2.28 | yes | 4.11 | 3.08 | much |
| indoor_forward_9_162 | 162 | 35.37 | 11.60 | 1.007 | 2.07 | yes | 4.56 | 3.79 | little |
| outdoor_forward_1_000 | 0 | 15.26 | 5.13 | 0.822 | 5.04 | yes | 0.94 | 0.00 | much |
| outdoor_forward_1_081 | 81 | 31.65 | 5.85 | 1.007 | 2.32 | yes | 7.28 | 3.35 | little |
| outdoor_forward_1_162 | 162 | 27.65 | 4.49 | 0.866 | 1.88 | yes | 6.69 | 5.27 | much |
| outdoor_forward_1_324 | 324 | 21.97 | 4.78 | 0.988 | 1.51 | yes | 5.63 | 4.87 | little |
| outdoor_forward_1_405 | 405 | 19.66 | 2.81 | 0.921 | 1.62 | yes | 6.30 | 5.42 | much |
| outdoor_forward_1_486 | 486 | 20.05 | 3.10 | 1.104 | 1.38 | yes | 5.19 | 4.98 | little |
| outdoor_forward_3_000 | 0 | 18.90 | 6.52 | 0.858 | 4.45 | yes | 1.41 | 0.00 | much |
| outdoor_forward_3_081 | 81 | 39.99 | 9.12 | 1.012 | 1.64 | yes | 6.77 | 5.21 | little |
| outdoor_forward_3_162 | 162 | 34.82 | 4.53 | 0.848 | 2.29 | yes | 8.65 | 5.22 | much |
| outdoor_forward_3_810 | 810 | 40.83 | 17.39 | 1.000 | 1.41 | yes | 8.87 | 6.45 | little |
| outdoor_forward_3_972 | 972 | 42.88 | 16.16 | 1.010 | 1.92 | yes | 6.93 | 5.00 | much |
| outdoor_forward_5_000 | 0 | 26.62 | 9.38 | 0.989 | 3.07 | yes | 3.19 | 0.01 | little |

## Files and checks

- `data/t14/real/windows.json` and `data/t14/real/windows.npz`.
- Job lists: `data/t14/jobs/real_read.json` and `data/t14/jobs/real_motion.json`,
  job name `t14_real`, inputs `center` and `whole`, levels `zero_0` and the two errors
  at 5 and 10 degrees.
- Clips: `data/t14/real/clips/<window_id>.mp4` (25 files, 91 MB). Remote path:
  `/t14/real/clips/<window_id>/clip.mp4` on `awmv-t-results`.
- Full truth: 9 flights under `data/t14/real/uzh_full/<sequence>/`.
- The full truth frames match the old prepared truth for all frames in `data/uzh`:
  t, pos, quat and t_unix are bit for bit equal.
- Clip check on indoor_forward_10_000: decoded frames match the old T13 clip exactly
  (mean and max absolute pixel difference 0.0). Both differ from the saved PNG frames
  by the same compression amount (mean absolute difference 0.89 grey levels).
- Measured truth arrays for the 8 windows shared with T13 agree to at most
  7.0e-12 in lean, tilt and measured lean.
- Remote dry runs: read 25 jobs, 75 levels, 12150 images, estimate 2202 seconds and
  0.67 USD. Motion 25 jobs, 75 runs, estimate 170 seconds and 0.05 USD.
