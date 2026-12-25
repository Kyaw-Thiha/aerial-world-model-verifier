# T3 — Tilt from camera motion as a second method

Pre-registration `configs/t3_second_method_prereg.yaml` (committed before scoring). Code
`experiments/t3_second_method.py`, shared scoring `experiments/t3_common.py`. Results under
`results/t3/`; main T01 table `results/t01/second_method.csv`.

## Decision

**The H04 control passes, the two tilt methods disagree on T01, and no amounts can be claimed.**
On H04 the median gain is **0.889** [0.842, 1.064] for the correct arm, **−0.0004** [−0.024, 0.029]
for level, and the mirrored-roll arm has median roll gain **−0.786**. On T01 the two methods'
median gains are **0.672 vs 0.481** for SANA-WM (difference 0.190 > 0.15; Spearman −0.065 < 0.5)
and **0.619 vs 0.684** for SolarWM (difference 0.065 <= 0.15; Spearman 0.386 < 0.5): both fail
the rank-correlation bar and SANA fails the difference bar. Per the handoff, the paper therefore
drops all amounts from the claim and keeps only right against wrong tilt. Five exploratory
post hoc checks qualify how these numbers must be read (no registered verdict changed): every
designed T01 command has a one-frame ~180° yaw flip; SolarWM's near-zero accel-brake tilt clips
are still pictures; SolarWM's recovered rotation fits its own 90°/432 px camera far better than
the picture's 240 px; path-following 0/105 is weak evidence (6/105 by published AUC@30); and the
convention check's 17.9° is accumulated DPVO drift, not an axis error.

**Path following:** under R2's rule (`1 − auc30_trans <= 0.29`) none of the 105 eligible T01 clips
follows its commanded path in DPVO translation (median AUC@30-trans 0.063 SANA, 0.260 SolarWM;
max 0.377 and 0.607), so all 105 drop out and the follower-only gain cannot be computed.

**SolarWM acceleration/braking (3 paths only, registered then superseded post hoc):** the
registered scale-free speed rule passed 6/6 SolarWM clips, but the post hoc image-motion check
shows **5 of those 6 clips are essentially still pictures** (median consecutive-frame MAD
0.419, median optical flow 0.112, DPVO median translation step 0.0) and the 6th moves and tilts
(median MAD 6.49, tilt 10.18 deg, gain 1.30). **These clips do NOT show "accelerates while
level": the camera does not move.** SANA-WM's 3 clips move (median MAD 6.48, flow 0.803, DPVO
median step 0.00862) and tilt (median 9.31 deg, gain 0.689).

## Question and pre-registered rule

Does a tilt series propagated from DPVO camera rotations (no tilt reader) reproduce the reader's
tilt gain on the 160 T01 hover-start clips? The rotations are DPVO with the picture focal
(121.89 deg SolarWM and H04, 122.38 deg SANA; 240/352 px). Gravity is propagated from a level
start (`u0 = R_cb.T @ [0, 0, 1]`) with `experiments/q_common.py::propagate` and converted with
`depicted_lean_from_gravity`; gain, eligibility and the 5,000-resample path bootstrap (seed 1)
are identical to Task 1.

Limits copied unchanged from the handoff:

* **Control (H04):** median gain below 0.2 for level clips, and median roll gain below 0 for
  mirrored-roll clips. Otherwise the method is not usable and the agreement line is skipped.
* **Agreement (T01):** for each model, the two methods' median gains differ by 0.15 or less and
  clip-by-clip rank correlation is 0.5 or more.

H04 required lean is the correct path's `lean_req_w037` / `tilt_req_w037` for all three arms
(B_level and C_mirrored_roll were *commanded* level/mirrored). Only crash and partial-pose DPVO
clips are excluded; frozen-rotation flags are reported and handled by a sensitivity row.

## Setup checks

**Equality with Task 1.** Reproducing `results/t01/tilt_gain.csv` from `results/t01/depicted`
with `t3_common.score` and `t3_common.interval` matches all 140 rows and all columns exactly at
4 decimals (max absolute difference 0.0), and reproduces the Task 1 intervals (SANA both axes
0.672 [0.620, 0.812], SolarWM 0.619 [0.554, 0.681]; `results/t3/equality.json`).

