# T14 own path: did the generated flights fly the commanded path?

Rule: `configs/t14_own_path_rule.yaml`, with amendments 1 and 2. The first run is kept in
`results/t14/own_path/run1/` and the standard-deviation readability run in
`results/t14/own_path/run2_std/`. The final run is in `results/t14/own_path/`.
All numbers use development clips only: testA (seed 42, SolarWM and SANA-WM), testA43
(seed 43, SolarWM) and the 3 new SolarWM seed 44 clips for s7, m1 and s2.

## Summary

| Suspect path | Clips looked at | Outcome | Reason |
|---|---|---|---|
| s7 | SolarWM seeds 42, 43, 44 and SANA-WM seed 42 | **nearly still** for seeds 43 and 44; seed 42 flies and tilt agrees | Seeds 43 and 44 have median frame difference 0.709 and 0.743 (below 1.0), optical flow median 0.067 and 0.077 and almost no expansion. The heading follows (0.0 and 0.1 degrees) but the picture hardly moves while a braking flight is commanded. |
| m1 | SolarWM seeds 42, 43, 44 and SANA-WM seed 42 | **unsure** | Heading follows (3.7 to 7.3 degrees). Picture moves strongly (median frame difference 7.35 to 8.48, flow 2.24 to 3.15). DPVO own path is not readable (body travel angle -79 degrees). Reader and camera gains are not both outside their limits on the same side. The turn is checked by heading but the speed is not, and expansion cannot exclude a speed 25 to 35 percent above the command. |
| s2 | SolarWM seeds 42, 43, 44 and SANA-WM seed 42 | **unsure** for SolarWM; **path not followed** for SANA-WM seed 42 | SolarWM heading follows (1.3 to 1.5 degrees) and the picture moves strongly. Reader and camera gains are not both outside their limits on the same side. Seed 43 own path is readable (body angle 11.0 degrees, spread 12.0) but its own-path gain 0.036 disagrees with the command gain 1.371. Speed is not checked by the turn rule and expansion cannot exclude 25 to 35 percent higher speed. SANA-WM seed 42 has heading error 17.8 degrees, above 15, so path not followed. |

Counted paths, not clips: s7 is nearly still (1 path), m1 is unsure (1 path), s2 is
unsure for SolarWM and path not followed for SANA-WM seed 42 (2 model paths). No suspect
path is called a mistake by the model.

One other correct night 3 clip is called a mistake by the model: SANA-WM g1 seed 42.
Its heading error is 11.9 degrees, below the 15 degree limit, the picture moves
(median difference 7.78, flow 0.86), and both readings are
wrong on the same side: reader gain 0.347 and camera gain -0.289, below their limits
0.744 and 0.511. This is exploratory and no path-level claim is made from one clip.

## 1. Rule, amendments and limits

The rule was committed before any governed number. Limits are the 5th and 95th percentile
of the correct night 3 clips of testA and testA43 on other paths (leave one path out).
The frozen S3 limits are 0.550 to 1.071 (m 0.810, w 0.260). The step 4 limits from
`results/t14/check/choice.json` are centre 0.932 for SolarWM and 0.786 for SANA-WM with
width 0.480; they are reported beside the frozen limits.

Amendment 1 was written after the first run was seen. It found that DPVO travel direction
is not usable on turning generated clips: the body-frame travel angle is about plus or
minus 80 degrees from the nose while the heading follows. It added the body-frame travel
angle as a validity test, with median under 20 degrees and spread under 20 degrees, and
replaced the path outcome by heading error over 15 degrees or the chosen still rule.

Amendment 2 changed only the spread definition, after the amended run showed that the
population standard deviation was dominated by a few frames at the speed floor. Spread is
now the median absolute deviation around the median. The thresholds stay 20 and 20 degrees.
This readability test is exploratory.

## 2. DPVO path readability and direction

| Run | Own path readable, correct clips | Note |
|---|---|---|
| First run before amendment (limits on DPVO direction and speed) | all computed | 45 of 57 correct clips path flown, 8 path not followed, 4 nearly still; own-path gain near 0 on almost every clip |
| Amendment 1, population standard deviation spread | 3 of 57 | Only g7 seed 43, m7 seed 43 and m2 seed 42; std 38 to 80 degrees on turning clips and on g7 seed 42 |
| Amendment 2, median absolute deviation spread (final) | 10 of 57 | Straight braking clips g7 (3 of 3), m7 (3 of 3), s7 seed 42 (1 of 3), plus m2 seed 42, s2 seed 43 and s5 seed 43 |

