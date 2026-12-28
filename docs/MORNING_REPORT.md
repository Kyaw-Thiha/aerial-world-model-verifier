# Morning report, 28 December 2026

**1. The six problems**

| | Problem | Result | The number that decided it |
|---|---|---|---|
| 1 | Needs the commanded path | **Better, not solved** | On 23 real windows, the path from the video plus the measured tilt catches 23 of 23 flights without tilt and 22 of 23 mirrored ones. With the tilt also read from the video: 12 and 12 of 23 |
| 2 | Which flights are truly correct | **Better** | A new still rule finds 5 of 99 SolarWM clips that hardly move. No suspect is a proven tilt mistake |
| 3 | Rejects correct flights | **Better, at a price** | 1 of 39, last night's check 9 of 39 on the same clips. With a second seed: 5 of 21, last night's 8 of 21 |
| 4 | Steep flights look harder | **Explained, not solved** | Over all flights 80% is reached at 66% of the required tilt. In steep flights 10 degrees is less than that: 3 of 10 caught |
| 5 | Constant offset and late tilt | **Offset failed; late tilt is a note** | Offset: roll only at 10 degrees, pitch at no size. Late tilt: 80% at 0.25 to 0.5 seconds, but in the verdict it pushes wrong rejections over 5% |
| 6 | Not easy to run | **Solved for saved readings** | Same verdict as the test script on 6 of 6 clips. Its own GPU run is not tested end to end |

**2. Main table** (24 new flights, 8 new drone photos, scored once; caught / total, correct flights)

| Required tilt | Check | 0 (wrongly rejected) | 2 | 5 | 7.5 | 10 degrees | 80% at, degrees | 80% at, share of required tilt |
|---|---|---|---|---|---|---|---|---|
| Gentle | new | 0/15 | 2/15 | 11/15 | 12/13 | 8/8 | 5.9 | 65% |
| | last night's | 4/15 | 10/15 | 13/15 | 13/13 | 8/8 | 4.0 | 61% |
| Medium | new | 1/14 | 2/14 | 2/14 | 6/14 | 13/14 | 9.4 | 68% |
| | last night's | 4/14 | 6/14 | 11/14 | 10/14 | 14/14 | 8.2 | 27% |
| Steep | new | 0/10 | 0/10 | 1/10 | 1/10 | 3/10 | over 10 | over 100% |
| | last night's | 1/10 | 1/10 | 2/10 | 3/10 | 6/10 | over 10 | 44% |
| All | new | **1/39** | 4/39 | 14/39 | 19/37 | 24/32 | over 10 | **66%** [57, 82] |
| | last night's | **9/39** | 17/39 | 26/39 | 26/37 | 28/32 | 8.9 | **54%** [35, 63] |

- **This is a trade, not an improvement.** Fewer correct flights are rejected, and fewer errors are caught. With both seeds the new check rejects 6 of 60 (10%). The 1 of 39 is partly luck.
- **Several clips work better than one.** With 5 flights of one model, a shared error of 5 degrees is found in 92 to 100% of draws. But 12% (SolarWM) and 21% (SANA-WM) of correct groups are flagged too, not 5%.
- **Commanded errors:** no tilt 12 of 12, mirrored 7 of 10. Missed: `nm1` in both models, and `nm3` in SANA-WM, where the video ignored the command. 10 more clips did not follow the path.
- **"Unsure" was never used:** it did not help on the development clips.
- **Existing scores** on the same clips catch at most 2 of 32 errors of 10 degrees.

**3. Video alone.** It breaks at the last rung: the path from the video is good enough (direction within 0.4 degrees), but the tilt reading on real flights is too weak.
On all 25 windows it would just pass (21 and 21 of 25), so the answer hangs on two take-off windows. There is no `--video-only` option.
On generated clips that turn, the direction of travel can't be read at all, because the scene is far away. So the paper covers models that take a commanded path.
**I found a time mistake** in our November code too: the UZH videos have dropped frames, and we treated them as evenly spaced. It may explain part of that failure (`docs/ERRATA.md`, item 5).

**4. The suspects.** `s7` is **not a tilt mistake**: with seeds 43 and 44 the picture hardly moves. SolarWM did this in 4 of 19 straight braking clips, SANA-WM in none of 9.
`m1` and `s2` tilt too much in 3 of 3 seeds. Over 12 turning paths of the arc kind, SolarWM shows about 25% too much tilt [12, 35] by both methods, SANA-WM doesn't.
I call it "unsure", because we can't check the speed: a faster flight would need more tilt.

**5. Who can use the check today.** Someone with a model that takes a commanded path. They need the video, the path as a CSV file, the field of view, and a CUDA GPU for the two readings (or saved readings).
A new model needs about 15 correct clips first. Best use: compare models with several clips each. A "pass" for one clip only means "no gross error seen".

**6. Spend.** 15.35 USD tonight, **58.71 USD** since 25 December. Nothing is running on Modal.

**7. Where things are**
- Guide: `docs/USE_THE_CHECK.md`. Command: `pixi run python -m src.tiltcheck VIDEO --path PATH.csv --fov 90 --model solarwm`
- Videos: `/home/kevin/Documents/Projects/aerial-world-model-verifier/data/viz/night4/index.html`
- Draft: `data/paper_draft_2026-12-28.pdf`

**8. Choices, and what needs you.** All choices are in `docs/STATUS.md`. The main one: I kept the written rule (at most 5% wrong rejections in development), which gave wide limits.

1. **Which trade do you want?** Another set of limits, shown but not claimed, rejected 5 of 39 and caught 27 of 32 errors of 10 degrees. Using it would need another new test.
2. **The claim.** I suggest: "finds shared tilt errors of 5 degrees with 5 clips of one model; for one clip, only gross errors".
3. **A lead.** Does SolarWM really overtilt in arcs? A model that also outputs its speed, or clips with near objects, would settle it.
4. **Author names.**

**Checks at the end:** 598 tests pass. After a review pass that only made the code easier to read, the frozen test gives exactly the same files again,
and the tool gives the same verdicts on the 6 clips. Everything is pushed. No project file, clip or data was deleted. The disk has 14 GB free.
