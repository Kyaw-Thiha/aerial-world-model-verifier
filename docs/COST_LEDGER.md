# GPU cost ledger

One line per job set. GPU prices are Modal list prices at the time of the job (A10/A10G 1.10,
L40S 1.95, A100-80GB 2.50, H100 3.95 USD/h) unless a dashboard figure says otherwise; CPU jobs
are recorded at $0.05/core-hour where the track did so. Rows are carried **verbatim** from each
track's branch ledger, which is the source of truth; no spend was added, removed or recomputed
during the round-2 consolidation.

The tables have different column sets because each track kept its own; "estimate" rows were
posted before the job set, "actual" rows are measured. No total is recomputed here: each
table's USD column is the record, and its rows say whether they are estimates or actuals.

## Track F — pixel-path verdict, stage 0 (2026-11-16)

Spend from the pre-Track-F tracks is recorded in their own reports (for example Track E's
~US$6.2 cumulative in `reports/E04_v3_r2_coherence.md`); this file starts at Track F and does
not restate numbers it did not measure.

| date | track | job | GPU | hours | USD | note |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-16 | F | F01 stage 0: five pixel-path statistics on stored DPVO poses | none (CPU) | 0 | 0.00 | reads stored artefacts only; Modal volume `awmv-c-data` read-only, no app started |
| 2026-11-16 | F | F03 stage 2 actual: ViPE on 82 level + 45 injected ANWM clips (plus an 8-clip retry) | A100-80GB | ~1.4 | ~3.50 | 36-40 s per 16-frame clip; one local wrapper timed out at 1 h, the remote function kept writing and the remaining 8 were finished in a second call |
| 2026-11-16 | F | F02 stage 1 actual: ViPE on 10 sequences (2.5 min each) + image builds | A100-80GB | ~0.45 | ~1.15 | from job wall times (1547 s + 172 s); builds are CPU-billed |
| 2026-11-16 | F | F02 stage 1 actual: MASt3R-SLAM on 10 sequences (789 s) | A100-80GB | ~0.22 | ~0.55 | plus one 45 s smoke and two build retries (CPU) |
| 2026-11-16 | F | F02 stage 1 **estimate** (posted before the job set): two image builds, 10 sequences x ViPE, 10 x MASt3R-SLAM, one smoke run each | A100-80GB | ~2.0 | <= 6.00 | 2.50 USD/h; ceiling 40 USD; under the 20 USD pre-approval line |

Ceilings: Track F stage 1 has a US$40 ceiling. Actual spend is filled in after each job
set from the Modal dashboard; the estimate above is posted before the run, not after.

## Track G — verifier statistics (2026-11-16)

| date | track | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-16 | G | `awmv-g-tilt-reader` smoke runs (3×: gradient flow, step cost, fixed pass) | A10G | 0.1 | 0.11 | before and after the batch-size change |
| 2026-11-16 | G | TII folds, **run 1** (8 folds, batch 2) | A10G | 2.0 | 2.20 | **wasted**: `NameError` on the volume handle killed every fold at the write step, after training |
| 2026-11-16 | G | TII folds, run 2 (8 folds; train 740-780 s each, then evaluation of 270-1284 frames each) | A10G | 6.7 | 7.37 | the reported TII result |
| 2026-11-16 | G | UZH folds, run 2 (3 folds) | A10G | 0.5 | 0.55 | reported in the UZH block of G03 |
| | | **Track G total** | | **9.3** | **10.23** | pre-registered estimate 5 USD; ceiling 50 USD |

Notes
* The pre-registration estimated 5 USD. The run cost about twice that, for two reasons: the
  LM-in-the-loop step cost is ~4 s per batch of two at 320 px (the smoke run measured 1.25 s at
  batch 2 before the label fix, and the evaluation pass over 1,267-1,284 frames per fold is not
  cheap either), and run 1 had to be repeated after a code bug. Both are recorded rather than
  absorbed, per the spend rule. Nothing approached the 20 USD pre-post line or the 50 USD
  ceiling.
* G01 and G02 are CPU-only and cost nothing.

## Track H — generator pilot (2026-11-16)

| date | job | GPU | hours | USD | status | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-16 | H01 ANWM seed generation (80 clips, seeds 1-4, 20 designed paths) | A10 | 4.9 (218.8 s/clip measured, 80 clips) | 5.35 | done | `awmv-h-anwm-b` (specs[40:], 8872 s) and `awmv-h-anwm-c` (specs[:40], 8776 s) |
| 2026-11-16 | H01 LingBot download (33 GB NF4 weights) | CPU 16 cores | ~0.2 | ~0.16 | done | `awmv-h-lingbot` download function |
| 2026-11-16 | H01 LingBot probe (3 clips) + model load | A100-80GB | 0.9 (3 x 652 s + 0.33 load) | 2.25 | done | level, +20 ramp, -20 ramp; 21.1 GB peak |
| 2026-11-16 | H01 LingBot strong probes (2 clips: fast20, 60) | A100-80GB | 0.6 (2 x 648 s + 0.22 load) | 1.45 | done | diagnostic only; both show no usable roll response |
| 2026-11-16 | H01 LingBot grid (60 clips at 20 steps) | A100-80GB | 0 | 0 | **not run** | conditional on a roll response; the probe failed, so the spend was avoided |
| 2026-11-16 | H01 Wan 2.2 TI2V-5B: 5 clips | A10 | 0.2 (5 x 135 s + load) | 0.21 | done | 49 frames, 40 steps, CPU offload, 15.2 GB |
| 2026-11-16 | H01 depicted-tilt extraction (ANWM seeds, LingBot, Wan) | A10/A10G | ~0.3 | 0.33 | done | 224 px GeoCalib; ANWM 80 clips, LingBot 5, Wan 5, plus partial passes |

**Track H pilot total (estimate): about US$13 of the US$75 ceiling.** ANWM seed generation
about US$5.4 (80 clips plus the early discarded runs), LingBot-World about US$6.5 (five probe
clips plus four model loads, including the stopped/aborted attempts), Wan 2.2 about US$0.6,
reader extractions about US$0.2. No scale-up job was run, so the conditional 60-clip LingBot
grid (US$14) was not spent.

## Track F2 — pixel-path round 2 (2026-11-21)

Spend from earlier tracks is recorded in their own reports (F01-F03 on `track-f-pixel-path`,
E04, …); this file starts at Track F2 and does not restate numbers it did not measure.