Example body-frame travel angles (median, spread in degrees) on SolarWM seed 42:
g1 -72.7, 11.7; g2 82.1, 3.4; m1 -79.9, 6.7; s1 81.4, 7.8; g7 1.1, 6.2; m7 17.2, 19.3;
s7 9.5, 13.5. These agree with the coordinator's observation of about plus or minus 85
degrees on turning paths and near 0 on straight braking paths.

Even on the 10 readable clips the own-path S3 gain is near 0: values range from -0.037 to
0.114, while the command S3 gain is 0.92 to 1.37. So the own-path required lean from DPVO
positions is not usable either, and the command-versus-own-path comparison is only
reported, not used for the final verdict.

## 3. Clips left out for heading error

All 15 non-correct clips of testA and testA43 were left out by heading error above 15
degrees; none was still under the night 3 rule. Under the amended path outcome all are
path not followed, except testA43 SolarWM s6 which is nearly still by the chosen still
rule.

| Job | Model | Path | Heading error (deg, share of required tilt) | Path outcome |
|---|---|---|---|---|
| testA | solarwm | m5 | 38.3 (245% of 15.6) | path not followed |
| testA | solarwm | s6 | 29.7 (111% of 26.8) | path not followed |
| testA | sana | g3 | 17.4 (260% of 6.7) | path not followed |
| testA | sana | m2 | 17.5 (148% of 11.9) | path not followed |
| testA | sana | m4 | 35.8 (249% of 14.4) | path not followed |
| testA | sana | m6 | 17.0 (101% of 16.9) | path not followed |
| testA | sana | m8 | 46.9 (242% of 19.4) | path not followed |
| testA | sana | s1 | 52.6 (255% of 20.6) | path not followed |
| testA | sana | s2 | 17.8 (82% of 21.8) | path not followed |
| testA | sana | s4 | 31.2 (128% of 24.4) | path not followed |
| testA | sana | s6 | 16.9 (63% of 26.8) | path not followed |
| testA | sana | s8 | 31.7 (108% of 29.4) | path not followed |
| testA43 | solarwm | g3 | 20.1 (301% of 6.7) | path not followed |
| testA43 | solarwm | s6 | 17.1 (64% of 26.8) | nearly still (median frame difference below 1.0) |
| testA43 | solarwm | s8 | 24.2 (83% of 29.4) | path not followed |

## 4. Tilt judgements and suspect details

Command readings come from the untouched clip reader (for testA43 the zero_0 reading, which
is the same frames; orig reading is absent). The own-path gain uses the recovered DPVO
required lean with speed scale equal to commanded average speed, and is shown only when the
own path is readable. Wrong means outside 0.550 to 1.071.

| Path | Model | Job | Heading err (deg, share) | Body angle med/spread (deg) | Own path readable | S3 command | Reader command | Camera command | S3 own path | Two readings side | Path outcome | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| g7 | solarwm | testA | 0.0 (1%) | 1.1 / 6.2 | yes | 0.981 | 0.970 | 0.982 | -0.005 | none | path flown | tilt agrees |
| m7 | solarwm | testA | 0.4 (2%) | 17.2 / 19.3 | yes | 1.168 | 1.124 | 1.210 | 0.069 | none | path flown | tilt agrees |
| m1 | solarwm | testA | 3.7 (35%) | -79.9 / 6.7 | no | 1.339 | 1.375 | 1.210 | not readable | none | path flown | unsure |
| s2 | solarwm | testA | 1.4 (6%) | 27.2 / 32.0 | no | 1.218 | 1.208 | 1.191 | not readable | none | path flown | unsure |
| s7 | solarwm | testA | 0.9 (3%) | 9.5 / 13.5 | yes | 1.043 | 1.039 | 1.060 | -0.029 | none | path flown | tilt agrees |
| g7 | sana | testA | 0.1 (1%) | 0.2 / 14.8 | yes | 0.957 | 0.927 | 1.021 | 0.044 | none | path flown | unsure |
| m7 | sana | testA | 0.3 (2%) | -2.6 / 9.2 | yes | 0.934 | 0.906 | 1.008 | 0.072 | none | path flown | tilt agrees |
| m1 | sana | testA | 4.5 (42%) | 27.1 / 41.9 | no | 0.856 | 0.827 | 1.036 | not readable | none | path flown | unsure |
| s2 | sana | testA | 17.8 (82%) | 10.8 / 56.3 | no | 0.817 | 0.940 | 0.587 | not readable | none | path not followed | path not followed |
| s7 | sana | testA | 3.2 (11%) | -6.3 / 35.3 | no | 0.846 | 0.944 | 0.713 | not readable | none | path flown | unsure |
| g7 | solarwm | testA43 | 0.0 (0%) | 0.6 / 5.2 | yes | 0.962 | 0.928 | 0.987 | 0.114 | none | path flown | tilt agrees |
| m7 | solarwm | testA43 | 0.4 (2%) | 5.6 / 10.1 | yes | 1.037 | 0.947 | 1.115 | -0.037 | none | path flown | tilt agrees |
| m1 | solarwm | testA43 | 4.6 (43%) | -79.3 / 12.8 | no | 1.293 | 1.356 | 1.161 | not readable | none | path flown | unsure |
| s2 | solarwm | testA43 | 1.3 (6%) | 11.0 / 12.0 | yes | 1.371 | 1.393 | 1.257 | 0.036 | none | path flown | unsure |
| s7 | solarwm | testA43 | 0.0 (0%) | -44.3 / 2.0 | no | -0.023 | -0.023 | -0.022 | not readable | low | nearly still | nearly still |
| s7 | solarwm | seed 44 | 0.1 (1%) | -25.0 / 10.7 | no | -0.001 | 0.006 | -0.001 | not readable | low | nearly still | nearly still |
| m1 | solarwm | seed 44 | 7.3 (69%) | -79.1 / 11.9 | no | 1.452 | 1.434 | 1.531 | not readable | none | path flown | unsure |
| s2 | solarwm | seed 44 | 1.5 (7%) | 6.6 / 23.1 | no | 1.213 | 1.188 | 1.239 | not readable | none | path flown | unsure |

