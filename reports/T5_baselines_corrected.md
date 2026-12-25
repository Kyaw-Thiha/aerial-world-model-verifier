# T5 — Why not just use rotation error? Comparing the tilt gain with existing metrics

Pre-registration `configs/t5_baselines_prereg.yaml` (written before any T5 score was computed).
Code `experiments/t5_baselines.py`, shared scoring `experiments/t3_common.py` and
`experiments/r02_pose_adherence.py::pose_metrics`. Post hoc yaw-free tilt-only check:
`experiments/t5_tilt_only.py`, `results/t5/tilt_only.csv`. Results under `results/t5/`.

## Decision

**On the H04 known-answer clips at the primary picture focal (fov122, 240 px), neither rotation
error against the command, camera-path AUC@30, nor rotation error against the attitude the path
requires separates correct from level or mirrored roll as well as our tilt gain. The claim
"existing metrics miss this" stands for both contrasts.** Rotation error against the command
gives AUROC **0.415** [0.342, 0.488] for correct vs level and **0.405** [0.344, 0.457] for
correct vs mirrored roll; camera-path AUC@30 (published `min(RRA, RTA)`) gives **0.429**
[0.356, 0.501] and **0.452** [0.399, 0.509]; rotation error against the required attitude,
the strongest pre-registered rival, gives **0.547** [0.475, 0.630] and **0.524**
[0.461, 0.595]. Our reader
gain gives **0.994** [0.981, 1.000] (both axes, level) and **0.988** [0.969, 1.000] (roll,
mirrored); camera-motion gain gives **1.000** [1.000, 1.000] and **0.997** [0.991, 1.000].
Every paired path-bootstrap difference between an existing score and the corresponding primary
gain row is negative with its 95 % interval entirely below zero (e.g. rotation error vs command
against reader gain: **−0.580** [−0.653, −0.508] level and **−0.582** [−0.650, −0.520]
mirrored).

Per the pre-registered claim rule, the two consequences do not fire on the primary rows: error
against the command does not separate as well as ours (so we do **not** drop "existing metrics
miss this"), and error against the required attitude does not separate as well as ours (so we
do **not** say that physics is all that matters and the gain is only one way to score it — raw
rotation error against the required attitude is itself not as good as the gain).

**Post hoc (not pre-registered), added after acceptance: even after removing yaw drift and the
camera's level-start offset, the required-attitude rivals still do not do as well as the
gain.** The strongest required-attitude rival is the clip-normalised offset-removed RMS lean
error from camera motion at fov90: AUROC **0.910** [0.816, 0.986] (level) and **0.921**
[0.871, 0.966] (mirrored), with the reader's normalised form at 0.757 / 0.772 and
offset-removed median lean error 0.558–0.796 / 0.621–0.731. Command-following scores miss the
defect even without yaw (best AUROC 0.312 level, 0.500 mirrored); raw error against
the REQUIRED attitude is also near chance, but once the constant offset is removed and the error
is scaled by the required tilt it separates the arms well (0.91 to 0.92 at 90 deg, 0.66 to 0.77
at 240 px). So the comparison with the required attitude matters, and so does how it is scored;
the gain is the best of the ways tried. Every paired path-bootstrap difference in the 56 post hoc rows
against both primary gain rows (112 comparisons) is negative with its 95 % interval below
zero; no paired interval includes 0 (closest upper bound −0.014). Because (ii), the required
attitude, still does not do as well as the gain by the pre-registered definition, the
conditional statement that physics is what matters and the gain is one way to score it is
**not** triggered; the claim stands.

