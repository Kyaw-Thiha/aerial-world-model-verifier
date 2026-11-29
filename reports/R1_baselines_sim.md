# R1 — Baselines against Check A on the development populations

Track R, 2026-11-29. Branch `track-r-baselines` (from `track-x-final-pipeline` `42a0b9e`).
Pre-registration `configs/r01_baselines_prereg.yaml` (sha256 `dc791e68…`, commit `8a79aa3`)
**before any baseline was scored**, plus amendment 1 (TII edited-clip detection is not computable
with the cached estimator; the edited-video population is UZH) written before any detection rate
was known. Results `results/r/`; code `experiments/r01_checka.py`, `r02_pose_adherence.py`,
`r03_quality.py`, `r04_tables.py`, `remote/r_dpvo.py`, `remote/r_quality.py`.

## Decision

The published trajectory-adherence metric is blind to an attitude defect **by construction, not
by estimator error**: with a perfect pose estimate a 12 deg tilt defect moves AUC@30 from 1.000
to 0.9985 (a 0.0015 separation) because the metric takes min(rotation accuracy, translation
accuracy) and the position is unchanged, while the same defect sits at 5.9 deg in the rotation
channel alone. Where Check A is defined (38 of 200 simulated clips) it detects 4/5 tilt removals
and 5/5 mirrored rolls at 0/80 feasible false-rejects, against 2/5 and 1/5 for the translation
baseline, 1/5 and 1/5 for the published AUC aggregation, and 5/5 and 1/5 for MUSIQ — and on real
TII development flights it detects 66/82 removals and 64/82 mirrors at 6/82 feasible
false-rejects. Visual quality is the one baseline that is not blind to tilt removal (MUSIQ
13/27), but it misses the pre-registered criterion S1 and it is not a verifier: it flags 10/80
feasible clips, it responds to how much the rendered view changed rather than to the tilt
relation (8/33 scale edits, 3/20 partial-interval clips), and on the generated set it rejects
9/10 SANA and 9/11 SolarWM clips purely on appearance.

## Question

Why not use an existing camera-pose-adherence metric or a visual-quality metric instead of the
tilt check? Where do those metrics succeed and where do they miss what Check A catches?

## Setup

### Populations

* **Simulated development**: the 200 Track-I development clips (80 feasible, 27 tilt-removed,
  27 mirrored-roll, 33 scale-edited, 20 partial-interval, 13 thrust-limit path-side). Three
  scene families, mounts 0/15/30/45 deg; **no held-out clip** (`field_settlement`,
  `coastal_cliff`) was read.
* **Real development**: the six TII development flights (01a, 04a, 13a, 01p, 07p, 16p), 82
  feasible windows and 82 windows per edit condition. The held-out flights 13p and 07a were
  never opened.
* **Real edited video (B1 only)**: the 63 UZH `outdoor_forward_1/3/5` clips (3 sequences × 3
  clips × 7 conditions), whose edited renders and cached DPVO poses both exist.

### Check A's arms (read from the frozen files, never refitted)

* `A_reader` — the reader-based frozen verdict that G06 scored on development and G07 once on
  held-out: coherence tier `1 − min(r_x, r_y)` over 12-frame windows (hop 4), BH within the clip
  at q = 0.10 (`configs/coherence_frozen.yaml`, `configs/g06_eval_frozen.yaml`). Verified to
  reproduce g07's `a2_bh_coh12_q10` on all 200 development clips with **0 per-clip differences**
  in flag or testability. This arm *is* baseline B2 (the pre-propagation reader verdict).
* `A_prop_anchor` — the deployed rule of `configs/x_final_frozen.yaml` ("path-anchored
  propagation where a 6 deg anchor exists, otherwise abstain"), implemented with the 2026-11-28
  hover-start protocol: anchor at the midpoint of the earliest 12-frame window whose maximum
  required tilt is ≤ 6 deg, `u_cam(k0) = R_cb^T e3`, propagate with DPVO relative rotations;
  never a reader start, never a level start.
* `A_prop_level` — N05's level-body start at frame 0 (exploratory; N05 showed it is wrong on
  clips that begin banked).

### Baselines, as published

