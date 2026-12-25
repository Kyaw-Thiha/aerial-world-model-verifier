# Index of track reports

Every numbered report from every track, one line each, with its owning track and status.
Report text is **not** edited by the consolidation; where a report is superseded or contains
stale sections, that is recorded here and in `report/CHECKS.md` / `report/MISSING.md`.

Files live in `reports/` at the repository root. Numbering restarts per track: Track A/A2 uses
`NN_`, Track B `bNN_`, Track C `CNN_`, Track D `DNN_`, Track E `ENN_`, Track F/F2 `FNN_`,
Track G/G2 `GNN_`, Track H/H2 `HNN_`, Track J `JNN_`.

`reports/README.md` is Track B's own short index of its `bNN` files and is kept as written.

## Track A — perception (branch `track-a-perception`, HEAD `164c5e0`)

| report | title | status |
| --- | --- | --- |
| `01_track_a_phase0_floor.md` | Phase 0 follow-ups: mocap physics floor and the oracle ladder | current |
| `02_track_a_phase1_depicted_attitude.md` | Phase 1: the depicted attitude (Gates 1a and 1) | current |
| `03_track_a_phase2_implied_tilt.md` | Phase 2: implied tilt from the recovered path, oracle ladder | current — contains its own correction section |
| `04_track_a_gate3_verdict.md` | Gate 3: the verdict test (Phase 3a) | current; its pre-registration sha256 is a *historic* value, see note below |
| `05_track_a_task4_dpvo_calibration.md` | Task 4: DPVO on a well-calibrated dataset | parked by the user; no number exists; **superseded in practice by `C01`/`C07`** |

## Track A2 — confidence gate (branch `track-a2-gate`, HEAD `428dd3f`)

| report | title | status |
| --- | --- | --- |
| `06_track_a2_confidence_gate.md` | A label-free confidence gate for the depicted tilt | current; the only source for the permutation-null summary statistics |
| `07_track_a2_gated_verdict.md` | The verdict test again, with the frozen gate and drag as an axis | current, but **sections 4-7 are duplicated**; the first occurrence is the one the report assets use |
| `08_track_a2_anwm_scored.md` | Scoring ANWM's generated flights | current for the numbers it reports; **§9 (Regime A amendment-3 vs frame-level counts) is stale** — recorded as prose-only in `tab_e5_anwm-verdict_7` |

## Track B — generation and input regimes (branch `track-b-generation`, HEAD `9ca9e90`)

| report | title | status |
| --- | --- | --- |
| `b01_anwm_feasibility_redo.md` | ANWM feasibility redo: what the release actually is | current; itself supersedes the first feasibility pass and its retraction |
| `b02_corrected_path_audit.md` | Corrected path audit of released and designed paths | current |
| `b03_gate2_native_pipeline.md` | Gate 2: the released model reproduces its own test trajectories | current |
| `b04_clip_set.md` | The ANWM clip set: 82 generated flights in three input regimes | current |
| `b05_pose_injection_stage0.md` | Pose injection stage 0: conventions verified before GPU spend | current |
| `b06_pose_injection_stage1.md` | Pose injection stage 1: the injected-true arm | current; scoring of the injected clips is still pending (`report/MISSING.md` item 1) |

## Track C — path from pixels (branch `track-c-pathrec`, HEAD `ed76a08`)

| report | title | status |
| --- | --- | --- |
| `C01_track_a_dpvo_reproduction.md` | Reproducing Track A's DPVO translation number | current; corrects Track A's "41 m vs 479 m" reading |
| `C02_extractor_survey_and_cost.md` | Extractor availability, cost, and the T1 substitution | current |
| `C03_gate1_bakeoff.md` | Gate 1: can the path be recovered from pixels? | current |
| `C04_gate2_verdict_scope.md` | Gate 2: what a pixel-path verdict may claim | current |
| `C05_anwm_attribution.md` | T3 attribution: ANWM generated vs ground-truth frames | current |
| `C06_failure_diagnostics.md` | Diagnostics: why the two hard UZH sequences fail | current |
| `C07_widened_uzh_and_dpvo.md` | Widened UZH set and DPVO: the calibration is the difference | current |
| `C08_calibration_and_scale.md` | Calibration sensitivity and scale provenance | current |
| `C09_anwm_dpvo_and_verdict_pilot.md` | DPVO on ANWM, and the pixel-path verdict pilot on UZH | current |

## Track D — verdict statistic (branch `track-d-verdict-stat`, HEAD `2a91765`)