Two-reading limits for SolarWM on m1 and s2 (other paths): reader 0.621 to 1.443, camera
0.755 to 1.412. For m1 seed 44 the camera gain 1.531 is high, but reader 1.434 is inside,
so the two readings do not agree. For all m1 and s2 seeds where the command S3 gain is
high, at least one reading stays inside its limit or the two readings do not sit on the
same side.

## 5. Picture motion, optical flow and expansion

Median over pair frame difference (MAD), moving pair fraction (MAD at least 1.0), Farneback
flow median, share of commanded moving pairs seen, expansion median over commanded moving
pairs, and correlation of expansion with command speed. Expansion is the median change in
distance from image center of tracked corners between consecutive frames.

| Path | Model | Job | MAD median | Moving fraction | Flow median | Motion seen share | Expansion median | Expansion corr with speed |
|---|---|---|---|---|---|---|---|---|
| g7 | solarwm | testA | 14.397 | 0.900 | 0.566 | 0.981 | 0.0024 | 0.76 |
| m7 | solarwm | testA | 15.486 | 0.900 | 1.207 | 1.000 | 0.0049 | -0.24 |
| m1 | solarwm | testA | 8.358 | 0.912 | 2.973 | 1.000 | 0.0844 | 0.43 |
| s2 | solarwm | testA | 24.400 | 0.938 | 2.279 | 1.000 | 0.0338 | -0.20 |
| s7 | solarwm | testA | 12.471 | 0.900 | 1.772 | 0.984 | 0.0047 | -0.01 |
| g7 | sana | testA | 8.423 | 0.912 | 0.374 | 0.981 | 0.0029 | 0.65 |
| m7 | sana | testA | 10.574 | 0.963 | 0.875 | 1.000 | 0.0078 | 0.37 |
| m1 | sana | testA | 7.671 | 0.963 | 3.153 | 1.000 | -0.0140 | 0.01 |
| s2 | sana | testA | 23.375 | 0.988 | 2.913 | 1.000 | -0.0163 | 0.16 |
| s7 | sana | testA | 10.085 | 0.963 | 1.546 | 1.000 | 0.0033 | 0.49 |
| m7 | solarwm | testA43 | 17.588 | 0.912 | 1.321 | 1.000 | 0.0025 | -0.60 |
| m1 | solarwm | testA43 | 7.352 | 0.887 | 2.235 | 1.000 | 0.0098 | 0.73 |
| s2 | solarwm | testA43 | 24.514 | 0.925 | 2.273 | 1.000 | 0.0425 | -0.37 |
| s7 | solarwm | testA43 | 0.709 | 0.250 | 0.067 | 0.311 | 0.0000 | -0.23 |
| s7 | solarwm | seed 44 | 0.743 | 0.400 | 0.077 | 0.410 | 0.0006 | 0.49 |
| m1 | solarwm | seed 44 | 8.483 | 0.900 | 2.780 | 1.000 | 0.0271 | 0.74 |
| s2 | solarwm | seed 44 | 23.958 | 0.912 | 2.513 | 1.000 | 0.0503 | 0.08 |

For s7 seed 43 and seed 44 the motion seen share is 0.311 and 0.410, flow median is 0.067
and 0.077, and expansion median is 0.0000 and 0.0006. Seed 42 has motion seen share 0.984,
flow median 1.772 and expansion median 0.0047. The near-still clips are 10 to 25 times
smaller in flow and expansion than seed 42 and the braking comparison clips m7 and g7.