**Axis convention (code check on simulated dev clips only, 200 clips in `data/n05`).** DPVO
relative rotations match gt camera-to-world `R_bw @ R_cb` relative rotations up to the
first-frame gauge with median 17.88 deg error against a wrong-transpose control's 89.13 deg; the
propagated up from the truth start has median dot 0.995 with `up_gt`, and the propagated lean
has median gain 0.864 against `lean_req` on 58 eligible excited dev clips
(`results/t3/convention_check.json`). The convention and sign are therefore right.

**Eligibility and failures.** T01: 140 scored clips (matching the Task 1 clip set), 105 eligible
(36 SANA, 69 SolarWM; 33 paths), 0 failed DPVO clips, 12 frozen-rotation flags (7 eligible).
H04: 234 clips, 72 eligible clips over 20 paths per arm; 0 crash, 0 partial, 0 frozen flags.
The Task 1 eligibility rule excludes the `accel_brake_10` and `accel_brake_12` H04 paths
(`results/t3/summary.json`, `results/t3/control.json`).

## Results

### H04 control (primary picture focal, `results/t3/control.csv`, `control.json`)

| arm | clips | paths | median gain [95% interval] | median roll gain |
| --- | --- | --- | --- | --- |
| A_flatness (correct) | 72 | 20 | 0.889 [0.842, 1.064] | 0.819 |
| B_level | 72 | 20 | −0.0004 [−0.024, 0.029] | −0.003 |
| C_mirrored_roll | 72 | 20 | 0.373 [0.173, 0.518] | −0.786 |

**Control limit: PASS.** Level median gain −0.0004 < 0.2 and mirrored-roll median roll gain
−0.786 < 0. The method separates the known arms.

### T01 agreement with the reader (primary, `results/t3/agreement.csv`, `agreement.json`)

| model | clips (paths) | reader median [95% interval] | camera-motion median [95% interval] | difference | Spearman | verdict |
| --- | --- | --- | --- | --- | --- | --- |
| SANA-WM | 36 (33) | 0.672 [0.620, 0.812] | 0.481 [0.381, 0.547] | 0.190 | −0.065 | FAIL (difference > 0.15; rank < 0.5) |
| SolarWM-5B | 69 (33) | 0.619 [0.554, 0.681] | 0.684 [0.562, 0.924] | 0.065 | 0.386 | FAIL (difference ≤ 0.15; rank < 0.5) |

**Agreement limit: FAIL for both models.** SolarWM passes the difference bar but not the rank
bar; SANA fails both. The two methods agree on the H04 contrast but not on T01 clip-by-clip
amounts.

Frozen-rotation sensitivity (`results/t3/sensitivity.csv`): excluding the 7 eligible SolarWM
frozen-flagged clips leaves 62 clips / 30 paths with median 0.764 [0.622, 0.970]; SANA is
unchanged (0 flagged, 0.481 [0.381, 0.547]). Per the pre-registration the flagged clips are not
excluded from the main result.

### SolarWM at its own default focal (sensitivity row only, 90 deg / 432 px)

SolarWM's fixed default intrinsics from Task 2 are 436.36 px horizontally and 430.98 px
vertically at 864×480; the saved 90 deg poses use 432 px, within 1 %. The primary 240 px run
stays the main result.

| analysis | SolarWM sensitivity result |
| --- | --- |
| H04 A_flatness median gain | 0.878 [0.826, 0.947] |
| H04 B_level median gain | −0.0029 [−0.0116, 0.0020] |
| H04 C_mirrored_roll median roll gain | −0.729 |
| T01 camera-motion median gain [95% interval] | 0.843 [0.775, 0.945] |
| T01 difference from reader (0.619) | 0.224 (FAIL > 0.15) |
| T01 Spearman with reader | 0.580 (PASS >= 0.5) |

The H04 control still passes at the default focal; the T01 difference still fails and the rank
correlation passes only in this sensitivity. (`results/t3/control_sensitivity.json`,
`agreement_sensitivity.json`, `sensitivity.csv`.)

### Did the clips follow the path? (`results/t3/path_following.csv`, `path_following.json`)

| model | eligible clips (paths) | following clips | dropped clips | median AUC@30-trans | max AUC@30-trans |
| --- | --- | --- | --- | --- | --- |
| SANA-WM | 36 (33) | 0 | 36 | 0.063 | 0.377 |
| SolarWM-5B | 69 (33) | 0 | 69 | 0.260 | 0.607 |

