# T4 — Tilt reader after generator VAE compression

Pre-registration `configs/t4_reader_compression_prereg.yaml` (committed before any compression or reader row was computed). Code `remote/t4_compress.py`, `experiments/t4_common.py`, `experiments/t4_score.py`. Results under `results/t4/`; every number in this report is generated from `results/t4/summary.json`, `gain.csv`, `per_scene.csv` and `clips.csv` by `experiments/t4_report.py`.

## Decision

**SolarWM-5B (Wan2.2 VAE) FAILS (scene spread 0.289 > 0.20).**

**SolarWM-5B (Wan2.2 VAE): FAIL.** On the eligible correct development clips the median corrected tilt gain is **0.944** before and **0.938** [0.917, 0.969] after compression. Limit 1 (median ≥ 0.70): PASS (0.938). Limit 2 (scene spread ≤ 0.20): FAIL (0.289; per-scene medians range from 0.727 in scene 105 to 1.016 in scene 101).

**SANA-WM (LTX-2 VAE): PASS.** On the eligible correct development clips the median corrected tilt gain is **0.940** before and **0.912** [0.838, 0.981] after compression. Limit 1 (median ≥ 0.70): PASS (0.912). Limit 2 (scene spread ≤ 0.20): PASS (0.196; per-scene medians range from 0.798 in scene 104 to 0.994 in scene 101).

**Consequence (handoff rule):** no statement about how much a model tilts.

## Question and pre-registered rule

Does the T01 GeoCalib tilt reader still recover the commanded (required) tilt gain from footage after it has passed through a generator's own video autoencoder? The two generators are SolarWM-Wan2.2-5B (Wan2.2 3D VAE) and SANA-WM (LTX-2 VAE). Only the VAE encode–decode pair is tested: no denoising or generation is run. The limits are the handoff's, unchanged:

* median corrected tilt gain on eligible correct clips after compression ≥ 0.70;
* the six development scene medians after compression differ by ≤ 0.20 (max − min).

Corrected gain is `experiments/t3_common.py::score` (identical maths to T01): for each clip, required lean is the commanded lean interpolated on the 81 window frames and depicted lean is `depicted_lean_from_gravity(gravity_up_cam, R_cb)`; the gain is the sum over pitch and roll of cov(required, depicted) / sum of var(required), each axis with its own intercept. Eligibility is the T01 rule on required lean (n ≥ 24, principal spread ≥ 2° at least 12 frames and at least 20 % of frames with required tilt ≥ 10°). Intervals are 5,000 scene-cluster bootstrap draws (seed 1) and are labelled descriptive because there are six scene clusters.

## Setup

**Data.** Development split only: `configs/sim_splits_frozen.json`, 200 clips in `results/n05/clips.csv`, `data/n05/videos` sha256-checked against it, `data/n05/gt` for the commanded `lean_req`. No held-out clip or held-out real flight is read (`results/t4/clips.csv`: all 48 ids have frozen split `dev`).

**Clip selection.** The 24 feasible development clips that are eligible under the Q3 report (`results/q/q3/budget.json`) are the correct arm. For each of the six scenes and each of the two defect conditions (`tilt_removed`, `mirrored_roll`) the first two clips by (T01 whole-clip eligibility, clip_id) form the defect arms: 12 tilt-removed and 12 mirrored-roll clips. Total 48 clips (`results/t4/clips.csv`).

**Window.** Each clip is cut to its best 81-frame (5.0625 s) window sampled at 16 fps (nearest 30 fps source frame, half up); the window start maximises the principal spread of the commanded required lean over the 81 frames, using no reader output. Eligibility on those windows: 24 of 24 correct, 6 of 12 tilt removed, 6 of 12 mirrored roll (36 of 48).

**Compression.** Frames are scaled by height to the generator input size and edge-padded at the sides (SolarWM 864×480 from 640×360; SANA-WM 1280×704), so the centre square and its 199.111 px focal at 224 are unchanged. SolarWM uses the release's own Wan2.2 VAE (`Wan5BVAE` from Junchao-cs/SolarWM commit `bef02908`, `solarwm/SolarWM-5B-base/vae/Wan2.2_VAE.pth`, bfloat16, posterior mean); SANA-WM uses its release builder (`NVlabs/Sana` commit `3c6650a6`, `sana/vae`, weight dtype from `sana/config.yaml`, framewise encode/decode, tiling). Before and after frames are saved losslessly as PNG.

**Reader.** The T01 feed unchanged: GeoCalib pinhole weights, 224×224 centre square crop, focal prior 199.111 px at 224 (2·degrees(atan(112/199.111)) = 58.72° focal field of view; the source clips are 640×360 with a 90° horizontal view, f = 320 px at 640 width). Identical settings on the before and after frames of both models.

**Checks.** The clip list is dev-only and its 48 local videos match `results/n05/clips.csv` sha256 (`experiments/t4_common.py::verify`); every compressed clip yields 81 before and 81 after PNG frames of the expected size and every reader pass yields 81 rows; reader rows with zero frame std or a non-finite gravity vector are dropped (frames count recorded per clip in `gain.csv`). One-clip tests on `i02_dev_002` for both models and reader passes ran before the full run.

## Results

### SolarWM-5B (Wan2.2 VAE)

