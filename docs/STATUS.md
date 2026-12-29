# Status

## T16 more checks, 29 December 2026 (0 USD)

| Step | State | Main number |
|---|---|---|
| 1. Second marking page | built, not marked | 45 pictures from 20 clips, all places filled |
| 2. Diagnosis in the tool | done, experimental | 571 of 571 saved stretches reproduced |
| 3. SolarWM claim "11 of 12" | nothing to correct | not found in `paper/`, `docs/` or `reports/` |
| 4. Full test suite | passed | 617 passed, 10 skipped |

Report: `docs/MORNING_REPORT.md`. The report it replaces is `docs/archive/MORNING_REPORT_2026-12-28_T15.md`.

### Choices made for Kevin

- The kit arrived as `more-checks.zip` and was unpacked to `more-checks/`. Neither is committed.
- The handoff said to work alone. Kevin asked for agents, so DeepSeek V4.1 Flash workers ran in a second herdr tab, in this one folder.
- Nothing was deleted. The cleanup pass only listed candidates.
- The handoff's example line has left and right swapped. In this repo positive sideways tilt is a left bank, so the nm1 stretch reads "needs 4.7 degrees right, shows 3.8 left". Checked from the camera and body frames and with a made-up left turn, not by looking at a clip.
- "Differ for 1 second or more" means 1 second in total, on either axis. The kit note's counts match 1.5 seconds: with 1 second, 2 more clips per model read "can't tell" (correct commands with a second reading: SANA-WM 23 reject, 11 can't tell, 14 approve; SolarWM 35, 7, 6).
- Added: with no stretch and under 24 comparable frames the clip is "can't tell", not "approve".
- An unknown `--model` now prints the diagnosis and "gain check not run" with exit 0. It used to refuse.
- With `--model`, a flight the old check refuses (too little tilt, under 24 frames) still refuses and gives no diagnosis.
- `--reader camera` has no diagnosis and does not read `fov_deg`. Calibration does not read `fov_deg` either.
- The `vision` environment already had pandas through the default feature. The line was added anyway.
- `scipy`, `pyyaml` and `pandas` were installed in `~/.venvs/awmv-geocalib`.
- The no-horizon list (69 of 180 numbers) is one agent's judgement from the sheets. The coordinating agent had seen the first 19 rows of `moments.csv`, verdicts included; it did not make or change the list.

## T15 quick run, 28 December 2026 (0 USD)

| Step | State | Main number |
|---|---|---|
| 0. Preflight | done | 25 of 25 windows reproduced |
| 1. Rule | committed before testing | old+camera: 63 of 85 frames |
| 2. Test A | **failed** | 14 of 16 windows refused |
| 3. Test B | **failed**; marks unusable | 10 of 20 clips refused |
| 4. Tool | `--reader camera`, marked experimental | no pass or fail |
| 5. Cheaper runs | laptop reading works; Modal scripts untested | 485 MB, about 35 s per clip |

Details: `reports/T15_quick_run.md`.

**First paid use of the new scripts (Kevin decides):** make one old clip again with the same seed using `remote/t15_sana.py` or `remote/t15_solarwm.py`, compare it with the saved video, and stop if they differ.

### Choices made for Kevin

- Sub-agents ran on DeepSeek V4.1 Flash, in a new herdr tab. The marker was too weak a choice: its horizon marks are unusable.
- No cleanup agent, to stay within the two approved sub-agents. Temporary files of the run stay outside the repo.
- "Tilt error" means the median over a window's frames, the definition behind the kit's numbers.
- The night 4 gain filter was applied as written (only if over a quarter of windows are outside 0.8 to 1.2). It left out none.
- Test B left out the 12 marked clips, not every seed of their paths, and used the saved level-0 readings of the old reader.
- The GeoCalib environment is `~/.venvs/awmv-geocalib`, outside the repo, built from cached PyTorch wheels.
- The kit folder and zip are ignored locally (`.git/info/exclude`), not committed.

## Night 4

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