Frame strips were extracted to scratch for s7 (SolarWM seeds 42, 43, 44; SANA-WM seed 42),
m1 (SolarWM seeds 42, 43), s2 (SolarWM seed 43), m7 and g7, and looked at. The seed 42 s7
strip changes view across frames (fields shift and the horizon moves). The seed 43 and 44
s7 strips show almost the same picture in all 11 sampled frames, with only a small drift
and cloud change. m1 and s2 strips show large turns and large view change. m7 and g7 strips
show steady motion. The motion numbers agree with what the strips show.

### s7 seed 43 provenance

All checks pass. The clip file sha256 is
5c121c3db650398e692afc018b5d643cb64efb0919f3537cbb6895d79c3a3885 (seed 42 clip differs:
1da8b598091ecf173550d6e8b2879f915d27fe0c61cbf641e7c16c1696e0d84f). The input picture
sha256 is 8e37804fb892ba9d30b0377630a3f8607329bf33be26b42b402b5fdf5e96b1b5, equal to
`data/t13/pictures/final/p08_solarwm.png`. The meta says path s7, picture p08, model
solarwm, peak 28.140 degrees, equal to the path tilt peak. The testA43 job lean_req equals
`results/t13/paths.npz` s7 lean_req. The first clip frame matches the input picture with
correlation 0.9992 and mean absolute difference 2.75.

## 6. Better still rule and the night 3 recount

The selection rule chose C2: still when median frame difference (all pairs) is below 1.0.
It was the candidate that flags s7 seed 43 with the fewest night 3 correct clips.

| Candidate | Rule | Flagged correct clips of 57 | s7 seed 43 flagged | Chosen |
|---|---|---|---|---|
| C1 | today: MAD median below 1.0 and moving pair fraction below 0.25 | 0 | no | no |
| C3 | moving pair fraction below 0.25 | 0 | no | no |
| C2 | MAD median below 1.0 | 1 | yes | yes |
| C4 | motion seen share below leave-one-path-out 5th percentile | 4 | yes | no |

C4 flags testA SolarWM m8, testA43 SolarWM s3, s4 and s7. C2 flags only testA43 SolarWM
s7. C2 also flags s7 seed 44 (MAD median 0.743) and no other correct clip.

Night 3 recount under C2, no night 3 file changed. Only SolarWM s7 seed 43 changes.

| Quantity | Before | After C2 |
|---|---|---|
| testA eligible / correct | 48 / 36 | 48 / 36 (unchanged) |
| testA43 eligible / correct | 24 / 21 | 23 / 20 |
| Together eligible / correct | 72 / 57 | 71 / 56 |
| Wrongly rejected at 0 deg, testA / testA43 / together | 6 / 8 / 14 of 57 | 6 / 7 / 13 of 56 |
| Caught at 1 deg, together | 15 of 57 | 14 of 56 |
| Caught at 2 deg, together | 19 of 57 | 18 of 56 |
| Caught at 3 deg, together | 30 of 57 | 29 of 56 |
| Caught at 5 deg, together | 37 of 57 | 36 of 56 |
| Caught at 7.5 deg, together | 38 of 53 | 37 of 52 |
| Caught at 10 deg, together | 40 of 47 | 39 of 46 |
| Wrongly rejected at 0 deg, steep group | 4 of 16 | 3 of 15 |

s7 seed 43 was wrongly rejected at 0 degrees and caught at every error size, so every
seed 43 rate drops by one clip. Night 3 testA (seed 42) does not change at all.

## 7. Seed 44 clips

The 3 SolarWM seed 44 clips were read at orig and zero_0 and included. All 3 are correct by
night 3 rules. s7 is nearly still (MAD median 0.743, path outcome nearly still, verdict
nearly still). m1 and s2 are unsure for the same reasons as their seed 42 and seed 43
clips. No other seed 44 path was run.

## 8. Outputs and limits

- `results/t14/own_path/clips.csv`: 75 rows (48 testA, 24 testA43, 3 seed 44), one row per
  clip with both tilt judgements, path outcome and verdict.
- `results/t14/own_path/paths.csv`, `still_rules.csv`, `limits.json`, `suspects.json`,
  `summary.json`.
- `results/t14/own_path/run1/` and `results/t14/own_path/run2_std/`: earlier runs.
- `data/t14/jobs/own_seed44_read.json`, `own_seed44_motion.json`,
  `own_seed44_orig_motion.json`: seed 44 job lists.

The main limit is that a radial expansion has no depth scale, so it cannot give speed in
metres per second. That is why m1 and s2 on turning paths stay unsure, as stated plainly.
The DPVO travel direction is not usable on turning clips, so the own-path S3 judgement is
only reported where the readability test passes (10 of 57 correct clips) and is not used
for the verdict.