| arm | eligible clips | median gain before [95 %] | median gain after [95 %] | median after pitch / roll | after − before |
| --- | --- | --- | --- | --- | --- |
| correct | 24 | **0.944** [0.930, 0.968] | **0.938** [0.917, 0.969] | 0.908 / 0.954 | **−0.001** [−0.002, 0.002] (n=24) |
| tilt removed | 6 | **−0.001** [−0.061, 0.026] | **−0.000** [−0.060, 0.034] | 0.021 / 0.002 | **0.001** [−0.002, 0.009] (n=6) |
| mirrored roll | 6 | **−0.447** [−0.775, 0.896] | **−0.448** [−0.772, 0.897] | 0.986 / −0.996 | **0.001** [−0.000, 0.003] (n=6) |

Per-scene medians of corrected gain on eligible correct clips (`results/t4/per_scene.csv`):

| scene | eligible clips | before | after |
| --- | --- | --- | --- |
| 101 | 3 | 1.017 | 1.016 |
| 102 | 6 | 0.967 | 0.967 |
| 103 | 3 | 0.930 | 0.917 |
| 104 | 6 | 0.800 | 0.801 |
| 105 | 2 | 0.730 | 0.727 |
| 106 | 4 | 0.896 | 0.895 |

**Verdict SolarWM-5B (Wan2.2 VAE):** median gain after **0.938** [0.917, 0.969] (pass criterion ≥ 0.70), scene spread 0.289 (fail criterion ≤ 0.20): **FAIL**.

### SANA-WM (LTX-2 VAE)

| arm | eligible clips | median gain before [95 %] | median gain after [95 %] | median after pitch / roll | after − before |
| --- | --- | --- | --- | --- | --- |
| correct | 24 | **0.940** [0.923, 0.968] | **0.912** [0.838, 0.981] | 0.989 / 0.900 | **−0.011** [−0.032, −0.008] (n=24) |
| tilt removed | 6 | **0.001** [−0.059, 0.026] | **−0.008** [−0.052, 0.024] | 0.000 / −0.008 | **−0.002** [−0.007, 0.007] (n=6) |
| mirrored roll | 6 | **−0.446** [−0.774, 0.896] | **−0.395** [−0.784, 0.922] | 0.985 / −0.953 | **0.023** [−0.010, 0.052] (n=6) |

Per-scene medians of corrected gain on eligible correct clips (`results/t4/per_scene.csv`):

| scene | eligible clips | before | after |
| --- | --- | --- | --- |
| 101 | 3 | 1.015 | 0.994 |
| 102 | 6 | 0.967 | 0.961 |
| 103 | 3 | 0.923 | 0.913 |
| 104 | 6 | 0.802 | 0.798 |
| 105 | 2 | 0.729 | 0.977 |
| 106 | 4 | 0.895 | 0.833 |

**Verdict SANA-WM (LTX-2 VAE):** median gain after **0.912** [0.838, 0.981] (pass criterion ≥ 0.70), scene spread 0.196 (pass criterion ≤ 0.20): **PASS**.

## Interpretation and caveats

* Both models' pass/fail outcomes are read only from the eligible correct clips after compression, as pre-registered; before-compression numbers are shown for comparison. Pooled median gain stays high for both models (before to after change is small), but the scene-spread limit is evaluated on the six per-scene medians after compression, not on the pooled median.
* The scene spread starts above the 0.20 limit on the uncompressed before frames for both models (0.287 SolarWM, 0.286 SANA). The spread therefore comes from the reader and the scenes, not from compression, and compression costs little: the pooled median gain changes from 0.944 to 0.938 for SolarWM and from 0.940 to 0.912 for SANA.
* **SANA's spread did change** (0.286 before to 0.196 after), and it changed only because scene 105 (2 eligible clips) moved from 0.729 to 0.977; its pass on the spread limit is therefore fragile.
* In scene 105 the selected mirrored-roll clips (i02_dev_112, i02_dev_118) are straight accel_brake runs with no required roll (the commanded roll component is exactly zero), so mirrored roll is not a defect there; the reader reads gain 0.793–0.999 on them; the negative roll median on the mirrored-roll arm comes from the eligible clips in scenes 101 and 102, which have nonzero required roll.
* Intervals resample six scene clusters with replacement and are descriptive; they describe between-scene spread, not a sampling distribution over flights.
* The compression is one VAE encode–decode pass on clean resized frames. Real generated clips differ by the diffusion trajectory, prompt conditioning and generated camera geometry, none of which is tested here; a passing result says the reader's tilt evidence survives the autoencoder, not that it survives generation.
* The reader is given a fixed 199.111 px focal prior; the generator input frames were isotropically scaled by height and edge-padded, so this prior remains exact for the centre square, and no anisotropy is introduced.
* The tilt-removed and mirrored-roll arms are secondary: they report whether the reader's gain stays near zero and its roll gain negative after compression on known-defect clips.

Only one VAE pair passes both limits on development clips; report each model separately and do not pool.

## Reproduction

```
pixi run modal run remote/t4_compress.py::main --model solarwm --tag run1
pixi run modal run remote/t4_compress.py::main --model sana --tag run1
pixi run python scripts/pull_volume.py awmv-t4-results t4/run1/depicted results/t4/readings
pixi run python experiments/t4_score.py
pixi run python experiments/t4_report.py
```

Files: `results/t4/clips.csv` (48 clips, windows, eligibility), `gain.csv` (per clip, model, pass, arm), `per_scene.csv`, `summary.json` (all table values, intervals, verdict), `readings/` (raw reader rows).
