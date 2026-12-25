# Morning report, 25 December 2026

**1. Main result.** The check tells right from wrong tilt, but the two methods do not agree on how much
tilt there is. So the draft makes no claim about amounts.

- **Known answers (H04, SolarWM only):** camera-motion gain is 0.89 for correct clips, 0.00 for level
  and -0.79 (roll) for mirrored.
- **Hover-start clips (T01), reader against camera motion:** SANA-WM 0.67 and 0.48, SolarWM 0.62 and
  0.68. The rank correlations are -0.07 and 0.39; the limit was 0.5.
- **I found a fault in the T01 clips.** All 46 designed paths told both generators to turn about
  180 degrees in one frame during the hover, and back. Leaving those frames out changes the
  gains little, but we can't tell how the models would act on a clean command. H04 is not affected.

**2. Tasks**

| Task | State | Main number | File |
|---|---|---|---|
| 1. Tilt gain | done, provisional | 0.67 [0.61, 0.80] and 0.62 [0.55, 0.69], as you expected | `reports/T2_tilt_gain_hover_start.md` |
| 2. Field of view | done | SolarWM assumes 436 px; its picture is 240 px | `docs/decisions.md` |
| 3. Second method | done | control passes, agreement **fails** | `reports/T3_second_method.md` |
| 4. Reader after compression | done | gain stays above 0.9; scene spread 0.196 (SANA-WM, just passes) and 0.289 (SolarWM, **fails**), limit 0.20 | `reports/T4_reader_after_compression.md` |
| 5. Existing metrics | done | AUROC: gain 0.99 or more, error against command 0.41 | `reports/T5_baselines_corrected.md` |
| 6. Held-out clips | rule ready, **not run** | keep the combined gain, 0.5 to 1.5 | `reports/T6_rule_choice_dev.md` |
| 7. Earlier work | first pass | same check not found; closest are VehDyn and Aero-World | `docs/related_work_2026-12.md` |
| 8. Draft | 7 pages, claim open | | `paper/`, PDF in `data/paper_draft_2026-12-25.pdf` |

Two more findings:

- SolarWM's straight braking clips can't be the paper's example: 5 of 6 are still pictures.
- An error against the *required* tilt, scaled by that tilt, reaches 0.91 to 0.92 (tried afterwards).
  The gain is better, but a reviewer may ask about this one.

**3. Folders.** Removed `awmv-t` and `awmv-archive`; both are still in the desktop trash. None kept.
The other folders were already gone. The five branches merged cleanly and 371 tests pass.

**4. Spent.** 6.29 USD of 10, all billed. No Modal apps are running.

**5. Choices I made.** The narrow claim without amounts, as your table says. The sleep guard at 98 C
instead of 90 C. Two fixes to the Task 3 rule before it was committed. The rest are in `docs/STATUS.md`.

**6. Needs you**

1. **The claim.** I suggest the narrow one, built on H04.
2. **Make the T01 clips again with a fixed path?** About 13 USD for both models. Without it, the paper
   has one generator with sound evidence, not two. I suggest doing it, and giving SolarWM a picture
   that matches its own camera.
3. **The held-out rule.** Should mirrored clips on straight flights count as wrong? They need no roll, so
   mirroring changes nothing. All 3 "misses" on development clips were of this kind. I suggest leaving
   them out, and deciding before the run.
4. Author names for the draft.