| date | track | job | GPU | hours | USD | note |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-21 | F2 | F04/F05 parts 1-2: spline fits, lean-error scoring | none (CPU) | 0 | 0.00 | stored poses only |
| 2026-11-21 | F2 | F06 part 3 **estimate** (posted before the job set): two image builds, MapAnything 10x150 frames, Pi3X 10x150 frames, probes | A100-80GB | ~1.0 | <= 8.00 | ceiling 30 USD |
| 2026-11-21 | F2 | F06 part 3 actual: MapAnything 10 sequences (501 s), Pi3X 10 sequences (378 s), one probe each | A100-80GB | ~0.25 | ~0.70 | from job wall times; image builds are CPU-billed |

Ceilings: part 3 has a US$30 ceiling. Actual spend is filled in after each job set; the
estimate above is posted before the run, not after.

## Track G2 — segment detection, round 2 (2026-11-21)

| date | track | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-21 | G2 | none | — | 0 | 0.00 | G04, G05 and the spike pilot are CPU-only and read stored artifacts |

Notes
* Track G2's ceiling is 10 USD (handoff 18). Nothing was spent: no Modal app was started, no
  volume created, and no R2 object written.
* Round 1 of this track (branches `track-g-segments` and `track-g-segments2`) spent 10.23 USD on
  the tilt-reader fine-tune; its ledger entry lives on that branch, not here, because this
  branch is off `main`.

## Track H2 — generator coverage with path control (2026-11-21)

| date | job | GPU | hours | USD | status | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-21 | H02 LingBot full-precision weights download (85 GB: fast 74 + T5/VAE) | CPU 16 | ~0.2 | ~0.16 | done | `awmv-h2-lingbot-full`, volume `awmv-h2-weights` |
| 2026-11-21 | H02 LingBot full-precision roll probe (5 clips, 49->45 frames) | A100-80GB | 0.15 (5 x ~60 s + 2 min load) | 0.38 | done | 55.2 GB peak, bf16, 51.7-62.9 s/clip |
| 2026-11-21 | H02 SolarWM 5B weights download (~61 GB) + image | CPU 16 | ~0.4 | ~0.32 | done | `awmv-h2-solarwm`, volume `awmv-h2-weights`; token account accepted 2026-11-21 |
| 2026-11-21 | H02 SolarWM probes (5 clips) + 3 failed setup calls | A100-80GB | 0.3 | 0.75 | done | 264 s for 5 clips including load; failures were publication/decode bugs, not model time |
| 2026-11-21 | H02 SolarWM grid (75 clips, 81 frames, 4 steps) | A100-80GB | 0.58 (2084 s incl. load/decode) | 1.45 | done | all 75 clips, 81 frames each |
| 2026-11-21 | H02 SolarWM seed batch (30 clips) | A100-80GB | 0.22 (782 s incl. load/decode) | 0.54 | done | 10 paths x 3 seeds |
| 2026-11-21 | H02 SolarWM seed reader (30 clips, every 2nd frame) | A100-80GB | 0.18 (649 s) | 0.45 | done | 1,230 frames |
| 2026-11-21 | H02 SolarWM grid reader (75 clips, every 2nd frame) | A100-80GB | 0.29 (1046 s) | 0.73 | done | 3,075 frames, GeoCalib |

**Track H2 pilot total (estimate): about US$5 of the US$90 ceiling.** SolarWM download CPU and
grid/seed generation/readers about US$4.0, LingBot download and full-precision probes about
US$0.6, R2/uploads negligible. No 14B or larger SolarWM route was run.

## Track J — reader error anatomy and bias-robust verdicts (2026-11-21)

| date | track | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-21 | J | none (Part 0, J01 + J02) | — | 0 | 0.00 | anatomy and noise budget are CPU-only and read stored reader outputs, mocap and poses |

## Track J

* Ceiling for the track: 30 USD total (handoff 19), with a cost estimate required before any job
  set expected to exceed 20 USD.
* Spent so far: **0.00 USD**. No Modal app was started, no volume created, no R2 object written.
* The only GPU branch the rules could select is 1c (learned reader confidence). Rule 3 fires on
  its literal reading; the estimate and the decision are recorded in `reports/J01` and
  `docs/decisions.md` [J] before any job.

## Other tracks

Round 1 (F/G/H) and round 2 (G2, I) kept their ledgers on their own branches
(`track-g-segments2`, `track-g2-segments`, `track-i-simset`), because those branches are not
merged into `main`. This file starts on `main` with the J entry.

## Track I — I01, the simulator spike (2026-11-16)

Track ceiling: **USD 40** (handoff 15); ask before exceeding.

| job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- |
| `awmv-i-flightmare` probe, 1st attempt | CPU image build | 0.02 | 0.00 | `libzmqpp-dev` absent on 22.04 |
| `awmv-i-flightmare` probe, 2nd attempt | CPU container | 0.4 | 0.04 | zmqpp + flightlib build; stopped during the Unity download |
| `awmv-i-isaac` probe, image build + start | L40S | 0.05 | 0.10 | app reached "Startup Complete" in 24 s |
| `awmv-i-isaac` probe, API iterations | L40S | 0.6 | 1.17 | three driver-side failures, one run that did not return |
| `awmv-i-blender` throughput and EEVEE clip (7 runs) | L40S | 0.6 | 1.17 | 1 GB image; 91-frame EEVEE clip at 0.145 s/frame |
| `awmv-i-geocalib` spike scoring, 3 clips | A10 | 0.13 | 0.14 | 91 frames per clip |
| **subtotal** | | | **2.62** | |

## Track I — I02, the labelled set (2026-11-21)

| job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- |
| `awmv-i-blender` scene-family previews (3 runs) | L40S | 0.1 | 0.20 | five families, one static frame each |
| `awmv-i-dataset` smoke tests (4 failed calls) + 2 clips | L40S | 0.2 | 0.39 | image/tooling debugging |
| `awmv-i-dataset` first 12-clip batch | L40S | 0.4 | 0.78 | 24 min wall; 0.14-0.36 s/frame |
| `awmv-i-dataset` family x mount grid (11 clips, one cancelled call + resume) | L40S | 0.35 | 0.68 | forest clips 2.3x the cost per frame |
| `awmv-i-score` first dev pass, 6 clips | A10 | 0.25 | 0.28 | 3,058 frames at 2.5-7.7 fps |
| `awmv-i-score` grid pass, 11 clips at stride 2 | A10 | 0.2 | 0.22 | 2,700 frames in 468 s |
| **subtotal** | | | **2.55** | |

## Track I — I02, the full-set render (2026-11-21, in progress)