**T01 is secondary and its accept/reject counts are mixed by the known commanded-yaw defect.**
On the 105 common eligible T01 clips (33 paths), rotation error against the command accepts and
our reader gain rejects **17** clips, and rejects while our gain accepts **23** (both accept 59,
both reject 6); using only frames 12 to 78 gives 21 / 20 / 62 / 2. The camera-path rule
`1 − auc30_trans <= 0.29` accepts **0** of 105 clips while our reader gain accepts 82 (5 / 82 /
0 / 18 on frames 12 to 78), because DPVO translation AUC on these short hover-start clips is
low. Command-following scores are distorted by the yaw flip at frames 6–10 and often 79; H04 is
clean, so the H04 verdict carries the claim.

## Question

Reviewers ask why rotation error against the commanded camera attitude, or the published
camera-path AUC@30 baseline, does not substitute for the tilt check. H04 has known answers
(correct flatness, commanded level, commanded mirrored roll), so AUROC on it can rank every
score on the same clips. T01 asks how the existing scores' accept/reject decisions compare with
our gain band.

## Setup

* **H04 population:** 234 clips (`results/n04/clips.csv`), 78 per arm; Task 1 eligibility on the
  correct path's required series leaves **72 clips per arm over 20 paths**, identical at both
  focals; 0 crash, 0 partial-pose. Only crash/partial poses would be excluded; there were none.
* **T01 population:** the cw-t3 common eligibility (reader `results/t01/tilt_gain.csv`
  eligible and in envelope, and camera-motion eligible and in envelope): **105 clips over 33
  paths** (36 SANA-WM, 69 SolarWM-5B), primary fov122.
* **Rotation error:** `pose_metrics(...).rot_med_deg` from `experiments/r02_pose_adherence.py`,
  the median relative-rotation error against frame 0 after the estimator's global rotation
  gauge is removed. Against the command uses the arm's commanded attitude: B_level zeroes
  pitch and roll, C_mirrored_roll negates roll. Against the required attitude uses the correct
  arm's attitude for all three arms. The AUROC score is `-rot_med_deg`.
