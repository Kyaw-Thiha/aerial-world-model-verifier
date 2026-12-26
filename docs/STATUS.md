# Status

As of 25 December 2026, after the overnight run. Rules: the two handoffs of 25 December.

| Item | State | Main number | File |
|---|---|---|---|
| Part 1, one folder | done | 371 tests pass before and after removal | `docs/CLEANUP_2026-12.md` |
| Task 1, tilt gain on hover-start clips | done, now provisional | SANA-WM 0.67 [0.61, 0.80], SolarWM 0.62 [0.55, 0.69] | `reports/T2_tilt_gain_hover_start.md` |
| Task 2, field of view | done | SolarWM assumes about 436 px, its picture is 240 px | `docs/decisions.md` |
| Task 3, second method | done: control passes, agreement **fails** | H04 correct 0.89, level 0.00, mirrored roll -0.79 | `reports/T3_second_method.md` |
| Task 4, reader after compression | done: SANA-WM passes, SolarWM **fails** on scene spread | gain 0.94 to 0.94 and 0.94 to 0.91; spread 0.196 and 0.289, limit 0.20 | `reports/T4_reader_after_compression.md` |
| Task 5, existing metrics | done | gain AUROC 0.99 or more; command error 0.41 | `reports/T5_baselines_corrected.md` |
| Task 6, held-out run | rule chosen on development clips, **not run** | combined gain in 0.5 to 1.5 | `reports/T6_rule_choice_dev.md` |
| Task 7, earlier work | first pass done | no published equivalent found | `docs/related_work_2026-12.md` |
| Task 8, draft | first draft, claim open | 7 pages | `paper/` |

GPU cost: 6.29 USD, `docs/COST_LEDGER.md`.

## Command fault in the hover-start clips

All 46 designed T01 paths told the generators to turn about 180 degrees in one frame during the
hover (frame 6 to 7) and back again (frame 9 to 10), with another flip at frame 79. Heading was
computed from a velocity of almost zero (`experiments/x01_common_paths.py:200`, called at
`experiments/t01_paths.py:292`). H04 does not have this fault. The path code is not fixed yet,
because a fix only matters if the clips are generated again.

## Choices made for Kevin

- The sleep guard ran with a 98 C limit, because other sessions keep the machine above 90 C.
- SolarWM's own focal length was scored from the poses already saved at 432 px, 1% from its 436 px.
- Changed in the Task 3 rule before it was committed: clips without rotation are flagged but not
  removed, and the braking check uses no absolute speed.
- Task 5 has no published threshold for rotation error, so R2's method (10% of real flights
  rejected) was applied to it. Harder tilt-only rivals were added afterwards and are marked post hoc.
- Task 6 rules tied on development clips, so the simpler one was kept.
- The draft uses the narrow claim without amounts, as the handoff's table says for this outcome.

# Night 2, 26 December 2026

- GitHub refused the push at the start of the night (the SSH key was not unlocked), so all work
  is committed locally and the push is tried again after each step.
- **Held-out run, conditions before the run:** rehearsal gives the known development numbers
  (21 of 24, 10 of 10, 5 of 5 with 3 left out); the script checks the split and refuses existing
  outputs; all tests pass; rule committed in `c78bb85` and script in `afe023c`, push refused;
  a second agent compared script and rule and found no difference.
