# Status

Updated through the night of 25 December 2026. Rules: `HANDOFF_part2_tonight.md`.

| Item | State | Main number | File |
|---|---|---|---|
| Part 1, one folder | done | 371 tests pass before and after removal | `docs/CLEANUP_2026-12.md` |
| Task 1, tilt gain on hover-start clips | done | SANA-WM 0.67 [0.61, 0.80], SolarWM 0.62 [0.55, 0.69] | `reports/T2_tilt_gain_hover_start.md` |
| Task 2, field of view | done | SolarWM assumes about 436 px, picture is 240 px | `docs/decisions.md` |
| Task 3, second method | running | | |
| Task 4, reader after compression | running | | |
| Task 5, existing metrics | running | | |
| Task 6, held-out run | not tonight | | |
| Task 7, earlier work | running | | |
| Task 8, draft | running | | |

## Choices made for Kevin

- The sleep guard ran with a 98 C limit, because other sessions keep the machine above 90 C.
- SolarWM's own focal length is scored from the poses already saved at 432 px instead of new runs
  at 436 px. The difference is 1%.