| job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- |
| `awmv-i-dataset` render batch 1 (150 clips, detached) | L40S | 4.2 | 8.19 | 0.15-0.36 s/frame, ~2 min per clip with encode and truth |
| `awmv-i-dataset` render batch 2 (145 clips, detached, in progress) | L40S | ~4.0 | ~7.8 | |
| `awmv-i-score` dev feasible grid, 80 clips at stride 2 | A10 | 1.1 | 1.21 | 19,081 frames |
| **subtotal so far** | | | **~7.2** booked, ~7.8 committed | |

## Booked and committed

| item | GPU | hours | USD |
| --- | --- | --- | --- |
| booked so far | | | **12.4** |
| render batch 2 (in progress) | L40S | ~4 | ~7.8 |
| remaining clips after batch 2 (about 0) | L40S | ~0 | ~0 |
| dev-pass scoring of the defect clips, stride 2 | A10 | ~4.5 | ~5.0 |
| **planned total** | | | **~25.2** |

Remaining headroom against the ceiling: about USD 15, which is the allowance for reruns.

The per-frame cost is what sets the plan and it is scene-dependent: open scenes render at
0.14-0.21 s/frame and the dense forest at 0.35 s/frame on the same L40S. The 149,450-frame
total at a 0.23 s/frame average is the ~10 h above. Actual per-clip wall time averages 2 min
(encode, truth write and volume commit included), which is what the estimates use.

## Track H3/H4 — reader validity and SolarWM continuous campaign (2026-11-22)

