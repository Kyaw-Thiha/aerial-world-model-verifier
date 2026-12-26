# T10 — Own mistakes (Step 1)

The Step 1 result-table row is **1 or 2 paths** (a lead). The number that decided it is **1 counted H04 base path** (`s_20`, from `results/t10/paths.csv` and `results/t10/summary.json`): **2 of its 3** non-still eligible clips are own mistakes (fraction 0.667, at least half). The `s_20` commanded-attitude check passed: its gain is **1.0155** against the required lean, inside the **0.9 to 1.1** band (`results/t10/s20_command.json`), and every one of the 22 H04 paths has a commanded-attitude gain in that band (minimum 0.9927, maximum 1.0939). This is development data; T12 is the test, and Step 5 applies this rule unchanged.

This lead is weak: the three draws are near copies of each other, but the recovered heading slope runs from -0.09 to 0.52 at the picture focal and from 0.43 to 1.02 at 90 deg, so the heading measurement on this path is noisy. The lead exists only under the "either focal" reading; the strict picture-focal-only reading gives 0 clips and 0 paths. The camera-path score **rejects both** counted clips (1 − AUC@30 translation 0.6103 and 0.4744, both above 0.29), so only rotation error accepts them (34.47 and 24.27 deg, both under 68.56).

## What the H04 correct arm shows

The H04 correct arm has **78** clips. **72** are eligible and not still; **0** are still; **2** are own mistakes. Both mistakes are on the same base path, `s_20`:

| Clip | Reader gain | Camera gain (picture focal) | Camera gain (own focal 90°) | Condition 2 focal | Slope picture / own | Heading error picture / own (deg) | Rotation error (deg) | Rotation accepts (≤ 68.56) | 1 − path AUC@30 trans | Path score accepts (≤ 0.29) |
|---|---|---|---|---|---|---|---|---|---|---|
| `main_s_20_A_flatness_g0` | 0.0989 | 0.2888 | -0.0255 | own | -0.0871 / 1.0196 | 25.2704 / 13.5926 | 34.4740 | yes | 0.6103 | no |
| `main_s_20_A_flatness_g1` | 0.1072 | 0.2999 | 0.1033 | own | 0.2649 / 0.9476 | 22.2547 / 12.2367 | 24.2668 | yes | 0.4744 | no |
| `main_s_20_A_flatness_g2` (not counted; not an own mistake) | 0.1027 | 0.2943 | 0.1539 | none | 0.5167 / 0.4260 | 6.6410 / 8.4915 | 18.8341 | yes | 0.6548 | no |

- Both counted clips have reader gain and camera-motion gain below 0.5 at **both** focal lengths, so conditions 3 and 4 hold (the same-side side is “low”).
- Their condition 2 passes only at SolarWM's own focal (90°), not at the picture focal. The third clip, `g2`, fails condition 2 at both focal lengths because its slope is outside 0.7 to 1.3; it is still added to the video list because `s_20` is always added.
- The strict picture-focal-only sensitivity leaves **0** own-mistake clips and **0** counted paths (H04; the T01 and X01 counts are 0 in every sensitivity).
- On the 2 own mistakes, the rotation-error baseline accepts both (limit 68.56°: errors 34.47° and 24.27°), while the camera-path baseline accepts neither (its 1 − AUC@30 translation values are 0.6103 and 0.4744, both above 0.29). The chance agreement result is not driven by path-level chance: H04 has 72 test clips over 20 paths, observed 5 same-side double-misfit clips, null mean 1.0074, one-sided p = 0.0062; the both-outside secondary statistic is observed 5, p = 0.0188, and the reader-shuffle sensitivity gives p = 0.0086.

## Funnel: clips failing each condition independently

From `results/t10/funnel.csv` (conditions are tested independently, not sequentially):

| Set / model | Clips | Fail condition 1 (eligible and not still) | Fail condition 2 (heading follow) | Fail condition 3 (both outside, same side) | Fail condition 4 (both focal lengths) |
|---|---|---|---|---|---|
| H04 / SolarWM | 78 | 6 | 17 | 73 | 75 |
| T01 / SANA | 48 | 12 | 48 | 45 | 0 (48 not applicable) |
| T01 / SolarWM | 92 | 28 | 49 | 70 | 76 |
| X01 / SANA | 22 | 14 | 18 | 15 | 0 (22 not applicable) |
| X01 / SolarWM | 34 | 23 | 23 | 23 | 23 |

Condition 4 applies only to SolarWM; for SANA it is recorded as not applicable. Straight braking paths (`accel_brake` family) are listed separately and never counted: there are **18** such paths across the three sets in `summary.json` (2 in H04, 6 each in T01 SANA and T01 SolarWM, 2 each in X01 SANA and X01 SolarWM).

## T01 and X01, reported separately

- **T01 (faulty command).** SANA has 48 clips (36 eligible, 0 still), SolarWM has 92 clips (69 eligible, 5 still). Neither model has an own mistake: **0** own-mistake clips and **0** counted paths for both. T01's command label is `faulty command` in `clips.csv`, and its numbers do not decide the result-table row.
- **X01 (available focal only).** X01 has 22 SANA clips (8 eligible, 1 still) and 34 SolarWM clips (11 eligible, 1 still); **0** own-mistake clips and **0** counted paths in both. The saved X01 DPVO poses exist only at the 90° focal (`data/r/r_volume/poses/gen2/`; `remote/r_dpvo.py` used `fov_deg = 90`). There are no picture-focal X01 poses, and SolarWM's condition 4 cannot be checked at both focal lengths. X01 is therefore reported with what exists as an explicitly non-compliant available-focal view (`rule_compliant = false`) and is not mixed into the registered H04/T01 totals.

## Chance tests

`results/t10/chance.json` uses 5,000 path-level shuffles with seed 1; the primary statistic is clips where both methods call misfit on the same side:

| Set / model | Test clips | Paths | Observed (same side) | One-sided p (camera shuffled) | Both-outside observed | Both-outside p |
|---|---|---|---|---|---|---|
| H04 / SolarWM | 72 | 20 | 5 | 0.0062 | 5 | 0.0188 |
| T01 / SANA | 33 | 30 | 3 | 0.1420 | 3 | 0.1420 |
| T01 / SolarWM | 63 | 30 | 9 | 0.0038 | 9 | 0.0060 |
| X01 / SANA | 7 | 6 | 0 | 1.0000 | 0 | 1.0000 |
| X01 / SolarWM | 10 | 7 | 4 | 0.1226 | 4 | 0.1226 |

The reader-shuffle sensitivity for H04 gives one-sided p = 0.0086.

## Video list

`results/t10/viz_list.json` was fixed before viewing (`fixed_before_viewing = true`). It contains **3** clips, all H04 `s_20`: `main_s_20_A_flatness_g0` and `main_s_20_A_flatness_g1` as own mistakes, plus `main_s_20_A_flatness_g2` added because `s_20` is always added. No T01 or X01 clips are on the video list because none is an own mistake.

## Files and decision

- Rule: `configs/t10_own_mistakes_prereg.yaml` (committed as `64fcd47`).
- Results: `results/t10/{clips.csv, funnel.csv, paths.csv, chance.json, s20_command.json, summary.json, viz_list.json}`.
- Under the Step 1 table, “1 or 2 paths” is a lead: use `s_20` as a worked example in the draft, marked development, and say that it is one case. Go on to Step 7 with these numbers.