| report | title | status |
| --- | --- | --- |
| `D01_gain_test.md` | The gain test on TII | **superseded** by `D02` for the frozen statistic (schema v1, rule R1); kept as the first-run record |
| `D02_gain_test_v2.md` | Gain decomposition, schema v2, coherence tier, OLS vs Deming | current; the frozen statistic (`configs/gain_frozen.yaml`) |
| `D03_shrinkage_window.md` | Shrinkage, per-type margins, flight-level FRR, window sensitivity | current; its window-sensitivity statement is qualified by `D04`/`E05` |
| `D04_bandwidth_window.md` | Label-free acceleration-bandwidth window on TII and UZH | current; **still contains the superseded UZH window statement and 35-62 samples at 500 Hz**, corrected by `E05` |

## Track E — depicted tilt on UZH-FPV (branch `track-e-depicted-uzh`, HEAD `dd209bf`)

| report | title | status |
| --- | --- | --- |
| `E01_uzh_audit_and_perframe.md` | UZH-FPV audit and whether the estimator transfers | current |
| `E02_mount_and_verdict.md` | Mount check, verdict clips, frozen-threshold transfer | current |
| `E03_dense_schema_calibration.md` | Dense-lean clip set, estimator calibration, the 45-rig question | current; CPU only |
| `E04_v3_r2_coherence.md` | v3: fixed-crop edits, official schema v2, Track D's R2 + coherence on UZH | current |
| `E05_window_rule.md` | Independent test of Track D's label-free window rule (`0.5 / f95`) | current; **supersedes** D04's UZH window numbers (0.07-0.12 s → 0.34-1.42 s at 500 Hz) |

## Track F — pixel-path verdict (branch `track-f-pixel-path`)

| report | title | status |
| --- | --- | --- |
| `F01_pixel_path_stage0.md` | Stage 0: statistics that avoid the second derivative | current; **decision: fail** (shooting 6/8 removal, 4/8 mirror; truth path 8/8 and 7/8) |
| `F02_stage1_extractors.md` | Stage 1: ViPE and MASt3R-SLAM on UZH-FPV, and the stage-0 tests on the best | current; ViPE 10/10 on the bake-off and no improvement to the gate; MASt3R 5/10; MegaSaM not run (Drive-only weights) |
| `F03_stage2_anwm.md` | Stage 2: ANWM clips against their commanded path | current; ViPE paths unusable on generated clips |

## Track F2 — pixel-path round 2 (branch `track-f2-pixel-path`)

| report | title | status |
| --- | --- | --- |
| `F04_spline_fit.md` | Spline-smoothed joint fit | current; **decision: fail** (pixel path 1/8 removal, 2/8 mirror; truth path 8/8, 6/8); the joint fit's scale collapse is a finding |
| `F05_lean_error_scoring.md` | What path error the verifier needs | current; windowed thrust-axis error ranks paths differently from the bake-off metric (correlation 0.65) and does not predict per-clip verdict quality |
| `F06_feedforward_and_sim.md` | MapAnything, Pi3X, and the simulated set | current; MapAnything 0/10 with metric scale, Pi3X 6/10 with Kalibr K; no extractor moves the gate; part 4 waiting on Track I (8/300 clips, no I02 report) |

## Track G — verifier statistics (branch `track-g-segments2`, HEAD `c189727`)

| report | title | status |
| --- | --- | --- |
| `G01_segment_detection.md` | Segment-level detection: windows, a scan statistic, and what it can localise | current; the pre-registered ungated design fails on four clips of one flight (threshold 89-94 deg); amendment G01-A calibrates on the gate-kept block instead |
| `G02_combined_score.md` | One decision from three tiers: max of standardised statistics, calibrated conformally | current; 100 % detection of removal and mirror but no gain over the best single tier, and the yaw control rises to 16.4 % |
| `G03_tilt_reader.md` | Fine-tuning the depicted-tilt reader on mocap-labelled frames | current; pooled median 3.97 -> 2.87 deg (-28 %), tail above 10 deg 12.7 -> 10.8 %; one of the two pre-registered clauses met |

## Track G2 — segment detection, round 2 (branch `track-g2-segments`, HEAD `61401ae`)

| report | title | status |
| --- | --- | --- |
| `G04_path_demand_segments.md` | Path-demand windows on real clips (item 1, preliminary) | current, preliminary; the every-window rule reproduces round 1 exactly, demand-window selection does not improve it, and the quiet test's real-clip false-reject is 25 % (4/16) |
| `G05_segments_on_simulated_set.md` | Segments on the simulated set: blocked, with the design frozen | current; **not executed** (no I02 labelled set); the round-2 design is frozen unexecuted and one 3-clip pilot is exploratory |

## Track G3 — segment detection on the simulated set (branch `track-g3-segments`, HEAD `e76411e`)