**No T01 clip passes R2's path-following rule** (`1 − auc30_trans <= 0.29`): all eligible clips
drop out, so the follower-only gain and bootstrap are undefined and no follower rescore is
reported. DPVO translation on these short hover-start paths is too noisy/scaled for the
translation direction metric. Post hoc: by the other published rule (AUC@30 = min of rotation
and translation) **6 of 105** eligible clips follow (3 SANA, 3 SolarWM); see Post hoc checks §4.

### SolarWM acceleration and braking example (`results/t3/braking.csv`, `braking.json`)

Paths `accel_brake_15`, `accel_brake_18`, `accel_brake_20`; eligible clips only.

| model | clips | speed up & brake (registered rule) | stays level (median tilt <= 5 deg) | median speed corr with commanded | median scaled path length | median tilt (deg) | median gain |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SANA-WM | 3 | 3 | 1 | +0.292 | 14.30 m | 9.31 | 0.689 |
| SolarWM-5B | 6 | 6 | 5 | −0.433 | 8.44 m | 0.134 | 0.00007 |

By the pre-registered scale-free rule all 6 SolarWM clips speed up and brake (first-5 and last-5
smoothed speeds <= 0.5 peak), and 5 of 6 stay level: SolarWM tilt ranges from 0.015 to 10.182 deg
(max is one clip, `s42 accel_brake_15`, gain 1.300), while the other five have median tilt under
0.23 deg and gains between −0.0004 and 0.002. SANA-WM clips tilt 3.03 to 9.77 deg (median 9.31)
with gains 0.502 to 0.959. The speed-profile correlation is negative for SolarWM (median −0.433
vs +0.292 SANA), so the translation timing does not match the commanded speed profile; this is a
descriptive 3-path example, not a pass/fail result. **Post hoc image motion shows the 5 SolarWM
near-zero-tilt clips are still pictures (see Post hoc checks §2), so the registered speed rule
is noise and does not show an accelerating level camera.**

## Post hoc checks

All of this section is **exploratory / post hoc**; no registered verdict or limit changed.
Sources: `results/t3/followup.json`, `results/t3/followup.csv`, code `experiments/t3_followup.py`.

### 1. Command fault: one-frame yaw flips in T01

Every designed T01 command path has a one-frame yaw flip at frame 6→7 (all **46** designed keys,
**42** base paths including scene swaps): step **176.6–180.0°** (median 179.94°), then returns
at frame 9→10 (**130.4–180.0°**), and flips again at frame 79→80 (**98.0–180.0°**). H04 paths
have no flip (22 yaw arrays, max step **7.15°**, 0 over 45°). In X01 the 6 arrays over 45° are
exactly the real UZH paths (`real_uzh_of1`/`real_uzh_of3` for SolarWM, SANA, LingBot; max step
135.09° and 147.33°); the 104 X01 yaw arrays contain no other flips. Delivered
`data/t01/<model>/<clip>/poses.npy` agrees with the table (48 non-control clips per model,
max rotation difference **2.2e-6°**, i.e. 0.0 at quoted precision), so both generators
received the same flipped command.

Cause: `experiments/t01_paths.py:292` calls `x01.attitude(pos_d, d["vel"], d["acc"])` on the
Savitzky–Golay derivatives (`line 291`), and `x01_common_paths.py:200` computes
`yaw = unwrap(arctan2(vel_y, vel_x))`; during the hover rest the true velocity is zero but the
SG stencil leaks a ~2e-6 m/s backward artifact, so `atan2` flips ~180°.

Sensitivity: gain on masked frames, full-clip eligibility, 32 designed paths (35 SANA / 67
SolarWM clips), path bootstrap 5,000 (seed 1). `cam_picture` is the primary 240/352 px poses,
`cam_90` the saved 90° poses.

