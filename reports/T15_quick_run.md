# T15 quick run: a camera-motion tilt reader

28 December 2026. 0 USD. No Modal compute. Rule: `configs/t15_quick_prereg.yaml`, committed before any test score.

## Short answer

**The new reader is not ready. Both tests failed.**

## Preflight

The kit code gave the same answer here on 25 of 25 real windows (within 0.5 degrees of tilt error). The frozen check was not changed.

## Choice for generated video (seen clips, not a result)

Frames within 2 degrees of the 85 hand marks: old reader 58, S3 59, DPVO 56, camera 58, old+DPVO 61, **old+camera 63**.

## Test A: real flights, camera 45 degrees down

16 windows from 5 flights; none left out by the measured-data rule. The reader agreed to read 2.

| Pass mark | Count | Result |
|---|---|---|
| Median tilt error within 2 degrees, at least 9 of 10 | 1 of 2 | fail |
| Bank gain below 0.2 on correct flights, at most 1 in 20 | 0 of 2 | pass (only 2 windows) |
| Mirrored bank caught, at least 9 of 10 | 2 of 2 | pass (only 2 windows) |
| No bank caught, at least 9 of 10 | 1 of 2 | fail |
| Windows refused, at most 1 in 4 | 14 of 16 | **fail** |

| Flight | Windows | Read | Within 2 degrees | Tilt error of each window, degrees (R = refused) |
|---|---|---|---|---|
| outdoor_45_1 | 1 | 0 | 0 | 52 R |
| indoor_45_2 | 4 | 1 | 0 | 18.6, 23 R, 36 R, 60 R |
| indoor_45_4 | 5 | 1 | 1 | 0.8, 38 R, 51 R, 31 R, 46 R |
| indoor_45_9 | 1 | 0 | 0 | 70 R |
| indoor_45_13 | 5 | 0 | 0 | 33 R, 46 R, 46 R, 1.4 R, 35 R |

- **Start wrong by 2 or 5 degrees** (the 2 read windows, four directions each): tilt within 2 degrees 0 of 8 both times.
- **outdoor_45_1 alone:** one eligible window, not about 3, and it was refused. Test A says nothing about outdoor reading.
- **Why** (`results/t15/testA_why.json`, explanation only): a typical frame-to-frame turn is followed to 0.1 to 0.3 degrees, but 5 to 17 of 80 steps per window are missed by over 3 degrees, and the misses add up. Turns reach 15 degrees per frame and frames are dropped.
- **Mount fit:** 70 degrees for indoor_45_2 and 4.3 degrees for indoor_45_4, both over 3. Each rests on one window, and the first is a tracking failure, so this says nothing about the mount. outdoor_45_1 was not fitted (its window was refused).
- The old reader has no saved readings on these flights.

## Test B: generated video, marked by hand

20 clips (10 SolarWM, 10 SANA-WM), drawn with seed 0. A second agent marked them without names. Repeat marking differed by 1.1 degrees (limit 2). Marks were committed before joining.

| | All | SolarWM | SANA-WM |
|---|---|---|---|
| Clips refused, of all 20 | 10 of 20 | 3 of 10 | 7 of 10 |
| Clips that can be judged (5 marks, enough bank) | 18 | 9 | 9 |
| Refused among those | 9 | 3 | 6 |
| Bank gain within 0.25 of the marks, among those read | 3 of 9 | 1 of 6 | 2 of 3 |

**Result: fail.** Refusing over 1 in 4 clips is a fail, and this does not depend on the marks.

**The marks are not usable, so the 3 of 9 and any count taken from them mean nothing.** 103 of 129 horizon marks are within 1.5 degrees of level, and 17 of 21 upright marks are exactly vertical. The pictures show level marks on visibly tilted horizons. The repeat check did not catch it, because a marker that always draws level lines agrees with itself. By these marks 17 of 18 clips show under half the required bank (SolarWM 9 of 9, SANA-WM 8 of 9): **do not put this in the paper.** Whether SANA-WM often misses bank is still open. Nothing was marked again after the scores were seen.

The 5 clips furthest from the marks (pictures in `results/t15/testB_worst/`; white is the mark, red the old reader, green the camera reader): SANA-WM `m3`, `nm3`, `g8`; SolarWM `g3`, `nm5`. What they share: no crisp flat horizon (open sea in haze, hills, soft buildings). In four the mark is level or exactly vertical; in `g8` it follows a hill slope.

## Started on time (note only)

Called late: 5 of 10 SolarWM clips (`s6` s43, `s1`, `s8` s43, `m8`, `g3` s43) and 5 of 10 SANA-WM clips (`m4`, `s1`, `g3`, `m8`, `ng3`). Not checked by eye. See `results/t15/testB_start.json`.

## Cheaper runs

- **Tested: reading on the laptop GPU** (RTX 3050). 32 to 37 seconds and 485 MB per 81-frame clip. Against the saved Modal readings: 0.02 to 0.08 degrees typical, 0.40 at most (`results/t15/local_geocalib.json`). DPVO was not built.
- **Tested locally only: reading every 3rd frame** (`remote/t15_read.py`): which frames are picked and how gaps are filled. The Modal function has not run.
- **Loading cost:** two SANA-WM clips took 143 and 126 seconds. In one log sampling took 50 s and decoding 3 s, so about 90 s was loading, start-up and saving. The SolarWM log has no timings, so its loading time is unknown.
- **Untested on Modal:** `remote/t15_sana.py` (model loaded once), `remote/t15_solarwm.py` (one machine, up to 40 clips), `remote/t15_read.py`. All save less and idle for 2 seconds.

## Departures from the plan

- The coordinate routine's separate cleanup agent was not run: two sub-agents were approved (marker, reviewer), and nothing may be deleted.
- The reviewer read the test A script before scoring. Fixed before the score: refused windows left out of the mount fit, a missing self-check value counts as refused, the wrong start turns the drone's roll and pitch rather than the camera's axes, and the refusal mark fails on zero windows.
- The first test B scoring run was stopped by a 400 second time limit before it printed or saved anything, and was run again.