| report | title | status |
| --- | --- | --- |
| `G06_segments_ablation_on_sim.md` | Segment detection on the simulated set: which of FDR, boundaries, alignment and multi-scale actually help | current; development pass closed on all 200 dev clips; FDR control is the one change that works, localisation below whole-clip coverage is not achieved, and the baseline fails on the forest |
| `G07_segments_frozen_evaluation.md` | Frozen evaluation of the G3 segment design on the held-out set | current; run once with `configs/g06_eval_frozen.yaml` (unedited); only boundary refinement holds |

## Track H — generator pilot (branch `track-h-generator-pilot`)

| report | title | status |
| --- | --- | --- |
| `H01_generator_pilot.md` | Generator pilot: ANWM seed variance, LingBot-World roll injection, Wan 2.2 cost | current; pilot only, no scale-up until the user decides |

## Track H2 — generator coverage with path control (branch `track-h2-generator-coverage`, HEAD `97fda68`)

| report | title | status |
| --- | --- | --- |
| `H02_generator_coverage.md` | Generator coverage with path control: SolarWM, LingBot full precision, inventory | current; SolarWM follows changing attitude (ramp probes pass) but not a held bank (1/5 paths by tilt); best-of-3 is below the pre-registered bar; full-precision LingBot still shows no coherent roll |

## Track H3 — reader validity on generated frames (branch `track-h3-reader-validity`, HEAD `20a93cb`)

| report | title | status |
| --- | --- | --- |
| `H03_reader_on_generated_frames.md` | Is the depicted-attitude reader valid on generated frames? | current; the pre-registered rule fails, carried by the non-learned estimator, and the LingBot eye-versus-reader case is resolved in the reader's favour |

## Track H4 — SolarWM continuous-attitude campaign (branch `track-h3-reader-validity`)