| mask | model | reader | cam_picture | cam_90 |
| --- | --- | --- | --- | --- |
| all frames | SANA-WM | 0.671 [0.610, 0.803] | 0.464 [0.381, 0.555] | 0.511 [0.439, 0.579] |
| all frames | SolarWM | 0.619 [0.554, 0.686] | 0.708 [0.562, 0.942] | 0.843 [0.775, 0.945] |
| speed >= 0.2 m/s | SANA-WM | 0.710 [0.619, 0.775] | 0.469 [0.349, 0.532] | 0.490 [0.425, 0.625] |
| speed >= 0.2 m/s | SolarWM | 0.693 [0.605, 0.768] | 0.596 [0.408, 0.791] | 0.864 [0.808, 0.924] |
| frames 12–78 | SANA-WM | 0.679 [0.618, 0.808] | 0.473 [0.370, 0.531] | 0.490 [0.415, 0.589] |
| frames 12–78 | SolarWM | 0.637 [0.578, 0.740] | 0.696 [0.561, 0.961] | 0.842 [0.790, 0.921] |

Masking frames in scoring does not show how the models would behave with a clean command: the
generators were conditioned on the flipped command, so this is only a scoring sensitivity.

### 2. Image motion: the SolarWM accel-brake clips are still pictures

Real image motion was measured for all 160 T01 clip.mp4s (mean absolute consecutive-frame
difference on 160×90 grey frames, plus Farneback optical flow; still = median MAD < 1.0 and
moving-pair fraction < 0.25, `results/t3/followup.json`). Across all T01 clips: SolarWM
**8/105** are still (s42 4/55, s43 4/50; median MAD 18.22, median flow 2.64); SANA **3/55**
are still (median MAD 13.73, flow 1.93).

For the 9 `accel_brake_15/18/20` clips:

| model | clips | still | median MAD | moving-pair fraction | median flow | median DPVO step | median gain | median tilt (deg) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SANA-WM | 3 | 0 | 6.48 | 0.9125 | 0.803 | 0.00862 | 0.689 | 9.31 |
| SolarWM-5B | 6 | 5 | 0.419 | 0.1625 | 0.112 | 0.0 | 0.00007 | 0.134 |

The five near-zero-tilt SolarWM clips have median MAD 0.367–0.437, median flow 0.069–0.145,
moving-pair fraction 0.15–0.17 and DPVO total translation 0.005–0.673; they are essentially
still pictures. The sixth (`s42 accel_brake_15`) moves (MAD 6.49, flow 1.082) and tilts
(10.18°, gain 1.30). **These clips do NOT show "accelerates while level": the camera does not
move.** The registered speed rule is noise for those five clips.

### 3. Focal: SolarWM's rotation matches its own 90°/432 px camera better

T01 median rotation error against the delivered command and pitch-rate slope (camera x axis),
all delivered clips at each focal:

| model | focal | clips | median rotation error (deg) | median pitch-rate slope |
| --- | --- | --- | --- | --- |
| SANA-WM | picture (352 px) | 55 | 48.09 | 0.105 |
| SANA-WM | 90°/432 px | 55 | 43.06 | 0.197 |
| SolarWM-5B | picture (240 px) | 105 | 35.93 | 0.279 |
| SolarWM-5B | 90°/432 px | 105 | 12.70 | 0.803 |

SolarWM by tag: s42 33.53°/0.366 at picture vs 13.05°/0.813 at 90°; s43 37.08°/0.253 vs
12.15°/0.794. H04 by arm (78 clips each):

| arm | focal | median rotation error (deg) | median pitch-rate slope | published AUC@30 followers |
| --- | --- | --- | --- | --- |
| A_flatness | picture | 11.61 | 0.819 | 53 |
| A_flatness | 90° | 4.27 | 0.644 | 72 |
| B_level | picture | 9.87 | — | 52 |
| B_level | 90° | 2.13 | — | 75 |
| C_mirrored_roll | picture | 9.14 | 0.717 | 60 |
| C_mirrored_roll | 90° | 4.52 | 0.645 | 75 |

(B_level has no commanded pitch rate, so the slope is undefined.) T01 camera gain at both
focals side by side on the 32 designed paths (67 SolarWM clips): cam_picture **0.708
[0.562, 0.942]** vs cam_90 **0.843 [0.775, 0.945]** (SANA 0.464 vs 0.511; reader 0.619 SolarWM /
0.671 SANA on the same paths). This **suggests** SolarWM's video follows its own default camera
(436/431 px ≈ 90°) so the reader's 240 px prior may be wrong for its pitch; it is not tested.

### 4. Path following is weak evidence