* **Camera-path AUC@30:** `pose_metrics` on DPVO centres/rotations against the commanded path;
  primary variant `auc30` = AUC@30 on `min(RRA, RTA)` as in r02_pose_adherence.py, with
  `auc30_trans` (R2's like-for-like channel) and `auc30_rot` reported beside it. Higher = more
  likely correct.
* **Tilt gain:** `experiments/t3_common.py::score` for the reader (from
  `results/h04/depicted_main` on H04; `results/t01/tilt_gain.csv` on T01) and camera motion
  (`experiments/t3_second_method.py::propagated`). Direction was fixed in the pre-registration:
  both-axes gain for correct vs level, roll gain for correct vs mirrored, and `-|gain − 1|` as
  a second row; all oriented higher = more likely correct.
* **Camera-motion poses:** picture focal `data/n04/poses/gen/fov122` and
  `data/t01/poses_fov122` (primary, 240/352 px); saved 90° poses
  `data/n04/poses/gen/fov90` and `data/t01/poses` as sensitivity. T3's right-focal retracking
  is used; H04 rows are reported at both focals side by side.
* **Thresholds, from R2, none invented from H04/T01:** `1 − auc30_trans <= 0.29`
  (`reports/R2_generated_pass_fail.md`). R2 gives no numeric line for its rotation-error
  column, so R2's stated real-flight 10 % false-reject rule is applied to it:
  `rot_med_deg <= 68.56°`, the 90th percentile over the 82 real feasible clips in
  `results/r/pose_real.csv` (`results/t5/thresholds.json`).
* **Bootstrap:** unit = path, 5,000 resamples, seed 1, 95 % percentile interval; paired
  differences resample the same paths for the two scores on identical finite clip rows.
* **Disclosures before the rule:** Task 3 control medians were known (camera gain 0.889 correct,
  −0.0004 level, mirrored roll −0.786; reproduced in `results/t5/summary.json`) and reader
  AUROCs were known to be high. No score is learned or fitted on the H04 arms: the commanded
  arm attitude is the generator's input condition, not a training target, and directions and
  thresholds were fixed before scoring. A generator that ignores commands affects a and b: its
  near-level output has small rotation error against a level command and its camera positions
  can still track the commanded path.

## Results

### H04 AUROC, primary fov122 and sensitivity fov90 side by side (`results/t5/h04_auroc.csv`)

Entry = AUROC [95 % path-bootstrap interval]; higher = more likely correct. Roll-gain rows use
69 clips over 19 paths where the roll signal exists; all other rows use 72 clips over 20 paths.

| score | correct vs level fov122 | correct vs level fov90 | correct vs mirrored fov122 | correct vs mirrored fov90 |
| --- | --- | --- | --- | --- |
| a, rotation error vs command | 0.415 [0.342, 0.488] | 0.192 [0.111, 0.272] | 0.405 [0.344, 0.457] | 0.497 [0.423, 0.575] |
| b, AUC@30 `min(RRA,RTA)` | 0.429 [0.357, 0.501] | 0.238 [0.157, 0.312] | 0.452 [0.399, 0.509] | 0.474 [0.392, 0.556] |
| b, AUC@30 translation | 0.490 [0.397, 0.577] | 0.433 [0.344, 0.507] | 0.526 [0.461, 0.591] | 0.500 [0.432, 0.570] |
| b, AUC@30 rotation | 0.395 [0.323, 0.468] | 0.209 [0.121, 0.299] | 0.412 [0.342, 0.473] | 0.514 [0.444, 0.589] |
| c, rotation error vs required | 0.547 [0.475, 0.630] | 0.697 [0.586, 0.811] | 0.524 [0.461, 0.595] | 0.656 [0.578, 0.750] |
| d reader gain, both axes | **0.994** [0.981, 1.000] | 0.994 [0.981, 1.000] | 0.807 [0.718, 0.897] | 0.807 [0.718, 0.897] |
| d reader gain, roll | 0.917 [0.834, 0.986] | 0.917 [0.834, 0.986] | **0.988** [0.969, 1.000] | 0.988 [0.969, 1.000] |
| d reader `-|gain-1|` | 0.994 [0.980, 1.000] | 0.994 [0.980, 1.000] | 0.754 [0.630, 0.867] | 0.754 [0.630, 0.867] |
| d camera gain, both axes | **1.000** [1.000, 1.000] | 0.990 [0.969, 1.000] | 0.832 [0.746, 0.912] | 0.920 [0.846, 0.986] |
| d camera gain, roll | 0.964 [0.904, 1.000] | 0.999 [0.997, 1.000] | **0.997** [0.991, 1.000] | 1.000 [1.000, 1.000] |
| d camera `-|gain-1|` | 0.999 [0.995, 1.000] | 0.990 [0.969, 1.000] | 0.792 [0.664, 0.894] | 0.917 [0.839, 0.986] |

The primary focal is fov122; fov90 changes the DPVO rotation errors substantially (a drops to
0.192 on level and rises to 0.497 on mirrored), while the gain rows change little. The
conclusion is unchanged at both focals.

### Paired AUROC differences on identical clips (`results/t5/h04_paired_diffs.csv`)

Primary fov122: existing score minus d (negative = d better); d is both-axes gain for the level
contrast and roll gain for the mirrored contrast. n = 72 correct / 72 wrong over 20 paths for
gain rows, 69 / 69 over 19 paths for roll rows.

| existing score | level: vs reader gain | level: vs camera gain | mirrored: vs reader roll | mirrored: vs camera roll |
| --- | --- | --- | --- | --- |
| a, rotation error vs command | −0.580 [−0.653, −0.508] | −0.585 [−0.658, −0.512] | −0.582 [−0.650, −0.520] | −0.590 [−0.654, −0.534] |
| b, AUC@30 `min(RRA,RTA)` | −0.565 [−0.639, −0.495] | −0.571 [−0.644, −0.500] | −0.535 [−0.595, −0.475] | −0.544 [−0.600, −0.486] |
| b, AUC@30 translation | −0.504 [−0.600, −0.416] | −0.510 [−0.603, −0.423] | −0.462 [−0.531, −0.393] | −0.471 [−0.537, −0.404] |
| c, rotation error vs required | −0.447 [−0.519, −0.367] | −0.453 [−0.525, −0.370] | −0.458 [−0.518, −0.389] | −0.466 [−0.528, −0.394] |

No primary paired interval includes zero or favours the existing score at either focal
(`as_well = false` for every primary row). The one `as_well = true` row in the whole file is a
secondary fov90 comparison, rotation error vs required against reader `-|gain-1|` on mirrored
clips: −0.099 [−0.252, 0.084], which includes zero. The full table is in
`results/t5/h04_paired_diffs.csv`.

### T01 accept/reject counts, fov122 all models (`results/t5/t01_counts.csv`)

n = 105 clips over 33 paths. "Existing accepts & ours rejects" and "existing rejects & ours
accepts" use our gain band [0.5, 1.5]; ours is the reader gain in the first block and the
camera-motion gain in the second.

| existing score | window | ours | existing accepts & ours rejects | existing rejects & ours accepts | both accept | both reject |
| --- | --- | --- | --- | --- | --- | --- |
| a, rotation error vs command | all frames | reader | 17 | 23 | 59 | 6 |
| a, rotation error vs command | frames 12–78 | reader | 21 | 20 | 62 | 2 |
| b, AUC@30 translation rule | all frames | reader | 0 | 82 | 0 | 23 |
| b, AUC@30 translation rule | frames 12–78 | reader | 5 | 82 | 0 | 18 |
| c, rotation error vs required | all frames | reader | 17 | 23 | 59 | 6 |
| c, rotation error vs required | frames 12–78 | reader | 21 | 20 | 62 | 2 |
| a, rotation error vs command | all frames | camera | 33 | 20 | 43 | 9 |
| a, rotation error vs command | frames 12–78 | camera | 37 | 17 | 46 | 5 |
| b, AUC@30 translation rule | all frames | camera | 0 | 63 | 0 | 42 |
| b, AUC@30 translation rule | frames 12–78 | camera | 5 | 63 | 0 | 37 |
| c, rotation error vs required | all frames | camera | 33 | 20 | 43 | 9 |
| c, rotation error vs required | frames 12–78 | camera | 37 | 17 | 46 | 5 |

Scores a and c are identical on T01 because the clips were commanded the correct path. By
model (reader, all frames): SANA-WM (36 clips, 33 paths) a/c = 1 / 13 / 20 / 2, b = 0 / 33 / 0
/ 3; SolarWM-5B (69 clips, 33 paths) a/c = 16 / 10 / 39 / 4, b = 0 / 49 / 0 / 20. At fov90 the
all-model reader a/c counts are 20 / 13 / 69 / 3 and b is 0 / 82 / 0 / 23; all rows are in
`results/t5/t01_counts.csv`.

**Why T01 is secondary.** All designed T01 paths have a faulty commanded yaw: a one-frame
~180° flip at frames 6–10 and often 79. Command-following scores are distorted there; H04 is
clean. The frames 12–78 rows show the effect (rotation-error counts move from 17 / 23 to
21 / 20 with the reader). We report T01 as a count comparison, not a pass/fail claim.

## Post hoc: tilt-only error

Added after T5 was accepted, at the coordinator's request; **not pre-registered** and labelled
post hoc. T5's pre-registered rotation error includes yaw drift, which makes the
required-attitude rival easier to beat. The first post hoc round added the yaw-free
gravity-angle median: per-frame angle between the shown and target world-up direction in the
camera frame, per clip median over frames in degrees, scored as minus that median. The second
round adds two lean-space rivals that remove the camera's level-start constant offset by
centering the shown and target lean per axis, as the gain does
(`d = (shown - mean shown) - (target - mean target)`):

1. offset-removed median lean error: per clip median of `degrees(norm(d))`, score minus that
   median;
2. offset-removed RMS lean error divided by the RMS spread of the REQUIRED lean:
   `sqrt(sum(d^2) / sum(required_centered^2))`, score minus that ratio (clip normalised).

Targets are (i) the commanded attitude (A path attitude, B-level zero pitch/roll,
C-mirrored-roll negated roll) and (ii) the required attitude. For the gravity-angle median,
required is the correct arm's path attitude (as in T5 score c), unchanged from the first
round. For the two lean metrics, the required target is the same required lean series the
gain scores (`lean_req_w037`), and the commanded target is the commanded-attitude lean for
that arm; the normalised denominator is the RMS spread of the required lean on the same
finite frames. Sources are the reader (`gravity_up_cam` / depicted lean) and camera motion
(`propagate` / propagated lean) at fov122 and fov90. Same H04 clips and eligibility as T5
(72 clips per arm over 20 paths; roll-gain paired comparisons 69 clips over 19 paths, because
roll gain is undefined on some clips), same path-cluster bootstrap (5,000 resamples, seed 1),
and paired differences against the primary gain rows at the same focal (both-axes gain for
level, roll gain for mirrored). Script `experiments/t5_tilt_only.py`, results
`results/t5/tilt_only.csv`.

### Gravity-angle median rows (first post hoc round, unchanged)

| target | source | level fov122 | level fov90 | mirrored fov122 | mirrored fov90 |
| --- | --- | --- | --- | --- | --- |
| commanded (i) | reader raw | 0.312 [0.200, 0.428] | 0.312 [0.200, 0.428] | 0.450 [0.368, 0.540] | 0.450 [0.368, 0.540] |
| commanded (i) | reader offset | 0.205 [0.123, 0.276] | 0.205 [0.123, 0.276] | 0.471 [0.393, 0.549] | 0.471 [0.393, 0.549] |
| commanded (i) | camera | 0.128 [0.043, 0.240] | 0.000 [0.000, 0.000] | 0.370 [0.289, 0.456] | 0.384 [0.303, 0.455] |
| required (ii) | reader raw | 0.463 [0.386, 0.552] | 0.463 [0.386, 0.552] | 0.563 [0.492, 0.650] | 0.563 [0.492, 0.650] |
| required (ii) | reader offset | 0.694 [0.601, 0.797] | 0.694 [0.601, 0.797] | 0.677 [0.585, 0.783] | 0.677 [0.585, 0.783] |
| required (ii) | camera | 0.459 [0.356, 0.569] | 0.344 [0.225, 0.459] | 0.581 [0.492, 0.669] | 0.614 [0.517, 0.708] |

### Offset-removed lean metrics (second post hoc round, new)

| metric | target | source | level fov122 | level fov90 | mirrored fov122 | mirrored fov90 |
| --- | --- | --- | --- | --- | --- | --- |
| offset-removed median | commanded (i) | reader | 0.193 [0.111, 0.265] | 0.193 [0.111, 0.265] | 0.495 [0.413, 0.576] | 0.495 [0.413, 0.576] |
| offset-removed RMS norm | commanded (i) | reader | 0.232 [0.142, 0.327] | 0.232 [0.142, 0.327] | 0.476 [0.395, 0.551] | 0.476 [0.395, 0.551] |
| offset-removed median | commanded (i) | camera | 0.163 [0.083, 0.260] | 0.036 [0.007, 0.076] | 0.372 [0.311, 0.436] | 0.500 [0.427, 0.569] |
| offset-removed RMS norm | commanded (i) | camera | 0.107 [0.047, 0.184] | 0.040 [0.004, 0.091] | 0.351 [0.280, 0.419] | 0.472 [0.396, 0.544] |
| offset-removed median | required (ii) | reader | 0.721 [0.622, 0.826] | 0.721 [0.622, 0.826] | 0.707 [0.616, 0.811] | 0.707 [0.616, 0.811] |
| offset-removed RMS norm | required (ii) | reader | 0.757 [0.646, 0.867] | 0.757 [0.646, 0.867] | 0.772 [0.682, 0.866] | 0.772 [0.682, 0.866] |
| offset-removed median | required (ii) | camera | 0.558 [0.457, 0.665] | 0.796 [0.694, 0.889] | 0.621 [0.546, 0.696] | 0.731 [0.657, 0.816] |
| offset-removed RMS norm | required (ii) | camera | 0.657 [0.560, 0.757] | 0.910 [0.816, 0.986] | 0.741 [0.661, 0.818] | 0.921 [0.871, 0.966] |

These reproduce the coordinator's quick camera numbers against the required attitude:
offset removed fov122 0.558/0.621, fov90 0.796/0.731; normalised fov122 0.657/0.741, fov90
0.910/0.921 (level/mirrored). Reader rows are the same at both focals.

### Paired differences against the primary gain rows

Every one of the 56 rows in `results/t5/tilt_only.csv` has a paired path-bootstrap difference
against both primary gain rows at the same focal (112 differences); all are negative with
95 % intervals below zero, and `as_well = false` for every comparison. **No paired interval
includes 0**: the closest upper bound is −0.014 (the required-attitude normalised fov90
camera rival against either gain row). Required-attitude paired differences (tilt-only minus
primary gain row; negative favours the gain):

| metric | source | focal | level vs reader gain | level vs camera gain | mirrored vs reader roll | mirrored vs camera roll |
| --- | --- | --- | --- | --- | --- | --- |
| offset-removed median | reader | fov122 | −0.274 [−0.368, −0.171] | −0.279 [−0.378, −0.174] | −0.269 [−0.365, −0.169] | −0.277 [−0.374, −0.175] |
| offset-removed median | reader | fov90 | −0.274 [−0.368, −0.171] | −0.269 [−0.363, −0.168] | −0.269 [−0.365, −0.169] | −0.280 [−0.376, −0.177] |
| offset-removed median | camera | fov122 | −0.437 [−0.536, −0.333] | −0.442 [−0.543, −0.335] | −0.359 [−0.433, −0.280] | −0.367 [−0.441, −0.288] |
| offset-removed median | camera | fov90 | −0.198 [−0.298, −0.110] | −0.194 [−0.289, −0.110] | −0.257 [−0.339, −0.164] | −0.269 [−0.346, −0.180] |
| offset-removed RMS norm | reader | fov122 | −0.237 [−0.343, −0.132] | −0.243 [−0.354, −0.133] | −0.219 [−0.311, −0.129] | −0.227 [−0.322, −0.133] |
| offset-removed RMS norm | reader | fov90 | −0.237 [−0.343, −0.132] | −0.233 [−0.338, −0.130] | −0.219 [−0.311, −0.129] | −0.230 [−0.327, −0.134] |
| offset-removed RMS norm | camera | fov122 | −0.337 [−0.430, −0.241] | −0.343 [−0.440, −0.243] | −0.232 [−0.304, −0.162] | −0.240 [−0.318, −0.168] |
| offset-removed RMS norm | camera | fov90 | −0.084 [−0.171, −0.014] | −0.080 [−0.160, −0.014] | −0.063 [−0.112, −0.015] | −0.074 [−0.124, −0.027] |

Commanded-attitude paired differences for both lean metrics are all negative with intervals
below zero as well; the full set is in `results/t5/tilt_only.csv`.

**Post hoc conclusion.** Command-following scores miss the defect even without yaw: across
every metric, source and focal the best command-following AUROC is 0.312 on the level contrast
(below chance) and 0.500 on mirrored (chance). Comparing with the REQUIRED attitude is what
gives most of the separation, up to 0.910 [0.816, 0.986] on level and 0.921 [0.871, 0.966]
on mirrored for the clip-normalised camera offset-removed RMS lean error at fov90. The gain
is the best of the ways tried: every paired interval against both primary gain rows lies
below zero and no paired interval includes 0 (closest upper bound −0.014). Because the
strongest required-attitude rival is still below the gain by the pre-registered definition
(`as_well = false` on every paired comparison), we do not switch the claim to "physics is
what matters and the gain is one way to score it".

## Plain verdicts against the pre-registered claim rule

* **Error against the command separates as well as ours? No.** Primary H04: a vs reader/d_cam
  differences −0.580 [−0.653, −0.508] and −0.585 [−0.658, −0.512] (level), −0.582 [−0.650,
  −0.520] and −0.590 [−0.654, −0.534] (mirrored). All intervals exclude 0 and favour the gain.
  Keep "existing metrics miss this".
* **Error against the required attitude does as well? No on the primary rows.** The strongest
  pre-registered rival reaches AUROC 0.547 and 0.524 against 0.994 and 0.988 for the reader
  gain, and the paired intervals are −0.447 [−0.519, −0.367] to −0.466 [−0.528, −0.394]; both
  exclude 0 and favour the gain. The post hoc yaw-free and offset-removed lean checks above
  also fail the "as well" test: their strongest required-attitude form reaches 0.910 and 0.921
  (clip-normalised camera lean error at fov90), with every paired difference in all 56 rows
  below zero (112 comparisons, no interval includes 0). We do not say physics is what matters
  and the gain is only one way to score it, because even the strongest required-attitude rival
  is not as good as the gain by the pre-registered definition.
* **Post hoc tilt-only error, command following (i):** it also does not separate as well as
  the gain (all paired intervals below zero); across all metrics, sources and focals the best
  command-following AUROC is 0.312 on the level contrast and 0.500 on mirrored.
* **Sensitivity focal fov90:** primary rows still fail the "as well" test in the same direction;
  one secondary comparison (rotation error vs required against reader `-|gain-1|` on mirrored
  clips) includes 0, as noted above.
* **What a generator that ignores commands does:** H04's B_level and C_mirrored_roll arms were
  commanded level/mirrored attitudes. A generator ignoring the command can look good on a and
  b for B_level (small rotation error against a level command, positions close to the commanded
  path) while being wrong for the physics-required attitude; this is why command following
  is the wrong target and why the gain is not a command-following score. No score is learned
  on the H04 arms.

## Limits

* H04 is SolarWM-5B only (234 clips, 72 eligible per arm over 20 paths); intervals are
  path-bootstrap and descriptive beyond this generator.
* T01 is secondary: the commanded-yaw defect at frames 6–10/79 distorts command-following
  scores, and the T01 population is the 105 clips common to reader and camera-motion
  eligibility, not the full delivered T01 set.
* Existing thresholds come from R2's report (`1 − auc30_trans <= 0.29`); R2 has no numeric
  rotation-error line, so the rotation-error threshold applies R2's stated real-flight 10 %
  false-reject rule to its `rot_med_deg` column (68.56°, 82 real feasible clips). It is not
  tuned on H04 or T01.
* Only crash or partial-pose DPVO clips are excluded; frozen-rotation flags are not excluded.
  No held-out simulated clip was opened.
* Camera-motion rows use Task 3's right-focal retracking (fov122 primary; fov90 sensitivity);
  reader rows are the existing depicted rows. The camera-motion gain matches
  `results/t01/second_method.csv` to 4.9e-05 max absolute difference over 105 checked clips
  (`results/t5/summary.json`).

## Exact commands and outputs

```bash
OMP_NUM_THREADS=4 PYTHONPATH=. pixi run python experiments/t5_baselines.py
```

Outputs: `results/t5/h04_scores_fov122.csv`, `results/t5/h04_scores_fov90.csv`,
`results/t5/h04_auroc.csv`, `results/t5/h04_paired_diffs.csv`, `results/t5/t01_scores.csv`,
`results/t5/t01_counts.csv`, `results/t5/thresholds.json`, `results/t5/summary.json`.
