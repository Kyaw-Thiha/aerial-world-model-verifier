# Status

As of 28 December 2026, after the fourth overnight run. The short version is `docs/MORNING_REPORT.md`.

| Step | State | Main number | File |
|---|---|---|---|
| 0. Preflight | done | 495 tests passed at the start, 598 at the end | |
| 1. More real windows | done, "counts only" case | 25 windows from 8 flights; measured gain 0.82 to 1.10 | `reports/T14_real_windows.md` |
| 2. Required tilt from the video | done: only rung 3 passes | path from video with measured tilt: 23 of 23 none, 22 of 23 mirrored | `reports/T14_video_only.md` |
| 3. Generated flights by their own path | done, exploratory | the direction of travel can't be read on turning generated clips; `s7` hardly moves | `reports/T14_own_path.md` |
| 4. Better limits | done | 3 of 95 wrong rejections on held-out paths, last night's check 14 of 95 | `reports/T14_check_dev.md`, `reports/T14_check_dev_v2.md` |
| 5. Blind spots | done | late tilt: a note only; constant offset: a limit of the method | `reports/T14_blind_dev.md` |
| 6. Freeze | done, audited by a second agent | 4 mistakes in the script found and fixed before any test clip was scored | `configs/t14_test_frozen.yaml` |
| 7. New test | scored **once** | 1 of 39 wrong rejections (last night's check 9 of 39); second seed 5 of 21 | `reports/T14_test.md` |
| 8. One command | ready | same verdict as the test script on 6 of 6 clips | `docs/USE_THE_CHECK.md` |
| 9. Videos and draft | done | 7 videos | `data/viz/night4/` (not on GitHub), `paper/` |
| Extra | done | existing scores, shares, what the models do by themselves | `reports/T14_extra.md` |

GPU cost: 15.35 USD tonight, 58.71 USD since 25 December (`docs/COST_LEDGER.md`).
Corrections to older results: items 5 and 6 of `docs/ERRATA.md`.

## Before the test was scored

1. Rule files were committed before the numbers they govern. Every later change is a dated amendment that says what had been seen.
2. The frozen rule and the script were committed, and the development numbers came out again: 3 of 95 held out, 6 of 36 and 24 of 29 for last night's check.
3. A second agent compared rule and script and tried to break the script with made-up data. It found 4 mistakes in tables and wording, and one more after the fix. All were fixed
   and committed before a test clip was scored. The check and its limits did not change.
4. The script refuses to run twice, and with changed files.
5. After the run, a recount from the raw readings with other code gave the same counts.

## Choices made for Kevin

Night 4:

- **Which rule was frozen.** The written choice rule asks for at most 5% wrong rejections on development clips. That made the limits wide, so the check catches fewer errors
  than last night's. I followed the rule and did not pick a tighter one, although a variant with 5 of 39 wrong rejections and 27 of 32 errors of 10 degrees caught is shown in the report.
- **A new still rule.** SolarWM `s7` with seed 43 hardly moves and was counted as a correct flight. The new rule (median frame change below 1.0) was chosen by a written selection rule on development clips.
  The limits were then fitted again (amendment 1 of `configs/t14_check_prereg.yaml`).
- **"Path not followed"** means heading error over 15 degrees or a still picture. It is counted apart, never as a wrong rejection and never as a catch.
- **Take-off windows.** Two real windows were left out of the main result because their measured tilt doesn't fit their measured path (rule on measured data only). With them the video-only check would pass at rung 4. Both results are in the report.
- **"Better readings once"** (step 2) had nothing to use: step 4 made new limits, not better tilt readings. So there is no `--video-only` option.
- **Not run:** ViPE on new windows, because its stored paths were not better than those from DPVO.
- **Four real windows** have no "10 degrees too little" version, and one SANA-WM clip has no late version: the re-tilt tool refused them. They are left out of the count, not counted as misses.
- **The late error** is made at 0.25 seconds in the test, the offset at 8 degrees.
- **Several clips.** The first group limits flagged too many correct groups, because they ignored the uncertainty of the centre. New limits were frozen before the test. On the new pictures they still flag 12% and 21%.
- **Modal outputs** of the tilt reader and camera motion are in new folders `t13/read/t14_*` and `t13/motion/t14_*`, because the old jobs were reused.

Earlier choices are in the git history of this file.