| date | job | GPU | hours | USD | status | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-22 | H03 reader image build + rotation sign probe (12 reads, GeoCalib + Perspective Fields) | A10 | 0.09 | 0.10 | actual | image build dominates; 28 s of inference |
| 2026-11-22 | H03 readers on the 150-frame sample (GeoCalib pinhole + native fisheye, Perspective Fields) | A10 | 0.10 | 0.11 | actual | 75 s of inference, 150 frames |
| 2026-11-22 | H03 Perspective Fields recompute on full clips (LingBot, SolarWM grid/seeds/probes, ANWM, sample) | A10 | 0.70 | 0.77 | actual | about 9,000 frames, ~20 s per 81-frame clip |
| 2026-11-22 | H04 SolarWM convention probes (2 clips x 81 frames) | A100-80GB | 0.09 | 0.23 | actual | 330 s including model load |
| 2026-11-22 | H04 convention-probe reader | A10 | 0.03 | 0.03 | actual | 162 frames, 59 s |
| 2026-11-22 | H04 campaign, batch 1 (234 clips) | A100-80GB | 1.60 | 4.00 | wasted | **stopped before writing any output**: the paths were exactly rank-deficient for the frozen statistic (amendment 2) |
| 2026-11-22 | H04 campaign, batch 2 (234 clips, amendment-2 paths), several failed attempts | A100-80GB | 2.30 | 5.75 | actual | four 59-clip calls died after ~15 min (sub-batch of 40 too large for the release's infer step; no clip written), plus 3 diagnostic calls (3, 12, 9 clips) that succeeded |
| 2026-11-22 | H04 campaign, batch 3 (234 clips, sub-batch 12) | A100-80GB | 2.25 | 5.63 | actual | four parallel 59-clip calls, ~1930-2440 s each, all 234 clips written |
| 2026-11-22 | H04 reader (234 clips x 81 frames = 18,954 frames) | A10 | 2.10 | 2.31 | actual | four shards, 1613-1928 s each, 18,954 rows |
| 2026-11-22 | H04 yaw control (22 clips warped on CPU, then read) | CPU 8 + A10 | 0.16 + 0.23 | 0.08 + 0.25 | actual | warp 575 s, reader 825 s |
| 2026-11-22 | H04 publish (468 objects to R2 with sha256 read-back) | CPU 4 | 0.4 | 0.02 | actual | `track-h3/clips/solarwm-main/` + manifest |
| 2026-11-22 | H04 yaw-control warp (22 clips, CPU) | CPU 8 | 0.10 | 0.04 | actual | pure numpy remap, per-clip commits |
| 2026-11-22 | H04 yaw-control reader (22 clips) | A10 | 0.23 | 0.25 | actual | 1,782 frames |
| 2026-11-22 | H04 14B download (183.4 GB, 81 files) | CPU 16 | 0.22 | 0.18 | actual | 799 s; volume `awmv-h3-14b-weights` |
| 2026-11-22 | H04 14B config-validation attempts (4 failures) | A100-80GB:2 | ~0.05 | 0.13 | actual | each died in 11-20 s on a config contract, not on the model |
| 2026-11-22 | H04 14B timing test (3 clips, 50 steps) | A100-80GB:2 | 0.67 | 1.67 | actual | loaded in ~14.5 min, then failed in the generation pass (dtype contract); no clip |
| 2026-11-22 | H04 14B single-clip probe, 4 GPUs, sp=2 | A100-80GB:4 | 1.75 | 4.38 | actual | 26.6 min, failed on the release's distributed contract; no clip |

**Track H3/H4 total (actual): about US$30 of the US$60 ceiling** (the 14B attempt adds the
183 GB download, the config-contract failures, the two-rank timing attempt and the probe), of
which about US$8 is
wasted work: the aborted first campaign (rank-deficient paths) and the failed 40-clip
sub-batches.  The pre-campaign estimate posted in the H04 pre-registration was
US$6.0 for the campaign and reader; the actual is higher by the aborted batch and by the
Perspective Fields recompute that the failed pre-registered rule triggered.  The 14B release
was downloaded and driven through its own CLI but produced no clip; LTX-22B and H3-33B were
never downloaded or run.

| date | job | GPU | hours | USD | status | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-22 | H03 reader image build + rotation sign probe (12 reads, GeoCalib + Perspective Fields) | A10 | 0.09 | 0.10 | actual | image build dominates; 28 s of inference |
| 2026-11-22 | H03 readers on the 150-frame sample (GeoCalib pinhole + native fisheye, Perspective Fields) | A10 | 0.10 | 0.11 | actual | 75 s of inference, 150 frames |
| 2026-11-22 | H03 Perspective Fields recompute on full clips (LingBot, SolarWM grid/seeds/probes, ANWM, sample) | A10 | 0.70 | 0.77 | actual | about 9,000 frames, ~20 s per 81-frame clip |
| 2026-11-22 | H04 SolarWM convention probes (2 clips x 81 frames) | A100-80GB | 0.09 | 0.23 | actual | 330 s including model load |
| 2026-11-22 | H04 convention-probe reader | A10 | 0.03 | 0.03 | actual | 162 frames, 59 s |
| 2026-11-22 | H04 campaign, batch 1 (234 clips) | A100-80GB | 1.60 | 4.00 | wasted | **stopped before writing any output**: the paths were exactly rank-deficient for the frozen statistic (amendment 2) |
| 2026-11-22 | H04 campaign, batch 2 (234 clips, amendment-2 paths), several failed attempts | A100-80GB | 2.30 | 5.75 | actual | four 59-clip calls died after ~15 min (sub-batch of 40 too large for the release's infer step; no clip written), plus 3 diagnostic calls (3, 12, 9 clips) that succeeded |
| 2026-11-22 | H04 campaign, batch 3 (234 clips, sub-batch 12) | A100-80GB | 2.25 | 5.63 | actual | four parallel 59-clip calls, ~1930-2440 s each, all 234 clips written |
| 2026-11-22 | H04 reader (234 clips x 81 frames = 18,954 frames) | A10 | 2.10 | 2.31 | actual | four shards, 1613-1928 s each, 18,954 rows |
| 2026-11-22 | H04 yaw control (22 clips warped on CPU, then read) | CPU 8 + A10 | 0.16 + 0.23 | 0.08 + 0.25 | actual | warp 575 s, reader 825 s |
| 2026-11-22 | H04 publish (468 objects to R2 with sha256 read-back) | CPU 4 | 0.4 | 0.02 | actual | `track-h3/clips/solarwm-main/` + manifest |
| 2026-11-22 | H04 yaw-control warp (22 clips, CPU) | CPU 8 | 0.10 | 0.04 | actual | pure numpy remap, per-clip commits |
| 2026-11-22 | H04 yaw-control reader (22 clips) | A10 | 0.23 | 0.25 | actual | 1,782 frames |
| 2026-11-22 | H04 14B download (183.4 GB, 81 files) | CPU 16 | 0.22 | 0.18 | actual | 799 s; volume `awmv-h3-14b-weights` |
| 2026-11-22 | H04 14B config-validation attempts (4 failures) | A100-80GB:2 | ~0.05 | 0.13 | actual | each died in 11-20 s on a config contract, not on the model |
| 2026-11-22 | H04 14B timing test (3 clips, 50 steps) | A100-80GB:2 | 0.67 | 1.67 | actual | loaded in ~14.5 min, then failed in the generation pass (dtype contract); no clip |
| 2026-11-22 | H04 14B single-clip probe, 4 GPUs, sp=2 | A100-80GB:4 | 1.75 | 4.38 | actual | 26.6 min, failed on the release's distributed contract; no clip |

**Track H3/H4 total (actual): about US$30 of the US$60 ceiling** (the 14B attempt adds the
183 GB download, the config-contract failures, the two-rank timing attempt and the probe), of
which about US$8 is
wasted work: the aborted first campaign (rank-deficient paths) and the failed 40-clip
sub-batches.  The pre-campaign estimate posted in the H04 pre-registration was
US$6.0 for the campaign and reader; the actual is higher by the aborted batch and by the
Perspective Fields recompute that the failed pre-registered rule triggered.  The 14B release
was downloaded and driven through its own CLI but produced no clip; LTX-22B and H3-33B were
never downloaded or run.

## Track L — L01, scene-stratified reader error

Earlier tracks keep their ledgers on their own branches; this file starts at Track L because
`main` (the base of this branch) did not carry one.

| date | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- |
| 2026-11-22 | `awmv-l-reader` feasible-dev re-score with gate and confidence fields (80 clips, stride 1) | A10 | 3.7 (actual, 4 shards x ~55 min) | 4.1 | 37,401 frames; two attempts, the first stopped when per-clip volume commits serialised; the resumed pass skips stored clips |

Estimated before running: **USD 3.0** (2.7 GPU-h); the actual wall clock is longer because each
clip decodes and commits separately, and the ledger is updated with the billed hours when the
pass finishes. Below the USD 20 pre-post line. The estimate
first written here (1.2 h at stride 2) was revised to stride 1 before the run, on the grounds
that the anatomy split wants the full 30 Hz; recorded rather than overwritten.

## Track L — L02, reader fine-tune

| date | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- |
| 2026-11-22 | smoke: 32 frames, batch 1, mixed route | A10 | 0.01 | 0.01 | 0.67 s/frame measured |
| 2026-11-22 | first finals attempt (mixed arm aborted on a frame-shape bug) | A10G | 1.3 | 1.4 | real and sim finals completed; mixed rerun after the fix |
| 2026-11-22 | first sim fold attempt (stopped: volume-read JPEGs dominated) | A10G | 1.0 | 1.1 | measured about 2 s/frame once the LM was in the loop on forest frames; no fold record |
| 2026-11-22 | arms: 18 folds (a 6, b 3, c 9) | A10G | 6.0 (actual, ~20 min each) | 6.6 | 600 frames x 2 epochs, plus held-out eval; two mixed folds rerun |
| 2026-11-22 | 3 final models + held-out evaluation | A10G | 1.1 (actual) | 1.2 | checkpoints written for the edit pass |
| 2026-11-22 | failed attempts: frame-shape stack, detached-LM abort | A10G | 1.5 (actual) | 1.7 | recorded as bugs, fixed, rerun |
| 2026-11-22 | downstream edit pass: 4 readers x 8 flights x ~5 clips x 5 conditions | A10G | 14.4 (actual, 4 shards x ~0.9 h per reader) | 15.8 | 24.5k frames per reader at 4-5 fps; frozen, real, sim, mixed |

## Running total

| item | USD |
| --- | --- |
| L01 scoring (all 80 clips, actual) | 4.10 |
| L02 training, finals, failed attempts and edit passes (actual, above) | 25.30 |
| **booked total** | **29.40** |
| remaining against the 50.00 ceiling | 20.60 |

## Track G3 — segment detection on the simulated set (ceiling 8.00, raised to 14.00 on 2026-11-22)

| date | job | GPU | USD | running total | source |
| --- | --- | --- | --- | --- | --- |
| 2026-11-22 | engineering probes, dev reader (170 clips, 84,658 frames, stride 1), yaw render (12 clips), yaw reader (12 clips), diagnostics | L40S / A10 / A100 | **5.27** | **5.27** | **billing**: score 4.484, yaw 0.778, diag 0.004 |
| 2026-11-23 | batch 2: 30 dev clips scored at stride 1 (28 new + 2 re-scored) | L40S | **0.64** | **5.90** | **billing**: score apps now 5.120, yaw 0.778, diag 0.004 |
| 2026-11-23 | held-out pass (100 sim clips + 18 real clips), later, once | L40S | ~2.3 (projected) | ~8.2 | projected |

**No overrun occurred.** An earlier version of this file estimated the first batch at 9.4 USD from
app wall time and called it a breach of the 8.00 ceiling. That was wrong: the containers were
mostly **waiting for L40S capacity**, which is not billed, and per-clip compute stayed at 15-17 fps
throughout. The billing export puts everything through the end of the development pass at
**5.27 USD**. The user raised the ceiling to 14.00 on the strength of the wrong estimate; that is
harmless, is recorded rather than silently reverted, and leaves ample room for the held-out pass.
The practical rule from the episode is kept anyway: **one GPU container at a time**, because
concurrency only buys wall time when capacity exists.

### Notes

* The reader is the only GPU cost; all statistics, ablations and tables are CPU.
* The yaw render (12 clips, 4,646 frames, EEVEE 16 spp, L40S) is the second GPU job.
* The 78 stride-2 reader files Track I published had to be re-scored at stride 1 for a uniform
  window duration; that re-scoring is inside the 5.27.

### G07 held-out pass (2026-11-23)

| job | GPU | containers | wall per container | USD |
| --- | --- | --- | --- | --- |
| one-clip path check (`i02_heldout_000`) | L40S | 1 | ~1 min | 0.03 |
| held-out scores, 4 shards of 25 clips (`heldout_c0..c3`) | L40S | 4 | 19-22 min each | 2.72 |

**G07 total: 2.75 USD.** The frozen recipe projected 2.3; the difference is the 4-container
overlap (Modal charged full wall time for all four, including the shard that queued for a GPU).
Cumulative for the track across both passes: **8.02 USD** against the raised 14.00 ceiling
(`configs/g06_segments_prereg.yaml` states 8.00; the user raised it to 14.00 on 2026-11-22).
No CPU or storage cost. All apps were stopped by `modal run` returning; `modal app list` shows no
running `awmv-g3-*` app after the pass.

## Track M — abstention gates (2026-11-22; ceiling USD 25)

All GPU work is on Modal, A10 (`awmv-m-readers`), list price 1.10 USD/h. Track M's own R2
prefix is `track-m/`; it has written nothing there yet, and it reads `track-i/`, `track-l/` and
`track-h3/` objects without writing to them. The TII camera zips and the A2 edit specs are read
from Track A2's `awmv-a-data` volume, mounted read-only.

| date | job | GPU | hours | USD | note |
| --- | --- | --- | --- | --- | --- |
| 2026-11-22 | **estimate posted before the job set**: Gate B readers (Perspective Fields + GeoCalib-224) on ~38k frames (TII 6 conditions + 170 simulated + 234 H04 + 80 H01), 4 shards, plus one probe run and one smoke run, plus image builds | A10 | <= 2.5 | <= 2.75 | 1.10 USD/h; well under the 20 USD pre-approval line and the 25 USD ceiling |
| 2026-11-22 | `awmv-m-readers` rotation-probe (24 frames x 3 rotations, both readers) | A10 | 0.02 | 0.02 | 28 s wall; the image build is CPU-billed |
| 2026-11-22 | `awmv-m-readers` smoke: 2 simulated clips | A10 | 0.02 | 0.02 | 27 s of inference after a 7 s model load |
| 2026-11-22 | `awmv-m-readers` v1 (crop feed) and v2/v3 (corrected feeds): 4 shards x (TII 25 clips x 6 conditions + 42 sim + 58 H04 + 20 H01), plus one killed first pass and its relaunch | A10 | ~2.6 | ~2.85 | wall times from the shard logs in `data/m02_logs/` (generators 15:22-15:44, pinhole TII 15:22-15:36, an earlier killed pass ~0.4 h); the throughput is ~15 s per simulated clip at stride 4 and ~38 s per TII clip at six conditions |
| 2026-11-22 | **Track M total** | A10 | ~2.7 | ~2.95 | against a 25 USD ceiling; nothing outside `awmv-m-data` was written, and every app is stopped |

## Track N — attitude from video rotation (2026-11-22)

Ceiling for the track: **30 USD** (handoff 26). Estimate posted before any job; the Part 0 job
set is expected to be about **1.5 USD** (rental), so no 20 USD pre-approval is needed.

| date | track | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-22 | N | `awmv-n-rotation` Part 0 (estimate, before the run) | A10 | 0.75 | 1.50 est. | ~53k frames (11 UZH sequences x 450; 80 sim clips x 300-900) at a conservative 20 frames/s, plus container start and a cached image build; A10 at 1.10 USD/h |
| 2026-11-22 | N | `awmv-n-rotation` Part 0 (actual) | A10/A10G | 0.231 | **0.25** | 94 runs, 42,782 frames, 830.4 s of measured DPVO wall time at 1.10 USD/h; one failed test run before the grayscale fix adds ~0.05; image builds are CPU |

Actual Part 0 spend: **about 0.30 USD**, one fifth of the estimate. The Part 1 translation
addendum ran locally on CPU at zero spend.

The Part 1 translation-direction addendum is pre-registered in
`configs/n02_initial_gravity_prereg.yaml` with an estimate of **0.00 USD**: SIFT +
`findEssentialMat` run on local CPU on already-local frames (a Modal CPU container is used only
if local runtime exceeds 3 h; it did not).
| 2026-11-22 | N | `awmv-n-rotation` Part 4 (generated clips) | A10/A10G | 0.12 | **0.13** | 234 H04 clips x 81 frames at 864x480 plus 24 focal-sensitivity runs; ~430 s of measured DPVO wall time at 1.10 USD/h |
| 2026-11-22 | N | `awmv-n-rotation` Part 2 (UZH edited clips) | A10/A10G | 0.03 | **0.03** | 63 clips x 60 frames at 320x240; ~80 s of measured DPVO wall time at 1.10 USD/h |

## Track N, round 2 (2026-11-23)

| date | track | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-23 | N | N05/N06 estimate (before the runs) | A10/A10G | 6.0 | 7.0 est. | reader 200 clips at stride 2 (4.9 h) + DPVO 200 clips (0.6 h) + N06 320x180/UZH full-res (0.5 h); A10 1.10 USD/h |
| 2026-11-23 | N | N05 reader, 200 clips stride 2 | A10G x4 | 2.57 | **2.83** | 2,312 s wall over 4 shards; 49,795 estimates; USD 1.10/h |
| 2026-11-23 | N | N05/N06 DPVO (two full draws, half-res, full-res UZH) | A10/A10G | 1.10 | **1.21** | ~330 clip-runs; sum of per-clip wall time |

## Track V — commanded vertical motion (2026-11-25; ceiling USD 15)

Estimate posted with the pre-registration before any job: Part 0 about 1.5 USD (33-44 units,
Pi3X at ≤64 frames per chunk on an L40S at 1.95 USD/h, one cached image build), Part 1 about
2.0 USD of EEVEE renders, Part 1-2 reconstructions about 1.8 USD. Billing is from
`modal billing report --start 2026-11-24 --end 2026-11-26`, by app id (the other `awmv-x-*`
apps in the same window belong to other tracks and are excluded).

| date | job | GPU | USD | note |
| --- | --- | --- | --- | --- |
| 2026-11-25 | `awmv-v-recon` image build + probes (7 app ids) | L40S | 0.45 | key/shape probes, one forced re-run of a single unit |
| 2026-11-25 | `awmv-v-recon` pilot, first two launches | L40S | 1.26 | includes about 1.0 USD of passes that mixed two code versions after a killed local client left the remote functions running; the volume directory was deleted and the pilot re-run |
| 2026-11-25 | `awmv-v-render` null-render test | A10G | 0.19 | one 364-frame render, 0.40 s/frame |
| 2026-11-25 | `awmv-v-recon` amended pilot (44 units, two parallel jobs) | L40S | 3.57 | 30 simulated clips + 14 UZH sequences under the per-chunk confidence floor (amendment 4), plus one single-unit re-run; one job stopped once the UZH sequences were done |

**Track V total: 5.02 USD** against the 15 USD ceiling (`modal billing report` by app name: `awmv-v-recon` 4.83, `awmv-v-render` 0.19). No R2 object and no storage was
used beyond the `awmv-v-data` volume (frames ~1.2 GB, recon ~200 MB).
## Track X — common path set and generator breadth (2026-11-25)

Ceiling 35 USD; Stage 1 capped at 30. Estimate posted before any job in
`configs/x01_common_paths_prereg.yaml`: 20.5 USD (SolarWM 3.3, ANWM 1.8, LingBot 3.6, SANA 8.0
cap, readers 1.0).

| date | track | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-25 | X | SANA-WM image build, DiT + LTX-2 VAE + Gemma-2-2B-IT download (18 GB) | CPU 16 | ~0.5 | ~0.5 | volume `awmv-x-weights`; two duplicate copies of the DiT landed (the download function was re-entered by an argument default) |
| 2026-11-25 | X | SANA-WM probe, 3 clips (2 of them the same path's two scenes) | A100-80GB | 0.05 | 0.13 | 20 steps, stage 1, 32 s sampling + 3 s VAE per clip |
| 2026-11-25 | X | SolarWM-5B, draw 42, 26 clips in 4 parallel sub-batches | A100-80GB | 1.5 (4 x 330-345 s wall) | 3.75 | 0.10 USD per clip at list price |
| 2026-11-25 | X | SolarWM-5B, draw 43, 8 reference paths in 2 sub-batches | A100-80GB | 0.3 | 0.75 | 0.09 per clip |
| 2026-11-25 | X | ANWM, 26 clips in one A10G container | A10 | 1.55 | 1.70 | 212 s per clip (13.4 s per frame) measured; the job ran 5,568 s wall |
| 2026-11-25 | X | LingBot-World NF4, three launches, **no clip** | A100-80GB | ~3.0 | ~7.5 | two interface failures (intrinsics shape) then a long model load; the largest single line of this track and a pure loss |
| 2026-11-25 | X | SANA-WM full campaign, 24 clips over 4 shards | A100-80GB | 1.6 | 4.0 | ~6 min per clip per shard (the model reloads per subprocess and dominates) |
| 2026-11-25 | X | frozen readers: SolarWM 26+8, SANA 22, ANWM 24 clips (three passes) | A10 | 0.70 | 0.77 | 0.009-0.03 USD per 81-frame clip; the ANWM set was re-read after its job finished |
| 2026-11-25 | X | contact sheets (labelling kit) | CPU 4 | 0.06 | 0.01 | 27 sheets written, rebuilt after the full clip set landed |

**Track X Stage-1 total (actual): USD 13.62**, from `modal billing report --start 2026-11-25
--end 2026-11-26 --json` by app: SANA-WM 5.61, LingBot 3.58, SolarWM 1.85, ANWM 1.81, readers 0.77.
That is 45 % of the 30 USD Stage-1 cap and 39 % of the 35 USD track ceiling. The wall-time estimate
above (18.4 USD) overstated the billing by 1.5x, consistent with the project's note that wall-time
arithmetic overstates real spend. LingBot's 3.58 USD bought no clip; that is recorded rather than
absorbed. Stage 4 (5 USD) was not spent because the held-out pass was not run
(`reports/X3_heldout_frozen_evaluation.md`).

## Track Q — start attitude and gain power (2026-11-29)

| date | track | job | GPU | hours | USD | note |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-29 | Q | Q1-Q4: start audit, start-error injection, gain power, ANWM null — CPU only | none | ~0.5 | **0.00** | cached rotations only (N05 `data/n05/poses`, N01 `data/n01/poses/uzh`, N04 `data/n04/poses/gen/fov90`); no Modal app, no generation, no reader pass |
| — | Q | *not run, priced for the next wave*: test-time yaw averaging needs 76 camera-model clips regenerated + readers | A100-80GB | 2-4 | ~8.5 | 0.08-0.10 USD per clip at the measured X1 rate, plus reader passes |

**Track Q total (actual): USD 0.00** of a 3.00 USD ceiling (0 %). The only future spend this
track identified is the yaw-averaging regeneration above and a rest-segment regeneration of the
common path set (about 8 USD), neither of which it ran.
## Track R — baselines (2026-11-29)

Ceiling **12 USD**. Estimate posted before the first GPU job: **0.6 USD** for one DPVO batch on
the X01 generated clips (80 clips, 16-81 frames each, ~3-6 s measured DPVO wall time each at
1.10 USD/h on an A10; the container start dominates). Text-free work (Check A arms, the cached
pose baselines, MUSIQ/LPIPS) runs on local CPU at zero billed cost.

| date | track | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-29 | R | DPVO on X01 generated clips (B1) | A10 | est. 0.1 | est. ≤0.6 | 80 clips; video from `awmv-x-results` read-only, poses to `awmv-r-data:/r/poses/gen` |
| 2026-11-29 | R | DPVO re-run keyed `<model>__<tag>` (draws 42/43 shared clip ids) | A10 | 0.1 | included above | 34 clips; measured wall 1.38 s per 81-frame clip and 0.29 s per 16-frame ANWM clip |
| 2026-11-29 | R | MUSIQ + LPIPS, 200 simulated clips (B3) | CPU 4-core x8 | ~0.4 | **0.18** | 16 frames per clip, batched 25 per container |
| 2026-11-29 | R | MUSIQ + LPIPS, real feasible and generated clips (B3) | local CPU | ~1.2 | 0.00 | 8 frames per clip, run locally |

**Track R actual: USD 0.323** (`modal billing report --start 2026-11-29 --end 2026-11-30`:
`awmv-r-dpvo` 0.140, `awmv-r-quality` 0.183) — 2.7 % of the 12 USD ceiling. Measured cost per
clip: DPVO 0.0017 USD (81-frame generated clip), MUSIQ+LPIPS 0.0009 USD (simulated clip),
against 0.009-0.03 USD per clip for the frozen GeoCalib reader row measured on X01. The 0.6 USD
estimate was an upper bound, and the wall-time arithmetic again overstated billing.
## Track T — hover-start generator scale-up (2026-11-29)

Ceiling 35 USD. Estimate posted before any job in `configs/t01_prereg.yaml`: 30.0 USD total
(SolarWM 5.7, ANWM 7.0, SANA 9.2, GeoCalib readers 2.9, DPVO 1.2, replacement-generator attempt
<= 4.0). Rates are X01's billing-measured USD per clip (SolarWM 0.054, ANWM 0.070, SANA 0.167,
reader 0.011, DPVO 0.0045), not wall-time arithmetic.

| date | track | job | GPU | hours | USD | note |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-29 | T | SolarWM-5B, tag `s42`, 55 clips in 6 containers | A100-80GB | est. 1.0 | est. 2.7 | 0.05 USD/clip at X01's measured rate |
| 2026-11-29 | T | SolarWM-5B, tag `s43`, 50 clips in 5 containers | A100-80GB | est. 1.0 | est. 2.5 | |
| 2026-11-29 | T | SANA-WM stage 1, tag `s42`, 55 clips in 4 shards | A100-80GB | est. 2.4 | est. 9.2 | 145 s/clip generation measured at the probe |
| 2026-11-29 | T | ANWM, seed 0 and seed 1, 55 specs each in 3 shards | A10G | est. 7.8 | est. 8.6 | 210-260 s/clip measured in the logs |
| 2026-11-29 | T | frozen GeoCalib reader on every delivered clip | A10 | est. 1.0 | est. 2.5 | 4 shards per (model, tag) |
| 2026-11-29 | T | DPVO rotations on every delivered clip | A10 | est. 0.5 | est. 1.2 | N04 settings, 90 deg FOV assumption |
| 2026-11-29 | T | Voyager weights download (80.9 GB) | CPU 16 | 0.07 | ~0.05 | ungated; `awmv-t-weights/voyager` |
| 2026-11-29 | T | Voyager image build + one conditioning-render attempt (MoGe missing `utils3d.pt`) | T4 / build | ~0.3 | ~0.15 | recorded as a build failure, not a model failure |

**Track T actual (from `modal billing report --start 2026-11-29 --end 2026-11-30` at the
cut-off): USD 25.24 total** — SolarWM 4.60 (105 clips, 0.0438/clip), SANA-WM 6.76 (55 clips,
0.1229/clip), ANWM 8.52 (110 clips, 0.0775/clip, all black, see `reports/T1`), GeoCalib readers
2.24, DPVO rotations 1.33, the Voyager replacement attempt 1.77 (no clip), collect 0.02. That is
72 % of the 35 USD ceiling. The wall-time estimate above (30.0 USD) overstated the billing by
1.2x, consistent with the project note that wall-time arithmetic overstates real spend; the
Voyager line came in under its 4.00 USD allowance because it stopped at the build.
## Track N2 — verdict tiers on the propagated lean (2026-11-23)

Ceiling for this track: **25 USD** (handoff 28). Track N had spent 4.45 USD before this branch
(0.41 round 1 + 4.04 round 2, above). No new GPU job, volume or R2 write was created: every N2
number is a CPU reanalysis of the stored N05 reader scores, the stored DPVO poses and the stored
H04 reader/path data.

| date | track | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-23 | N2 | N07 (F0/sign/C2/coherence, 5 arms × 2 draws × 200 clips) | — | 0 (CPU ~20 s) | **0.00** | local CPU |
| 2026-11-23 | N2 | N08 (two-draw aggregation, 80 clips) | — | 0 (CPU ~2 s) | **0.00** | local CPU |
| 2026-11-23 | N2 | N09 (Part C, 78 H04 clips) | — | 0 (CPU ~2 s) | **0.00** | local CPU |

**N2 spend: 0.00 USD.** Track N total after N2: **4.45 USD** of its 30 USD ceiling; the 25 USD
ceiling of this handoff is untouched (24.94 USD unspent).

## Track N3 — path-anchored start (2026-11-24)

Ceiling for this track: **15 USD** (handoff 29). Nothing was estimated above 5 USD because nothing
needed a GPU: every N3 number is a CPU reanalysis of the stored Track N truth, reader scores and
DPVO poses, the UZH mocap truth and the TII mocap CSVs. No Modal app, volume or R2 write was
created, and no long job was run detached.

| date | track | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-24 | N3 | N3A anchor availability (200 clips + 14 UZH + 8 TII) | — | 0 (CPU ~20 s) | **0.00** | local CPU |
| 2026-11-24 | N3 | N3B anchored tiers (10 arms × 2 draws × 200 clips) | — | 0 (CPU ~12 s) | **0.00** | local CPU |
| 2026-11-24 | N3 | N3C drift flag (2 draws, 200 clips) | — | 0 (CPU ~17 s) | **0.00** | local CPU |
| 2026-11-24 | N3 | N3D fallback coverage | — | 0 (CPU ~2 s) | **0.00** | local CPU |

**N3 spend: 0.00 USD.** No billing check was needed (`modal billing report` covers only Modal
spend, and no Modal resource was created or used). Track N total across N, N2 and N3: **4.45 USD**.

## Track P — rate consistency and thrust envelope (2026-11-25)

Ceiling for this track: **3 USD** (handoff 30). Nothing was estimated above 5 USD because nothing
needed a GPU: P0, P1 and P2 are CPU reanalyses of stored truth paths, stored DPVO rotations and
the sim manifest. No Modal app, volume or R2 write was created and no detached job was run.

| date | track | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-25 | P | P0 error budget (220 units, 8 noise draws) | — | 0 (CPU ~160 s) | **0.00** | local CPU |
| 2026-11-25 | P | P1 Check B (454 units incl. 234 generated) | — | 0 (CPU ~50 s) | **0.00** | local CPU |
| 2026-11-25 | P | P2 envelope (20 real flights, 222 paths) | — | 0 (CPU ~11 s) | **0.00** | local CPU |

**P spend: 0.00 USD** of the 3 USD ceiling. No billing check was needed.

## Track S — drift-robust Check B (2026-11-29)

Ceiling for this track: **3 USD** (handoff 35). Nothing needed a GPU: S1 is a reanalysis of
stored truth paths, stored DPVO rotations and the sim manifest. No Modal app, volume or R2 write
was created and no detached job was run.

| date | track | job | GPU | hours | USD | notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-29 | S | S1 five variants + controls + 45° diagnosis (454 units) | — | 0 (CPU ~3.5 min) | **0.00** | local CPU |
| 2026-11-29 | S | S1 secondary (LOO, mount strata, step errors, mount control) | — | 0 (CPU ~35 s) | **0.00** | local CPU |

**S spend: 0.00 USD** of the 3 USD ceiling. No billing check was needed.

## Tasks 3 and 4: second tilt method and reader after compression (2026-12-25)

Ceiling for the handoff: **10 USD**. Costs are from `modal billing report --for today --resolution h`.

| date | task | job | GPU | clips | USD |
| --- | --- | --- | --- | --- | --- |
| 2026-12-25 | 3 | `awmv-t3-rotations`, T01 camera motion at the picture's focal length | A10 | 160 | **0.52** |
| 2026-12-25 | 3 | `awmv-n-rotation --which gen --fov 121.89`, H04 control | A10 | 234 | **0.22** |
| 2026-12-25 | 4 | `awmv-t4-compress`, one-clip tests | A100-80GB, A10 | 2 | **0.27** |
| 2026-12-25 | 4 | `awmv-t4-compress`, SolarWM and SANA-WM autoencoders and tilt reading | A100-80GB, A10 | 96 | **5.28** |

**Spend: 6.29 USD** of the 10 USD ceiling. Tasks 1, 2, 5, 6 and 7 used no GPU. New Modal volume:
`awmv-t4-results`. New folders on existing volumes: `t01/poses_fov122`, `poses/gen/fov122`.

## Night 2: clean two-generator set T12 (2026-12-26)

Ceiling for the night: **18 USD** new, no launch at 15 USD. Start: 6.29 USD already spent. Costs are
from `modal billing report --start 2026-12-25 --end 2026-12-28 --resolution h`.

| date | step | job | GPU | clips | USD |
| --- | --- | --- | --- | --- | --- |
| 2026-12-26 | 4, 5 | `awmv-t12-solarwm`, pilot and full run, two pictures | A100-80GB | 91 | **5.14** |
| 2026-12-26 | 4, 5 | `awmv-t12-sana`, pilot and full run | A100-80GB | 33 | **4.80** |
| 2026-12-26 | 4, 5, 6 | `awmv-t12-readers` | A10 | 149 readings | **1.54** |
| 2026-12-26 | 4, 5 | `awmv-t12-rotations` | A10 | 157 tracks | **1.07** |
| 2026-12-26 | 6 | `awmv-t12-h04-reader`, H04 correct arm at 58.11 degrees | A10 | 79 | **0.31** |

**Spend: 12.87 USD.** Total since 25 December: **19.16 USD**. Outputs are under `t12/` on the
volume `awmv-t-results`.

## Night 3: how small a tilt error, T13 (2026-12-27)

Ceiling for the night: **30 USD** new, no launch at 26 USD. Start: 19.16 USD already spent since 25 December. Costs are
from `modal billing report --start 2026-12-25 --end 2026-12-29 --resolution d`.

| date | step | job | GPU | what | USD |
| --- | --- | --- | --- | --- | --- |
| 2026-12-27 | 3, 6, 7 | `awmv-t13-solarwm` | A100-80GB | 110 clips: pilot 4, test 24 + 58, second seed 24 | **5.60** |
| 2026-12-27 | 3, 6 | `awmv-t13-sana` | A100-80GB | 52 clips: pilot 5, test 24 + 23 | **6.59** |
| 2026-12-27 | 4, 6, 7 | `awmv-t13-read` | A10 | tilt reader on about 940 clip versions | **9.22** |
| 2026-12-27 | 4, 6, 7 | `awmv-t13-motion` | A10 | about 3,000 camera-motion runs | **2.41** |
| 2026-12-27 | 3, 7 | `awmv-t13-quality`, `awmv-t13-vquality` | A10, CPU | picture quality | **0.32** |
| 2026-12-27 | 2, 3 | `awmv-t13-level`, batch checks | A10 | level test of photos, reader check | **0.06** |

**Spend: 24.20 USD.** Total since 25 December: **43.36 USD**. New outputs are under `t13/` on the volume `awmv-t-results`.

## Night 4: a check that others can use, T14 (2026-12-28)

Ceiling for the night: **25 USD** new, no launch at 22 USD. Start: 43.36 USD already spent since 25 December. Costs are
from `modal billing report --start 2026-12-25 --end 2026-12-31 --resolution h`.

| date | step | job | GPU | what | USD |
| --- | --- | --- | --- | --- | --- |
| 2026-12-28 | 3, 7 | `awmv-t14-solarwm` | A100-80GB | 67 clips: test 24 + 16, second seed 24, seed 44 of three suspects | **4.37** |
| 2026-12-28 | 7 | `awmv-t14-sana` | A100-80GB | 40 clips: test 24 + 16 | **5.23** |
| 2026-12-28 | 1, 3, 5, 7 | `awmv-t13-read` | A10 | tilt reader on 566 clip versions | **4.82** |
| 2026-12-28 | 1, 3, 5, 7 | `awmv-t13-motion` | A10 | 647 camera-motion runs | **0.92** |
| 2026-12-28 | 1, 7 | `awmv-t14-uzh`, `awmv-t13-level` | CPU, A10 | 9 full UZH flights, level test of photos | **0.02** |

**Spend: 15.35 USD.** Total since 25 December: **58.71 USD**. New outputs on the volume `awmv-t-results`: `t14/`, `t13/read/t14_*`, `t13/motion/t14_*`.

## T15 quick run (2026-12-28)

**0.00 USD.** No Modal compute. Only `modal volume ls` and `modal volume get`. Total since 25 December stays **58.71 USD**.