| report | title | status |
| --- | --- | --- |
| `H04_solarwm_continuous_attitude.md` | SolarWM-5B on continuously changing commanded attitude | current; two amendments before any clip existed (path realisation, and the forward-speed modulation forced by the frozen statistic's rank deficiency) |

## Track I — simulated labelled flights (branch `track-i-simset`, HEAD `272bb93`)

| report | title | status |
| --- | --- | --- |
| `I01_simulator_spike.md` | Simulator spike: four candidates for a labelled flight set | current; **recommended Blender + own dynamics**, EEVEE Next for the full set |
| `I02_simulated_set.md` | The simulated labelled flight set: construction, splits and first batch | current; the full 300-clip set (200 development / 100 held-out) rendered, published and verified on R2 — 600 objects, 0 missing, 0 bad; held-out scenes not scored |

## Track J — reader error anatomy and bias-robust verdicts (branch `track-j-reader`)

| report | title | status |
| --- | --- | --- |
| `J01_reader_error_anatomy.md` | What the depicted-tilt error is made of | current |
| `J02_noise_budget.md` | The synthetic noise budget: how small a violation is visible | current |
| `J03_per_clip_calibration.md` | Per-clip calibration on the gate-kept population, and what it absorbs (Stage 1a) | current; negative result for per-clip calibration as a primary tier |
| `J04_fusion_and_learned_confidence.md` | Learned reader confidence (Stage 1c); 1b not run | current; Stage 1c is selected by rule 3's *literal* reading only — J01 states the premise is weak |

## Track K — calibration modes and offline physics refinement (branch `track-k-calibration`)

| report | title | status |
| --- | --- | --- |
| `K01_calibration_mode_reconciliation.md` | Every published floor mapped to its construction, mode, nuisance and population; the schema-v2 semantics and the J02/J03 label errors | current; Part 1 of the track |
| `K02_physics_model_refinement.md` | M0-M5 airframe models, LOFO and cross-domain, schema v3, thresholds and edit detection | current; Part 2 of the track |
| `K03_exact_semantics_absorption.md` | J03's absorption and J02's floor re-derived under exact drag semantics, with the pre-registered survival rules | current; Part 3 of the track |

## Track L — reader on simulated scenes (branch `track-l-reader-simreal`)

| report | title | status |
| --- | --- | --- |
| `L01_scene_stratified_reader_error.md` | Scene-stratified reader error on the simulated development set | current for the 80 feasible dev clips; held-out scenes deferred with I02 |
| `L02_reader_finetune_sim_real.md` | Fine-tuning the reader on simulated scenes, with the real held-out flights | current when written; see its own status line |

## Track M — abstention gates (branch `track-m-gates`, HEAD `d80abc5`)

| report | title | status |
| --- | --- | --- |
| `M01_signal_strength_gate.md` | Gate A: is there enough required lean to give a verdict? | current; a path-side signal gate does not deliver the abstention guarantee |
| `M02_reader_agreement_gate.md` | Gate B: do two independent tilt readers disagree where the verdict reader is wrong? | current; reader disagreement predicts the reader's error far better than the frozen signal; frozen at `tau = 4.5` deg **version 2** — v1 (`tau = 3.0`) was edited after its freeze, recorded in the round-2 consolidation report |
| `M03_abstention_end_to_end.md` | Abstention end to end: four gate configurations against three verdict tiers | current; abstention buys detection and loses specificity on the real development clips |
| `M04_sign_deadband.md` | The sign sub-tier with a reader-noise-tied dead-band | current; new pre-registered variant; the frozen sign tier is not usable as a detection tier at a 5 % budget |
| `M05_dynamic_coverage.md` | Coverage restricted to dynamic clips | current; coverage is much worse where it matters; Gate B is the better gate on dynamic clips (40/85) |

## Track N — attitude from video rotation (branch `track-n-rotation`, HEAD `8e280f3`)

| report | title | status |
| --- | --- | --- |
| `N01_rotation_pretest.md` | Rotation-propagated gravity: the Part 0 pre-test | current; Part 0 **passes** (10 s drift 1.80 deg simulated, 0.43 deg real outdoor, against a reader of 8.4-8.5) |
| `N02_initial_gravity_and_translation.md` | Initial gravity, drift, and the translation-direction addendum | current; a one-frame gravity start carries exactly its own error, and the translation-direction addendum fails its rule |
| `N02b_propagated_lean_verdicts.md` | Verdict tiers on the rotation-propagated lean (UZH outdoor, descriptive) | current, descriptive; no tier detects edits better on the propagated lean than on the reader lean |
| `N03_agreement_gate_and_coverage.md` | Reader-versus-propagation agreement gate and coverage (UZH, descriptive) | current, descriptive; the gate collapses coverage (5/35) and detects no violation |
| `N04_generated_video_rotation.md` | Video rotation on generated clips (H04 SolarWM, H01 ANWM) | current; rotation works on all 234 SolarWM clips and follows the commanded attitude better than the reader at every horizon |
| `N05_sim_propagated_verdicts.md` | C2 and coherence on the propagated lean over the 200 simulated dev clips | current; with a level-body start and no reader, C2 loses the verdict (0/27 removals against the reader's 16/27) |
| `N06_mount_drift_diagnosis.md` | Diagnosing the 30/45 deg mount drift | current; the drift is run-to-run DPVO variance, not a stable bias |

## Track V — commanded vertical motion (branch `track-v-vertical`, off `main` `8f404af`)

| report | title | status |
| --- | --- | --- |
| `V0_feasibility.md` | Commanded vertical motion: feasibility | current — the pre-registered stop rule fired, so no V1 report exists |
## Track R — baselines against Check A (branch `track-r-baselines`)

| report | title | status |
| --- | --- | --- |
| `R1_baselines_sim.md` | Pose adherence, visual quality and the reader verdict against Check A | current; the published trajectory metric is blind to an attitude defect even with a perfect estimator (0.0015 separation); Check A detects 4/5 removals and 5/5 mirrors on the clips it can score; MUSIQ is a proxy that fails the pre-registered specificity bar |
| `R2_generated_pass_fail.md` | Do the generators pass the baselines while failing the tilt check? | current; 16 of the 19 SolarWM/SANA clips the trajectory baseline accepts are outside the tilt band; ANWM's release clips are black frames and supply no evidence |
| `R3_quality_vs_dynamics.md` | Visual quality versus tilt fidelity | current, descriptive; within-generator rank agreement with tilt gain is not established (Spearman −0.53 SolarWM, +0.16 SANA, 10-11 paths) |

## Notes

* Report 04 quotes the pre-registration sha256 `b8fd7013…` for `configs/verdict_preregistration.yaml`
  at "commits `d6b2003`, amendment `addd9ec`". That hash is the file **after amendment 1**
  (`addd9ec`); the file at the original commit `d6b2003` hashes `203e9518…`. It was amended again
  (amendment 2, `d8941e8`, `4e8661bf…`) and the current file, at `0834204`, hashes `c8ffac93…` —
  the value `report/tables/tab_frozen-configs_1.tex` records. The sequence is chronology, not
  drift; every version is frozen at its own commit. Recorded, not resolved.
* Track D's `D01`/`D02` split, the duplicated A2 report 07 sections, report 08's stale §9 and
  report 03's transcribed DPVO correlations are all restated in `report/CHECKS.md`
  ("Known open discrepancies"). Nothing was re-analysed during consolidation.
* Superseded material is listed in `docs/archive/README.md`; it stays where the reports and
  scripts expect it.