* **B1 pose adherence.** Estimator: DPVO, Track A/N's build and settings (commit `0ac95b6`,
  48 patches), the only estimator cached for the simulated and real populations; generated clips
  re-tracked with the same build at 90 deg assumed field of view (N04's assumption). Alignment:
  Sim(3) Umeyama on camera centres, plus the rotation analogue of that gauge. Scores: ATE
  (normalised by commanded path length), AUC@30 and AUC@15 over `min(RRA, RTA)` relative to
  frame 0 (Captain Safari arXiv:2511.22815 §5.2, citing EvoWorld arXiv:2510.01183 App. A.7),
  rotation-only and translation-only AUCs as decompositions, median rotation error, and the
  cosine similarity of the flattened relative camera pose. Detection score: `1 − AUC@30`.
* **B2 reader tilt.** Identical to `A_reader`; reported once.
* **B3 visual quality.** MUSIQ (pyiqa 0.1.17, KonIQ weights) on 8 evenly spaced frames, clip
  score = median; LPIPS-Alex between adjacent sampled frames (temporal consistency) and against
  the first frame (subject-drift analogue of VBench subject consistency). VBench itself is not
  installed and is stated as a substitution. Detection scores: `−MUSIQ`, `LPIPS_t`,
  `LPIPS_drift`.

### Thresholds, matching and intervals (pre-registered)

Real population: leave-one-flight-out 95th percentile of the feasible scores of the other five
flights (LOFO). Simulated population: leave-one-scene-seed-out 95th percentile (LOSO). Check A
has no threshold knob (BH controls FDP), so its own rate is reported and the baselines are also
shown at Check A's operating point. Every rate carries k/n; clusters are 6 scene seeds or 6
flights, so **no cell reaches ten clusters and every interval is descriptive** (cluster
bootstrap, 5,000 replicates, `default_rng(1)`).

## Results

### 1. Check A on real flights, where it was built to work (confirmatory)

| condition (TII dev, 82 windows each) | flagged | rate | 95 % (descriptive) |
| --- | --- | --- | --- |
| feasible (`__real`) | 6/82 | 7.3 % | 2.7-16.7 % |
| tilt_removal | **66/82** | 80.5 % | 43.8-95.9 % |
| mirror_roll | **64/82** | 78.0 % | 37.5-94.8 % |
| scale 0.5 | 12/82 | 14.6 % | 7.3-22.2 % |
| scale 1.5 | 13/82 | 15.9 % | 6.3-33.3 % |
| yaw control (no tilt change) | 9/82 | 11.0 % | 5.8-22.7 % |
| null edit | 6/82 | 7.3 % | 2.7-16.7 % |

The scale edits sit near the false-reject rate by design (a scale-free statistic cannot see a
gain change, G06 §"what it does not show"), the yaw control sits at twice the null (a reader
artefact the control was built to expose), and the null edit equals feasibility.

### 2. Check A on the simulated defects: the limit is testability, not power (confirmatory)

| arm | testable clips | coverage inside testable | feasible flagged | tilt_removed | mirrored_roll | tilt_scaled | partial |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `A_reader` (B2) | 38/200 (19 %) | 0.93 | 0/80 | 4/27 | 5/27 | 0/33 | 2/20 |
| `A_prop_level` (exploratory) | 38/200 | 0.79 | 1/80 | 3/27 | 5/27 | 1/33 | 2/20 |
| `A_prop_anchor` (frozen rule) | **5/200 (2.5 %)** | 0.26 | 0/80 | 0/27 | 0/27 | 0/33 | 0/20 |

Read the denominators, not the rates: a window needs at least two frames with a required tilt
≥ 10 deg, and a constant-bank manoeuvre never supplies them. **Within the clips that are
testable, the check detects 4/5 removals and 5/5 mirrors** (`A_reader`), which is the number to
compare with the baselines below.

The frozen deployed arm collapses further: 149 of 200 clips have no ≤ 6 deg window at all (their
commanded lean never comes near hover), 46 have an anchor but no signal window, and only 5
clips are testable. The frozen D3 coverage criterion (≥ 50 % of clip time on testable feasible
clips) is therefore **not met on this population** and the R1 comparison is declared descriptive
for that arm. This is a property of the Track-I manoeuvres, not of the X01 hover-start paths.

### 3. B1 pose adherence: the published aggregation cannot see an attitude defect

**(a) With a perfect estimator** (oracle: the rendered camera attitude and position are the
"estimate"; `pose_sim_oracle.csv`). This isolates the metric from the estimator.

| condition | median rotation error | median AUC@30 | median (1 − AUC@30) | median of rotation-only AUC@30 |
| --- | --- | --- | --- | --- |
| feasible | 0.00 deg | 1.000 | 0.0000 | 1.000 |
| tilt_removed | **5.87 deg** | **0.9985** | 0.0015 | 0.808 |
| mirrored_roll | **6.30 deg** | 0.9992 | 0.0008 | 0.795 |
| tilt_scaled | 2.56 deg | 0.9993 | 0.0007 | 0.914 |
| partial | 0.00 deg | 1.000 | 0.0001 | 1.000 |

The defect is fully present in the rotation channel (5.9 deg) and **almost invisible in the
published aggregation** (0.15 % of the metric's range), because `min(RRA, RTA)` takes the
unchanged translation channel whenever the path is unchanged. Rank separation is 1.0 (every
defect clip ranks above every feasible one) but the effect size is 0.0015, so any threshold that
"detects" it is a numerical artefact. This is the same mechanism StrideWorld (arXiv:2611.24408)
reports for scale alignment absorbing pace: the published reference lets the defect pass.

**(b) With the project's estimator** (DPVO, cached).

| condition | ATE / path length | median rotation error | 1 − AUC@30 |
| --- | --- | --- | --- |
| feasible | 0.072 | 58.8 deg | 0.568 |
| tilt_removed | 0.088 | 50.6 deg | 0.498 |
| mirrored_roll | 0.071 | 56.8 deg | 0.588 |
| tilt_scaled | 0.098 | 44.0 deg | 0.624 |

The rotation channel is **estimator-limited on this population**: DPVO's heading drift reaches
58.8 deg on feasible clips (N06 measured 10-16 deg/s at the 30/45 deg mounts and found the
estimator not bit-reproducible), which is ten times the defect being sought. ATE separates the
removals by 0.016 of path length, i.e. within the estimator's own noise on feasible clips.

**(c) Detection at the matched operating points** (LOSO on the simulated feasible clips; k/n).

| baseline (score) | feasible FRR | tilt_removed | mirrored_roll | tilt_scaled | partial | on Check-A-testable removals / mirrors |
| --- | --- | --- | --- | --- | --- | --- |
| Check A `A_reader` (BH, its own rule) | 0/80 | 4/27 | 5/27 | 0/33 | 2/20 | **4/5 · 5/5** |
| B1 ATE / path length | 8/80 (10 %) | 4/27 | 6/27 | 7/33 | 4/20 | 2/5 · 1/5 |
| B1 1 − AUC@30 | 7/80 | 2/27 | 1/27 | 3/33 | 3/20 | 1/5 · 1/5 |
| B1 median rotation error | 9/80 | 4/27 | 1/27 | 4/33 | 3/20 | 0/5 · 0/5 |
| B1 cosine similarity (lower) | 10/80 | 6/27 | 2/27 | 7/33 | 4/20 | 1/5 · 1/5 |
| B1 oracle rotation error | 9/80 | 27/27 | 23/27 | 33/33 | 1/20 | 5/5 · 5/5 |
| B1 oracle 1 − AUC@30 | 8/80 | 27/27 | 23/27 | 33/33 | 3/20 | 5/5 · 5/5 |
| B3 MUSIQ (low) | 10/80 (12.5 %) | 13/27 | 9/27 | 8/33 | 3/20 | 5/5 · 1/5 |
| B3 LPIPS adjacent (high) | 12/80 (15 %) | 0/27 | 3/27 | 7/33 | 1/20 | 0/5 · 3/5 |
| B3 LPIPS drift (high) | 11/80 (13.8 %) | 2/27 | 5/27 | 7/33 | 4/20 | 0/5 · 3/5 |

The oracle rows show what the metric could do with a perfect estimator; their flags are
material only for the **rotation-error** row (separation +9.2 deg on removals, +19.6 deg on
mirrors). The oracle `1 − AUC@30` flags 27/27 at a 0.0015 separation and are reported for
completeness, not as detection.

### 4. Visual quality: not blind, and not a verifier (B3)

| baseline | feasible FRR (sim) | tilt_removed | mirrored_roll | tilt_scaled | partial | Check-A-testable removals / mirrors | separation (removals) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| MUSIQ (low) | 10/80 | **13/27** | 9/27 | 8/33 | 3/20 | 5/5 · 1/5 | +4.2 points |
| LPIPS adjacent (high) | 12/80 | 0/27 | 3/27 | 7/33 | 1/20 | 0/5 · 3/5 | −0.12 |
| LPIPS drift (high) | 11/80 | 2/27 | 5/27 | 7/33 | 4/20 | 0/5 · 3/5 | −0.07 |

MUSIQ **does** respond to tilt removal: on the five Check-A-testable removals it flags 5/5,
with an 11-point separation against feasible clips. That is not a measurement of adherence:
(a) the response is not specific — 8/33 scale edits and 3/20 partial-interval clips are also
flagged, and neither family changes the camera attitude the same way; (b) it is not
directional — only 1/5 testable mirrored rolls are flagged; (c) it cannot be used as a
verifier because 12.5 % of feasible clips are flagged at its own threshold and 9/10 SANA and
9/11 SolarWM generated clips fall below the real-flight 5th percentile purely on appearance
(R2).

**The pre-registered criterion S1 therefore fails for MUSIQ** (it requires ≤1/3 removal and
≤1/5 mirror detection at the real-flight 10 % operating point; MUSIQ gives 10/27 = 37 % and
6/27 = 22 %) and passes for both LPIPS variants (0/27 and 0/27). This is reported as a
falsified prediction of this track, not reinterpreted: visual quality is not blind to a level
camera, it is blind to *why* the camera is level.

### 5. Real-flight false positives (first-class, confirmatory)

| baseline | population | flags | rate | 95 % (descriptive) |
| --- | --- | --- | --- | --- |
| Check A `A_reader` | TII feasible, 6 flights | 6/82 | 7.3 % | 2.7-16.7 % |
| B1 ATE / path length | TII feasible, LOFO q90 | 10/82 | 12.2 % | 11.0-15.0 % |
| B3 MUSIQ | TII feasible, LOFO q90 | 10/82 | 12.2 % | 11.0-15.0 % |
| B3 LPIPS adjacent | TII feasible, LOFO q90 | 10/82 | 12.2 % | 10.9-14.5 % |
| B3 LPIPS drift | TII feasible, LOFO q90 | 10/82 | 12.2 % | 11.0-15.0 % |

B1's detection on real *edited* video is **not computable** with the cached estimator (one DPVO
estimate per flight, from the unedited video). On the UZH edited clips, where poses exist
(translation channel only; the commanded attitude is not stored):

| UZH outdoor, 9 clips per condition | ATE / path length | AUC@30 (translation) |
| --- | --- | --- |
| real | 0.080 | 0.711 |
| tilt_removal | 0.070 | 0.710 |
| mirror_roll | 0.050 | 0.767 |
| scale 0.5 / 1.5 | 0.060 / 0.125 | 0.667 / 0.421 |
| yaw control | 0.017 | 0.836 |
| null edit | 0.119 | 0.589 |

The edit does not move the trajectory metric in the anomalous direction (tilt removal scores
*better* than real), which is the same mechanism as §3(a) on real footage.

## What it supports

1. **The baseline question has a constructive answer.** The published trajectory-adherence
   metric cannot see an attitude defect even with a perfect estimator: the defect leaves the
   camera path unchanged and the published aggregation takes the better of the rotation and
   translation channels. A verifier that compares tilt with the tilt the motion requires is not
   a re-parameterisation of AUC@30.
2. **Check A works where its window is defined**: 4/5 removals and 5/5 mirrors on the
   Check-A-testable simulated clips at 0/80 feasible false-rejects, and 80 %/78 % on real TII
   development flights at 7.3 %.
3. **The baselines are cheaper in coverage, not in evidence**: they score every clip, Check A
   abstains on 81 % of the simulated set; on the clips both can score, Check A detects 4/5 and
   5/5 where the trajectory baselines detect 2/5 and 1/5.
4. **Visual quality is a proxy, not a test.** MUSIQ's partial success on removals is the
   campaign's clearest example of a metric that correlates with the defect without measuring it:
   it cannot say which axis is wrong, it flags feasible clips at the same rate, and on generated
   video its ranking is dominated by synthetic appearance.

## What it does not show

1. **Not a cost verdict yet** — R4's measured cost table is in `docs/COST_LEDGER.md`; Check A is
   cheaper per clip than either baseline in compute terms (reader rows are cached), and that is
   reported there, not claimed here.
2. **The frozen deployed arm is not evaluable on Track I**: 5/200 testable. §2 is the reader
   arm. The hover-start paths of X01 are the population where the frozen arm is defined (R2).
3. **The simulated rotation channel is estimator-limited**, so §3(b) is a lower bound on B1 for
   a practitioner who uses DPVO; §3(a) is the estimator-free statement.
4. **Real edited-clip detection is missing for the TII flights** (no re-tracked edited renders).
   UZH covers the same question with 9 clips per condition.
5. **B3's damped success is not a detection claim.** MUSIQ's 13/27 is measured on the same
   clips with the same thresholds as every other row, but the report does not claim it as a
   usable detector: its false-reject rate is 12.5 %, its response is non-specific, and its
   ranking on generated clips is opposite in sign to tilt fidelity in SolarWM (R3).

## Caveats

* Six clusters everywhere. No 95 % interval in this report is a real interval; all are
  descriptive, as labelled.
* DPVO is not bit-reproducible (N06) and drifts in heading on the simulated clips; the same
  cached poses were used by N05, and their per-clip propagated results reproduce exactly.
* The UZH subset is 9 clips per condition from three sequences of one rig.
* The oracle rows use the rendered attitude (`R_bw_cam`) as the estimate, which is the best any
  estimator could do for rotation, but they keep the commanded position for translation (the
  rendered camera centre is not stored). That biases the oracle *in favour* of the baseline on
  the translation channel, i.e. against our conclusion.
* `A_prop_anchor`'s 6 deg anchor and the Readme's "path anchor" are the same idea but not the
  same code: no N3B implementation exists in the repository, and the definition used here is
  written in the pre-registration.
* B3's frame count deviates from the pre-registration: 16 evenly spaced frames for the
  simulated clips, 8 for the real and generated clips (amendment 2, written after the run began
  because the shared machine was at load 15-31). No threshold or rule changed.
