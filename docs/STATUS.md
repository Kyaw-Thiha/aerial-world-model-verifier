# Status

As of 26 December 2026, after the second overnight run. Its plan is `HANDOFF_night2.md`, kept in
`data/handoffs/` on this computer.

| Item | State | Main number | File |
|---|---|---|---|
| 1. Models' own mistakes, old clips | done, development | one weak lead, `s_20` | `reports/T10_own_mistakes.md`, `reports/T10_video_check.md` |
| 2. Held-out run | done **once**, never again | correct 12 of 12, tilt removed 5 of 5, mirrored 3 of 3 (too few to judge) | `reports/T6_heldout_final.md` |
| 3. Clean paths, T12 | done | 25 paths, largest heading step 7.0 degrees | `results/t12/paths_summary.json` |
| 4. Pilot | done | all three groups pass | `reports/T12_two_generators.md` |
| 5. Full run | done, 75 clips plus 25 with the old picture | 0 own mistakes; 48 of 61 follow the turn | `reports/T12_two_generators.md` |
| 6. Two methods | SolarWM agrees, SANA-WM narrowly misses | rank correlation 0.64 and 0.48, limit 0.5 | `reports/T12_two_generators.md` |
| 7. Draft | 7 pages, claim open | | `paper/` |
| 8. Videos | done | 29 videos and a reel | `data/viz/` (not on GitHub) |
| Earlier work | all 35 references checked, 7 papers added | no published equivalent found | `docs/related_work_2026-12.md` |

Results of 25 December: `reports/T2_*` to `reports/T5_*`. The hover-start clips (T01) followed a
faulty command, so their gains are not findings. GPU cost: 12.87 USD tonight, 19.16 USD since
25 December (`docs/COST_LEDGER.md`).

## Held-out run: conditions before the run

Rehearsal gave the known development numbers (21 of 24, 10 of 10, 5 of 5 with 3 left out). The
script checks the split and refuses existing outputs. All tests passed. The rule was committed in
`c78bb85` and the script in `afe023c`; the push was refused. A second agent compared script and
rule and found no difference. The run was made once on a clean tree at `99134e6`.

## Choices made for Kevin

Night 2:

- **Push refused.** The SSH key for GitHub is not unlocked. Everything is committed locally. The
  GitHub command-line login was not used instead, because the plan says to commit locally.
- **Disk.** 23 GB were free, not 25. The night needed much less, so it went on.
- **Heading in the own-mistake rule.** For SolarWM's old picture a clip passes at either focal
  length, because we don't know which camera the model follows. The strict count is always shown.
- **Matching picture.** Its focal length is the model's own, so it needs only one view.
- **Chance test and paths across models.** Counted as written in `configs/t12_prereg.yaml`.
- **Corrected after seeing results:** the scoring code had left braking clips out of the agreement
  test. The rule includes them. SANA-WM's correlation went from 0.35 to 0.48; no verdict changed.
- **Extra focal-length check.** Run for SolarWM's old picture and for H04's correct flights. H04
  barely changed, so Task 5 was not rerun.
- **Claim.** The held-out rule could be judged for two of the three groups only. The draft states
  those two and gives counts for the third.
- **Seeds 44 and 45** were not made, because no own mistake was found.
- The OpenCode key expired at about 03:19. The code review and file cleanup ran on Claude Sonnet.
- The sleep guard ran with a 98 C limit, as the night before.

25 December: SolarWM's own focal length was scored from poses saved at 432 px, 1% from its 436 px.
Task 5 used R2's method (10% of real flights rejected) as the limit for rotation error.