The registered translation rule (`1 − auc30_trans <= 0.29`) gives **0/105** eligible clips. The
other rule R2 tabulated, published AUC@30 = min(rotation, translation), gives **6/105** (3 SANA
of 36; 3 SolarWM of 69; median AUC@30 0.190 SANA, 0.372 SolarWM). The 0/105 is weak evidence of
not following: distant sky/water scenes give DPVO little parallax, the commanded yaw flips at
frames 6 and 79 disturb alignment, and the hover-start has near-zero motion; DPVO translation
is noisy/scaled on these 5 s paths. Even the published rule accepts only 6 clips.

### 5. Convention check: 17.9° is accumulated drift, not a convention error

On the 200 simulated dev clips, the per-frame DPVO rotation step error is **0.319°** (median),
but the error relative to frame 0 grows from **2.91°** over the first 2 s to **22.38°** over the
last 2 s (correlation full vs late error 0.87; median clip length 16.31 s, 490 frames). The
17.9° median is therefore cumulative orientation drift over long simulated clips, not a wrong
axis or sign; the convention check's sign evidence is the up dot 0.995 and lean gain 0.864.

## Plain verdicts per limit

* **H04 control:** PASS — level and mirrored-roll arms are separated as required; the method is
  usable.
* **T01 agreement:** FAIL — SANA difference 0.190 (> 0.15) and rank −0.065 (< 0.5); SolarWM
  difference 0.065 (pass) but rank 0.386 (< 0.5). Amounts from camera motion are not substituted
  for the reader's amounts; the paper keeps right-versus-wrong tilt.
* **Path following:** registered 0/105 by `1 − auc30_trans <= 0.29` (all drop out, followers-only
  gain undefined); weak evidence post hoc — the published AUC@30 rule accepts 6/105.
* **Braking example:** the registered rule said 6/6 speed up and brake, but post hoc image
  motion shows 5/6 SolarWM clips are still pictures; **these clips do NOT show "accelerates
  while level": the camera does not move.** SANA-WM's 3 clips move and tilt (median 9.31°).

## Limits

* H04 is SolarWM-5B only; two H04 paths (`accel_brake_10`, `accel_brake_12`) fail the Task 1
  eligibility rule, leaving 20 paths / 72 clips per arm.
* T01 commands contain the one-frame yaw flip (post hoc §1); masked-frame sensitivities remove
  the flipped frames from scoring only, not from the generator's conditioning.
* DPVO translation has no metric scale and is noisy on these generated clips; the path-following
  and braking translation summaries are consequently weak, while rotation/gravity is stable.
* T01 paths are short hover-start 5 s paths, which makes relative translation AUC@30 low; the
  original X01 clips were longer and faster.
* The T01 agreement population follows `results/t01/tilt_gain.csv` (140 clips, 105 eligible, 33
  paths including `real_uzh_of3`); the held-out 100 clips were not opened.
* Frozen-rotation clips are not excluded from the main result (handoff resolution), only in the
  sensitivity row.

## Exact commands

```bash
pixi run python scripts/pull_volume.py awmv-t-results t01/poses_fov122 data/t01/poses_fov122
pixi run python scripts/pull_volume.py awmv-t-results t01/poses data/t01/poses
pixi run python scripts/pull_volume.py awmv-n-data poses/gen/fov122 data/n04/poses/gen/fov122
OMP_NUM_THREADS=4 PYTHONPATH=. pixi run python experiments/t3_second_method.py
# run after the script above, which rewrites results/t3/summary.json
OMP_NUM_THREADS=4 PYTHONPATH=. pixi run -e gpu python experiments/t3_followup.py
```

`t3_followup.py` reads the 160 cached `clip.mp4`s at `data/t01/clips/<model>/<tag>/<clip>.mp4`
(pulled read-only from `awmv-t-results` `t01/<model>/<tag>/<clip>/clip.mp4`)
and uses cv2 from the gpu pixi environment for optical flow.

Outputs: `results/t01/second_method.csv`; `results/t3/{control,control_sensitivity,agreement,agreement_sensitivity,path_following,braking}.csv`, `results/t3/*.json`
(`equality.json`, `convention_check.json`, `control.json`, `agreement.json`, `path_following.json`,
`braking.json`, `followup.json`, `summary.json`, `sensitivity.csv`, `t01_detail.csv`,
`t01_sensitivity_detail.csv`), `results/t3/followup.csv`.
