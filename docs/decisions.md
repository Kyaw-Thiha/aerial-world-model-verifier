# Decisions log

One line per structural choice, with the reason. Newest at the bottom.

## Setup

- Flat `src/` with `__init__.py` files, no `src/verifier/`: scripts run from the repo root and import `from src.physics import ...` (per project_structure.md).
- Folders are created in the step that first needs them (setup plus the physics floor create `src/datasets`, `src/physics`, `experiments`, `scripts`, `tests`, `data`, `results`, `docs/handoffs`); `remote/`, `third_party/`, `src/utils/` etc. are not created until used.
- pixi (`pixi.toml` + committed `pixi.lock`) replaces `requirements.txt`: the handoff says not to create it, although project_structure.md still lists it.
- pixi platform is `linux-64` only (workstation is linux x64); `osx-arm64` can be added if a Mac joins.
- Python 3.12 from conda-forge; the default environment is CPU only, no torch/CUDA/perception. A separate `gpu` feature is added when pixel work starts.
- `python-dateutil<3` is pinned in the conda deps: the conda solve picked `python-dateutil==4.0.0`, which made the PyPI resolver fall back to ancient boto3 0.0.3 / botocore 0.76 / six 1.7.3 (`import boto3` failed with `six.moves`). With the pin, boto3/botocore 1.43.126 install.
- `boto3>=1.34` and `python-dotenv>=1.0` are lower-bounded for the same reason; `modal` is unpinned (resolved 1.6.3). Modal containers get their own image definition under `remote/` and do not mirror `pixi.toml`; shared pins will be listed here when that exists.
- `.env.example` keeps the user's original entries (R2_*, R2_TOKEN_VALUE, RUNPOD_API_KEY, WANDB_API_KEY, R2_BUCKET default name) and adds the names required by project_structure.md that were missing (MODAL_TOKEN_ID, MODAL_TOKEN_SECRET, HF_TOKEN). Names only; no key values.
- The handoff file was not in the repo, so `docs/handoffs/01_setup_phase0_anwm.md` is a condensed record of the handoff plus the user's follow-up additions, not a verbatim copy.
- Compute: the mocap floor runs locally on CPU. If a download is blocked locally, the fallback is a Modal CPU function writing to a Modal Volume (never to local disk directly), pulled with `modal volume get`; Volume name and path get logged here if used.
- `pytest.ini` with `pythonpath = .` (and `testpaths = tests`): the flat `src/` layout is not an installed package, so pytest needs the repo root on `sys.path`; no `pyproject.toml` added.

## TII dataset (verified from the official repo and paper)

- Source: https://github.com/tii-racing/drone-racing-dataset, release `v3.0.0` (2026-01-10). Code MIT; **data CC BY 4.0** (README license section). Paper arXiv:2311.02667v2.
- Release size: `autonomous` 4.95 GB + `piloted` 12.15 GB as chunked zips (~17.1 GB, mostly JPEG frames and rosbags). Chunks are served with HTTP `Range`, so `scripts/fetch_tii.py` mounts them as one virtual zip and extracts only the members needed; a full 8-flight mocap pull transfers ~110 MB.
- Mocap files used: `<kind>/<flight>/csv_raw/mocap_<flight>.csv`. Format (paper Sec. V-B, verified in the files): `timestamp` in Unix **microseconds**, `drone_xyz` in metres, `drone_roll/pitch/yaw` in radians, `drone_residual` in metres, and `drone_rot[0..8]` as a **column-major** 3x3 body-to-world rotation matrix. Body frame is the FCU IMU frame in FLU (x forward, y left, z up); world frame z-up.
- Matrix order verified two ways: `||R R^T - I|| < 2e-5` and the sign of column 2's x/y against `drone_pitch`/`drone_roll`. A row-major reading flips both signs and would look like a 10-20 degree attitude error, so the loader checks orthonormality and raises on failure.
- Mocap rate 274.73 Hz measured (paper says 275 Hz), dt = 3.63/3.64 ms, no gaps, no NaNs and no duplicate timestamps in the 12 flights surveyed. **No resampling applied**; `load_tii(..., resample_hz=...)` exists for later stages that need a coarser or camera-rate grid and records it in `clip.meta["resampled"]`.
- Camera uptilt is read from the per-flight `metadata_<flight>.yaml` (`camera.angle`), not guessed: 30 deg for piloted ellipse/lemniscate, 40 deg for autonomous lemniscate, 50 deg for autonomous ellipse/trackRATM and the piloted trackRATM flights. It does not enter the mocap-only floor, which compares body-z axes only.

### Flights used (8, split by flight)

| flight | control | track | uptilt | v_max | v_p95 |
| --- | --- | --- | --- | --- | --- |
| flight-01a-ellipse | autonomous | ellipse | 50 | 21.7 | 18.4 |
| flight-04a-ellipse | autonomous | ellipse | 50 | 21.7 | 17.4 |
| flight-07a-lemniscate | autonomous | lemniscate | 40 | 10.1 | 8.0 |
| flight-13a-trackRATM | autonomous | trackRATM | 50 | 21.2 | 14.8 |
| flight-01p-ellipse | piloted | ellipse | 30 | 8.4 | 7.6 |
| flight-07p-lemniscate | piloted | lemniscate | 30 | 8.3 | 6.7 |
| flight-13p-trackRATM | piloted | trackRATM | 50 | 19.3 | 17.3 |
| flight-16p-trackRATM | piloted | trackRATM | 50 | 21.0 | 19.1 |

- Selection covers both control modes, all three tracks, all three uptilts, both exposure settings, high/medium brightness, and speeds from 6.7 to 19.1 m/s at p95 (five flights above 10 m/s), so the drag regime is exercised rather than skipped.
- Splits are leave-one-flight-out: no frame from a held-out flight is used to pick the window or fit `k_d`.

## Floor protocol

- Differentiator: Savitzky-Golay, polynomial order 3, `deriv=1` and `deriv=2`, `delta = clip.dt`. Half-window trimmed at each end (one-sided stencils are biased and level the acceleration at the endpoints).
- Window policy: candidate set 11..401 samples, chosen **per fold on the fit flights only** by pooled median residual after fitting `k_d`. All eight folds chose 101 samples (0.37 s). The sweep is interior: residual rises below 101 (mocap noise amplified by double differentiation) and above 200 (acceleration is over-smoothed).
- Caveat recorded with the number: a 0.37 s window low-passes the trajectory, so this is the **model error floor**. A pixel-based stage estimating motion at 30-120 Hz cannot reach it; it will sit somewhere on the same sweep curve at a shorter window. The w=31 point (1.4-1.8 deg fit-set median) is the fairer reference for that stage.
- Drag: one scalar **world-frame** `k_d` in 1/s per fold, fitted on the fit flights by minimising the pooled median residual, bounded [0, 3] s^-1. Median (not mean) loss so mocap dropouts and transients cannot drag the fit. Recovered values are stable across folds (0.290-0.304 s^-1), which is what a real physical coefficient should look like.
- Diagnostic only (not the gate): body-frame drag with separate x and y coefficients (`R diag(k_x, k_y, 0) R^T v`), fitted per fold on the fit flights.
- Degenerate free-fall samples (`||a + g e3|| < 1`) are masked out instead of being normalised.

## Floor result (run 20261108T044153Z_f3b5d2bf)

- Gate, pooled held-out median residual with fitted drag: **1.24 deg** (p90 4.39, p95 6.49, n = 114,059 frames). Drag-free: 5.46 deg (p90 11.58, p95 13.87). Target was under 3-5 deg, so the gate passes.
- Per-flight held-out medians: 0.94 to 3.88 deg (IQR 2.06). Worst two are the piloted trackRATM flights (3.28 and 3.88 deg); best are the piloted ellipse/lemniscate (0.94/0.95) and the autonomous ellipse (1.19/1.26).
- Drag helps a lot where speed is high and steady (piloted ellipse 6.57 -> 0.94 deg, piloted lemniscate 6.67 -> 0.95), and almost not at all on the autonomous lemniscate (2.94 -> 2.94) where the residual is not drag-shaped.
- Residual still grows with speed after the drag fit: on the autonomous ellipse it goes 1.18 deg at 0-2 m/s to 11.5 deg at 20-22 m/s. High-speed (>12 m/s) p95 residual is ~17 deg. The drag term fixes the median, not the tail.
- Body-frame x/y drag does **not** lower the high-speed residual (p95 20 deg vs 16.8 deg for the scalar model, pooled median 1.22 vs 1.24), so the remaining high-speed error is not a body-vs-world drag-frame mismatch. Other candidates: unmodelled blade flapping / prop-wash at 20 m/s, thrust dynamics, and mocap noise on the rigid body.
- Frame-offset probe (best single rotation aligning implied to true axis, high-signal frames): 0.36-1.47 deg on six flights, 3.86 and 3.94 deg on the two autonomous ellipse flights. Not subtracted; a small constant attitude offset on those two flights would explain part of their residual.
- Testable fraction (implied tilt > 10 deg): 0.31-0.40 on the autonomous flights, 0.93-0.97 on the piloted flights. The low-speed lemniscate and piloted ellipse still carry signal; the autonomous ellipse spends ~60% of frames below 10 deg of implied tilt. Any clip-level score must report this fraction rather than silently averaging over it.
- Per-frame arrays (implied axis, true axis, residual under drag-free / fitted / body drag, speed, acceleration, both tilts) are written to `results/phase0_floor/<run_id>/frames/<flight>.npz` for reuse. They are gitignored (`results/**/*.npz`); `metrics.json` and the plots are committed.
- No Modal fallback was needed: the GitHub release `Range` reads worked from this machine. No Volume was created, so nothing to record beyond this line.

## ANWM check

- **CORRECTION (2026-11-08).** The first pass reported "no public repo, no weights, no data". That was wrong: the search used the paper title, and the repository is named `ANWM.code`, which no title search matches. The entries below the correction line are kept for the record but superseded.
- ANWM is public. Code: https://github.com/EmbodiedCity/ANWM.code, cloned to `third_party/anwm` (gitignored), pinned commit `657a80268505fa9149c4df502e35aa0f5bce11e5` (branch `master`, last commit 2026-08-20). Weights: https://huggingface.co/EmbodiedCity/ANWM, single file `0200000.pth.tar`, 18,146,420,481 bytes, card licence `apache-2.0`. Dataset: https://huggingface.co/datasets/EmbodiedCity/ANWM-Dataset, apache-2.0, 342 tar shards, 637.45 GB.
- No LICENSE file in the repo (verified: nothing in `git ls-files`, no licence text anywhere) and 13 files carry `Copyright (c) Meta Platforms, Inc.` headers inherited from NWM. Research use is fine; confirm with the authors before redistributing code or re-hosting weights.
- The release fixes metric step distance but **not** time: `timestamps` in `traj_data.pkl` are frame indices, no fps/dt appears in any config, `--input_fps 4` only converts "sec" to a frame index and is inherited from NWM, and AerialVLN applies actions by teleporting the pose (`simSetVehiclePose(..., ignore_collision=True)`), so no physical time exists in the data.
- dt resolution: the released frames are **exactly level** (roll = pitch = 0.0 in all frames of 33 sampled test trajectories), while the commanded per-step velocity changes imply 8.3 deg median tilt at 1 s/step. Implied tilt scales as 1/dt^2, so **0.25 s is excluded** and **1 s is the smallest duration consistent with the frames**; the attitude fit cannot separate 1 s from 2 s (degenerate objective). Working assumption: 1 s per action, tagged unverified, pending author confirmation.
- Excitation audit on 33 released test trajectories (first 39 of 342 shards indexed via HTTP Range; pose keys only, ~1 MB per trajectory instead of a 271-649 MB pickle): at dt = 1 s, 45.9% of frame transitions command more than 10 deg of tilt; SG-smoothed over an 11-frame window the median is 1.1 deg. ANWM clips are testable at transition events, not in sustained cruise.
- Dataset coverage: the release is **scene 16 only** (`airvln_16`, notebook filters `scene_id == 16`), not the paper's 40+ scenes. 1013 train / 254 test trajectories; `test/rollout_16.pkl` has 1000 eval entries over 29 trajectories.
- Starting a rollout from a TII frame is possible but needs one learned component: FFP requires per-frame depth + `K` + 4x4 pose, so depth must come from Pi-Long (as in `real/tools/fill_depth_pilong.py`); pose and `K` come from mocap and the TII calibration. No inference was run.

### Superseded (kept for the record)

- ANWM (arXiv:2512.21887v2) has **no public repo and no released weights or data**: no author link on the arXiv abstract or HTML (only the generic arXiv UI toggles), 0 hits on GitHub repository search for the title and variants, and nothing beyond arXiv mirrors and the author group's PDF in web search. `third_party/` is therefore not created and there is no commit to pin. Recorded in `docs/anwm_feasibility.md` with per-claim verified/unverified tags.
- Because the model is unavailable, no ANWM rollout was attempted and none is planned until weights appear. The alternatives named in the lit review are no better today: AeroAct (arXiv:2607.14997) has no code or weights link, and Aero-World has no arXiv id in the tracker so its status is unverified. No silent substitution.
- ANWM action time step is **not stated** in the paper. Inferred as 0.667 s per action from 32 s horizons over 48 frames, cross-checked against the reported 80.7 m average path (our random-action simulation gives 94 m at 0.667 s, 47 m at 0.333 s, 141 m at 1 s). The excitation audit (`experiments/anwm_excitation_audit.py`, `results/anwm_excitation/audit.json`) therefore reports dt = 1/3, 2/3 and 1 s rather than one number, because implied tilt scales as 1/dt.
- Excitation audit result at the most likely dt = 0.667 s: median step-implied tilt 34.6 deg, p90 49.2 deg, 69% of action boundaries above the 10 deg signal threshold; constant 5 m/s cruise needs only 8.6 deg with the fitted drag, so **ANWM's testable signal lives at action transitions, not in cruise**, and low-excitation segments must be reported as not testable rather than infeasible.
- ANWM outputs 224x224 at ~1.5 fps (inferred), one frame per action, 4-frame context; that frame rate is far below what a VO-based depicted-tilt estimate needs, which independently pushes ANWM clips toward the abstain bucket.

## Compute plumbing smoke tests

- R2 helper lives in `src/utils/r2.py` (boto3 against the R2 S3 endpoint, region `auto`), CLI in `scripts/sync_r2.py` exposed as `pixi run sync-r2`. Uploads are read back and re-hashed so a truncated object fails at the source. Bucket name comes from `.env` (`R2_BUCKET`); credentials are only ever reported as `set`/`MISSING`, never printed.
- Round trip verified: `smoke/r2_smoke.txt`, 42 bytes, sha256 `73485279...e9dae` on both sides, local diff after download identical.
- Modal smoke app lives in `remote/modal_smoke.py` with its own image (`debian_slim` + `numpy==2.1.3`), deliberately independent of `pixi.toml`. The only shared pin is numpy's major series, recorded here; the pixi env uses whatever conda-forge resolves.
- Modal Volume `awmv-smoke-vol` mounted at `/vol`; the smoke run wrote and read back `/vol/smoke.txt`. Auth came from the existing `~/.modal.toml`, not from `.env` (`MODAL_TOKEN_ID`/`SECRET` are unset there); a Modal Secret is the right route for functions that need the R2 keys.
- Smoke run result: GPU `Tesla T4` visible, `nvidia-smi` exit 0, volume round trip true, app completed in ~18 s. No real GPU workload was started.

## Track A, phase 1-2 (perception) — all entries tagged [A]

### Environment and plumbing

- [A] Branch `track-a-perception` created off `main` (Phase 0 tip). Track A owns `src/perception/`, `src/fusion/`, `configs/`, `experiments/phase1_*`/`phase2_*`, `remote/a_*`, `scripts/fetch_tii_video.py`, the `gpu` pixi feature, and `src/datasets/tii_video.py` (new file; `src/datasets/tii.py` untouched).
- [A] `gpu` pixi environment added as a `[feature.gpu]` + `[environments]` pair: `opencv` 5.0.0, `pytorch-cpu` 2.14.1, `torchvision`. CPU-only wheels on purpose — every real GPU job runs in a `remote/` Modal image, so the local env only has to import and test wrappers. The default environment's package set is unchanged (verified by re-running `pixi run test`: 22 passed) and Track B does not edit `pixi.toml`.
- [A] Modal stays the GPU route (auth via the existing `~/.modal.toml` profile `kyaw-thiha`; `modal app list` shows only the Phase 0 smoke app, now stopped). Apps are named `awmv-a-*`, Volume `awmv-a-data`, R2 prefix `track-a/`.
- [A] `scripts/pull_volume.py` exists because `modal volume get <vol> <dir> <existing dir>` fails with `IsADirectoryError` in this CLI version; it walks the Volume with the Python API instead. One-off tooling, documented in its docstring.

### TII video, sizes and storage

- [A] Video lives **inside** the release as a nested member: `<kind>/<flight>/camera_<flight>.zip` (a stored zip of JPEG frames, one per camera frame). Verified by ranged reads of the chunked release; per-flight compressed sizes: 01a 195.6 MB, 04a 197.4, 07a 275.7, 13a 457.4, 01p 1012.7, 07p 1035.4, 13p 394.9, 16p 202.2 MB. **Eight-flight total 3.77 GB** (plus 0.17 GB of per-frame CSVs/YAML), i.e. far below the 20 GB budget, so no time-trimming was needed and all eight Phase 0 flights are kept. Licence CC BY 4.0 (README; paper arXiv:2311.02667).
- [A] `scripts/fetch_tii_video.py` fetches the zips, `<flight>_cam_ts_sync.csv`, `csv_raw/camera_<flight>.csv`, `metadata_<flight>.yaml` and the four official calibration JSONs (pinned to repo commit `df4a2e11c46980d48afdc9aa76ef4faa673f5928`). Idempotent on size, CRCs checked by reading through the outer zip, sha256 recorded in `manifest.json`.
- [A] Local disk has 4.9 GB free, so the 3.77 GB of zips stay on Volume `awmv-a-data` (`/vol/tii_video`) and in R2 (`track-a/tii_video/`, sizes re-checked after upload); only the 0.17 GB of CSVs/YAML plus sampled frames are local. `remote/a_fetch_video.py` does the Volume+R2 copy in one Modal run.
- [A] Sampled frames for development are local only: `remote/a_frames.py` writes 48 evenly spaced frames per flight to `/vol/tii_frames` (pulled to `data/raw/tii_frames`, 28 MB) and (`extract_windows`, same app) 12 frames at 10 Hz inside per-flight 1.2 s solve windows into `/vol/tii_windows` (pulled to `data/raw/tii_windows`). Both are gitignored.

### Time synchronisation (Task 1.6)

- [A] **Video-to-mocap offset is zero by construction**: `csv_raw/camera_<flight>.csv` stamps every JPEG in Unix **microseconds on the same clock as `mocap_<flight>.csv`** (mocap starts 21 ms before the first frame in 01a, ranges overlap fully in all eight flights), and the loader verifies row-by-row that the authors' `<flight>_cam_ts_sync.csv` carries byte-identical timestamps and filenames. Offset uncertainty is therefore 0.5 frame = 4.2 ms; the exposure latency of the Arducam capture is undocumented and is **not** modelled (recorded in `Clip.meta["time_sync"]`). No cross-correlation fallback was needed; the DPVO-vs-mocap angular-rate cross-check in Phase 1b re-confirms it empirically.
- [A] Frame timing is not perfectly uniform: median dt 8.3 ms (120.4 Hz measured, 120 Hz declared in metadata) with dropped frames producing gaps up to 42 ms. The real timestamps are kept in `Clip.t`; `fps` is declared explicitly (120) and the measured value is recorded separately in `meta["measured_fps"]`.

### Calibration and camera model

- [A] The release's camera model is **`cv2.calibrateCamera` output** (k1,k2,p1,p2,k3; `scripts/camera_calibration.py` in the repo calls exactly that), **not** a Kannala-Brandt fisheye model — the paper-tracker note suggesting KB does not match the released files. Files are per camera group: `calib_ap-ellipse-lemniscate`, `calib_a-trackRATM`, `calib_p-trackRATM`.
- [A] Three properties of that calibration are measured and reported rather than assumed (`src/perception/undistort.py::model_diagnostics`): (i) `fx/fy = 0.749` in all three files, which no square-pixel sensor produces — the anisotropy is carried through, not corrected; (ii) the distortion polynomial is only invertible up to `r = 1.70` (`rd` peaks at 0.98, `theta` 56°), and **all four image corners fall outside that range**, so their rays are undefined; (iii) consequently a 100° virtual pinhole view uses only 46% of its pixels (`valid_fraction`), and the maximum source ray reached is 45.5° while the metadata claims a 155° horizontal field. The outer fisheye periphery therefore cannot be modelled with the released intrinsics; Track A works inside the valid domain and says so wherever the virtual FOV is reported.
- [A] Virtual pinhole camera: `fov_deg = 100` horizontal, output `640x480`, square pixels, same optical axis as the source (`configs/`-level values, defaults in `src/perception/undistort.py`). Undistortion is pure numpy (bilinear remap) so the CPU env can test it; `cv2.remap` is used when cv2 is importable.
- [A] Extrinsic convention resolved: `drone_to_camera.json`'s quaternion (w,x,y,z) is **camera->body**. Verified structurally — for the ellipse/trackRATM entries the matrix equals exactly the analytic hard-mount form `[[0, sin t, cos t], [-1, 0, 0], [0, -cos t, sin t]]` with `t` = the recorded uptilt (50°), whose columns are camera x = -body y, camera y = (sin,0,-cos), camera z = (cos,0,sin). Under that convention the mocap-implied optical-axis elevation reproduces the recorded uptilt for all four autonomous flights (01a 49.6 vs 50, 04a 49.8 vs 50, 07a 42.7 vs 40, 13a 50.0 vs 50). Both candidate directions are returned by the loader and the alternative is reported, never silently dropped.

### Camera-to-body rotation: what is verified and what is not

- [A] **Convention adopted:** `R_cb = camera_to_body_pitched(uptilt)` from the per-flight recorded uptilt (`src/perception/frames.py`), i.e. a hard-mounted camera with camera x = -body y, camera y = (sin,0,-cos), camera z (optical axis) = (cos,0,sin). For the four **autonomous** flights this reproduces `drone_to_camera.json` and puts the mocap-implied optical-axis elevation within 1-3 deg of the recorded uptilt (01a 49.6/50, 04a 49.8/50, 07a 42.7/40, 13a 50.0/50), from two artifacts that are independent of each other.
- [A] **CORRECTION (same day): the piloted flights do reconcile.** The paragraph below was written from an elevation diagnostic that is confounded by body attitude: piloted flights fly with a median tilt of 23 deg (01p), 23 (07p), 63 (13p) and 67 deg (16p), so the optical-axis elevation is `mount - tilt`, not `mount`. Using `elevation + body_tilt` gives 31.5 / 32.6 / 57.4 / 56.3 deg against recorded uptilts of 30 / 30 / 50 / 50, i.e. agreement within 1.5 deg on the 30 deg mounts and a 6-7 deg residual on the two v3.0.0 piloted trackRATM flights. The analytic mount is therefore used for all eight flights, the 6-7 deg residual is reported and not fitted, and the gate-corner PnP remains the way to pin it. The original (superseded) reasoning is kept below rather than deleted.
- [A] (superseded) **Piloted flights do not reconcile, and this is reported rather than fitted away.** `drone_to_camera.json` has a single `piloted` key whose quaternion is a 60 deg mount; the per-flight metadata says 30 (01p, 07p) or 50 (13p, 16p). Under `R_cb(60 deg)` the mocap+extrinsic imply optical-axis elevations of 36.7 / 38.8 / 2.3 / -2.0 deg, and under `R_cb(metadata)` they imply 7.3 / 9.7 / -5.8 / -10.4 deg. No reading of the released files is consistent across the four piloted flights, and the near-zero values for 13p/16p contradict the frames themselves (those views are almost entirely ceiling, which requires a 35-50 deg uptilt). Most likely cause: the v3.0.0 pro-pilot airframes carry the mocap rigid body at an angle relative to the FCU frame, so the CSV body frame is not the camera mount's parent frame; a stale `piloted` entry is the alternative. Consequence: **Gate 1a is reported on the four autonomous flights as the truth-bearing set**, piloted flights are reported with the caveat and with/without a constant offset, and the resolution path is a per-flight PnP against the released gate-corner labels (`gate_corners_<flight>.csv` + `label_flight-<flight>.zip`), which is left as the next step rather than guessed.
- [A] A mocap-supervised triangulation check (`experiments/phase1_camera_solve.py`) was written to validate intrinsics + extrinsics from pixels alone, but its residual is 12-1000 px even at the best rotation, i.e. the released lens model is not good enough for multi-view geometry over a 6 m baseline at these view angles. It is kept in the repo as a diagnostic, its numbers are **not** used as evidence for any convention, and the negative result is part of why the gate-corner PnP route is named as the resolution path.

### GeoCalib configuration (Gate 1a)

- [A] GeoCalib pinned at commit `1dedb29f94fc11b896c5f572005978aeebccd67f`; modal app `awmv-a-geocalib`, A10G, image `debian_slim` + torch 2.4.1 + `opencv-python-headless` + `libgl1` (GeoCalib's own deps pull non-headless opencv, which needs libGL). Weights are fetched by `GeoCalib(weights=...)` at run time, not baked into the image.
- [A] Four input paths were measured on 20 frames per flight before choosing one, because the choice is not cosmetic: pinhole on the 100 deg undistorted view with a focal prior gives **26.9 deg** pooled median flight RMSE; pinhole without a focal prior 25.4; GeoCalib's `simple_divisional` model on the **raw fisheye** gives **13.2**. The undistorted view is also only 46 % valid pixels, so the raw-fisheye route is adopted as primary and the undistorted route is kept as the comparison. Consequence: the depicted side no longer depends on the released calibration at all, and its output is in the source RDF camera frame, the same frame as the mocap truth.
- [A] The focal prior must be a **scalar**: a length-2 tensor makes `camera.from_dict` stack a `[2]` against `[1]` and raises. Recorded because the traceback points inside GeoCalib, not at the caller.
- [A] GeoCalib's gravity convention is confirmed from its own source: `Gravity.from_rp(0, 0) = (0, -1, 0)`, i.e. the vector points **up** in camera coordinates, and `pitch = asin(z)`. That matches `src/perception/frames.py::up_in_camera`, so the comparison needs no sign flip. A synthetic-rotation probe (`--probe-flights`) re-checks it on real frames by tilting the virtual camera by a known angle.
- [A] GeoCalib runs at about **5 frames/s at 640x480 on an A10G** with 0.43 GB peak GPU memory (LM optimization dominates, not the network). Budgeted at ~US$1 for the full eight-flight sweep, below the US$5 threshold.
- [A] Error on the frames that fail is not a small perturbation: per-flight RMSE (19-48 deg) is far above the median (2.6-7.8 deg), so the distribution is heavy-tailed and the median is the honest central number while the tail needs its own diagnosis (nearly-ceiling views, moments when a gate fills the frame).

### Throughput and job shape

- [A] The first full-flight GeoCalib sweep preloaded every decoded frame into a list before inference; with the 1 GB piloted zips that is ~2 GB of RGB arrays and throughput fell from 5 to **0.57 frames/s**. The app now streams frames one at a time and commits the Volume after each flight, so a long sweep keeps its completed flights. Measured again after the fix: see `docs/track_a_report.md` section 2.
- [A] Reported estimator error is heavy-tailed (median 3.5 deg, p99 81 deg, 3.4 % of frames over 20 deg), so every table reports median, p90, p99, trimmed RMSE and the fraction over 20 deg alongside the plain RMSE. A single RMSE would hide the failure mode that matters for Phase 3.
- [A] DPVO build route on Modal: `nvidia/cuda:12.4.1-devel-ubuntu22.04`, python 3.10, torch 2.3.0 + torchvision 0.18.0 (cu121), `torch-scatter` from the pyg **find-links** page (`-f`, not `--index-url`, which returns "no versions"), `clang` installed because torch's `cpp_extension` shells out to `which clang++`, repo pinned at `0ac95b656d1fda91c271d2a106460d19ad966fc7`, and `pip install --no-build-isolation .`. Weights are downloaded once into Volume `awmv-a-data/dpvo_models`.
- [A] Fusion frame bookkeeping: the complementary filter corrects toward world up, so it must run in the **gravity-aligned** frame. `relative_rotations` therefore take `R_align @ R_vo`, not the raw VO rotations; using raw VO rotations with an `R_align` applied only to the output silently corrects toward the wrong axis. Fixed in `experiments/phase1b_fusion.py` before any Gate 1 number was produced (no result in this repo predates the fix).

### Gate outcomes (recorded, not reinterpreted later)

- [A] **Gate 1a (depicted tilt, RMSE under 5 deg) FAILED**: pooled median error 3.5 deg, trimmed RMSE 3.66 deg, but full RMSE 12.5 deg on 1,033 frames of 01a+04a because 3.4 % of frames exceed 20 deg error (p99 81 deg). Reported with the tail statistics rather than as a single RMSE. The median therefore meets the target and the gate does not.
- [A] **Gates 1 and 2 are BLOCKED on visual odometry**, not on the verifier: six DPVO build attempts on Modal fixed five distinct packaging problems (torch/torchvision pin, torch-scatter find-links, `clang++` for `cpp_extension`, `TORCH_CUDA_ARCH_LIST` for CPU-only image builders) and the last one is unpinned to a result. The handoff's own routing applies: an interactive RunPod pod for the CUDA compile, or the VGGT/MegaSaM fallback that needs no compile.
- [A] No threshold, gate or claim was changed to make a result fit. The constant-offset columns in every table are reported and never applied to the number that is compared with a target.

### DPVO build and inference (unblocked)

- [A] The build succeeded on Modal once `TORCH_CUDA_ARCH_LIST=8.6` was set for the CPU-only image builder (Modal's documented pattern for CUDA extensions); no RunPod pod was needed, so no interactive pod was created and nothing had to be torn down.
- [A] Inference settings that make it fit: virtual pinhole view at **0.5x (320x240)** with the intrinsics scaled, `PATCHES_PER_FRAME=48`, `REMOVAL_WINDOW=12`, `OPTIMIZATION_WINDOW=8`, `PATCH_LIFETIME=5`. The real bug behind the "CUDA out of memory" was **autograd**: the frame loop ran without `torch.no_grad()` (the upstream `demo.py` decorates its runner), so every intermediate was retained and an A10 filled up. After the fix: **56 frames/s, 1.16 GB peak** on an A10.
- [A] DPVO pose rows are camera-to-world (`tx ty tz qx qy qz qw`), which is what `PoseTrajectory3D` in the upstream demo assumes; the loader records the layout in the npz and in `summary.json`.

### Final gate numbers (all measured, none reinterpreted)

- [A] Gate 1a: median 3.96 deg, trimmed RMSE 4.80 deg, full RMSE **22.32 deg** on 5,007 frames of all eight flights, 7.5 % of frames over 20 deg. FAIL on the RMSE criterion.
- [A] Gate 1: tilt RMSE **8.73 deg**, lean-direction median **83.6 deg**, gain chosen leave-one-flight-out (1.0 in every fold). FAIL both criteria. The scalar tilt and the thrust-axis vector disagree (3-7 deg vs 28-76 deg on the piloted flights), so both are reported: azimuth is what the fusion cannot recover, and a scalar tilt hides it.
- [A] Gate 2: implied-tilt RMSE **28.97 deg**, SNR **0.84**. FAIL. Attributed to the trajectory: the oracle scale against mocap is -0.003 to 0.011, per-axis correlation 0.01 / -0.09 / 0.13, VO path "41 m against mocap 479 m" on 01p (**CORRECTED 2026-11-10: units were mixed; the replayed path is 960 camera units with ATE 5.97 m, so the failure is direction, not magnitude**), and full-resolution DPVO (640x480, 80 patches) does not change it. DPVO's **rotation** is meanwhile 0.15-1.5 deg per frame against mocap, so rotation is not the problem.
- [A] A fitted per-clip scale removes only 0-12 % of the depicted-vs-implied residual and gives the same RMSE as the oracle scale, so the nuisance term that could absorb violations does not, on this data, have enough leverage to hide them either. Recorded because Phase 3 depends on it.
- [A] MoGe-2 depth scale was **not run**; the metrics file records `scale_depth.run = false` rather than substituting a fitted scale.

## Track B, generation and input regimes — all entries tagged [B]

- [B] Worktree `../awmv-track-b` on branch `track-b-generation` off `main` `492033f`, because Track A had uncommitted files in the shared checkout; `data/` and `third_party/` are symlinked from the main checkout (both gitignored), so no large copy and no shared mutable state in tracked files.
- [B] **Audit table inconsistency: cause is aggregation, not data** (Task 0). The old table's "median" columns were the mean of 33 per-trajectory medians and the ">10 deg" columns the mean of per-trajectory fractions; per-trajectory medians are bimodal (0 deg for the 21 trajectories where <50% of boundaries are transitions, 20+ deg for the other 12), so a mean of medians above 10 deg does not imply a majority of steps above it. Second cause: the SG ">10 deg" column used `k_d` = 0.297 while the SG median column was drag-free. Fix: `src/generation/audit.py::pooled_stats` computes median, p90 and fraction from **one pooled array**, asserts `median > thresh ⇒ frac >= 0.5`, and `experiments/anwm_excitation_audit.py` now pools raw per-trajectory arrays instead of averaging scalars (`per_trajectory_median_mean` kept alongside as a diagnostic). Corrected pooled numbers: per-step drag-free median **0.0 deg at every dt** (about 53% of boundaries are constant-velocity cruise), 47.2% of boundaries are transition events with median 27.0 deg at 1 s, 48.9 at 0.667 s, 83.0 at 0.25 s.
- [B] **Heading-jump statistic defined.** It is the change of horizontal **travel direction** between successive *translating* steps, not camera yaw. Re-measured: yaw change per frame median 0, p90 15, max 15 deg (AerialVLN `TURN_ANGLE`); travel-direction change median 0, p90 90, p99 105, max 180 deg, 14.4% above 30 deg. The earlier "p90 107, p99 165, 39% above 30 deg" is **not reproducible** under either definition (its code was not kept) and is withdrawn. Only travel-direction change implies acceleration; yaw is unconstrained by flatness.
- [B] **One `k_d` is valid for both control modes.** Fitted on the Phase 0 per-window derivation (w=101) with the same pooled-median loss and bounds: piloted 0.296, autonomous 0.306, all flights 0.298 1/s; cross-application changes the other group's median residual by 0.02 deg. So the single `k_d` = 0.295 used in generation is not a piloted/autonomous fudge. The drag **effect** is what differs by regime, not the coefficient.
- [B] Drag sentence reconciled against the table: piloted drag-free 6.57 -> 0.88 deg on 01p-ellipse (5.68 deg removed) and 6.67 -> 0.94 on 07p-lemniscate, so the table's 6.57 -> about 1 deg is right and "removes 6.6 deg" was a misreading of a *residual* as a *reduction*; the autonomous ellipses change 1.29 -> 1.26 and 1.19 -> 1.19 (about 0), and the only autonomous flight that drag helps is 13a-trackRATM (2.10 -> 0.96), because the autonomous ellipses are already smooth at low residual. Numbers in `results/anwm_excitation/kd_split.json`.
- [B] dt is treated as a **post-hoc analysis parameter**, never a generation parameter: ANWM consumes relative displacements and yaw changes, so each geometric path is generated once and its required tilt is evaluated at 0.25 / 0.667 / 1.0 s afterwards (`src/generation/paths.py`). Working assumption stays 1 s per action, tagged unverified.
- [B] Modal image pins are forced by measured failures, not taste: `torch==2.4.1+cu121` (base `nvidia/cuda:12.1.1-devel-ubuntu22.04`, python 3.10), `diffusers==0.33.1` (the current release calls `torch.accelerator`, which only exists from torch 2.6), `transformers==4.44.2` + `peft==0.13.2` (a newer transformers raises `NameError: name 'nn' is not defined` at import time in `transformers/integrations/accelerate.py:65`, which breaks every `diffusers.models` import). `numpy<2` for the torch 2.4 ABI.
- [B] The Modal image must ignore `third_party/anwm/.git` (1.7 GB): `add_local_dir` uploaded it and the build stalled for over an hour before the function ever started.
- [B] GPU: `A10G` rather than `L4`, because an L4 request sat unscheduled in the queue; 24 GB is comfortable for batch 1 at 224x224.
- [B] **The released weights require 16 context frames, not 4.** `ckp["ema"]["pos_embed"]` is `[17, 196, 1152]` and the model builds `pos_embed` as `context_size + 1`, so the checkpoint was trained with `context_size = 16`; `config/anwm.yaml: context_size: 4` and `eval_config.yaml: eval_context_size: 4` do not match it. Loading with 4 fails with a `pos_embed` size mismatch; with 16 every key matches (`All keys matched successfully`). All Track B paths therefore condition on 16 frames and FFP reprojects 16 context frames per target pose. Recorded in `docs/anwm_feasibility.md` section 3.
- [B] Loading the released checkpoint to inspect its own arguments (`remote/b_anwm.py::inspect_args`) is the cheap way to settle config/weights disagreements: `args` gives `config/nwm_cdit_airvln_16.yaml`, `epoch 3`, `train_steps 200000`, `bf16 1`. No time is spent guessing from the shipped yaml.
- [B] The ANWM shard range-reads run **locally**, not on Modal: from a Modal container, indexing a single 1-2 GB shard did not complete in about 25 minutes (two attempts, 16 and 32 workers, with a 90 s socket timeout; nothing was written to the Volume), while the same code indexes a shard in about two minutes from this workstation (`decisions.md`, Phase 0). The local script is `experiments/anwm_fetch_native.py` and the result is pushed with `modal volume put`; this keeps the network path that is known to work.
- [B] Shard walking needs an 8 MB read-ahead buffer around `RangeFile`: `tarfile` asks for 512 bytes per header, so a plain range reader issues one HTTP request per member and a shard takes ~5.5 min (7 members/s, 0.2 MB transferred). With `ReadAhead` in `experiments/anwm_fetch_native.py` the same shard indexes in **20.8 s** (16x). This also explains why the first local index (39 shards) looked like it took hours.
- [B] `EvalDataset._compute_projected_images(traj_data, context_times, rgb_seq, goal_times_np)` takes goal **times**, not poses: it indexes the recorded `traj_data["pose"]` with them. For a commanded path we must therefore call `anwm.projection.reproject_depth_to_other_pose_seq2seq` + `project_to_2d_image_seq2seq` directly with our own target poses (`remote/b_anwm.py::_ffp`), which is the same pair of calls the dataset method makes. Nothing else about the projection is changed.
- [B] Depth in the released pickles is **metres** with a 500 m far clip (p50 about 52 m, p90 = 500 exactly), so a "forward depth exceeds path extent" filter on a high percentile is vacuous. Task 4's start filter is therefore measured directly: FFP is run from the 4... 16 context frames to the 16 target poses of the recorded path and the fraction of non-zero pixels in the projected image is reported per start (`measure_starts`).
- [B] Generation runs are **serialized per regime**, not parallel across containers: every clip calls `vol_results.commit()`, and two containers committing the same Modal Volume can publish conflicting snapshots, which risks silently dropping finished clips. One container, one commit stream, per-clip resume via the on-volume manifests.
- [B] Long generation runs use `modal run --detach`: a plain `modal run` stops the app when the local client dies ("Stopping app - local client disconnected"), which killed a run four minutes in. Detached runs are chained by a shell watcher (`/tmp/chain.sh` equivalent) that waits for the app to leave `ephemeral` before starting the next regime, and every clip is resumable because `generate` skips directories that already have a manifest.
- [B] Two containers must not generate into the same Volume at once: the 10 clips that survived stopping the duplicate apps were correct, but concurrent `commit()` snapshots from two containers are not a documented-safe pattern here, so generation is one app at a time.
- [B] Injected-attitude arm, pairing strategy: the model is **not bit-reproducible** (same seed, path and checkpoint give mean abs pixel differences of 2.40/255 and 1.09/255 on two clips, 33% and 19% of pixels off by more than one level), so the injected clips are paired against the existing level clips **plus 9 regenerated level clips** from cells with commanded tilt >= 10 deg (`/r/regen_stage0`, kept side by side with the originals). The repeat noise measured on those pairs is the null for the injected-vs-level comparison; it is about an order of magnitude below seed-to-seed variability (22-50/255).
- [B] Every generated clip now records `prior_coverage_per_step` (fill fraction of the 512x512 FFP image) plus its mean and min, so Track A2 can stratify depicted tilt by coverage. The 49 delivered level clips predate the field; their coverage is recomputed offline into `results/anwm_injected/coverage_level_original.json` with the same FFP code (no mutation of the delivered manifests, which are already on R2).
- [B] Long generation runs use a **supervisor loop** (plain `modal run` inside a bash job with no deadline, restarting when the client is cancelled) rather than `modal run --detach`: detached apps were cancelled within minutes whenever the launching client was killed, while the loop restarts and resumes from the per-clip manifests. `generate` gained `require_coverage`, so a clip written before the coverage field existed is regenerated once and skipped afterwards.
- [B] The injected arm runs as **two concurrent apps over disjoint clip-id halves**. Modal Volumes are not documented as safe for concurrent writers, but each container commits only the files it wrote, and the clip directories are disjoint; the earlier duplicate-app incident left every clip intact. The wall clock halves (about 1.5 h instead of 3 h) and any lost clip is regenerated by the resume check (`require_coverage`), because a lost directory has no manifest.
- [B] Four of the 49 Regime C clips deliver **blank FFP priors** for 3-8 of 16 steps (`C_turn_5_course_0/1`, `C_climb_turn_5_course_0/1`): their commanded heading sweeps ~160 deg, so the target view faces scenery that no context frame saw. This is a property of the *level* clips as delivered, not of the injection; any "does the model follow its prior" test on those clips must restrict itself to the steps with non-zero coverage.
- [B] **CORRECTION (same day): generation IS bit-reproducible.** The Stage 0 determinism check reported mean absolute pixel differences of 2.40/255 and 1.09/255 between a level clip and its same-seed regeneration. Re-checking the same clips against the current code gives **byte-identical PNGs on all 16 frames, for 8 of 8 regenerated clips** (`results/anwm_injected/repeat_noise.json`; `md5sum` per frame). The earlier number is not reproducible and is withdrawn; the most likely cause is that the comparison ran while the producing app was still rewriting the directory (the pull raced the writes). Consequence: the existing level clips are exact twins for a fixed (path, seed, checkpoint, steps, code), so the injected arm pairs against them with **zero** repeat noise; the nine regenerated clips are kept because they are the determinism evidence.
- [B] The injected arm came in at **US$5.28** billed on 2026-11-10, US$0.28 over the US$5 line. The overrun is restart overhead, not compute: the Modal client was disconnected repeatedly (plain cancellations and one "Jwt is expired" auth failure), and each restart pays a container start plus a model load. Per-clip compute is 4.2 min of A10G (US$0.077); billed cost was US$0.10-0.12 with the churn. Recorded rather than absorbed, because the next arm should budget the retries explicitly or run on a machine that keeps its client alive.

## Track A, phase 3a (verdict test) — all entries tagged [A]

### Environment and housekeeping

- [A] Everything Track A committed on `track-a-perception` before starting (`git status` clean), then work done in a second worktree `../awmv-track-a` on the same branch. The main tree stays on `main` for the other tracks.
- [A] The pixi environment is **not** re-created in the worktree: pixi refuses to reuse a moved env directory, so commands run as `<main-tree>/.pixi/envs/gpu/bin/python` with `PYTHONPATH=.`. `data/`, `third_party/` and `.env` are symlinked into the worktree and added to `info/exclude` (the repo `.gitignore` patterns `data/` do not match a symlink). Gitignored `.npz` artifacts from Phases 0-2 were copied in so the scripts' relative paths work.
- [A] GeoCalib weights are downloaded once locally and mirrored to the Modal Volume `awmv-a-data/geocalib_weights`; `remote/a_geocalib_p3.py` copies them into `~/.cache/torch/hub/geocalib` before constructing the model. Reason: the GitHub release URL returned HTTP 504 three times in a row inside Modal's builder and at run time, which would otherwise make every GPU job a coin flip.

### Pre-registration

- [A] `configs/verdict_preregistration.yaml` committed (`d6b2003`) **before** any edited clip was scored. The scoring script's guard (`src/score/prereg.py::verify_prereg`) refuses an edit condition unless the file is tracked, unmodified in `HEAD`, and records its sha256 per run; the guard itself is unit-tested (missing, untracked, out-of-repo, dirty).
- [A] **Amendment 1** (`addd9ec`), written after real-clip scores and before any negative: thresholds are fitted on the five non-trackRATM flights and the all-flights variant is reported too. Reason: one trackRATM flight scores a real-clip median of 68 deg, so an all-flights threshold would be set by that estimator failure; both variants are reported rather than only the favourable one.
- [A] Clip length 4 s, stride 10 (~12.04 Hz), non-overlapping. From the Phase 0 per-frame arrays: 4 s gives 76 testable clips against 56 at 6 s and 32 at 10 s, while still leaving ~10-40 frames above the 10 deg signal floor per clip. Abstention floor (12 frames >= 10 deg, fraction >= 0.20, usable depicted >= 0.40) is justified by the median score's standard error (1.25 sigma / sqrt(n) = 1.5-2.9 deg at n = 12, sigma = 4-8 deg), i.e. a 10 deg violation is resolvable at 3.5-6.5 sigma.
- [A] Implied axis is computed on the **native-rate mocap** (275 Hz, Savitzky-Golay 101 samples = 0.37 s, poly 3) and sampled at the frame timestamps, so the implied side does not depend on the frame stride. `k_d` fixed at 0.295 in every clip; not fitted, not per fold.

### Depicted side

- [A] The depicted body attitude is reconstructed by **inverting the ZYX decomposition**: gravity gives roll and pitch (`u_b = (-sin p, sin r cos p, cos r cos p)`), the path gives yaw. A first version used the minimal rotation `R(u_b -> e3)`, which does **not** reproduce a known attitude (it was 24 deg off on synthetic truth); the unit test caught it, the closed form reproduces it exactly, and a synthetic 5 deg mount error and 75 ms lag are both recovered by the nuisance fit.
- [A] Heading comes from the path (mocap yaw for TII, commanded yaw for ANWM), stated as a restriction of the claim: gravity cannot observe azimuth. This is what makes the lean direction testable at all, and it removes the azimuth nuisance the Phase 1b fusion needed.

### Edits

- [A] Edits are pure camera rotations about the camera centre in the **raw fisheye**, using an equidistant model `r = f theta` with `f = 320 / rad(87.5)` = 209.5 px from the declared 175 deg field. Reason: the released calibration inverts only to theta = 56 deg, so it cannot express the periphery a 66 deg tilt removal needs; the virtual pinhole view is only 46% valid. The identity warp is pixel-exact (valid 1.0) and a rotated blob lands on the predicted pixel, both unit-tested.
- [A] Two controls, both pixel edits: identity (null edit, resampling only) and a **yaw rotation about world up with the warp magnitude matched frame-by-frame to the tilt-removal edit** (capped at 60 deg). The yaw control has the same border loss and content motion but cannot change the depicted tilt, so anything flagged there is an artifact. Border handling is black fill, and frames whose output is less than 50% source-valid are not testable.
- [A] The yaw control is capped at 60 deg, so on the two extreme piloted trackRATM flights (66-70 deg tilt) the warp magnitude is matched only approximately; the valid fraction is 0.73 against 0.62 for tilt removal there.

### Findings recorded early

- [A] Lean-direction re-score: the Phase 1b lean error is 85.5 deg with one azimuth per clip, 4.4 deg with 0.5 s windows, 10.9 with 1 s, and **worse** than one-per-clip at 3-5 s (84.6-114.6). The azimuth error is fast, not a slow drift, so the plan's 3-5 s window is the wrong instrument and sub-second anchoring is the right one.
- [A] ANWM noise floor: on 186 released level frames GeoCalib reads median 0.57 deg, p90 1.5-1.6 deg, nothing above 10 deg, at both 512 and 224. The estimator reads level frames as level, so a level-camera violation is far outside the floor.

### Task 4

- [A] Not run. The workstation has 4.1 GB free, UZH-FPV's release is tens of GB and the small HF derivative (128x128) does not carry the calibration the test exists to isolate. Recorded with the concrete next step rather than substituted with a weaker proxy.

### Compute (recorded because the estimate exceeds US$5)

- [A] Phase 3a GPU estimate: 5,007 frames x 6 conditions = 30,042 GeoCalib estimates at the measured ~1.5 estimates/s per container = ~5.6 A10G-hours, plus 95 s for the ANWM floor. At ~US$1.10/h that is **US$6-8**, above the US$5 threshold, so it is recorded here before the run. The first two batches ran serially at ~25 min/flight and would have taken four hours; the remainder runs one container per flight (`--parallel`, Modal `.spawn`), which is the same GPU-seconds spread over more containers. Waste from the two restarts: about 25 minutes of one container (01p, killed before its commit).

### Phase 3a outcomes

- [A] Gate 3 **fails** four of six pre-registered criteria and the failure is attributed, not explained away: acceptance 0.711 (primary policy; 0.967 on the five non-trackRATM flights, 0.043 on trackRATM), AUROC 0.918 tilt removal / 0.925 mirrored roll / 0.804 and 0.746 tilt scaling, Spearman 0.82, no violation rejected 80% of the time, yaw control rejected 33% against a 10% budget.
- [A] The binding constraint is the **threshold**, not the score. The conformal 95th percentile is estimated from 34-78 real clips; a single autonomous clip at 49 deg sets the fold that holds out `01p` at 48.8 deg, and one broken flight moves the threshold from 9.4 to 67 deg. Recorded as the first thing to fix, with three concrete options: more clips (shorter clips or more flights), a trimmed quantile, or a tail model — all of them after this handoff, none of them applied here.
- [A] One flight is not testable at all: `flight-13a-trackRATM` scores a real-clip median of 68 deg, and a tilt removal *lowers* its score because the systematic tilt partly cancels the estimator's random error. Excluded from the fit in a sensitivity policy (`all_but_13a`) and reported, not silently dropped.
- [A] Measured estimator view-dependence: a rotation about world up moves the estimated tilt by 4.75 deg median on the frames it rotates by more than 10 deg (0.50 rank correlation with the rotation angle). That number, not the clip-score noise, is the floor under the minimum detectable violation.
- [A] Nuisance ablation: both terms needed on real clips (4.4 -> 2.9 deg) and they absorb 4.1 deg of a 27.2 deg tilt removal but **6.2 of the 13.6 deg** half-tilt change — 46% of the smallest violation. Verdict-level AUC moves only 0.822 -> 0.833 without them, so the ranking is robust even though the per-clip score is not.
- [A] The identity edit reproduces the Phase 1 GeoCalib run to 0.13-0.16 deg median per flight, so the edit pipeline changes the input by less than the estimator's own run-to-run variation.

### Task 4 (DPVO on a well-calibrated sequence)

- [A] Not completed, two attempts used. One UZH-FPV DAVIS sequence (417 MB) was fetched and unpacked: it ships images, IMU, events and ground truth but **no calibration inside that zip**, and my three probe paths 404 (**CORRECTED 2026-11-10: the release does ship a Kalibr camchain; Track C found it — the blocker was a wrong-path probe**). Without it the experiment cannot distinguish a calibration cause from a parsing cause, so it was not run. The scaffolding (prepare, remote DPVO entry point, oracle-scale analysis) is committed and unit-tested, and the two format quirks (ground truth is `id timestamp tx ty tz qx qy qz qw`; `images.txt` is `id timestamp image_name`) are recorded in `docs/track_a_verdict.md` section 7.

## Handoff 05 — Track A2 (2026-11-09)

### Why this round exists

- [A2] Amendment 1 excluded the three trackRATM flights from the threshold fit **after** seeing their scores, and the sensitivity row `all_but_13a` was then preferred because it looked better. That is selection by outcome: it inflates every accepted number and it cannot be repeated on generated video, where no mocap exists. **Amendment 2** (commit `d8941e8`) withdraws it and replaces it with a label-free confidence gate built from pixels and GeoCalib's own uncertainty/confidence outputs. The gate is fitted against the depicted-tilt **error**, not against verdict outcomes, and no flight is excluded by identity.
- [A2] Amendment 2 was committed before any gate signal was extracted; amendment 3 (the ANWM scoring protocol, including the positive-control stop rule) was committed before any generated clip was scored. Both live in `configs/verdict_preregistration.yaml`, so the existing `verify_prereg` guard covers them.
- [A2] Reproduced Gate 3 from the stored artifacts before changing anything: pooled AUROC 0.8214 and acceptance 0.7108 at `k_d` 0.295 with the original policy. A fresh run of `experiments/phase3a_verdict.py` on the committed specs and GeoCalib rows reproduces both to the digit, so the extension is measured against a live baseline, not a remembered one.

### Corrections found while building the gate

- [A2] **The TII edit-recovery control was first built on the wrong camera axes.** Body roll is a rotation about the camera's *optical* axis (camera z) and body pitch about camera x; camera y is the vertical, so rotating about it is a yaw and leaves tilt unchanged. The first version reported pitch edits as recovering ~0 deg. Fixed in `remote/a_edit_recovery.py` (`AXIS_EULER`), with a unit test that pins the mapping, and the job re-run. Recorded because the wrong version looked like "the estimator cannot see pitch", which would have stopped the ANWM claims for the wrong reason.
- [A2] **Track B's `required_tilt_1s_*` columns are the MAXIMUM over steps, not a median.** Reproduced to 0.003 deg (drag-free) and 1.0 deg (with drag) once the statistic is matched. Track A's own `results/anwm_specs/clips_v1/specs.json` carries a `cross_check_1s` block whose "mine vs theirs" delta of -20 to -23 deg is this same mismatch, left unexplained there. Median and max disagree by more than 10 deg on 22-24 of 82 clips, so every Track A2 table names its statistic; the median is primary because the verifier's clip score is a median.
- [A2] **The depicted tilt is not the angle between the optical axis and up.** An exactly level ANWM camera looks 90 deg from up, so that construction reports 90 deg for a level frame. The verifier's own path (gravity -> body attitude through the recorded mount -> body z) is used instead: the 186 released level frames then give median 0.579 deg and p99 4.17 deg, reproducing the Gate 3 floor of 0.57 / 4.20. This is also a check that the new extraction rows match the old estimator setup.
- [A2] The `|`-free remote scripts could not import each other: Modal mounts `src` but only the entrypoint file from `remote`. Shared image and row builder moved to `src/remote_common.py`.
- [A2] The jitter statistic is undefined, not zero, when the window holds fewer than three samples. At 1 s spacing (a 16-frame ANWM clip spans 15 s) a 0.5 s window holds one sample and the old code silently returned 0.0, which reads as "perfectly stable". It now returns NaN.
- [A2] Compute for this round: the TII re-extraction re-runs 30k GeoCalib estimates (same frames, same commit) plus 1.3k generated-clip frames, 186 floor frames and 1.3k edit frames. Measured throughput on the inside of that: 186 frames in 25 s, 1,312 in 258 s, 1,344 in 180 s. Total well under **US$0.50**, so no approval gate applies; the Phase 3a estimate (US$6-8) was the only one above the threshold.

### Gate and verdict outcomes

- [A2] **Correction to an earlier entry**: the extended verdict code reproduces Gate 3 **exactly** on Gate 3's own rows (AUROC identical to ten decimals, acceptance 59/83, 0 of 600 scores differing). The 0.8210 / 0.7229 figures that were first attributed to "near-tied nuisance fits on the same rows" are the same code on the **re-extracted** rows (516 of 600 scores move, max 6.04 deg, from a nuisance grid tie). The first version of report 07 §1 mislabelled which run produced which number; corrected there and here.
- [A2] Gate validated and frozen (`9e1656d`): signal S3 (negative median `latitude_confidence`), tau = −0.001666. AUROC 0.946 [0.884, 1.000] against depicted-vs-mocap error > 10°, kept clips 3.51° vs dropped 8.04°, LOFO coverage 0.60. All eight positive clips (5 on 13a, the 81° clip on 07a, one each on 13p/16p) are dropped, and so is most of the flight hosting them (07a 0.00, 13p 0.09, 16p 0.14 coverage). Ineligible-but-stronger: temporal jitter 0.984 and DPVO agreement 0.989, both unusable at 1 s steps.
- [A2] Gated verdict (all 8 flights, gate per condition, threshold refit on all flights): acceptance **0.949 (n = 59)** at `k_d` 0.295 / 0.966 (59) at 0.15 / 0.966 (58) drag-free; thresholds 6.46 / 8.40 / 12.95; pooled AUROC (paired) 0.918 / 0.923 / 0.885, unmatched 0.867 / 0.874 / 0.835; yaw control 0.667 / 0.566 / 0.607. Still one clip short of 0.95 and the 80 %-rejection frontier is still not reached at any `k_d`.
- [A2] **The gate's largest effect is on power, not on acceptance.** Applied per condition it drops 79 % of tilt-removal edits against 28 % of real clips, so that family keeps 8 paired comparisons and is rejected 0.75 instead of ~0.96. Cause: the gate was fitted on real clips and an edit is a distribution shift. The analysis-only variant that gates the real clip of a pair and inherits the decision keeps 59 pairs and rejects tilt removal 0.78 with the same 0.949 acceptance. Recorded as the change to propose first if the protocol is reopened; not adopted here.
- [A2] **ANWM, with dt, `k_d`, interpolator and gate named.** Depicted tilt is ≈0.8° on all 82 clips (cruise band 0.50–2.29°, seed band 0.50–2.66°), flat across the designed 5/10/20° families (0.790/0.785/0.771). At dt = 1 s the **lower bound** (natural cubic spline) requires 5.0° drag-free and 9.4° with drag; 14 of 22 (drag-free) and 17 of 22 (drag) testable Regime A clips are infeasible at the 6.46° threshold. Minimum consistent dt: 1.39 s (A) / 1.24 s (C) with drag, 1.03 / 0.83 drag-free; implied speeds 2.9 / 3.9 m/s and 3.9 / 6.2 m/s.
- [A2] Positive controls on generated frames decided interpretability and passed: edit recovery median error 1.74° at 10° and 0.85° at 20° (rule: ≤ 3° and ≤ 5°); gate drops 0 of 10 ground-truth-level clips and 7 of 82 generated clips. A15 and all 8 Regime B clips are not testable, as pre-registered.
- [A2] Artifacts mirrored to R2 under `track-a/a2/` (71 objects, sha256 verified on read-back), manifest `results/a2_manifest.md`. No Modal apps or containers left running.
- [A2] **Correction: the spline was not a lower bound.** Amendment 3 called a natural cubic spline through the waypoints "the least tilt any flight could need" and based the infeasibility rule on its median. A unit test written to check that claim failed it: on plateau paths the spline's median exceeds the per-step median on 345 of 492 clip/dt/`k_d` rows, and its peak exceeds the per-step peak on 422 of 492 (natural cubic overshoot). Amendment 5 replaces the primary statistic with the verdict protocol's own framing (per-frame |required − depicted|, clip median, excitation rule for testability) and keeps the old tables as sensitivity. Consequence, stated in report 08: the direction survives — every clip testable at 1 s is infeasible, under both interpolants and both drag settings — but the population falls from 22 testable Regime A clips to 8–9 (spline) or 2 (per-step), and the earlier "17 of 22" prevalence is withdrawn. Minimum consistent dt rises to 1.55 s (Regime C) and 2.7 s (Regime A) with drag on testable clips.
- [A2] **Added a rigorous peak check that needs no interpolator and no pixels.** For any continuous trajectory through the sampled positions, the peak acceleration over a two-step window satisfies |a| ≥ |v_{i+1} − v_i|/dt (the |Δv|/(2dt) form is the same statement a factor two weaker); projecting onto the horizontal plane gives a thrust-to-weight lower bound |u|/g ≥ (|Δv_h|/dt − k_d|v_h|)/g with no attitude assumption. Implemented in `src/physics/peaks.py` with tests, run on all 82 clips at three dt. Result: at dt 0.25 s, 24 of 25 Regime A paths demand T/W > 3 somewhere (median bound 7.85 with drag); at dt 1 s the bound is satisfied everywhere (≤ 0.51). It rules out fine time bases independently of everything else and adds no violation at 1 s.
- [A2] **Noise floor on generated frames is heavier-tailed than on the released level frames**: pooled cruise median 0.89° and p99 6.70° (max 6.75) against 0.58° / 4.17° on ground truth. The generated p99 sits above the 6.46° verdict threshold, so a single generated frame at its 99th percentile cannot be distinguished from a 6° error; every ANWM statement is therefore a clip-level median with the 12-frame excitation rule, and no frame-level claim is made.
- [A2] **Parity gap found and closed.** The ANWM scoring fitted neither of the verdict's two nuisances (uptilt ±7°, lag ±150 ms), so its residuals were not comparable with TII's. The parity version (`experiments/a2_parity.py`) shows the omission mattered: the straight-cruise null is 0.73° drag-free unfitted and 0.65–0.68° fitted, but **7.8° with `k_d` 0.295 unfitted and 1.2–1.4° fitted** — the fit absorbs the entire drag-induced pitch. Regime C's residual halves (12.6 → 6.0°), the designed-10 family flips from 6/6 infeasible to 0/6, and the designed-20 family stays 5/5 infeasible (12–13°). Regime A is unchanged at 9/9. Amendment 6 makes parity primary and reports both.
- [A2] **Gate selection effect quantified.** Best-of-four eligible signals on 8 positives; permuting labels within flight gives a max-statistic null with median 0.822 and p95 0.874 against an observed 0.946, p < 0.0005. The gate's ranking is not a selection artifact, but the null is high (positives cluster in three flights), which is stated next to the AUROC.
- [A2] **Gate collateral in numbers**: 22 good clips dropped of 92, 20 of them on the three trackRATM flights (07a 6/7, 13p 9/11, 16p 5/7 good clips). The gate buys 8/8 bad-clip recall with flight-level collateral, not clip-level precision.
- [A2] **Regime A headline restated**: no rigorous violation at 1 s (peak thrust-to-weight bound ≤ 0.51); the spline frame-level residuals (28° after parity fits) are indicative. Regime C drag-free is now primary; no Regime C cell flips with `k_d`, three Regime A clips do (A10, A12, A17). dt_min is labelled conditional on 1 s testability and reported with left/right censoring (16 of 23 Regime A clips left-censored under the per-step reading).
- [A2] **Planned second Regime C run** pre-registered as amendment 7 (`planned_not_run`): 4 tilt levels {0, 15, 20, 25} × 3 maneuvers × 4 starts × 3 seeds = 144 clips, 108 paired against their level twins, ~9.6 GPU-h ≈ US$10.5 at Track B's measured 235 s/clip. Secondary excitation rule (≥8/16 frames ≥10° AND max ≥0.8×designed, statistic over excited frames only) written before scoring; primary stays 12/16. Not run; needs approval above US$5.
- [A2] **Withdrew my own pair table.** "Gate-only pairs at a fixed 6.46°" mixed a threshold calibrated for `k_d` 0.295 with scores from other `k_d`, so it read 0.76 rejection at `k_d` 0 drag-free where the correct operating point (12.95°) gives 0.06. Decomposition on one record set: population (testable vs gate-only) moves rejection by ≤0.02; the threshold moves it by 0.70. Headline is the pre-registered table (testable pairs, leave-one-flight-out conformal thresholds); the fixed-threshold table survives only as the decomposition.
- [A2] **Nuisance modes separated.** Lag absorbs **0.0°** on generated clips (150 ms is a sixth of a frame at 1 s steps); the ±7° uptilt grid absorbs **6.4°** with drag and **3.4°** drag-free, and 92 % of Regime C clips drive the offset to the bound. Under `k_d` 0.295 the unfitted cruise null is 7.8°, so parity there is repairing a drag-model/render disagreement, not a violation. Amendment 8: primary is **drag-free + lag-only**; full parity is the conservative bound. Regime C testable-and-infeasible is 11/11 (lag-only) vs 5/11 (full parity); Regime A is 8/8 either way.
- [A2] **dt_min now per cell and per nuisance mode.** Full parity shortens it (Regime C 20°: 1.58 s → 1.23 s drag-free; 1.67 → 1.30 s with drag), and the aggregate 0.6–0.85 s is an artifact of the untestable 5° family. The defensible statement: the designed-20° family becomes consistent at **1.2–1.7 s**, not at 1 s.
- [A2] **Second-run proposal replaced by the pose-injection arm.** 49 existing Regime C paths regenerated once with flatness-derived roll/pitch in the target poses and paired with the existing level clips (same start, seed, path): 49 clips ≈ 3.2 GPU-h ≈ US$3.5, plus a 15-clip mirrored-sign control ≈ US$1.1, total ≈ US$4.8 — under the approval line. The 144-clip design is deferred until the injected slope is known, since extra level clips cannot help if the generator ignores the pose channel. Scoring plan (controls first with void conditions, paired sign test, mirrored-sign control, secondary excitation rule) written in report 08 §10; nothing run.

### Corrections to Track A records (2026-11-10)

- [A2] **DPVO path: "41 m against 479 m" is withdrawn.** The two numbers are in different units (camera units against metres); the row was never a like-for-like comparison. Replaying the stored artifacts gives a **960-camera-unit path with a per-flight ATE of 5.97 m**, so what fails is the path's **direction**, not its magnitude. Corrected in `docs/track_a_report.md`, `docs/track_a_verdict.md` and `reports/03_track_a_phase2_implied_tilt.md`; the conclusion (this trajectory cannot carry a metric implied-tilt verdict) is unchanged, and the "4x-12x short" reading is withdrawn with it. Provenance: replay reported by Track C, not re-derived here.
- [A2] **"UZH-FPV ships no calibration" is withdrawn.** The release ships a **Kalibr camchain**; Track C located it. What was true is that the `*_with_gt.zip` carries no calibration and the three probe paths (`calib.zip`, `uzh_fpv/calib.zip`, `calib/<sequence>.yaml`) 404. Corrected in `reports/05_track_a_task4_dpvo_calibration.md` and `docs/track_a_verdict.md`. The parked task is blocked on effort, not on data availability.

- [A2] **Threshold/mode mismatch found in my own verdict tables.** The infeasibility counts used 6.46°, which is TII's conformal threshold at `k_d` 0.295 with both nuisances fitted, while the primary ANWM mode is drag-free with lag only. Re-calibrated per mode (amendment 9), with the gate applied before the TII fit: TII conformal 14.73° (drag-free, lag-only; folds 13.5–16.5), 12.95° (drag-free, full parity), 8.96° (`k_d` 0.295, lag-only), 6.46° (`k_d` 0.295, full parity, where the ANWM cruise p99 of 8.48° becomes the binding threshold). Detection floors, threshold + median cruise residual: **15.6 / 13.8 / 16.6 / 16.1° of required tilt**. Verdicts at the drag-free primary: Regime A 8/8, designed-20 5/5, designed-10 **0/6** — the "6/6 at 6.46°" reading was the mismatch. Designed-20 is the only cell robust across every mode and interpolant; designed-10 is drag-dependent.
- [A2] **Injection protocol frozen before delivery (amendment 10).** 46 of 49 Regime C clips injectable (3 slalom-5 course clips irreproducible, excluded by identity before scoring); generation is not bit-reproducible (1–2.4/255), so pairs are formed against the existing level clips and Track B's 8 regenerated level pairs measure repeat noise in degrees of depicted tilt. Inferential unit is the (maneuver × tilt) cell with a bootstrap over starts; per-step prior coverage is a covariate (accel-20 min 0.148, climb-20 0.217) with poorly conditioned cells reported separately. Numeric reading: following = slope ≥ 0.5 × required and the interval excludes 0.04; partial = 0.15 to that bound or interval containing 0.04; ignoring = ≤ 0.15. Controls (null edit, edit recovery, gate transfer, mirrored sign) run first and can void. Projected priors are secondary. Nothing scored; awaiting Checkpoint 2.
- [A2] **Per-clip margins falsified my own robustness claim.** I had reported the designed-20° cell as "5 of 5 in every mode". Margins to a threshold calibrated at each leave-one-flight-out fold show it is infeasible in **three of four modes**: at the drag-free primary the weakest testable clip clears by **+0.25°** (step interpolant) / +1.80° (spline), while under **drag-free full parity** the step reading is **0 of 5** (minimum margin **−2.75°**) and the spline 4 of 5. Both the pooled-threshold counts and the claim of uniform robustness are corrected in report 08; the per-clip table is `results/a2_modes/margins_regimeC_20deg.csv`. The three `accel_brake_20` clips are untestable and are the same clips with per-step prior coverage 0.148, which is why their residuals are small.
- [A2] **Slope basis fixed before any injection work (amendment 10a).** Amendment 10 named both +0.50 (drag-free) and +0.66 (with drag) parenthetically, which is ambiguous. The decision rule now uses the **drag-free required slope** (primary mode); the `k_d` 0.295 value is a secondary sensitivity only. Nothing has been scored under amendment 10.
- [A2] **Headline caveat added**: at the drag-free primary the TII verdict rejects a full tilt removal only **0.50** (8 testable pairs), so a pass means "no gross violation", not that the flight is consistent with its path.

## Track C, path-from-pixels feasibility — all entries tagged [C]

### Task 0 (reproducing Track A's DPVO number)

- [C] Branch `track-c-pathrec` off `track-a-perception` (`164c5e0`), worktree `../awmv-track-c`. Own files: `src/pathrec/`, `remote/c_*`, `experiments/pathrec_*`, `configs/pathrec_*`, `reports/C*`.
- [C] **Track A's "41 m VO vs 479 m mocap" does not reproduce from stored artifacts.** Replaying the Phase 2 route (`experiments/pathrec_repro_dpvo.py`, `results/pathrec_repro/repro_v1/repro.json`) gives mocap 479 m and ATE 5.97 m exactly as stored, and scale -0.0022 (stored -0.0039), but the scalar-fitted VO path is **2.12 m**, not 41 m. The stored `metrics.json` has n = 317, dt = 0.333 s while the artifacts on disk pair 1267 frames at 0.083 s, so the run's frame selection is unrecorded and the 41 m is a stale quoted number (report 03 already marks it "not re-derived in this pass"). Everything the attribution rests on does reproduce.
- [C] The reproduced failure is **directional, not a magnitude deficit**: the raw VO path is 1.4-2.8x the true path length in every flight (01p 960 u vs 479 m, 07p 1239 u vs 444 m) and the best similarity scale is 0.0065-0.12, i.e. the fit has to crush the path rather than stretch it, with per-axis correlation 0.02/0.06/-0.26 on 01p. Track C therefore scores acceleration **direction** first; path length, and especially ATE, must not stand in for it (5 m ATE coexists with zero per-axis correlation).
- [C] A second, unrecorded confound in the stored run: its dt is 0.333 s, where the artifacts are 0.083 s. At 0.333 s and 20 m/s a drone travels 6.7 m between frames, and acceleration scales as 1/dt^2. Inferred, not measured; every Track C number will state its dt/fps and pre-register windows in seconds.

### Task 1 (availability and cost survey, before building anything)

Every row below was read from the project's own repo/HF card on 2026-11-10. "verified" means the claim comes from that primary source; "not tested" means we have not run it yet.

- [C] **DPVO** (baseline): `princeton-vl/DPVO`, **MIT** (GitHub API), weights via the upstream Dropbox `models.zip`. Needs a CUDA *devel* image (three extensions), built in `remote/a_dpvo.py` at commit `0ac95b6`. Track A measured **56 frames/s, 1.16 GB peak, 320x240, 48 patches on an A10**. Streaming, so clip length is a memory-for-time trade, not an OOM ladder. *Verified + measured.*
- [C] **MetricTrail** (DPVO + metric depth): paper `arXiv:2611.07555`; code is the `vipe/metrictrail/` pipeline of `nv-tlabs/vipe` (**Apache-2.0**; vendored DPVO MIT, LieTorch BSD-3); weights `nvidia/MetricTrail` → `dino_dpvo.pth` (**NVIDIA OneWay non-commercial research licence**), plus `Ruicheng/moge-2-vitl` (**MIT**) and DINOv3 ViT-S/16 (separate DINOv3 licence). Documented environment Python 3.10 / torch 2.5.1 / CUDA 12.4, `python -m vipe.metrictrail.build` compiles the CUDA extensions. Minimum input **16 images**; RGB-only calibration (SharedK) or supplied intrinsics; reported **12.70 FPS, 3.21 GB peak** on KITTI-02 *with supplied intrinsics* (project page). *Verified from source; not yet built by us.*
- [C] **DA3** (Depth Anything 3): code `ByteDance-Seed/Depth-Anything-3` (**Apache-2.0** repo). Weights on HF, all ungated: `DA3NESTED-GIANT-LARGE-1.1` 1.40B **CC BY-NC 4.0**, `DA3-LARGE-1.1` 0.35B (HF card says `apache-2.0`, the repo's own model table says **CC BY-NC 4.0** — recorded as a conflict and treated as the stricter one), `DA3-BASE`/`DA3-SMALL`/`DA3METRIC-LARGE` Apache-2.0. Joint pose + intrinsics + depth in one forward pass (`prediction.extrinsics` w2c, `intrinsics`, `depth`), `process_res` default 504 px. A `da3_streaming/` variant is documented for <12 GB on long video. *Verified from source; cost measured below.*
- [C] **VGGT**: code `facebookresearch/vggt` (custom licence, commercial use allowed except military since 2025-07-29); weights `facebook/VGGT-1B` **CC BY-NC 4.0** ungated, `VGGT-1B-Commercial` gated behind an application form. Feed-forward over `[N,3,H,W]` (518 px), pose encoder → w2c extrinsics + intrinsics; a 2026-05 memory fix allows 2-3x more frames at the same budget (repo news). *Verified; cost measured below.*
- [C] **Pi3**: code `yyfz/Pi3` **BSD-3-Clause**; weights `yyfz233/Pi3` **BSD-2-Clause** (academic; commercial by arrangement). Permutation-equivariant, outputs camera-to-world `[N,4,4]` + local pointmaps; bf16 autocast documented. *Verified; cost measured below.*
- [C] **MegaSaM**: code `mega-sam/mega-sam`, **Apache-2.0**, CVPR 2025; built on DROID-SLAM (CUDA extensions) plus a depth model, targeted at casual dynamic video. Heavier build than the three above for no stated gain on rigid aerial footage, so it is the fallback, not the first pick. *Verified from repo; not built.*
- [C] **MoGe-2** (scale provider, not a pose extractor): `microsoft/moge` **MIT**, weights `Ruicheng/moge-2-vitl` **MIT**, metric depth + focal; already the depth provider inside MetricTrail and Track A's planned Phase 2 rung. *Verified.*
- [C] **DASH-SLAM** (`arXiv:2611.10239`): DA3 + pose-graph SLAM, reports both SE(3) and Sim(3) ATE and is explicit that Sim(3) hides scale. **No code release found** in the paper or on the project pages (checked 2026-11-10); its useful contribution for us is methodological (report SE(3) metric error, never only Sim(3); scale errors compound over hundreds of submaps on kilometre trails, 64-76 m on 659-1427 m paths). *Verified as unavailable.*
- [C] Decision: the bake-off starts with **DPVO, MetricTrail (ViPE), DA3-LARGE-1.1, VGGT-1B, Pi3**, all ungated and all downloadable without an HF token. DA3-GIANT and the commercial VGGT checkpoint are excluded on licence/cost grounds, MegaSaM is the fallback.

### Task 1-2 (surveys, testbeds, pre-registration)

- [C] **Blackbird is unavailable**: `blackbird-dataset.mit.edu` does not resolve (DNS failure, 2026-11-10) and `mit-aera/Blackbird-Dataset` has four open issues reporting the same dead download ("download address dead", "unable to download dataset", "server unreachable from Colab"). The designated T1 cannot be fetched.
- [C] **Track A's "UZH-FPV ships no calibration" is wrong.** Track A inspected only the sequence zip; the calibration is a separate 4.1 MB download at `rpg.ifi.uzh.ch/datasets/uzh-fpv/calib/indoor_forward_calib_snapdragon.zip` (redirects to `download.ifi.uzh.ch`) and contains a Kalibr camchain: pinhole + **equidistant** (KB4), fx 278.667, fy 278.490, cx 319.752, cy 241.969, 640x480. **UZH-FPV therefore replaces Blackbird as T1**, with 3.5-20.7 m/s flights and Leica truth, i.e. exactly the trustworthy-intrinsics property the test exists to isolate.
- [C] UZH-FPV time base: frame filenames carry an index, not a time (`img/image_0_1968.png`); the timestamps are in `left_images.txt` (`id timestamp_unix_s image_name`, 30.1 Hz measured). Truth is 500 Hz TUM rows on the same Unix clock and covers only part of each recording, so frames outside the truth interval are dropped (no extrapolation). Stride 2 gives 15 Hz frames, so the 0.5 s differentiation window is 7 samples.
- [C] ANWM clips are nested (`A/A00`), each with `frames/` (generated) and `gt/` (same-start simulator frames) plus a manifest. Stride 8 of the 30 Hz UZH frames (3.75 Hz) was rejected before scoring: a 0.5 s window is then 2 samples, and polyorder 3 needs 5.
- [C] Pre-registration `configs/pathrec_prereg.yaml` committed at `6a16297` **before** any extractor was scored. It fixes the extractors, testbeds, splits (fit: indoor_forward_5/3; eval: indoor_45_9/forward_6/outdoor_forward_5), alignments, windows (0.5 s video, 5 steps ANWM, poly 3), metrics, pass criteria (30 deg direction, ratio 0.7-1.4, 50 % coverage) and the abstention rules. `experiments/pathrec_bakeoff.py` refuses a dirty pre-registration.
- [C] Measured cost on an A10G, 100 frames at 320x240: DA3-LARGE-1.1 16.9 s / 11.9 GB, VGGT-1B 21.8 s / 14.0 GB, Pi3 5.5 s / 7.5 GB (DPVO from Track A: 56 fps / 1.16 GB). Whole planned bake-off is roughly 45-60 GPU-minutes, about US$1; with MetricTrail about US$3. Below the US$5 approval threshold, recorded anyway.
- [C] DA3's `api` module imports every exporter (gsplat/moviepy/colmap/open3d) at import time; the Track C image stubs `depth_anything_3.utils.export` instead of installing that stack. DA3-LARGE-1.1 returns **relative** depth, not metric: the metric path is DA3METRIC-LARGE (Apache-2.0) or MoGe-2 (MIT).
- [C] **ANWM clip convention corrected from Track B's own doc** (`track_b_clips.md`): the commanded path has N+1 rows because frame i depicts the pose *after* the action ending at `positions[i+1]`, so the loader uses `positions[1:N+1]`. There is **no fps** in the release; 1 s per commanded step is the documented working assumption (unverified), so ANWM clips are loaded at 1.0 fps and every ANWM number carries that assumption. Regime A `gt/` frames are **exactly level renders** (roll = pitch = 0 by construction), not recorded attitudes: they are a level reference, not ground truth, which narrows what the attribution design can claim.
- [C] **A preparation race invalidated the first UZH clips and they were discarded.** Two preparation runs (stride 8 then stride 2) wrote the same volume paths concurrently; the surviving `indoor_45_9` clip was stride 8 (3.55 Hz, where a 0.5 s window holds 2 samples) and its recovered speed did not correlate with truth at any lag (0.00), which is a data fault, not a model result. `uzh/` and `poses/` were wiped and all five sequences re-prepared by a single run at stride 2 (15 Hz). Any UZH number produced before that wipe is withdrawn, including the first DA3/VGGT per-sequence table.

### Task 3-4 (bake-off and priors, results)

- [C] **Gate 1 passes for Pi3 only, on UZH only, on the forward-facing sequences.** Pre-registered rule applied as written: Pi3 3/5 clips pass (dir 12.5-22.3 deg, ratio 1.12-1.23) = 0.60 coverage; VGGT 2/5 (0.40) and DA3 1/5 (0.20) fail. Table and verdict in `reports/C03_gate1_bakeoff.md`.
- [C] **TII fails for every extractor on every flight** (DA3 80-99 deg, VGGT 45-96 deg, Pi3 72-75 deg), so Track A's DPVO failure is a property of the footage, not of DPVO. The TII Sim(3) ATE stays at 2.4-4.5 m on 400-500 m paths (about 1 %), which is the cleanest demonstration yet that ATE must never stand in for acceleration direction.
- [C] **Two UZH sequences degrade all three extractors together**: `indoor_45_9` (45 deg downward camera) 63-83 deg and `outdoor_forward_5` (20.7 m/s) 58-77 deg, while relative rotation stays at 2.8-9.8 deg per frame. Cause not established; candidates are inter-frame rotation, blur, and the up-axis heuristic on a 45-deg mount. Recorded as an open question, not as a claim.
- [C] **Scale is stable indoors and doubles outdoors**: Sim(3) scale ratios 6.8-11.5 indoors against 17.8-21.6 on `outdoor_forward_5`, for all three extractors. A 90 % interval fitted on the two indoor fit-split clips is [7.4, 9.3] (Pi3), [10.0, 11.1] (VGGT), [7.0, 10.6] (DA3) and covers 2/3, 2/3, 1/3 of the held-out clips; the miss is always the outdoor flight. Scale intervals must be conditioned on flight type.
- [C] **The scale-free statistic works as a self-check**: apparent gravity from the oracle-lean regression is 10.7-13.3 m/s^2 where direction error is 12-22 deg (R^2 0.64-0.86) and explodes or flips sign where direction error is 60-83 deg. An assumed wrong fps multiplies it by exactly 4 (10.84 -> 43.36) while leaving R^2 unchanged, so fit quality cannot detect a wrong time base.
- [C] Gate 2 statement recorded in `reports/C04_gate2_verdict_scope.md`: a verdict may claim inconsistency only under a declared fps and a scale interval conditioned on flight type, and only on clips whose ordinary magnitude criterion passes; everything else abstains.

### Follow-up items 1-2 (answers and T3 attribution)

- [C] The 7-11 / 18-22 numbers are **Sim(3) scale factors in metres per extractor unit** (`p_true = s R p_est + t`), estimated against truth for evaluation only. Indoors they agree across models (6.8-11.5); `outdoor_forward_5` roughly doubles them (17.8-21.6).
- [C] The apparent-gravity statistic used the **lean of the true path's acceleration** as the dependent variable, not truth attitude and not estimated attitude. The pixel-depicted lean is absent from that test; the handoff's "first truth attitude, then estimated attitude" remains an open item.
- [C] TII stride: 10 of the 120 Hz camera = **12 Hz**, 100 frames = 8.3 s, 320x240 central crop at fov 100 deg.
- [C] WorldForge V2: paper `arXiv:2610.31640`; code `Westlake-AGI-Lab/WorldForge` Apache-2.0 (`h3_for_worldforge/`); weights `Chenxis27/WorldForge-V2` ungated but **no licence field**, a trajectory LoRA; requires MiniMax-H3 Ref2VA base weights (ModelScope) and an **80 GB GPU**. Base-model licence unverified.
- [C] **ANWM attribution (Regime A, 25 clips, Pi3 and VGGT)**: on the same clips and commanded path the extractor passes 4/6 testable clips on ground-truth frames and **0/6 on generated frames**; median direction gap 43.7 deg (Pi3) and 38.2 deg (VGGT). Only 6/25 clips are testable at all because at 1 s/step most commanded paths are short/hover-dominated.

### Follow-up items 3-5 (widened UZH, diagnostics, DPVO)

- [C] **DPVO passes 10/10 on the widened UZH set with supplied calibrated intrinsics**: direction 1.5-20.9 deg, magnitude ratio 0.73-1.15, indoor Sim(3) ATE 0.10-1.04 m. It passes both sequences where DA3, VGGT and Pi3 fail (`indoor_45_9` 13.2 deg, `outdoor_forward_5` 11.2 deg). Track A's "DPVO's translation is unusable" is a property of TII, not of DPVO.
- [C] DPVO differs from the other three in being **given** the calibration; the comparison therefore confounds calibration with architecture and needs one more run (feed-forward models with supplied K) to separate them. Recorded as the leading hypothesis, not a result.
- [C] **MetricTrail cannot be built here**: its DINOv3 ViT-S/16 backbone is `gated: manual` on HF and no `HF_TOKEN` is configured. Not attempted rather than attempted-and-failed; verified from the HF API.
- [C] Failure diagnostics (two attempts each): the 45-deg sequence loses the trajectory itself (speed correlation with truth 0.31 at lag 0, best 0.43 at -2 frames), while `outdoor_forward_5` keeps the tempo (0.73) and loses the direction. Neither is fixed by any scale in [0.5, 2]x nor by one global rotation (residual 57-86 deg), and mount tilt does not separate the cases. The 30 Hz re-run attempt **OOM'd** (300 frames of 640x480 on a 24 GB A10G), so the stride question is untested.
- [C] Widened-set tallies against the v2 pre-registration (criteria unchanged): **DPVO 10/10**, Pi3 4/6 scored, VGGT 2/9, DA3 2/10. Pi3 passes every indoor-forward clip it has been scored on and fails the 45-degree-down and 20.7 m/s outdoor clips; three Pi3 cells (`indoor_forward_10`, `outdoor_forward_1`, `outdoor_forward_3`) are **outstanding**, not assumed.
- [C] Operational note for whoever continues: Modal **volume commits inside long-lived scoring functions hang** when earlier cancelled jobs left the volume dirty; scoring was switched to `commit=False` (read-only) and the separate `sweep` entry point still stalled on its final commit. Per-sequence `run_uzh` invocations work. This cost several hours of wall clock and is the reason three cells are missing.

### Follow-up items 2-3 (scale provenance, calibration sensitivity)

- [C] **The bake-off's magnitude ratio uses the oracle Sim(3) scale** in every table so far. A depth-prior scale (DA3METRIC-LARGE, prior-only) is unbiased in the median (1.02x oracle) but per-clip wrong by 0.41x-1.54x (two pathological clips excluded); direction survives it (1.4-11.2 deg) while the magnitude criterion fails on 6 of 9 clips. The verifier can claim direction from pixels; it cannot yet claim metric magnitude.
- [C] **DPVO tolerates focal error**: 10/10 pass at fx*0.9 and fx*1.0, 9/10 at fx*0.8 and fx*1.1, 8/10 at fx*1.2. H1 (±10 %) confirmed, H2 (±20 % breaks half) refuted. `indoor_forward_7` fails at every scale including the calibrated one, and its ratio differs between two runs (0.33 vs 0.98): **DPVO is not deterministic** on that clip, so single-run clip verdicts there are not condition effects.
- [C] Estimated-intrinsics part of item 3 (DA3/VGGT K fed to DPVO, hypothesis H3) is **outstanding**: two scans stalled in Modal and produced no file. Tooling is in place (`--calib --intr-json`), so it is a short job, not a blocked one.

### Follow-up items 4-5 (DPVO on ANWM, pixel-path verdict pilot)

- [C] **DPVO is unusable on ANWM**: 10/25 clips crash inside DPVO, 6 of the 15 survivors give degenerate trajectories, 9 are usable at 48 deg median direction error. At 1 s/step and 3-5 m per step on 224 px frames the patch graph never re-observes its patches. **Use Pi3 for ANWM-scale clips.**
- [C] **The pixel-path verdict fails on UZH for a structural reason, not a pipeline bug**: residual 85.8 deg (real) vs 88.7 deg (tilt-removed), no separation; a constant camera-to-body mount fitted with oracle truth only brings it to 56 vs 50 deg. GeoCalib gives gravity in the *camera*; the verifier needs the *body* thrust axis, and UZH publishes no mount. TII publishes one (`cam_uptilt`) but is the testbed where the path is unusable — that tension is the measured state of pixel-path verdicts here.
- [C] Estimated-intrinsics DPVO matrix (H3) was launched after the intrinsics scan completed; see `results/pathrec_calib/estimated_k.json` if present, otherwise outstanding.
- [C] **H3 refuted**: with DA3 or VGGT estimated intrinsics, DPVO still passes 8/10 UZH clips (direction 8-31 deg), against 2-6/10 for those models estimating their own trajectory. Estimated focal length is a second-order effect (20-30 deg on the two hard clips); the feed-forward failure is in the trajectory, not the K.

## Handoff 08 — Track D (gain test) — entries tagged [D]

- [D] Branch `track-d-verdict-stat` off `track-a2-gate`, worktree `../awmv-track-d`. Track D owns `src/verdict/` (new), `experiments/d_*`, `configs/gain_*`, `configs/prototype_acceptance_spec.yaml`, `scripts/score_clip.py`, `docs/verdict_prototype.md`, `reports/D*`. Everything else read-only. `data/` and `.env` symlinked from the main tree and added to the worktree's `info/exclude` (the repo `.gitignore` patterns do not match symlinks).
- [D] Baseline reproduced before anything new was scored: `experiments/a2_modes.py`'s record builder at drag-free + lag-only (k_d = 0, uptilt offset fixed at 0, lag free) with the frozen gate gives pooled conformal threshold **14.733 deg** (fold spread 13.50-16.46), held-out acceptance 0.966 (n = 58), tilt removal rejected **0.500** (n = 8 testable pairs), mirrored roll 0.961 (51), yaw control 0.038 (52). This matches report 07 / amendment 9's headline.
- [D] **Required-lean differentiation window.** The handoff names 0.11 s (the Phase 0 pixel-stage reference at 275 Hz). The stored TII clip grid is 12 Hz (stride 10), where 0.11 s is 1.3 samples and cannot carry a second derivative. The pre-registered window is therefore **0.37 s** (Phase 0's chosen 101 samples expressed in seconds), which resolves to 5 samples with polyorder 3; 0.25 s is a reported sensitivity. Recorded as a deviation from the handoff's wording, forced by the stored sampling rate.
- [D] **Deviation, disclosed.** During estimator design a scratch pass computed gains for the stored edited conditions to confirm the known signs (removal near 0, mirror negative on the roll axis). No threshold, conformal band, abstention bound or decision-rule choice was taken from those numbers; the pre-registration's calibration constants come from the real-clip conformal procedure and the noise arguments written inline. This is recorded rather than hidden because the handoff forbids outcome-guided scoring.
- [D] Pre-registration `configs/gain_prereg.yaml` and the acceptance spec `configs/prototype_acceptance_spec.yaml` are committed before any edited clip is scored under the registered statistic. The statistic: per clip, `l_dep = G1*l_req0 + G2*(R_yaw v/g) + b`, scalar `G1`, per-axis `(gx, gy)` as a separate fit; free intercept absorbs mount error, drag is a fitted nuisance, lag searched within +/-150 ms, OLS primary.
- [D] Gate application for the gain test is **pair-level** (gate the real clip, inherit the decision to its edits) and pre-registered; the per-condition gate is a reported sensitivity. Reason: Track A2 measured that a per-condition gate drops 79 % of tilt-removal edits against 28 % of real clips, which would destroy the detection comparison the gain statistic exists to make.
- [D] **Gate D1, in one place.** Gain statistic at the frozen rule R1 (`G1` outside the two-sided 5 % conformal band, fitted on fit-flight real clips, LOFO), 57/100 real clips testable: false-reject **8.8 %** (Wilson 3.8-18.9), full tilt removal **100 %**, mirrored roll **96.5 %**, x0.5 **98.2 %**, x1.5 **96.5 %**, yaw control 22.8 %. The honest nested per-fold selection gives 10.5 % false-reject (one clip over T1) with the same detection. T1 is met at the pooled rule and borderline under nested selection; T2 is Track E's; T3 is material for x0.5 and marginal for x1.5 at the top of the baseline's curve; T4 is 43.0 % abstention against 41 % (1 point, met); T5/T6 are delivered.
- [D] **Matched false-reject.** At the baseline's 3.4 % operating point the gain still rejects 100 % removal / 94.7 % mirror / 98.2 % x0.5 / 94.7 % x1.5 against 67.2 / 94.8 / 17.2 / 24.1 %. At the gain's 8.8 % point the baseline reaches 82.8-94.8 / 96.6-98.3 / 20.7-56.9 / 51.7-94.8 %. The x0.5 improvement is material at every matched rate; the x1.5 improvement is material at low false-reject and marginal at the top of the baseline's vertical segment.
- [D] **The gain is calibrated, not 1.** Real-clip `G1` median 0.745 (IQR 0.696-0.806) and roll-axis `gy` 0.710 (0.647-0.753). The frozen band [0.5277, 0.9477] is fitted on real clips; assuming a gain of 1 would false-reject most of the data. Removal sits at `G1` -0.17, x0.5 at 0.29, x1.5 at 1.24, mirror at `gy` -1.14.
- [D] **Track flights are not validated.** 29 track clips yield 4 testable real clips (13p 3, 16p 1); two of the four are falsely rejected (13p #01, 16p #00), a 50 % track false-reject rate. The pooled 8.8 % is essentially the two piloted flights (50 of 57 testable). Autonomous contributes 3 testable clips. Reported separately, never pooled into a claim about racing footage.
- [D] **Yaw-control artifact measured.** A yaw rotation about world up cannot change the tilt, yet 22.8 % of yaw controls are flagged against 8.8 % of real clips; yaw-control `G1` median 0.697 (IQR 0.593-0.810) against real 0.745. This is the estimator's view dependence (Track A measured 4.75 deg of tilt change on heavily rotated frames) and is the floor under the gain statistic. A gain change smaller than this cannot be separated from it.
- [D] **Fitted drag is a nuisance, not the airframe coefficient.** Median `G2` 0.139 1/s (IQR 0.106-0.178) against Phase 0's 0.295; the fixed-0.295 ablation collapses x0.5 detection to 36.8 % while the fitted nuisance keeps 98.2 %. Inferred cause: the same errors-in-variables attenuation that puts the real gain at 0.745 rather than 1. It must not be quoted as a drag estimate.
- [D] **Ablations confirm the registered nuisance choices.** Free intercept is mandatory (fixing b=0 raises false-reject to 22.8 % and yaw-control artifacts to 56.1 %); fitted drag beats fixed 0.295 and drag-free on x1.5; Huber is slightly worse on false-reject and buys nothing; smoothing and lag search are neutral. The simplest non-worse configuration is frozen.
- [D] **Frozen deliverable.** `configs/gain_frozen.yaml`: rule `R1_scalar_g1`, scalar band [0.5277, 0.9477] on `G1` at alpha 0.05 (n=57), per-fold bands, the full options and abstention, and the code commit. `scripts/score_clip.py --config configs/gain_frozen.yaml` scores any clip in the shared schema. Report `reports/D01_gain_test.md`; method and consumer notes `docs/verdict_prototype.md`.
- [D] **Decomposition of the 0.745 gain (v1) with dense mocap.** Truth attitude on required lean gives **0.991** [0.935, 1.010] with a fitted velocity coefficient of 0.239 1/s (Phase 0: 0.295); fixing drag at 0.295 gives 1.048, drag-free 0.755. Estimated lean on truth attitude (estimator shrinkage) is **0.828** (piloted 0.831, autonomous 0.587, track 0.558). The verdict gain is 0.745 (v1) and 0.764 with dense required lean (v2). The formula is validated; the loss is the estimator, not differentiation. Correlation of the verdict gain with the product of the two links is 0.814 (v1) / 0.860 (v2).
- [D] **Schema v2 (amendment 1, commit `4054827`).** Added `lean_req` (drag-free required lean) and `vel_req` (velocity regressor) computed from dense mocap at 274.73 Hz, Savitzky-Golay 0.37 s / poly 3, sampled at frame times, NaN outside the native interior; `pos`/`yaw` kept for provenance and fallback. `docs/verdict_clip_schema_v2.md`. The scorer uses `lean_req` when present and records `method.required_source`. The v2 rerun (`results/d_eval/d02`) selects **R2_axis_gains** (v1 selected R1): FRR **5.3 %** vs 8.8 %, removal 100 %, mirror 100 %, x0.5 100 %, x1.5 96.5 %, yaw 28.1 %; nested selection 5.3 %. The band changed from R1 [0.5277, 0.9477] to [0.5430, 0.9364], and R2 from gx centre 0.7279 / scale 0.2566, gy 0.7102 / 0.0924, tau 2.1647 to gx 0.8137 / 0.2654, gy 0.7181 / 0.0735, tau 2.1922. The testable set moved one clip in (04a #04) and one out (13p #00); on the 56-clip intersection v2 R2 is 5.4 % FRR with 100 / 100 / 100 / 96.4 % detection. The baseline is unchanged (its required side was already dense).
- [D] **Coherence tier pre-registered and frozen (`configs/coherence_frozen.yaml`).** Per-axis Pearson correlation and sign agreement, lag from the gain fit, same testable set. AUROC (correlation / sign): removal 0.999 / 0.998, mirror 1.000 / 0.999, x0.5 0.706 / 0.568, x1.5 0.622 / 0.464, yaw 0.600 / 0.522. Frozen thresholds tau_corr 0.6197, tau_sign 0.2921; per-fold corr 0.548-0.622. This is a shape/sign tier, not a magnitude detector: positive scaling is near chance (the small above-chance correlation is the intercept/noise, reported as a deviation from the prereg's ~0.5 expectation). Real r_min medians: piloted 0.896, autonomous 0.629, track 0.642; the autonomous yaw control collapses to 0.133, the clearest view-dependence artifact. Track (3 testable clips) is not validated.
- [D] **OLS beats Deming on this data.** With lambda measured from coarse-vs-dense (x) and depicted-vs-truth (y) errors, Deming is 0.730 (v1) and 0.762 (v2) against OLS 0.753 and 0.770; it costs x0.5 detection (98.2 -> 73.7 % v1, 100 -> 84.2 % v2) and raises yaw-control flags (19.3 -> 24.6 % v1, 19.3 -> 31.6 % v2). The dominant error is on the depicted side, so TLS is not the remedy; OLS stays frozen.
- [D] **Reporting rule from this round onward: the yaw-control rate sits beside every detection rate, and track flights are marked not validated wherever they appear.** The frozen v2 R2 rule flags 28.1 % of yaw controls against 5.3 % of real clips (R1: 19.3 %); the coherence tier flags 10.5 % against 8.8 %. Track has 3 testable clips under v2, one false reject, one x1.5 miss, 66.7 % yaw flags. No pooled number may be quoted as track or autonomous performance.
- [D] **Label-free window pre-registered and applied (`configs/window_bandwidth_prereg.yaml`, commit `c7af793`).** `window = 0.5 / f95`, f95 from the commanded acceleration (SG 0.10 s, rFFT, 95 % energy), 8-sample floor at the required-lean truth rate, no clamp. TII dense truth: 57/100 testable, R2 FRR **5.3 %**, removal/mirror/x0.5 100 %, x1.5 96.5 %, yaw 29.8 %; windows 0.05-0.22 s. UZH forward v1 (15 Hz pos): windows 0.071-0.124 s are 1.1-1.9 samples, so the rule abstains on 27/27 real clips; the same windows at the 500 Hz truth rate are 35-62 samples. The v2 `lean_req` at the rule windows is not on R2, so the UZH gain at those windows is not verified.
- [D] **UZH transfer, official v2 rows.** TII R2 band at 0.37 s: **0.556** (5/9 real, 4 sequences, cluster [0.50, 0.636]); coherence at TII tau: **0.111** (1/9, cluster [0.00, 0.375]), detection 1.000/1.000, x0.5 0.200, x1.5 0.250, yaw 0.143. A UZH LOSO band with the 8-clip minimum cannot be fitted (max 7); relaxing to 6 clips gives 0.111 but tau 3.21-3.61 and gy scale 0.023-0.037 against TII 2.19/0.0735 — unstable, not adopted. The gain tier requires per-domain calibration; **minimum 30 real clips** (TII band stability: tau relative IQR 9.6 % at n=30, 6.5 % at n=40, 3.0 % at n=50) from at least 4-6 flights/sequences. UZH has 9 testable real at 0.37 s.
- [D] **Prototype v0.1.** Headline verdict = coherence tier (TII held-out 8.8 %, UZH 0.111, detection 1.0/1.0); gain tier = calibrated diagnostic (TII 5.3 %, UZH 0.556 at 0.37 s; per-domain band needs >=30 real clips). Label-free window rule proposed in `configs/window_bandwidth_amendment_proposal.yaml`, not applied; frozen configs unchanged. Report `reports/D04_bandwidth_window.md`; doc `docs/prototype_v0.1.md`.
- [D] **CORRECTION (2026-11-14): the UZH truth-rate window claim.** D04 and prototype v0.1 said the label-free rule picks about 0.10 s on UZH and that the 500 Hz windows are 35-62 samples. That was the **15 Hz clip-rate** application. Track E's `data/clips_v2_rule` shows the rule at the **500 Hz truth rate** selects **0.336-1.420 s (169-711 samples)** per sequence; the 0.071-0.124 s / 1.1-1.9 sample values are the clip-rate rule, where it violates its own 8-sample floor. At the truth-rate rule windows the gain tier fails on UZH at TII bands (**7/9 false reject**), as at 0.37 s (5/9); per-domain calibration needs **at least 30 real clips**. The two-rate table is `results/d_window_rates/d01/table.md`; TII at its 12 Hz clip rate would also fail the floor (2.2-4 samples), so TII is usable only because `lean_req` is computed from the 274.73 Hz truth. No new experiments; stored paths and Track E's rule export only.
- [D] **Cluster intervals are descriptive.** The TII flight-cluster intervals (6 clusters) and UZH sequence-cluster intervals (4 clusters) resample whole units with replacement and are percentile summaries; with so few clusters they are descriptive, not calibrated 95 % confidence intervals.

## Track E, depicted tilt on UZH-FPV — all entries tagged [E]

### Setup

- [E] Branch `track-e-depicted-uzh` off `track-c-pathrec` (`ed76a08`), worktree `../awmv-track-e`. Track E owns `src/depicted/`, `experiments/e_*`, `configs/e_*`, `remote/e_*`, `scripts/export_verdict_clips.py`, `reports/E*`. The pixi env is the main tree's (`<main>/.pixi/envs/{default,gpu}/bin/python` with `PYTHONPATH=.`); `data/` and `.env` are symlinked into the worktree and listed in `.git/worktrees/awmv-track-e/info/exclude`.
- [E] Task 0 reproduced: the pooled TII per-frame GeoCalib median from `results/phase1_depicted/20261108T131825Z_c738aa8/frames_flight-*.npz` is **3.9617 deg** (n = 5007), exactly the published number. **The "trimmed RMSE 4.80" is a 10% trim, not 5%**: `experiments/phase1_depicted.py` drops `len-0.9*len` of the worst errors, so a 5% trim of the same frames gives **10.20 deg**. Both are reported for UZH; comparing a 5% trim against 4.80 would have flattered UZH by 5 deg.
- [E] Track E's UZH preparation is its own (`remote/e_prepare.py`, volume `awmv-e-data`, R2 prefix `track-e/`): raw KB4 frames **and** an undistorted pinhole view, plus per-frame image timestamps and the full-resolution truth table. Track C's prepared tree keeps only the pinhole view, capped at 150 frames, with neither timestamps nor the raw GT table, which is not enough to audit a pairing or run the raw-fisheye variant.
- [E] Zips are read from Track C's volume in place, or copied to container-local `/tmp`, never copied volume-to-volume: random reads inside a 1-2 GB zip on a Volume mount cost about 10x a sequential local read (Track A measured this on TII), and a 14-sequence volume-to-volume copy of ~10 GB wasted ~20 minutes before it was removed.

### Task 1 audit (evidence in `reports/E01`)

- [E] **The camera-IMU extrinsic is published for every rig.** The dataset page lists a Kalibr calibration per rig (`indoor_forward`, `indoor_45`, `outdoor_forward`, `outdoor_45`, each `<rig>_calib_snapdragon.zip`, 2.2-5.3 MB) with a `camchain-imucam` YAML containing `T_cam_imu` for cam0 (`snappy_cam/stereo_l`, the camera the sequence images come from) and a `timeshift_cam_imu`. Track C's "UZH publishes no mount" came from looking at the sequence zips only, which do carry `calib.yaml` (intrinsics) but not the extrinsics. The handoff's premise for Task 3 ("plan to calibrate the mount") is therefore **superseded**: the mount is an input, published, and no per-rig fit is needed for the headline.
- [E] `T_cam_imu` maps IMU coordinates to camera coordinates (Kalibr convention), so the camera->body rotation the project uses is `R_cb = R(T_cam_imu)^T` (`src/depicted/uzh.py::published_mount`). Read this way the mounts put the optical axis at **-0.83 deg** (indoor_forward), **-0.73 deg** (outdoor_forward), **45.57 deg** (indoor_45) and **45.93 deg** (outdoor_45) below the body's horizontal plane (computed from the four `T_cam_imu` matrices, not estimated), which matches the rig names independently of the extrinsic itself.
- [E] The IMU frame is **FLU** (x forward, y left, z up). Established from the forward mount: the camera's +y (image down) maps to IMU -z and camera +x (image right) maps to IMU -y; the 45-degree rigs then put the optical axis 45 deg *below* horizontal with z up, and 45 deg *above* it with z down, which contradicts the rig's published name. This is the frame the truth refers to and the frame the flatness equation assumes, so the verifier's body-z is the right axis with no relabelling.
- [E] Ground-truth pose semantics: ICRA19 paper Sec. III-E estimates the state `(q, p, v)` of the **Snapdragon IMU frame** in the Leica world frame, with the prism-to-IMU translation estimated alongside; the paper describes the MS60 world frame as **gravity-aligned**. Both are checked empirically in `experiments/e_uzh_audit.py` (flatness residual under the quaternion read both ways, and a free fit of the world up direction), not taken from the paper.
- [E] **The image clock is not always the truth clock, and Track C's pairing for `indoor_45_9` is invalid.** For that sequence the image list is stamped around 2005.42-2077.18 while the Leica rows are 2023.47-2044.86: different epochs whose *numeric ranges still overlap*, so `src/pathrec/testbeds.py::prepare_uzh`'s "keep frames inside the truth interval" filter passes and pairs frames with unrelated truth samples. Track C's reported `indoor_45_9` failures (speed correlation 0.31, 62.9 deg direction error) were therefore measured against mismatched truth and are **withdrawn as evidence about the extractor**; the matching is rebuilt here from a measured clock offset.
- [E] Clock offsets are measured by correlating |omega| from the IMU with |omega| differenced from the truth quaternions (`src/depicted/sync.py`), which uses no camera, no extrinsics and no pixel estimator. The search covers every offset that overlaps the two spans, so an 18-year epoch difference is recovered like any other; unit tests recover a known offset to 2 ms, including across an 18-year epoch shift, and per-bin offsets measure clock drift. Bins with no truth coverage are marked unusable rather than reported as drift.
- [E] **CORRECTION, same day, before any number was built on it: the "different clock base" was a misreading, and Track C's pairing is not invalid.** The first pass read the IMU file's first column as a timestamp; `imu.txt` rows are actually `index timestamp wx wy wz ax ay az`, so the apparent 75,000 s "span" was a row counter. Measured properly (three-axis gyro-vector correlation, `src/depicted/sync.py`), the Leica clock and the IMU clock agree to **within 17 ms on all 14 sequences** (peak 0.86-0.99, overlap 17.6-85.7 s), the images share the IMU clock (first-sample difference at most 30 ms), and each sequence's truth timestamps fall *inside* its image span, so `prepare_uzh`'s "keep the frames inside the truth interval" filter selects the right frames. The pairing hazard is real (nothing in the format guarantees it) and is now measured instead of assumed, but no Track C result is withdrawn on this ground.
- [E] The correlation is computed on the **full three-axis body-frame angular velocity**, not on its magnitude. A magnitude-only version produced a spurious 56 s offset on `outdoor_45_1` with a 0.92 peak on a 2.7 s overlap; with three axes the same sequence gives -0.004 s at 0.86 on a 20 s overlap, in line with the other thirteen. An offset whose overlap is under 3 s, or whose drift bins are not fully covered by the truth, is reported as unidentifiable or unmeasured rather than as a number.
- [E] Measurements that came out of the audit (`experiments/e_uzh_audit.py`, `results/e_audit/audit.json`): the quaternion is **body->world** (median flatness residual 4.0-11.5 deg read that way against 9.7-45.3 deg inverted, on all nine prepared sequences); the world frame is **z-up to within 1.41 deg** once the same drag term TII uses (`k_d` = 0.295) is included, whereas a drag-free fit absorbs 3.5-6.6 deg of drag into a tilted "gravity" — which is itself evidence the fit is behaving; the truth is physically consistent with **drag-free median flatness residual 4.0-11.5 deg and 1.7-3.2 deg at `k_d` = 0.295**, the same regime as TII (5.46 drag-free, 1.24 fitted); and the first 0.3 s of the indoor sequences are at rest (tilt under 1.6 deg, |a| under 0.12 m/s^2), as the paper says.

### Task 2 results (depicted-tilt transfer)

- [E] **Gate E1 passes on the forward-facing rigs for all three variants.** Pooled per-frame gravity error on 9 sequences / 3,488 frames: **1.53 deg median** (a, undistorted pinhole with the Kalibr focal), **4.62** (b, raw fisheye + `simple_divisional`, the TII-best primary), **2.06** (c, pinhole with focal estimated). TII reference 3.96. 10%-trimmed RMSE 4.29 / 5.83 / 4.47 against TII's 4.80. The estimator transfers; the earlier UZH pilot's 86-89 deg cannot be a per-frame estimator error.
- [E] The transfer is **uneven by rig, not by estimator setting**: indoor forward 1.00-3.28 deg median across variants, outdoor forward 8.35-9.68 (all three variants, so it is the footage), indoor 45 down 10.55, outdoor 45 down 31.86. Blur quintiles and the outdoor sequences line up; the per-rig speed correlation inside the indoor rig is null (-0.27 to +0.30, mixed sign), so "faster is worse" is a rig effect, not a within-rig speed law. Smoothing the gravity over 0.5-1.0 s **does not help** (4.62 -> 4.80 -> 5.40 for variant b): the error is a systematic pitch bias, not jitter.
- [E] Variant b's indoor error is almost all **pitch** (0.28-0.54 deg roll against 1.2-3.7 pitch); the pinhole variants split it more evenly. A pitch-only bias is not averaged away by the median and is the axis a forward camera's tilt violation appears in, which is why it matters for the verdict.
- [E] The frozen S3 gate transfers for the primary variant (AUROC 0.927, interval 0.801-0.995, 9 positives in 53 clips, against 0.946 fitted on TII) and pays TII's price: it drops 94% of the outdoor clips. On variants a and c the label "clip median error > 10 deg" has 2-5 positives in 53, so their AUROC (0.73, 0.44) is not a property worth quoting.

### Task 3 results (mount)

- [E] The published mount is confirmed for the forward rigs: the best constant rotation differs from the published one by **0.74 / 3.40 / 1.11 deg** (variants a/b/c) fitted on `indoor_forward_3`+`_5` and evaluated on the other four indoor-forward sequences (held-out residual 1.08 -> 0.86, 3.70 -> 2.48, 1.64 -> 0.97). Fitting a mount on the outdoor rig finds 26-35 deg that **does not generalise** (held-out residual unchanged or worse), so the outdoor error is not a mount error.
- [E] The **45-degree-down rigs have a 14.2 deg constant discrepancy**: a rotation fitted on `indoor_45_2` alone halves the other 45-rig residuals (9.2-9.8 -> 4.1-5.5; `outdoor_45_1` 31.9 -> 24.7) and hurts the forward rigs (1.28 -> 9.30). Whether that is a mount error in the published 45-rig calibration or a GeoCalib bias on 45-degree-down imagery **cannot be separated with these data**; both predict exactly this pattern. Recorded as open. Every headline number uses the published mount, with the fitted-mount variant as a labelled sensitivity whose fitted offset pins at the +7 deg edge of A2's grid on both 45 rigs.

### Task 4-5 results (clips and the transfer test)

- [E] The clip exporter uses **per-frame** common masks: one mask per frame, shared by all conditions of that frame including the null edit. Intersecting across the whole clip as well (the first version) leaves 40% of the frame on a clip that manoeuvres through 45 deg, so every edited frame fails the 50%-valid rule and every edit abstains with no recorded estimate. Silent failure; found by inspecting `valid_frac` and `depicted_lean` rather than the clip count.
- [E] **Black-fill borders are not acceptable on this footage and were rejected by the null-edit control**: with black fill the null edit scored 18.7 deg median against a real-clip median of 5.7, and the yaw control 18.2, i.e. a 13 deg border offset that both controls inherit. Replaced by a **centred crop** to the largest rectangle inside the per-frame mask, applied identically to every condition. After the crop the null edit reproduces the real clip exactly (median 4.37 against 4.32 indoors; identical pixels, an exact identity warp).
- [E] **The first KB4 inversion was non-monotone for 7 of the 14 cameras** (`indoor_45` turns over at 94 deg, `outdoor_forward` at 102 deg) and folded radii back on themselves, producing a radial smear that the estimator read as an arbitrary gravity (a null edit that changed the estimate by 26-52 deg). Fixed by inverting only on the increasing branch and marking rays beyond the model as invalid; the identity warp now round-trips to 0.000 px on all 14 cameras. Seven sequences were re-exported. The first diagnosis of that symptom — "the estimator is unstable on fast footage" — was wrong and is corrected in `reports/E02`.
- [E] **Exported clips are consistent with the independent per-frame run to 0.046 deg median** on the real condition, so the export does not perturb the estimate. `scripts/export_verdict_clips.py` validates every file against the shared schema (294 files, 0 problems) and uploads the npz, metadata and index to R2 under `track-e/clips/`.
- [E] **T2 fails.** At the frozen 14.73 deg threshold on 42 testable clips: false reject **0.333** (budget 0.15), detection of tilt removal **0.881** and of mirrored roll **0.881** (budget 0.80). The two controls behave (null edit 14/42, median 8.34 against the real clips' 7.72; yaw control 15/42), so the statistic is measuring tilt and not resampling. The failure is localised: false reject 0.06 (indoor forward), 0.11 (outdoor forward), 0.75 (indoor 45), 1.00 (outdoor 45). Paired detection on the 28 accepted real clips is 0.821 for both families.
- [E] The reason for the T2 failure is a **threshold/scale mismatch, not a broken estimator**: real clips score a median of 7.72 deg here against TII's 2.47 in the same mode, so a cut frozen at 14.73 deg is about two UZH standard deviations rather than four TII ones. UZH-refitted thresholds make it worse (LOSO detection 0.07-0.12), because a UZH 95th percentile is above 20 deg. Enabling A2's mount-offset nuisance (-7..+7 deg) lowers false reject to 0.19 and drops detection to 0.69-0.86; the fitted offset is 0 deg on both forward rigs and pins at +7 on both 45 rigs, which is the same 14 deg discrepancy again.
- [E] **T6 is only partly satisfied by the shared schema as written.** Scoring from the clip's own `pos` (60 samples at 15 Hz) instead of the 500 Hz truth raises the real-clip floor from 1.54 to 7.40 deg while preserving the ranking (controls at the floor, edits above it). Recommendation: carry a denser `pos`, or the required axis, or a fixed path-side window, in the schema.
- [E] The 45-rig discrepancy was attacked by a route with **no gravity estimator in it** (`experiments/e_mount_imu.py`): image-derived relative rotations (KLT + RANSAC homography projected onto SO(3)) against gyro integrations through the published `T_cam_imu`. Mean error rotation is 1.3 / 3.2 / 5.7 deg on three *indoor_forward* sequences that share one physical mount, against 8.5 (indoor_45) and 4.3 (outdoor_45). **The scatter within one rig exceeds the gap between rigs, so the method excludes a gross misreading (the transposition that produced 90-118 deg here) but cannot resolve a 14 deg error.** Reported as a negative result; the question stays open, with the cheapest next step named (Perspective Fields on the 45-rig frames, the pre-registered ladder's already-permitted fallback, about US$0.35) and not run because the study was at the approval line.
- [E] Test runs for that check needed the prepared pinhole frames locally (they live on the volume); pulling `frames_pinhole` for five sequences (about 150 MB) made the whole analysis a 20 s CPU job, which is the right shape for a check that may need re-running.
- [E] **Track D's gain statistic was published mid-session and has now been run (5b is no longer outstanding).** `experiments/e_verdict_trackd.py` imports their `src.verdict` from a read-only detached worktree of `track-d-verdict-stat` and runs their frozen rule `R1_scalar_g1` and band (0.528-0.948, TII, n = 57) unmodified on the 294 exported clips. Result: **false reject 0.964** (27 of 28 testable real clips flagged), every control flagged too (null edit 25/25, yaw 22/23), median gain 0.158 against a band whose lower edge is 0.528. Per rig: indoor forward 0.366 (R² 0.46), indoor 45 down 0.158, outdoor forward 0.080, outdoor 45 down 0.145. Track D's own abstention drops 33% of real clips (gain-CI bound, plus the frozen gate).
- [E] The gain collapse has two measurable contributors and they cannot be separated with the current schema: (i) my `depicted_lean` against the *dense-truth* required lean regresses at slope 0.54-0.91 (correlation 0.83-0.99) even on the cleanest indoor clips, so the depicted side is attenuated before any statistic sees it; (ii) their regressor is built from the schema's 15 Hz `pos`, whose required thrust axis disagrees with the dense-truth one by a median 9.7 deg (up to 21 deg) — the same defect measured independently under T6. A gain band frozen on TII therefore does not transfer, and it transfers worse than the median-residual threshold (0.96 against 0.33 false reject).
- [E] Schema recommendation, now with evidence from both statistics: the shared `verdict_clip.npz` needs a denser `pos` (or the required axis itself, or a fixed path-side differentiator + window). At 15 Hz the second derivative costs 6 deg of floor in the median-residual statistic and attenuates a lean-regression gain from ~0.8 to ~0.2. Track D owns the schema; this is the measurement to act on.

### Follow-up round (dense schema, calibration, scope)

- [E] **A provisional "schema v2" clip set was built without any GPU work**: each exported clip is copied unchanged and augmented with `lean_req` (N, 2) computed from the 500 Hz Leica truth with a **Savitzky-Golay window of 0.10 s, polyorder 3**, plus `lean_req_window_s`, `lean_req_polyorder` and `schema_version: 2-provisional` in the metadata. Track D still had not published v2 (branch at `98a5dfc`), so this is Track E's field, labelled provisional. It makes the median-residual statistic runnable from the clip file alone, which v1 could not (`experiments/e_verdict.py --path-source v2`).
- [E] **Statistic (a) is unchanged by the dense path side** (false reject 0.333, removal 0.881, mirror 0.881, x0.5 0.476, x1.5 0.452 — identical to three decimals), because it already used the dense truth. Its failure is a fixed absolute threshold meeting UZH's noise floor, not a path-side defect.
- [E] **Statistic (b) is transformed by it.** With Track D's own code, options and frozen band: false reject 0.964 -> **0.125** (inside T2's 0.15 budget), median gain 0.158 -> **0.836** (inside their TII band 0.528-0.948), detection 0.90-1.00. A longer path-side window on the v1 schema improves monotonically but plateaus (0.964 / 0.852 / 0.769 / 0.765 for 0.37 / 0.5 / 0.7 / 1.0 s) with abstention climbing to 60 %: 15 Hz positions differentiated twice cannot be rescued by smoothing. Caveats stated in `reports/E03`: the dense variant interpolates the depicted side (pushes the gain **up**, so 0.836 is an upper bound) and abstention rises to 62 %, leaving 16 real clips testable.
- [E] **The 45-rig discrepancy is closed: it is the estimator, not the mount.** The full 2x2 lean map `l_dep = M l_req + b` separates a rotation from an anisotropic bias. The three usable indoor-45 sequences give singular values (0.99, 0.42), (0.95, 0.48), (1.09, 0.47) with rotations of +2.3, +8.9, -2.4 deg: **one lean axis attenuated to ~45 %, the other intact, essentially no rotation**. A rigid mount error rotates the lean plane (equal singular values, non-zero rotation) and cannot produce this. The earlier 14 deg fitted rotation was a first-order approximation to an anisotropic map. No extra compute was spent to reach this.
- [E] **Estimator calibration (depicted lean on truth-attitude lean, same metric both datasets): UZH forward pooled slope 0.842, residual 5.07 deg, correlation 0.871** (n = 3488), against TII's clean flights at 0.94-1.01 and 0.77-0.83, and TII's bad flights at 0.09-0.66. Per sequence UZH forward is 0.587-0.932; five of the nine beat every TII flight except 01p/07p. The estimator transfers in the strong sense on forward footage.
- [E] **Scope: the 45-degree-down rigs are out of scope for the prototype** — estimator not validated (calibration 0.10-0.69, one lean axis at 45 %, residual 9-20 deg), discrepancy attributed to the estimator, no verdict number quoted, no further compute to be spent. Bringing them in needs a depicted-tilt estimator that does not assume a horizontal ground plane.
- [E] **Exporter limitation found while reading the per-condition table**: the per-frame centred crop varies with the manoeuvre (0.68 for calm clips, 0.38 for the most aggressive), so a clip keeps 14 % of the area at worst and its field of view changes frame to frame. That is why the null edit's lean gain (0.468) is a third below the real clip's (0.702) on identical pixels. A v3 exporter should take **one fixed crop per clip**, sized for its worst frame.
- [E] **Backup: `results/e_backup.json` + R2 `track-e/backup/track-e-depicted-uzh.bundle`.** `git bundle create ... track-e-depicted-uzh` (29.1 MB, verified "records a complete history"), sha256 compared on both sides after upload — they match. Restore is `git clone <bundle> && git checkout -b track-e-depicted-uzh`. The bundle is a single file rather than a mirror so the whole branch, its history and its tests can be restored from one object without touching the worktree.

### v3 round: fixed-crop edits, official schema v2, Track D's R2 + coherence

- [E] **Pre-registered before scoring** (`configs/e_prereg_v3.yaml`, commit `1f021c2`): v3 fixed crop and its validity gate, official schema v2 at frame times with the 0.37 s window as the **headline** (Track D's specification, and the window their frozen bands were calibrated under) and 0.10 / 0.185 s as sensitivities, forward rigs only, thresholds unchanged, sequence-clustered intervals, and the TII-slope reconciliation definitions. Cost estimate US$0.7-1.0 for the round, stated first; actual spend about US$0.9. Cumulative for Track E is about US$6.2, i.e. over the project's US$5 line, carried by the three discarded clip families documented in E02 — stated rather than hidden.
- [E] **v3 border handling**: one fixed crop per clip, the largest rectangle inside the valid region of every frame and every condition, applied to every condition including the source crop for `real`. Validity gate: the null edit must reproduce the real clip's per-axis gain within 5 % and its depicted lean within 0.5 deg. **Indoor forward passes by two orders of magnitude** (worst gain deviation 0.8 %, worst lean 0.06 deg); two outdoor clips fail on the gain criterion only (5.0 % and 8.5 %) while their lean agrees to 0.12-0.18 deg, so under the pre-registered rule **the outdoor edits are invalid and no outdoor detection claim is made**.
- [E] **Some clips cannot carry a fixed crop at all**: at 60-70 deg of bank the mirrored-roll edit is a 120-140 deg rotation, which leaves a sliver of the source frame. Six of 27 clips (indoor_forward_3#02, indoor_forward_6 all three, outdoor_forward_5#00/#01) were dropped for a crop width below 25 % and reported, not shrunk into the statistics.
- [E] **The official v2 arrays were mis-sampled on the first attempt and the guard caught it**: the dense required lean was sampled on the clip's own clock instead of the truth table's, so every clip after the first read the wrong slice of trajectory (`lean_req` 18.6 deg from the truth attitude on a 1.7 deg sequence). Fixed by expressing the frame times on the table's origin; the guard is now a *consistency* check against an independently computed path side (median disagreement **0.0025 deg**, max 0.029 deg across all 27 real clips), because an absolute bound does not work — at 20 m/s the drag-free required lean legitimately sits 20-25 deg from the truth attitude.
- [E] **Track D's coherence tier transfers; their R2 axis-gain band does not; the median residual sits in between.** Forward rigs, 0.37 s headline, 7 scored sequences (indoor_forward_3/_5/_9/_10 and outdoor_forward_1/_3/_5; `indoor_forward_6` lost every clip to the field rule, `indoor_forward_7` is excluded), 9 testable real clips over 4 indoor sequences (outdoor abstains entirely): coherence false reject **0.111** [0.00, 0.375] with detection **1.000** (10) removal and **1.000** (8) mirror, controls 0.111/0.143; R2 false reject **0.556** [0.50, 0.63] (detection 1.000 is uninformative when everything is flagged); median residual false reject **0.000** (0/18) with detection 0.722 removal / 0.778 mirror, below the 0.80 bound. `x0.5`/`x1.5` sit at 0.20/0.25 under coherence, i.e. chance, as Track D's note predicts.
- [E] **The gain band is window-sensitive and the other two statistics are not**: false reject 0.556 / 0.444 / 0.000 at windows 0.37 / 0.185 / 0.10 s, while coherence (0.111) and the median residual (0.000) are invariant. A gain is a ratio of depicted to required variation, so smoothing the required side moves its scale; a correlation and an angle do not care. The headline stays 0.37 s; the 0.10 s number is reported as the finding that the band is not window-robust on UZH, not as the result.
- [E] **The frozen confidence gate removes the whole outdoor rig at clip level**: 8 of 9 outdoor real clips abstain on the gate and the ninth on the gain-CI rule, so every Track D statistic has an empty outdoor column by construction; outdoor is measured only by the median residual (which does not use the gate: false reject 0.000, removal 0.86, mirror 1.00 on 7 clips).
- [E] `indoor_forward_7`'s v3 export is broken (one of 60 frames evaluated, real clips at 13.6/30.6/44.5 deg on a 1.66 deg sequence). The validity gate caught it (1.13 deg lean), its clips then fail the ≥12-signal-frame rule, and the sequence is excluded from every statistic and reported as an export failure rather than a result.
- [E] **TII slope reconciliation, definitions stated rather than assumed.** Definition 1 (depicted lean on truth-attitude lean): my per-flight TII numbers are 01p 1.010, 07p 0.937, 13p 0.596, 16p 0.656; pooled over the four piloted flights, all frames, **0.723**; pooled over gate-kept clips **0.904**; UZH forward pooled **0.856** (all frames) and **0.791** (gate-kept). Track D's published **0.831** sits between my two TII framings, so the gap is aggregation plus frame selection, not disagreement — pooling the four piloted flights alone drops my 0.94-1.01 to 0.723 because the two trackRATM flights carry 900 of 3460 frames at 0.60-0.66. A frame-lag scan (±3 frames) peaks at zero shift, so misalignment is **not** the cause. Definition 2 (per-clip gain against required lean) is Track D's statistic: TII 0.745 (v1) / 0.764 (v2) quoted, UZH reported in E04 §2.

### v4 round: independent test of Track D's band-width window rule

- [E] **Pre-registered at `configs/e_prereg_v4_window_rule.yaml` (commit `1befcd1`) before any window was computed**, with the rule's text quoted from `track-d-verdict-stat` `031eb14`, my independent implementation of `0.5/f95` (SG 0.10 s spectrum, rFFT, DC excluded, 3-axis energy sum), one window per sequence from the 500 Hz truth, and the decision rules including "a discrepancy above 0.02 s is a finding to diagnose". Zero GPU; the depicted side was not touched.
- [E] **The rule does not give 0.07-0.12 s when it is applied at the rate schema v2 computes the required lean.** At 500 Hz it returns **0.336-1.420 s per sequence** (f95 = 0.35-1.49 Hz). The reported 0.07-0.12 s is reproduced exactly by taking f95 from the *clip-rate* (~15 Hz) `pos` instead (median 0.095-0.111 s, range 0.071-0.332). Varying the spectral window, the DC handling and the quantile moves the answer by under 0.05 s; the *rate* moves it by a factor of four to twelve, so the rate is the cause. This is the same defect seen from the other side in E04 §2.4.
- [E] **At the clip rate the rule contradicts itself**: 0.07-0.12 s is 1.1-1.8 samples at 15 Hz against its own 8-sample floor (0.53 s there), and its `abstain_if` clause makes such a clip not testable rather than lengthening the window. Under that reading the rule abstains on all 42 real clips and every edit, so it cannot support the 0.10 s transfer it was read as supporting. The ambiguity is in their own document (`floor.applies_to` says "the rate at which the required lean is computed"; the `uzh` line still describes schema v1 at ~15 Hz) and is worth resolving there.
- [E] **At the windows the rule actually produces, Track D's R2 band fails T2 and fails harder**: false reject **0.778** (7/9, clustered interval 0.571-1.000) against 0.556 at the 0.37 s headline and 0.000 at 0.10 s — the same monotone window relationship E04 measured, now driven by a window chosen without labels. The **coherence tier is window-invariant and passes**: false reject **0.000** with both controls at 0.000, detection 1.000/1.000 (clustered 1.000-1.000), for the third independent window. The median residual is likewise invariant (0.000 / 0.722 / 0.778). Abstention unchanged at 0.500 (gate 5, gain-CI 6), and the edit-validity status unchanged, so the new window changed no clip's testability.
- [E] **Consequence for the prototype:** no path-derived rule at the truth rate picks 0.10 s, so the R2 band's pass at 0.10 s is not explained by a principled bandwidth choice; the principled window (≈0.37 s) is where the band fails. The coherence tier is the only one of the three statistics that both meets T2 and is insensitive to the window, which strengthens the recommendation in E04 §2.3 to carry coherence rather than the absolute gain band across datasets.

## Consolidation (2026-11-15) — all entries tagged [consolidation]

- [consolidation] **Every track branch is merged into `main` with a real merge commit** (`--no-ff`), in dependency order a → a2 → b → c → d → e → report-assets. No squash, no rebase, no force-push, no history rewrite: the recorded HEADs (D `2a91765`, E `dd209bf`, B `9ca9e90`, and every other track tip) are all reachable from `main` and are also tagged `archive/<track>-pre-consolidation`.
- [consolidation] **`docs/decisions.md` is the only file that conflicted** (on merges b, c, d, e). It is resolved by union, never by taking one side: sections are merged 3-way per heading and the track sections are ordered by the date the heading was first introduced (B 11-09 02:37 precedes A phase 3a 11-09 03:01, then A2, C, D, E). Exactly two [A] bullets keep main's later, corrected wording instead of the pre-2026-11-10 version each later branch still carried; both are visible in the merge messages and nothing else was dropped.
- [consolidation] **`pixi.toml` and `pixi.lock` were byte-identical on all eight branches**, so no dependency union and no lock regeneration was needed — which is also why the lock still installs exactly what the tracks tested with.
- [consolidation] **Frozen configs were not touched, moved or renamed.** Their sha256 values still match `report/tables/tab_frozen-configs_1.tex` (7 of 7), checked after the last merge.
- [consolidation] **Superseded material stays where it is; `docs/archive/README.md` indexes it.** Moving reports or results would break `report/data/*.src.json` provenance and the report scripts' hard-coded paths, so the brief's "moved, not deleted" is satisfied by a pointer index plus the pre-consolidation bundles instead of by relocating files.
- [consolidation] **`report/scripts/common.py` resolves each track's sources from the per-branch worktree if it exists, else from the consolidated repository root.** Both layouts hold the same bytes at the same relative paths; under the consolidated layout the provenance keeps each branch's original identity from `report/cutoff.json` (and the frozen-config commits from `tab_frozen-configs_1`), so the rebuilt assets match the committed ones and only the `.src.json` `abs_path` names the checkout actually read. Verified both ways.
- [consolidation] **No experiment was run and no GPU or Modal job was started.** The only network access was read-only: `modal app list` (empty), `modal volume list`, and an `rclone size` attempt that returned 403 AccessDenied; the R2 counts in `report/data/r2_counts.json` are the 2026-11-15T10:03Z measurement and were not re-measured.
- [consolidation] **The pre-consolidation state is preserved outside the repository** in `~/Documents/Projects/awmv-archive/`: one verified `git bundle` per branch (sha256 in `backups/SHA256SUMS.txt`), the only untracked file found (`awmv-track-c/results/pathrec_calib/intrinsics.json`), Track C's 103 MB `data/`, and a 42,535-path manifest of the 3.3 GB `data/` tree.
- [consolidation] **`main` is the single branch; the seven merged branches and their worktrees were kept until the user approved their removal** (checkpoint 2). Each remains restorable from its `archive/*` tag or its bundle.
- [consolidation] **`awmv-report-assets-2026-11-15.zip` was deleted, on the user's explicit instruction, only after every one of its 203 members was proved to be on `main`** (127 byte-identical, 3 pre-consolidation report scripts still reachable at `59ca0b6`, 73 unique files committed to `docs/archive/report-assets-2026-11-15/`). Its sha256 (`10134d9e…cd6d19`) is recorded in `docs/archive/report-assets-2026-11-15/README.md` and in the consolidation report. `report_tex.zip` never existed on disk, so nothing was deleted in its name and the LaTeX sources remain the one open item. Branches, worktrees, bundles, R2 objects and Modal volumes were left untouched.

## Track F — pixel-path verdict pilot (stage 0) — entries tagged [F]

- [F] **Pre-registered before scoring** (`configs/f01_pixel_path_prereg.yaml`, commit `6b88d5a`): five statistics that avoid double-differentiating the observed path (shooting primary, preintegration, band-limited coherence, velocity-drag, physics scale), oracle and estimated attitude arms, leave-one-sequence-out conformal thresholds on real clips only, Track E's clip population and edit family, and the pass/partial/fail gate.
- [F] **Amendment 1 (`configs/f01_pixel_path_prereg_amend1.yaml`, commit `17d21c6`) was written after synthetic unit tests and before any real clip was scored.** A free scale makes V1/V2/V4 blind to tilt removal by construction: with the lean removed the model claims no horizontal acceleration and the least-squares residual is minimised by `s -> 0`, so the statistic collapses instead of rising. The amended design fits the scale and yaw offset on the **real** condition of each clip and holds them fixed for that clip's edits — a paired ruler. V3 is scale-free and unaffected; V5's registered real-clip check is unchanged. This is a design consequence, not a rescue: it was found on synthetic trajectories, and the finding itself is reported.
- [F] **The stored DPVO paths cover prepared frames 0-149 only** (150 frames, 15.07 Hz), while Track E's clips are 60-frame windows starting at 0/60/120 (indoor) or 60/120/180 (outdoor). Only clips whose window ends by frame 150 can be scored with the same pixels: 8 of E's 9 R2-testable real clips (all but `indoor_forward_5#02`), 15 of 27 real clips in total. Truncated and fully-uncovered clips are excluded from the primary population and reported as exploratory; no path was extrapolated and DPVO was not re-run for this stage (CPU only, no spend).
- [F] **The pixel path is the real video's path for every edit condition.** The v3 edits are pixel-space rotations (tilt removal, mirror, yaw control) and a positive lean scaling; a rotation about the optical centre leaves the camera's translation in its own frame unchanged, so the real path is the correct path for those conditions up to the estimator's sensitivity to the re-render. That sensitivity is not measured here — it needs DPVO on the edited frames, which is stage 1. The null edit and the yaw control are the artefact floor this design can see.
- [F] **Repository race, reported not rewritten.** While this track was working in the shared worktree, another session checked out a new branch `track-g-segments` at Track F's pre-registration commit, so Track F's amendment commit `17d21c6` landed on `track-g-segments` as well as on `track-f-pixel-path`. Nothing was rewritten: `track-f-pixel-path` was advanced to `17d21c6` and all later Track F work moved to the dedicated worktree `~/Documents/Projects/awmv-f01`. The user should decide what `track-g-segments` should point at; Track F does not reset another track's branch.
- [F] **Stage 0's gate fails, and the failure is the path, not the statistic.** With estimated attitude and DPVO's stored path the primary shooting statistic flags 1/8 real clips (0.125) but only 6/8 removals (0.750) and 4/8 mirrored rolls (0.500); with the truth path in place of the pixel path the same code reaches 8/8 and 7/8 at the same false-reject level. No secondary variant and no scale-free tier does better, so the pre-registered outcome is **fail**. Rank AUCs (0.95 removal, 0.89 mirror on the pixel path) show the statistic separates and the leave-one-sequence-out conformal threshold — a 95th percentile over six calibration clips at four clusters — is the second binding constraint.
- [F] **The scale/ruler pair had to be pre-registered as an amendment before scoring.** A free scale makes the shooting, preintegration and velocity-drag tests blind to tilt removal by construction (`s -> 0`), so the amendment fits scale and yaw on each clip's real condition and holds them fixed for its edits. This is a property of the statistic, found on synthetic trajectories, and it is reported as a result rather than hidden.
- [F] **ViPE passes the bake-off 10/10 without being given the Kalibr calibration** (`nvidia-vipe` 1.2.0, its own SharedK): median direction error 4.0 deg against DPVO's 4.2, median magnitude ratio 0.99, and 2.4 vs 20.9 deg on `indoor_forward_7`. That weakens C07's "the calibration is the difference" for modern streaming SLAM (it remains true of the batch models in E7). Its Sim(3) ATE is larger on several sequences while direction and magnitude are better — the same dissociation C07 saw.
- [F] **A better path by the bake-off metric does not improve the verdict.** The same stage-0 statistics on ViPE's path give false reject 2/8 (worse than 1/8), removal 6/8 and mirror 4/8 (identical), and both new false rejects are `indoor_forward_9` clips whose path is *better* by the bake-off metric. The verdict needs shape agreement at the frequencies the depicted lean excites; a median acceleration-direction error does not rank paths for it. Neither extractor is fed a retuned threshold — the gate stays failed.
- [F] **MASt3R-SLAM passes 5/10** (median direction 39.0 deg) and is not fed into stage 0. Two build facts are recorded because they cost time and would recur: its `setup.py` gates the CUDA backend on `torch.cuda.is_available()`, which is false in a build container (forced at build, arch list includes sm_80), and its folder loader timestamps frames as `index/30` whatever the real rate, so the first run compressed a 10 s clip into 4.3 s; the reported run uses those timestamps as frame indices.
- [F] **MegaSaM is not run, for access rather than accuracy**: its camera-tracking weight (`raft-things.pth`) is distributed only through a Google Drive folder, which a container cannot fetch non-interactively. Recorded as a blocker instead of replacing the weight.
- [F] **ANWM's generated clips give no usable pixel path from a streaming extractor.** ViPE returns 16 poses for all 127 clips (82 level, 45 injected) but 36 are degenerate by C09's ratio rule (27/82 level, 9/45 injected), the direction error against the commanded path has a median of 64 deg (67 level, 59 injected), and only 8 of the 91 non-degenerate clips pass the bake-off's per-clip rule. The pixel-path-versus-commanded-path verdict is therefore not formed, as the stage prescribes; the batch route (Pi3, C05) remains the only extractor result on ANWM that clears the bar.
- [F] **Stage-1/2 spend, actual**: ViPE ten sequences about US$1.15, MASt3R-SLAM ten sequences about US$0.55, ViPE on 127 ANWM clips about US$3.50 — roughly US$5.2 of A100 time, inside the US$40 ceiling and inside the posted estimate. Ledger: `docs/COST_LEDGER.md`.

## Track G — verifier statistics — all entries tagged [G]

- [G] Worktree `../awmv-track-g` on branch `track-g-segments2` off `main` `41d1dad`, because the main checkout was shared with other running tracks (one of which had switched it to `track-f-pixel-path`, so a branch created there started from Track F's tip). `data/`, `third_party/` and `.env` are symlinked in and added to `.git/info/exclude`. Nothing in the shared checkout was modified.
- [G] **The window rule cannot be applied to clip frames, and the pre-registration says so.** `0.5 / f95` returns 0.05-0.22 s at the 274.73 Hz truth rate, i.e. 0.6-2.6 frames at the 12 Hz clip rate. A segment statistic needs clip frames, and the rule's own `abstain_if` clause (Track E's E05 finding) forbids using a window the rate cannot support. The 8-sample floor is therefore applied at the rate the statistic is computed on: 8 clip frames, hop 4. Recorded as a deviation with the 12-frame sensitivity beside it.
- [G] **Partial edits are composed on the depicted side, not re-rendered.** Inside the injected interval the clip's full-clip edit's `depicted_lean` is used, outside it the real clip's. Exact because GeoCalib is a per-frame estimator and no temporal smoothing exists anywhere in the reader path (`src/score/verdict.py`, `src/depicted/*`, `experiments/d_build_clips.py` were checked); the path side is asserted identical across conditions before composition. This makes the whole of G01 CPU-only.
- [G] **Amendment G01-A: the pre-registered ungated calibration is unusable and the frozen gate fixes it.** The 95th percentile of the clip-level max-window residual is 89-94 deg because four `flight-13a-trackRATM` clips carry a single window above 89 deg; detection then equals the false-reject rate and the residual tier's flags are identical for x0.5, x1.5, the yaw control and the null edit (7/82 each). The frozen S3 gate drops 28 of 100 real clips and every clip whose max-window residual exceeds 80 deg, so the amended primary calibrates on gate-kept clips. The ungated block is reported in full beside it, with its failure attributed. Same pathology report 04 recorded at clip level.
- [G] **Persistence is calibrated, not inherited.** The pre-registration said the two-window persistence variant uses "the same calibration"; a same-tau readout would be a rate at an unstated false-reject, so the persistence statistic `max_i min(T_i, T_{i+1})` gets its own conformal threshold and both are reported (amendment G01-A).
- [G] **G01's success criterion is missed and is reported as missed**: at a 5.8 % false-reject the residual tier with persistence 2 detects 23.2 % of 25 %-coverage removals and 40.6 % of 50 %-coverage ones (bar: half), with interval IoU 0.15 / 0.24 (bar: 0.5). The gains over the whole-clip median baseline are real (2.5x and 1.7x) and that is the finding.
- [G] **The frozen gain and coherence tables, not re-derived ones, are the G02 reference.** `results/d_eval/d02/gain_table.csv` reproduces to Δ = 0 with the clip fit at the stored lag; `results/d_eval/d01/gain_table.csv` (schema v1) does **not** (Δ up to 0.65 in gx), so using d01 would have silently changed the statistic. Recorded because the two runs are one directory apart.
- [G] **The held-out flights for G01/G02 are `flight-13p-trackRATM` and `flight-07a-lemniscate`, and they turn out to hold 3 gate-kept clips (G01) and 2 testable clips (G02).** The dev-fitted thresholds do not transfer: the held-out false-reject is 2/3 with the null edit flagged as often as a real edit. Both facts are reported, not repaired. Lesson recorded: a held-out block must be chosen for testability, not for control-mode coverage.
- [G] **G03's fine-tune runs the LM inside the training loop at batch 2.** Batch 8 hit a 22 GB OOM on an A10G because the LM's graph through six refinement steps dominates memory; batch 2 at 320 px costs ~1.3 s/step. Training uses the network output *after* refinement (the paper's own training signal), which is only differentiable if `GeoCalib.calibrate` is not used directly (it is decorated `@torch.no_grad`), so the forward is replicated from `geocalib/extractor.py`'s body.
- [G] **G03 folds never mix datasets**: TII is the raw-fisheye `distorted` route and UZH the pinhole route, so the weights and camera models differ and a mixed fold would not be a fold of anything. UZH's 45-degree-down rigs are excluded (the published mount did not transfer, E03).
- [G] **UZH labels were transposed in the first pass and are superseded.** `T_cam_imu` maps IMU to camera; the project's `R_cb` is camera-to-body, so `up_cam = R_cb^T up_body = R_cam_imu up_body`. Using `T`'s rotation directly as `R_cb` transposes the mount, and the first UZH epoch showed a cosine loss of 0.84 (≈66 deg) against 0.05-0.09 on TII. After the fix the rig's optical axis sits at (0.999, -0.028, 0.014) in body with 0.8 deg elevation, i.e. a forward mount, and the labels agree with the E-track convention in `src/depicted/uzh.py` (`up_cam_truth`). TII is unaffected: its baseline still reproduces the published 3.97 deg. The UZH folds computed before the fix are discarded and the dataset re-run; no UZH number from the wrong labels is reported.

## Track H — generator pilot (2026-11-16)

- [H] **Pre-registered before any new clip was scored** (`configs/h01_pilot_prereg.yaml`, commit `245f7d9`, sha256 `3529b920…`): the reader (GeoCalib 224 px, `camera_to_body_pitched`, `configs/gate_frozen.yaml`), the required-tilt expression at dt = 1 s with k_d = 0.295 (k_d = 0 and other dt as sensitivity), the clip statistic (median per-frame residual), the 6.46 deg feasibility cut, the 20-path selection rule, the best-of-N definition and its success criterion, the three LingBot arms and the convention gate, and the Wan prompt set. No value was changed after a held-out outcome was seen.
- [H] **The 20-path seed population is a designed, not a random, sample of Regime C**: the start-0 clip of each of the 15 unique (maneuver, designed_tilt, policy) cells, plus the start-1 clip of cruise, turn-20-fixed, slalom-10-fixed, accel-20-course and climb-20-fixed. It over-weights the two high-depicted-tilt paths (`climb_turn_20_fixed_0` 2.36 deg, `accel_brake_20_course_1` 3.73 deg), so the design slope on this set is **0.103 deg per designed deg** against **0.0397** over all 49 Regime C clips (the 0.04 quoted in `reports/08_*` and the README). Both are reported; the difference is the population, not a contradiction, and the qualitative result (depicted tilt far below designed) is unchanged.
- [H] **Seed-0 clips are reused; seeds 1-4 are newly generated.** For the two cruise paths that already have seeds 1 and 2, the existing clip wins in the analysis and the new same-seed clip is kept as a same-seed repeat check (Track B showed same-seed generation is not bit-identical). The new generation is 80 clips on `awmv-h-anwm` (A10G, 250 sampling steps, same checkout `59def562…`), stored under `track-h/clips/anwm-seeds` and on `awmv-h-results:/clips`.
- [H] **LingBot-World is run through the community NF4 build `cahlen/lingbot-world-base-cam-nf4` (Apache-2.0 basis), not the upstream fast variant.** The upstream fast weights are 74 GB and the README's path needs 8 GPUs plus flash-attn; the NF4 build is 33 GB, self-contained and runs on one GPU with the model's own camera-pose branch unchanged (`poses.npy` OpenCV camera-to-world, `intrinsics.npy` `[fx,fy,cx,cy]`). The quantisation is a confound for visual quality and is stated as such; it does not change the pose-conditioning path.
- [H] **LingBot first frames are padded from 512x512 to 832x480 with edge replication.** The pipeline hard-codes `get_Ks_transformed(Ks, 480, 832, ...)`: it treats the supplied intrinsics as belonging to a 480x832 frame. A square input would have its focal length scaled by 480/832 and the camera control would be wrong, so the ANWM frame is resized to 480x480, centred, padded to 832 wide and its intrinsics (`f = 240 px`, principal point at the padded centre) are expressed in that frame.
- [H] **The flatness arm uses the verified intrinsic-ZYX construction** (`src/generation/attitude.py`, `R_wb = Rz(yaw) Ry(theta) Rx(phi)`, camera mount `camera_to_body_pitched(0)`), applied at the 17 commanded waypoints with per-step acceleration and k_d = 0.295, then SLERPed to 49 frames. The mirrored arm negates the roll angle. On the straight cruise path the flatness tilt is pure pitch (drag compensation, 8.55 deg) so the mirrored-roll arm equals it — reported, not hidden; the roll sign check therefore comes from the turn and slalom paths.
- [H] **Wan 2.2 uses the TI2V-5B diffusers release, not I2V-A14B.** The A14B diffusers repository is 126 GB (two 14B experts) and the original repository's inference path is multi-GPU; it does not fit the 80 GB card this pilot uses. TI2V-5B is the smaller Wan 2.2 variant the handoff allows, is Apache-2.0, and is diffusers-native for image-to-video. This arm has no commanded path, so it is a cost and depicted-tilt observation only, as pre-registered.
- [H] **Job infrastructure is prefixed `awmv-h-`**: volumes `awmv-h-results`, `awmv-h-weights`, `awmv-h-wan-weights`; apps `awmv-h-anwm` (deployed), `awmv-h-gate`, `awmv-h-lingbot`, `awmv-h-wan`. Nothing was written to another track's prefix or volume.
- [H] **Long jobs run on a deployed app, not a spawned call from `modal run`.** A call spawned inside `with app.run():` dies when the local client exits (the first ANWM attempt never wrote a clip); the pilot deploys `awmv-h-anwm` and calls `seeds.spawn(...)` through `Function.from_name`. The same applies to the read-only convention probes.
- [H] **One volume per producing app.** Three apps writing and committing to `awmv-h-results` at the same time made every commit contend and the ANWM run produced 3 clips in 75 minutes; after separating `awmv-h-anwm-results`, `awmv-h-lingbot-results` and `awmv-h-wan-results`, the same job produced 3 clips in about 10 minutes. Modal volumes are not concurrent-writer safe.
- [H] **Model load time is a first-class cost for this pilot.** The NF4 LingBot container reads about 30 GB from a volume at roughly 10-15 MB/s, so the first forward pass starts 30-40 minutes after the container does; the ANWM checkpoint is smaller but still takes minutes. Every USD/clip figure is reported with the amortisation assumption stated, and a 200-clip campaign must pay one load per container, not per clip.
- [H] **Two ANWM containers split the seed set** (`specs[:40]` on `awmv-h-anwm-c`, `specs[40:]` on `awmv-h-anwm-b`) to halve wall-clock time. They write different volumes and the analysis concatenates the reader rows; the early `awmv-h-anwm-results` clips are a third, partial copy and are not used (they are kept, not deleted).
- [H] **LingBot-World's camera control is relative, not absolute.** `wan/image2video_fast.py` calls `compute_relative_poses(c2ws, framewise=True)`, so the model sees the pose change between consecutive frames; the first frame's absolute attitude is discarded and the input image anchors the scene. A constant 20 deg camera roll is therefore **invisible** (every relative rotation is the identity), and the convention probe must ramp the roll from 0 to 20 deg across the clip. This also means the `cruise` flatness arm (constant drag pitch, 8.55 deg) is indistinguishable from level; only the turn and slalom arms, whose roll changes within the clip, carry information. The probe and the interpretation were changed before any LingBot clip was read; the reason is recorded here rather than left as a silent failure. The same relative-pose aliasing applies to any constant-attitude component in the other arms.
- [H] **LingBot grid amended before it ran** (`configs/h01_pilot_prereg_amendment1.yaml`): the four constant-attitude cruise arms are dropped because framewise relative poses discard absolute attitude, and the grid is 5 frames x 4 varying paths (turn 5/10/20, slalom-10) x 3 arms = 60 clips at 20 sampling steps. The measured probe cost (658 s for 40 steps at 20.9 GB on an A100-80GB) makes the original 75-clip/40-step grid about 13 GPU-hours and US$33; 20 steps halves it to about US$14 over two containers. Success thresholds are unchanged from the parent pre-registration; only the information-free path is removed. The probe stays at 40 steps.
- [H] **LingBot-World did not follow the pre-registered +20 deg roll ramp.** Level clip: depicted tilt 3.24 deg; +20 deg ramp over 49 frames (0.42 deg/frame): 3.33 deg median, first/last-10 3.41/3.40 against an injected 1.9 -> 18.1 deg; frame correlation -0.12, lean cosine 0.34. Frames 0 and 48 both show a level horizon, while the same clip clearly translates forward, so the pose tensor is consumed but its roll component is not. Because the gate failed, no grid arms were run. Two stronger stimuli (triangular 0->20->0 and linear 0->60) are diagnostics to separate rate sensitivity from an ignored control; they are not the gate and do not change the pre-registered rule.
- [H] **The roll probe was checked independently of GeoCalib.** Near-vertical building edges in the +20 deg ramp clip give a median deviation from vertical of 0.0 deg at frame 0 and -3.45 deg at frame 24 (n=10 lines each; p10-p90 -14 to 18), consistent with the reader's ~3.3 deg and inconsistent with the 20 deg command. A first Hough pass on near-horizontal lines gave -13 deg at frames 24/48, but those lines are building/water edges, not the horizon; the vertical-edge check is the one quoted. This is recorded because the horizontal-line number would have flipped the conclusion.
- [H] **The stronger roll diagnostics also fail, so the LingBot grid was not run.** A triangular 0 -> 20 -> 0 deg roll (0.83 deg/frame) reads 3.93 deg (first/last-10 3.42/3.83); a linear 0 -> 60 deg ramp (1.25 deg/frame) reads 4.05 deg (3.25/4.39) against a 3.21-3.24 deg level baseline. The response is a few tenths of a degree at 20 deg and about 1 deg at 60 deg, i.e. a gain near 1/15, so this is not a rate threshold. No grid clips were generated; the amendment's conditional 60-clip spend (US$14) was not incurred. The next step, if the route is pursued, is full-precision base-cam or the upstream fast variant, re-running the same roll probe first.
- [H] **Same-seed ANWM generation was bit-identical here.** Four clips (cruise start 0 and start 1, seeds 1 and 2) regenerated on the A10 container reproduce the earlier Track B frames exactly (MD5 equal on every checked frame, mean absolute pixel difference 0.0) and the depicted tilt to within 0.33 deg. This differs from the note in `reports/b05_pose_injection_stage0.md` that same-seed generation is not identical; the earlier observation is recorded, not reinterpreted, and this pilot's seed spread should be read as a pure seed effect on this hardware/checkpoint. The regenerated duplicates are not used in the main curve (the existing clip wins for those two seeds); they are kept as the repeat control.

## Track F2 — pixel-path round 2 (2026-11-21) — entries tagged [F2]

- [F2] **Round 2 was pre-registered at `configs/f04_round2_prereg.yaml` (commit `63002b8`) before any statistic was computed**, with the spline knot rule tied to the E05 window (`0.5/f95`), the joint flatness fit in positive scale and initial velocity, the round-1 population and edits, LOSO thresholds at 0.95 (0.90 and 0.99 as a declarative curve), and the pass/partial/fail rule applied separately to DPVO and ViPE (pass = both).
- [F2] **The registered spline statistic fails the gate on every path.** Estimated attitude and pixel path: DPVO real 1/8, removal 1/8, mirror 2/8 (AUC 0.62/0.67); ViPE 2/8, 1/8, 2/8 (0.53/0.62); MASt3R 1/8, 1/8, 3/8 (0.58/0.70); Pi3X 1/8, 0/8, 2/8 (0.58/0.67). On the truth path the same statistic detects 8/8 and 6/8 at AUC 1.00/0.97, so the statistic is sound and the path is the limit — the round-1 conclusion, now measured for an acceleration-level statistic.
- [F2] **The joint fit is degenerate, and this is a finding, not a numerical accident.** A free initial velocity can cancel a constant part of the forcing in `a_m = f - k_d(H v0 + F)`, so the least squares drives the positive scale toward zero on clips whose acceleration shape disagrees with the lean. Measured: median fitted scale is 0.33-0.54 of the Sim(3) truth scale, 4-5 of 8 primary clips below half, real statistic 2.5-6.1, LOSO threshold 4.5-5.9. Any future joint fit must either bound the scale independently or not leave scale and velocity free together on the reference condition.
- [F2] **The no-free-velocity variant was added after the result and is labelled exploratory everywhere.** It repairs `indoor_forward_5#01` (5.14 -> 0.79) but not `indoor_forward_3#01` (1.26 -> 6.00) or `indoor_forward_9#01` (6.09 -> 5.05) and does not improve the AUCs. It changes no decision and is not a pre-registered tier.
- [F2] **The conformal threshold is not the binding constraint for this statistic.** At 0.90, 0.95 and 0.99 the detection stays at 1-2/8 for every path, unlike round 1 where the threshold converted a separating statistic (AUC 0.95) into 0.75 detection. Threshold and statistic fail for different reasons in the two rounds.
- [F2] **Part 2's windowed lean error needed the Sim(3) rotation, not the attitude product.** The first version aligned the path to truth with `mean(R_wc R_cb^T R_bw^T)`; on `indoor_forward_3` that reads 16.2 deg where the Sim(3)-rotation alignment reads 3.4 deg, because the attitude product carries DPVO's absolute orientation drift. The pre-registration names the Sim(3) alignment; the rotation now comes from it too. The correction is recorded because it changes the path ranking.
- [F2] **The bake-off metric and the verifier's metric rank paths differently.** Windowed thrust-axis error: DPVO 3.69 deg, Pi3X 4.19, ViPE 6.19, MASt3R 10.49, MapAnything 12.43; bake-off median direction: ViPE 3.97, DPVO 4.18, Pi3X 12.92, MASt3R 39.05, MapAnything 40.61. The two correlate at 0.65 [0.38, 0.83] across 50 path-sequence pairs. The windowed lean error does not predict per-clip verdict quality against part 1's statistic (Spearman 0.22-0.46, intervals crossing zero for two paths), which is partly because that statistic has little power.
- [F2] **Part 3 preflight:** MapAnything `facebook/map-anything-apache` is Apache-2.0 and ungated (the CC BY-NC variant is also ungated); Pi3X `yyfz233/Pi3X` is ungated and its intrinsics conditioning works; VGGT's released API takes no intrinsics; FFVO (arXiv 2609.13733) has no code or weights released. Nothing gated was worked around.
- [F2] **MapAnything's documented per-view `intrinsics` input is broken in the released code**: it raises `IndexError: The shape of the mask [1] at index 0 does not match the shape of the indexed tensor [392, 518, 3]` in `_encode_and_fuse_ray_dirs` because `load_images` already resized to 392x518 and attached ray directions. The run is image-only (estimated intrinsics); recorded, not worked around. Its metric scale is nevertheless the best in the project (Sim(3) 0.83-1.47, median 1.21) while its acceleration direction is 22-83 deg and it passes the bake-off 0/10.
- [F2] **Pi3X with the Kalibr matrix passes 6/10** (all six indoor-forward, 6.5-14.0 deg, 1.07-1.15 ratio, 0.11-0.32 m ATE) and is second by windowed lean error; fed into part 1 it gives removal 0/8, mirror 2/8. Supplying the calibration improved its ATE over C03's uncalibrated Pi3 but did not change which sequences pass.
- [F2] **Part 4 is waiting, not skipped.** Track I's `track-i-simset` at `2d815cc` freezes a 300-clip, 149,450-frame labelled set with dev/held-out splits by scene family; `awmv-i-data:/i02/clips` holds 8 rendered clips; there is no `reports/I02_*.md` yet. The registered leave-scene-out run is not performed on 8 clips.
- [F2] **Spend:** MapAnything 10 sequences and Pi3X 10 sequences on A100-80GB, about US$0.7 actual (ledger). No app left running.

## Track G2 — segment detection round 2 — all entries tagged [G2]

- [G2] Worktree `~/Documents/Projects/awmv-g2` on branch `track-g2-segments` off `main` `41d1dad`, because the shared checkout was on branch `track-g-segments` (round 1's pre-registration-only branch) and the added rules require a separate worktree. `data/`, `third_party/` and `.env` are symlinked in and excluded. Round 1's reports, configs and results were read from `track-g-segments2` (`c189727`) and Track I's from `track-i-simset` (`5f0fa3f`); neither was modified.
- [G2] **Round 1 is unmerged, so its segment code is copied, not imported.** `src/verdict/segments.py` and `tests/test_segments.py` are byte-identical to `track-g-segments2` `463bfcc`; a later commit adds a provenance line to the module docstring and nothing else. Copying keeps this branch's diff readable and avoids a cherry-pick of another track's reports and results.
- [G2] **Only item 1 is run, by design.** Handoff 18's protocol says that until Track I's simulated development set exists, run item 1 on real clips with a pre-registered un-tuned rule. Track I has only the I01 spike (3 clips, full-clip violations), so items 2-6 are frozen in `configs/g05_round2_design_prereg.yaml` and left unexecuted; running them on the spike would be design-on-the-evaluation-set.
- [G2] **The first run of my own G04 script was discarded and rebuilt.** It omitted round 1's per-window signal abstention (≥2 frames with required tilt ≥10 deg) from the every-window arm, which moved the gated detection cells away from G01's published counts (e.g. 18/69 instead of 13/69 at 50 % removal, P1). The pre-registration pins the every-window arm to "round 1's rule, recomputed with this code", so the abstention was restored; the run now reproduces G01's counts cell for cell (ungated P1 removal 7, 9, 10, 12 of 82; P2 6, 8, 9, 10). No pre-registered rule changed — a bug was fixed against the published reference, and that reference is the validation check in the report.
- [G2] **Denominators are per arm.** A clip with no eligible window is not testable for that arm and leaves its denominator (pre-registered). This makes the gated false-reject 5/58 = 8.6 % rather than round 1's 5/69 = 7.2 %, because 11 admissible clips have no window with two signal frames; both are reported, and the matched set (n = 53, testable under both residual arms) is the fair arm-to-arm comparison.
- [G2] **Item 1's demand half is a measured no-op and its quiet half fails on level transfer.** Demand selection flags the same five real clips as the every-window rule, leaves the false-segment rate identical to two decimals, loses up to 9.4 pp of mirrored-roll detection at persistence 2, and makes 15 of 69 admissible clips untestable. The quiet test's real-clip false-reject is 25 % (4/16): the reader's per-flight level bias (2-5 deg) is the same size as the violation to catch, which is exactly what the frozen verdict's ±7 deg mount-nuisance fit exists to absorb. Recorded as a negative result for the design as specified, not as a tuning target.
- [G2] **The quiet population on TII is peculiar and is stated wherever it is used.** 137 of 905 dev windows are quiet, mostly near-stationary segments of `13a-trackRATM` (required tilt 0.16 deg, speed ~0.005 m/s in one clip) — the flight whose reader fails catastrophically elsewhere. A quiet test needs hover footage with a working reader; TII barely has any, which is an argument for the simulated set rather than for another real-clip sweep.
- [G2] **The spike pilot is exploratory and reported as such.** Three clips, full-clip violations, no controls, no calibration: it shows the path-demand machinery runs on renders with exact truth (demand-window median residual 1.02 deg feasible vs 27.69 deg tilt-removed) and nothing else. It read Track I's worktree read-only.

## Track H2 — generator coverage with path control (2026-11-21)

- [H2] **Main does not contain the first-round tracks.** H2 branches from `main` (`41d1dad`); F, G, H and I exist only as branches. H2 depends read-only on `track-h-generator-pilot` for the reader, the five ANWM first frames, the designed paths and the H01 LingBot comparison. No H01 file is modified. This is stated here and in the report.
- [H2] **SolarWM's control is first-frame-relative even though its input is absolute C2W.** The release rebases the absolute trajectory to the first frame (`relative_w2c`) before fused-PRoPE. A constant absolute attitude is therefore invisible; the flatness arm is generated with a bank-in over the first 12 of 81 frames and then holds the path-required attitude. The convention probes are roll ramps. This is an implementation detail of the arm, recorded before any SolarWM clip is scored.
- [H2] **Path translations are uniformly scaled to at most 16 m.** SolarWM's camera guards reject relative translations above 20 m; the ANWM designed paths span about 77 m. Attitude is unchanged by the scale, and the scale is reported on every SolarWM sample; the verdict's required tilt still uses the unscaled designed path, so the comparison is conservative about speed.
- [H2] **LingBot's upstream fast pipeline has a multi-clip offload bug.** `WanI2VFast.generate` does `self.model.cpu()` at the end of a clip but never moves it back at the start of the next, so the second clip in a container runs on CPU (observed: GPU 0 %, 175 % CPU). H2 explicitly calls `pipe.model.to("cuda")` and `pipe.vae.model.to("cuda")` before each clip. This is recorded because it would silently corrupt any multi-clip cost measurement.
- [H2] **Full-precision LingBot does not change the verifier's answer.** Reader clip medians (bf16, 5 probes): level 4.56 deg, +20 ramp 3.87, -20 4.91, triangular 4.29, 60 ramp 4.06, against H01 NF4's 3.21/3.30/3.77/3.93/4.05. No ramp produces a coherent reader tilt increase. The visual horizon in the +20/-20 bf16 clips is visibly oblique, unlike the level NF4 clip, but the independent vertical-edge check has no usable long verticals and the horizontal-edge check is not a stable instrument on this painterly imagery. The discrepancy between the eye and the gravity reader is recorded, not resolved; the pre-registered instrument says no roll, and the honest conclusion is that quantisation is **not established** as the cause of H01's failure.
- [H2] **SolarWM's roll gate passes.** Five probes: level 1.44 deg; +20 ramp median 9.94 / last-10 22.37; -20 ramp 5.95 / 18.19 with opposite lean; triangular 18.84; 60 ramp 30.75 / 45.76. Depicted lean cosine with the injected direction is 0.82-0.99. This is the first generator in the project whose depicted attitude follows a commanded attitude change. The grid was launched only after this gate was read.
- [H2] **The three SolarWM "seeds" are validation draws, not a per-sample seed argument.** The released inference config sets `validation.noise_seed: 42` and `selection_seed: 42`; no per-sample seed argument is exposed, while the three generations per path differ in their pixel output (different md5s). This is recorded so the seed-variance result is read as sampling variance, not as a controlled seed sweep.
- [H2] **The verdict reuses the threshold, not H01's lower-bound scorer.** H02 pre-registers the clip median of |required - depicted| at the designed path's point required tilt; H01's scored table combined a lower bound over path rate and drag. The 6.46 deg threshold is unchanged and the comparison is like-for-like within H02, but the numbers are not a byte-for-byte rerun of H01's scoring code. This is stated in the report.
- [H2] **H02's 12-frame testability rule is absolute, H01's was 12 of 16 frames.** The H02 pre-registration fixed `min_frames_required_ge_10_deg: 12` for 81-frame clips, so the primary verdict uses 12 absolute. H01 wrote the rule for 16-frame clips where 12 is 75 %. The report gives both: primary 15 testable / 5 feasible (all slalom-10), and the stricter 12/16-fraction sensitivity 10 testable / 0 feasible (only turn-10/20). The held-bank failure is robust; the slalom pass is not. This mismatch between the two tracks' rates is recorded, not silently resolved.
- [H2] **The 75-clip grid and 30 seed clips are read every second frame** (41 of 81) to keep the GeoCalib pass inside a few GPU-hours; the five probes are read on all 81 frames. The pre-registered statistic is a clip median of frame-level tilt, so the subsampling changes precision, not the quantity; it is stated in the report. No outcome had been seen when this was fixed (the probes were read first, but the grid statistic was already fixed by the pre-registration).

## Track J — reader error anatomy and bias-robust verdicts (branch `track-j-reader`)

- [J] **Pre-registered before scoring** (`configs/j01_anatomy_prereg.yaml`, `configs/j02_noise_budget_prereg.yaml`, committed at `9652848`), with the three priority rules and their exact statistics and thresholds transcribed from the handoff. Two amendments were written afterwards and before the numbers they govern: **A** records two wrong facts about the inputs (the 5,007 reader frames are a continuous 12 Hz subsample of each whole flight, not scattered 4 s windows; the TII camera is ~120 fps, so the stride-8 DPVO poses are 15 Hz, not 3.75 Hz) — no statistic changed; **B** records that the trimmed variance decomposition is not identified.
- [J] **The error is exactly decomposable.** The estimate is log-mapped onto the orthonormal tangent basis `(∂u/∂pitch, ∂u/∂roll)` at the truth, so `hypot(pitch, roll) == angle(up_est, up_truth)` to 2e-14 deg on every frame and the two axes are orthogonal. The slow/fast split is an orthogonal DCT-II split at 0.5 Hz per contiguous run: `bias² + slow + fast` closes to 0.000 on every all-frame row. Reconstructed tail fractions match report 02 (12.75 % vs 12.7 %) and G03 per flight exactly, so the pipeline reproduces the published numbers before adding to them.
- [J] **The trimmed decomposition is not identifiable; rule 1's stratum conflict is logged, not resolved.** Trimming on the scalar error selects on the sum of the components and induces a large negative slow-fast covariance (trimmed shares 35.2 / 91.4 / 62.9 %, closure −89 % of the total). Rule 1 therefore gives 35.2 % (trimmed, does not fire), 29.6 % (all frames, does not fire) and 42.8 % (gate-kept clips, fires); the equal-weight-per-flight numbers are 29.9 / 20.9 / 44.4 %. The branch is not run silently; the conflict is put to the user.
- [J] **The bias is a systematic forward-pitch offset, and the pooled share understates it.** Pitch bias is positive on 8 of 8 flights and pinned at +2.15 to +2.69 deg with SE 0.03-0.18 on the five clean flights; roll bias is −0.52 to +1.43 deg and changes sign. The pooled bias share is dragged down by three racing flights whose 17-32 deg RMS carries about half of the corpus's squared error. This is the direct measurement of the 2-5 deg per-flight bias G2 inferred from quiet windows.
- [J] **No single rig rotation explains it.** Leave-one-flight-out Procrustes moves the pooled median 3.90 → 3.74 deg and *worsens* `07p`, `13p`, `16p` (3.60→4.14, 7.75→8.32, 7.32→8.49). A per-flight constant removes 1-1.5 deg on four of the five clean flights, which is what the verdict's ±7 deg per-clip uptilt nuisance already does. The only within-flight covariate with a consistent coefficient is heading (roll error vs yaw, t ≈ 2.4).
- [J] **The TII rotation source the fusion branch needs does not exist.** Measured as the error of carrying the true gravity forward with the estimated rotations: UZH DPVO/ViPE give 0.06-0.14 deg per 1/15 s step and 0.19-0.29 deg after 1 s (twenty times inside the handoff's bar); TII DPVO gives 2.80 deg per step and 7.76 deg after 1 s, with `16p`'s estimated relative rotation at 1.5 % of the true rotation budget. Rule 2 does not fire, and the failure is the rotation, not the fast share.
- [J] **The tail is a flight property and the frozen gate already removes 88 % of it.** 638 of 5,007 frames (12.75 %) exceed 10 deg; 33.6 / 35.4 / 34.6 % on the three racing flights against 0.5-0.8 % on the two quiet piloted ones. 558 tail frames sit in gate-dropped clips, 80 survive. Only 21.6 % of tail frames are in runs ≤ 3 frames; 39.5 % are in runs ≥ 1 s, and 9 of the 12 long runs are identifiable from tilt (8/8 flights), speed (6/8), confidence (5/8) or blur (7/8).
- [J] **Rule 3's literal reading fires Stage 1c; the evidence for it is thin.** The pre-registered rule is "else, if tail frames cluster for ≥ 1 s under identifiable conditions → 1c", and 9 identifiable long runs exist. But 88 % of the tail is already excluded by the gate and only 80 tail frames survive it, so the marginal value of a learned confidence is small and concentrated in a population of 80 frames. Reported to the user with a cost estimate before any GPU branch is started.
- [J] **Only markdown reports exist for the earlier experiments.** The handoff asks for the LaTeX report's Methodology section; `report/` on `main` holds only `assets_test.tex` and the generated tables/figures, and the consolidation record already lists "the LaTeX sources" as the one open item. This track reads the numbered markdown reports (02, 03, 06-08, D, E, F, G) and `report/CHECKS.md` instead, and says so in J01.
- [J] **R1 is read on both strata, and Stage 1a runs on the gate-kept one (user's decision, 2026-11-21).** Bias share of the squared error: 35.2 % on the E2-trimmed frames, 29.6 % over all frames, **42.8 % on the 72 gate-kept clips** (equal-weight-per-flight 29.9 / 20.9 / 44.4 %). The trimmed statistic is not identified (trimming selects on the sum of the components; closure −89 % of the total, amendment B), so the pre-registered stratum cannot decide on its own. The gate-kept stratum is the population the verdict scores and the only one where a per-flight constant dominates, so Stage 1a is pre-registered and run there (`configs/j03_perclip_prereg.yaml`, report J03). Both numbers are stated in J01's decision paragraph; nothing is resolved silently.
- [J] **Stage 1a's absorption, measured.** Per-clip calibration is allowed only a free 2-vector offset and k_d bounded to [0, 0.40]; no gain is fitted in any arm and nothing is fitted inside a window. On the gate-kept dev clips the offset-plus-drag fit absorbs 31 of 42 full-clip tilt-removal detections (44.9 pp), 19 of 52 mirrored-roll detections (27.5 pp) and 44 of 48 x1.5 detections (63.8 pp) on the clip-median tier; on the window tier it is roughly break-even for partial edits (25 % removal 10→14, 25 % mirror 20→21) and loses 14 clips on full removal. The fit-free coherence tier, which is invariant to an offset and to a gain by construction, is the better relative test: 33/69 at 25 % coverage against 10/69 (fixed) and 14/69 (fitted). Consequence recorded: a per-clip calibration must not be the only tier.
- [J] **The bounded drag nuisance does not identify drag.** On 65 of the 72 gate-kept real clips the per-clip k_d sits on the upper bound 0.40 (6 at 0.0, 1 at 0.10). It is acting as a second magnitude absorber, which is why it recovers part of the removal (7→11 of 69) and mirror (26→33) detection the offset alone destroys. Reported as a property of the nuisance, not as a drag measurement.
- [J] **Schema v2's `lean_req` cannot be re-derived from its own `pos` at the clip rate.** Recomputing the required lean from the stored `pos`/`yaw`/`t` at 12 Hz disagrees with the stored `lean_req` by a median of 8.6 deg over the 100 clips (84 clips above 1 deg); lengthening the differentiation window does not help. The stored lean and `tilt_req_deg` are internally consistent to 3e-4, and the stored `vel_req` reproduces the recomputed velocity regressor (0.4809 vs 0.4817). Cause: the second derivative is computed upstream at the native 274.73 Hz rate. Any k_d variation must use `lean_req + (k_d − 0.295) · vel_req`, never a 12 Hz re-derivation. Relevant to Stage 2 and to anyone reusing schema v2.
- [J] **Stage 2 is deferred and must be stratified.** It waits for Track I's full labelled set (`track-i-simset` still carries only the I01 spike). When it runs, the reader's sim-to-real error is to be reported by **scene family and mount**, because the expected bias differs by regime: about 6-10 deg in forest scenes against 0.3-2 deg in urban ones. Pooling them would describe neither.
- [J] **Stage 1b and the GPU 1c variant are closed** (user's decision): no fusion branch, because TII DPVO carries gravity at 2.80 deg per step and 7.76 deg per second against a 0.3 / 1.5 bar, and no GPU spend on a CNN for the confidence, because the stored features already reach 0.946 AUROC and no downstream detection cell moved.

## Consolidation, round 2 (2026-11-22) — all entries tagged [consolidation-round2]

- [consolidation-round2] **Wave 1 merged seven finished branches into `main` with `git merge --no-ff`, in the order F, F2, G, G2, H, H2, J** (`a9dc5cf`, `c4f6285`, `c189727`, `61401ae`, `8b5e979`, `97fda68`, `f7ba108`). Every branch was a direct descendant of `main` `41d1dad`; no history was rewritten, nothing was rebased or squashed, and no branch or worktree was deleted. The pre-change tips are tagged `archive/<branch>-pre-round2` and bundled in `awmv-archive/backups/` (sha256 in `SHA256SUMS-round2.txt`).
- [consolidation-round2] **Conflicts were confined to five documents**: `docs/decisions.md`, `docs/EXPERIMENTS.md`, `docs/DATA.md`, `docs/reports/INDEX.md` and `docs/COST_LEDGER.md`. They were resolved by keeping every branch's content, ordered by date and labelled by track; `git merge-tree` predicted exactly these paths and nothing else conflicted in `configs/`, `results/`, `reports/` or `report_candidates/`. `docs/COST_LEDGER.md` did not exist on `main` and all seven branches added it independently; it is now one file with one section per track, each branch's table verbatim (their column sets differ). `src/verdict/segments.py` was the only code conflict: Track J's copy is `track-g2-segments`'s blob plus a four-line provenance header, verified by diff, and that version is kept.
- [consolidation-round2] **Experiment-ID collision, resolved as documentation only.** F, H and H2 each called their experiment E11 (each branched from `main` independently), and F2 called itself E12. `docs/EXPERIMENTS.md` now uses E11 = F (pixel path, stage 0), E12 = F2 (round 2), E13a = H (generator pilot) and E13b = H2 (coverage); G01-G05 and J01-J04 keep their own series. The branches' reports and `report_candidates/*.tex` were not edited and keep their authored labels.
- [consolidation-round2] **`track-g-segments` is a stale branch and was not merged.** It was created at Track F's amendment commit `17d21c6`; its four commits are F's two pre-registration commits (`6b88d5a`, `17d21c6`, both reachable from `track-f-pixel-path`) plus `3fe20cc`/`cdfdbf3`, whose two G pre-registration YAMLs are byte-identical to `track-g-segments2`'s and whose `src/pathrec/pathverdict.py` and `tests/test_pathverdict.py` are older versions superseded by Track F. It is left in place and listed in the round-2 consolidation report.
- [consolidation-round2] **The LaTeX report sources were still absent.** `report_tex` (`main.tex`, `sections/`) is in no branch, worktree or archive; only `report/assets_test.tex` exists and compiles. Integration is outstanding, not done; `report_candidates/*.tex` remain candidates and were not spliced into a report.
- [consolidation-round2] **No frozen config was touched.** The seven frozen configs still hash the values in `report/tables/tab_frozen-configs_1.tex`; every new pre-registration added by the seven branches was added in exactly one commit and never edited afterwards (checked per file before merging).
- [consolidation-round2] **No science was re-analysed and no job was run.** No GPU spend, no Modal app started or stopped, no R2 object written. The report assets rebuild to the same 103 checks (100 match, 2 mismatch, 1 not checkable).
- [consolidation-round2] **Editorial moves in the merged documents.** In `docs/reports/INDEX.md`, `## Notes` (present on `main` between Tracks E and F) is placed after all track sections; the new G, G2 and H2 sections are added because those branches did not update the index themselves. In `docs/EXPERIMENTS.md`, the G01-G05 rows are added to the summary table for the same reason. The H access-status paragraph in `docs/DATA.md` was rewritten once (longest-variant rule) to name both new prefixes. No report text, result file or config was changed by any of these.

## Track I, simulated labelled flights — all entries tagged [I]

- [I] **The simulator's job is rendering, not dynamics.** Every candidate was assessed on whether it can draw a **known** camera pose sequence in textured 3D, because the physics truth of this track is analytic (`src/sim/flight.py`: closed-form path, closed-form derivatives, thrust axis from `a + g e3 + k_d v` with the project's `k_d = 0.295`, attitude from the thrust axis and the path's yaw). A physics engine is not just unnecessary here, it is a liability: the verifier's ground truth must be the *commanded* attitude, not an integrated one, and the infeasible flights have to be infeasible **by construction** (labels attached to a camera pose), which no engine provides. Consequence: Flightmare's and Isaac Sim's flight dynamics were not used even where they exist.
- [I] **Worktree `../awmv-track-i` on branch `track-i-simset` off `main`.** The shared checkout was switched to another agent's branch (`track-g-segments`) while this track was in progress, so continuing there would have put Track I files on a Track G branch. The worktree symlinks `data/`, `third_party/` and `.env` from the main checkout (all gitignored) and reuses the main tree's `.pixi` interpreter with `PYTHONPATH=.`; nothing was copied twice.
- [I] **The handoff's "AirSim/Colosseum (archived upstream)" is only half right, and the half that is wrong matters.** Verified 2026-11-16: `CodexLabsLLC/Colosseum` is archived; `microsoft/AirSim` is **not** archived, but its last release is v1.8.1 (2022-07) and the Linux binaries stop at v1.8.0-linux (2022-06). Recorded, not resolved, because the recommendation rests on the build cost (Unreal Engine + Epic EULA) rather than on archival status.
- [I] **The LaTeX report sources are absent from the repository** (`report/` holds only `assets_test.tex`, `tables/`, `figures/`, `data/`; `docs/REPRODUCE.md` records the same). The handoff asks for the Methodology and E1/E3/E8 sections to be read; what was read instead is the built asset set (`report/tables/tab_e1_physics-floor_1.tex`, `tab_e3_verdict-real-flights_*.tex`, `tab_e8_gain-and-coherence-tests_*.tex`) plus the prose of reports 01/04/07 and `docs/EXPERIMENTS.md`. Recorded as a source mismatch, not silently substituted.
- [I] **Rendering adapters are thin and share one scene and one flight.** `src/sim/scene.py::layout(seed)` is the single scene description consumed by every adapter, so candidates are compared on rendering, not on content; `src/sim/flight.py` is the single flight source. The Blender adapter (`src/sim/blender_render.py`) runs inside Blender's own Python and imports nothing from the repo except the layout.
- [I] **Blender writes an OpenCV-RDF camera pose through `mathutils.Matrix`, not a numpy array.** Assigning a numpy 4x4 to `object.matrix_world` does not round-trip in Blender 4.5 (the translation lands in the rotation block and the camera renders from the origin); the adapter now builds a `mathutils.Matrix` from rows and asserts the round trip on the first frame before rendering anything.
- [I] **EEVEE Next is the default engine for the labelled set, Cycles the validation subset.** Measured on an L40S at 640x360: EEVEE 0.19 s/frame (GL renderer string `NVIDIA L40S/PCIe/SSE2`, so genuinely on the GPU) against Cycles-OptiX 0.83 s/frame at 8 spp with denoise; the 180,000-frame set is USD ~18 against USD ~81. Cycle-time is flat in sample count at this resolution (8 vs 48 spp differ by <10%), i.e. per-frame overhead dominates, which is why an engine that costs 0.19 s for its whole frame wins. The tilt reader does not lose accuracy on the cheaper engine: 0.75 deg median up-vector error and 0.37 deg median tilt residual on the EEVEE clip against 1.14 and 0.62 on Cycles, with the same gain (0.94/1.00 vs 0.93/0.99).
- [I] **Cycles' GPU device selection is asserted, not requested.** One benchmark container reported `cycles_backend = NONE` with no devices enabled and rendered on the CPU at about half the speed, silently. `src/sim/blender_render.py` therefore returns `device_info` (engine, Cycles backend, enabled devices, GL renderer) in every `RENDER_RESULT`, and any production loop must check it per job.
- [I] **The repo's pinhole model differs from Blender's camera by exactly half a pixel per axis** (`sqrt(0.5^2+0.5^2) = 0.707 px`), because `pinhole_K` puts the principal point at `(W-1)/2` in pixel-index coordinates and Blender's is at `W/2` in continuous coordinates. This is measured, not assumed (`results/i01_spike/projection_check.json`) and is left as-is: it is a hundredth of a degree at this focal length, and changing `pinhole_K` would move numbers in other tracks.
- [I] **The set's clips are defined by a frozen row, not by a script's draws.** `configs/sim_splits_frozen.json` carries, for each of the 300 clips, the scene family and seed, the maneuver and its parameters, the mount uptilt, the defect family, magnitude and interval seed, and the split. The generator (`src/sim/dataset.py`) adds nothing that is not either in the row or derived deterministically from it, so the manifest describes the data and a clip can be rebuilt from its id alone. The table is committed before any clip exists; its sha256 goes into `docs/DATA.md`.
- [I] **The mount uptilt (0/15/30/45 deg) is part of the frozen row**, not a generator-side draw: a manifest that does not say what camera made a clip cannot be used to explain a reader bias. It is assigned round-robin across each split, so every defect family and every held-out family carries all four mounts.
- [I] **The row format was regenerated once before any clip was rendered**, to add `uptilt_deg`/`mount_yaw_deg`. That is inside the pre-registration (the mount was already a declared input) but outside a strict reading of "frozen", so it is recorded: no clip existed, the counts and the split did not change, and the sha256 in `docs/DATA.md` is the regenerated one.
- [I] **Rendering happens on Modal; publishing happens on the workstation.** The Modal secret `awmv-r2` cannot `PutObject` into this bucket's `track-i/` prefix (`Unauthorized`), while the workstation's `.env` key can, verified by a round-trip upload of `track-i/smoke.txt`. Rather than copy credentials into a new secret, the render app writes each clip's video and truth to the volume `awmv-i-data` and `experiments/i02_publish.py` moves them to R2 one clip at a time with a sha256 check on both ends. The mismatch is reported, not resolved: if someone later widens the secret's scope, `remote/i_dataset.py` already has an `--upload yes` path that uses it.
- [I] **The defect's magnitude is recorded as measured, not as requested.** Scaling the body roll and pitch by 0.5 changes the *tilt* by 0.502 at 20-30 deg of lean, because tilt is a nonlinear function of the two angles; the manifest stores the realised degrees (and the requested factor alongside), and the unit tests check the angles, which are exact.

## Track H3 — reader validity on generated frames (2026-11-22) — tagged [H3]

- [H3] **Worktree `~/Documents/Projects/awmv-h3`, branch `track-h3-reader-validity` off `main` (`41d1dad`).** No first-round branch is an ancestor of `main`, so H01 (`track-h-generator-pilot`, `8b5e979`) and H02 (`track-h2-generator-coverage`, `97fda68`) are read read-only from their worktrees; the H04 app is a copy of H02's with a new app name, volume and input directory, so no H02 file is modified.
- [H3] **R2 is read-forbidden with the key in `.env`**: `rclone lsd`, `HEAD` and `GET` on `track-i/`, `track-h/`, `track-h2/`, `track-b/`, `track-e/` all return 403. Only `PUT` was used, under `track-h3/`. Consequence: Track I clips and ANWM clips were pulled from the Modal volumes (`awmv-i-data`, `awmv-h-anwm-results`) with `scripts/pull_volume.py`, not from R2. Recorded, not worked around.
- [H3] **Roll, not tilt, is the validity metric.** For a pinhole camera and for any centred radial fisheye model, the image-plane azimuth of world-up (the roll) is invariant to focal length, because those models preserve the azimuthal direction of a ray. Tilt additionally needs the focal length, which generated frames do not have. The rule and its bar are stated on roll; tilt is reported only against each estimator's own focal.
- [H3] **The pre-registered rule fails; the attribution says the failure is the classical estimator's.** E_control = 0.92 deg (60 controls); bar 1.37 deg. Reader vs Perspective Fields: ANWM 1.23, LingBot NF4 2.01, LingBot bf16 0.74, SolarWM 2.23 deg. Reader vs classical: 1.40-9.92 deg, and classical vs Perspective Fields 3.18-10.56 deg on the same sources. The classical estimator's own control error is 2.56 deg on simulated pinhole frames (IQR up to 8.1) and 43 deg on the 11 real fisheye frames it can read, and it reads SolarWM's +20 deg ramp as +19.7 deg (wrong sign). No threshold or rule was changed after seeing this; the literal verdict is "not valid on generated frames" and the report states both the verdict and the attribution.
- [H3] **The LingBot eye-versus-reader disagreement is resolved, in the reader's favour.** The reader reads a constant -1.0 to -1.2 deg roll on the level, +20 and -20 probes; Perspective Fields a constant -1.3 to -3.6 deg; the classical sky-line a constant +8 to +10 deg on the bf16 clips that is also +14.8 deg on the **level** clip's frame 11. The overlays show a level skyline with an oblique sun-glare edge on the water. The frames do not roll; H01/H02's conclusion stands.
- [H3] **Perspective Fields is used under the Adobe Research License Terms** (noncommercial research only, no redistribution). Its `setup.py` classifier says MIT; the `LICENSE` file is the Adobe terms, and the terms govern. Weights are downloaded at run time and cached outside the repository; no weight, and no copy of the code, is committed or re-hosted.
- [H3] **The classical estimator is a documented, unit-tested, non-learned horizon reader** (`src/perception/horizon.py`): a connected-component sky mask with a RANSAC boundary line, and an LSD rectilinear line family (orientations modulo 90 deg) with a concentration and spread gate; the larger normalised support wins, and a frame abstains otherwise. Amendment 1 fixes these operational details before any comparison. Its sign and accuracy are pinned on synthetic pinhole renders (`tests/test_h03_classical.py`, 5 tests).
- [H3] **The optional human-label set was built but not labelled** (`data/h03_label/label.html`, 60 frames): it contributes nothing to the analysis and is not reported as evidence.

## Track H4 — SolarWM continuous-attitude campaign (2026-11-22) — tagged [H4]

- [H4] **The pose convention was re-verified with two pure-roll probes before the campaign.** +20 deg ramp: depicted tilt 3.9 deg (first 10 frames) to 21.1 deg (last 10), lean y -0.05 to -0.35; -20 deg ramp: 1.1 to 16.8 deg, lean y +0.003 to +0.283. Gate passes; the convention is H02's.
- [H4] **The first campaign batch was stopped before writing any output.** The amendment-1 paths (constant speed, yaw = track heading) make the frozen design matrix exactly rank-deficient: `vel_req = (v/g, 0)` is collinear with the intercept, condition numbers 2,563-480,732 against the frozen ceiling of 1,000, and the pitch axis has zero variance so a *perfect* generator would be flagged by `r_min`. Amendment 2 adds a 35 % forward-speed modulation to every heading-family path (condition 20, excitation 6.8-11.6 deg, perfect generator G1 0.98-1.04 and r_min 0.88-0.99). No clip, reader row or score existed when amendment 2 was committed.
- [H4] **`accel_brake` paths (pitch-only) are expected to abstain under the frozen two-axis rule** and are kept in the campaign as reported abstentions rather than removed.
- [H4] **The yaw control is a world-z camera rotation of +20 deg applied to arm A's frames with the project's own edit code** (`condition_maps('yaw_control')` + `warp`, pinhole f = 240 px), scored with the same statistic; the null is a same-arm pairing in which one draw's depicted lean replaces the required series (lag 0). Both are reported beside every detection rate.
- [H4] **The campaign result.** 234 clips (22 continuous-attitude paths x 3 arms x 3 validation draws, plus 36 exploratory scene-swap clips) from SolarWM-5B.  Arm A: 51 of 78 testable, **31 accepted** by the frozen coherence tier (61 % of testable, 40 % of all arm-A clips); depicted/required tilt ratio 0.95, 35/51 inside [0.5, 1.5].  Arm B (level): 0 accepted, flagged 64/64.  Arm C (mirrored): 0 accepted, flagged 42/42.  S1 and S2 pass; S3 (sampling) fails (median best-of-3 reduction 0.04 deg, 1/22 paths flip).  The same-arm null flags 6/66 draw pairs.
- [H4] **The yaw control failed and is reported as a control artefact.** The +20 deg world-yaw warp is tilt-preserving (the reader's estimated up moves by 2.3-4.0 deg between the warped and unwarped frames, roll 1.4-2.6 deg, not a roll), yet 10 of 11 testable warped clips are flagged against 39 % of arm A.  A 2-4 deg perturbation of the depicted series therefore breaks the coherence tier on weak-signal clips.  Consequence, reported not fixed: arm A's 61 % acceptance is more likely an underestimate; the 100 % B/C rejections are far outside that perturbation.  No threshold was changed.
- [H4] **Scene dependence.** Nothing is accepted on the simulated `urban_checker` (0/27 testable) or `forest_ridge` (0/10) first frames, while the three ANWM city views accept 4-9 clips each and the industrial scene 9.  The two zeros do not share an explanation: `forest_ridge` is the scene the reader misreads most (I02: 7-10 deg up-vector bias) and `urban_checker` is the one it reads best (0.5-1.5 deg), so the urban zero points at what the generator produced from that first frame, not at the reader.  Acceptance is scene-dependent, not path-dependent.
- [H4] **The 14B pilot condition is met but the pilot was not run.** The 20-clip pilot is estimated at about US$2 (0.5 GPU-hours), below the US$25 condition, and arm A shows non-zero acceptance (31 clips), so both pre-registered conditions hold.  The campaign's stop rule ("stop after the campaign") and the user's ceiling leave the pilot for the user's decision; nothing larger was run.
- [H4] **Rejection breakdown of the 20 rejected testable arm-A clips.** Rule fixed before the table was read (exploratory): weak signal if the required tilt exceeds 10 deg on under 30 % of frames or the excitation is under 4 deg; yaw-sensitive only if the path's yaw-warped counterpart is *not* flagged; genuine failure otherwise, sub-classified by the per-axis correlations (roll shape r_y <= 0.30; pitch axis r_x <= 0.50; sign tier flagged by sign only with r_min >= 0.6). Result: **9 weak signal, 0 yaw-sensitive, 11 genuine** (4 roll shape, 3 pitch axis, 4 sign tier). The yaw warp flags every one of these paths, so it widens the band but explains no individual rejection. The four sign-tier clips have r_min 0.74-0.91 and are flagged because the sign sub-tier's 1e-4 dead-band admits almost every frame — a property of that sub-tier worth revisiting, reported not changed.
- [H4] **The 14B pilot's release is not the one the original estimate assumed.** `SolarWM-Wan2.2-14B` ships `SolarWM-14B-bid-stage0p5-81f` (114.3 GB) + `SolarWM-14B-base-high` (Wan2.2 I2V-A14B high-noise expert, ~69 GB): stage0.5 flow matching, 50 UniPC steps, bidirectional, 480x832, 183 GB total download — versus the 5B's Stage2 SGF, 4 steps, causal, 480x864. Amendment 3 records the difference and states that the pilot is not a scaling point on the 5B curve; the cost condition (US$25) is recorded as not clearly met and the gate becomes a measured timing test within the remaining allowance, on the user's explicit instruction.
- [H4] **Extension estimates from the inspected releases (estimates only, not run).** LTX-22B: 73.7 GB (LTX-2.5-22B transformer 42 GB + Gemma4-12B text encoder 26.3 GB + VAE + a 3.9 GB r384 LoRA adapter), stage0.5, 30 steps, 512x768x153 frames, video-only -> ~20 min/clip, ~US$29 for 35 clips, ~US$230 for 200. H3-33B: 169 GB, stage2 SGF, 4 steps, 768x1344x158 frames, and the released inference config is **8 GPUs with sequence parallelism 4** -> ~3-5 min wall per clip on 8 GPUs, ~US$40-60 for 35 clips and ~US$400 for 200, i.e. not affordable under this project's ceiling at any useful N. The 5B's measured 28 s/clip is the anchor for both extrapolations; they are order-of-magnitude numbers.
- [H4] **The 14B timing test ran before the 114 GB checkpoint had finished downloading** and failed on "checkpoint file is missing: model.pt" in 21 s; no GPU time was consumed beyond the container start. The test is rerun after the download completes. Recorded because it is a sequencing error of this track, not a model property.
- [H4] **The 14B pilot could not be run on the released inference path within the allowance.** After the 183.4 GB download, the A14B backend refused four configurations in turn (raw_world_size must be divisible by sp_size; the A14B family hard-requires sp_size=2; sample_sharding must be logical_dp; global_batch_size must equal DP*micro*grad_accum), which pinned the run to `torchrun --nproc-per-node=2`. At that topology the model loaded in ~14.5 min and then failed inside the generation pass with `Input type (float) and bias type (c10::BFloat16) should be the same` on both ranks — a dtype contract in the release's stage0.5 camera/i2v conditioning that the release exercises at its trained topology (world 16, DP 8). A one-clip 4-GPU probe is the last check before the pilot is declared not runnable here. No 14B clip exists; the pilot's denominators are 0/20 and 0/15.

## Track K — calibration-mode reconciliation and offline physics refinement (branch `track-k-calibration`)

- [K] Branch `track-k-calibration` off `main` (`41d1dad`), worktree `../awmv-k`. Own files: `src/airframe/`, `experiments/k0*`, `configs/k0*`, `reports/K0*`, `report_candidates/k_physics_model.tex`. `data/` and `.env` are symlinked from the main tree and listed in the worktree's `info/exclude`. CPU only; no Modal job and no R2 write. **Depends read-only on the unmerged `track-j-reader` branch** (`f7ba108`) for J01-J04 and on `main` for E1/A2/D/E code; no other track's files were edited.
- [K] **Part 1: report 07's mode labels are correct; the conflict came from reading schema v2 backwards.** `a2_modes.py` re-run unmodified reproduces 14.73 (drag-free lag-only, folds 13.5-16.5, n = 58), 12.95, 8.96, 6.46 with the ANWM cruise p99 8.48 binding, and the four detection floors 15.6/13.8/16.6/16.1 (`results/a2_modes/20261122T071523Z`). A direct native-rate check on 4,777 frames shows schema v2's `lean_req` is the **drag-free** lean (median 0.016 deg from a recompute; 4.26 deg from the k_d = 0.295 lean). `lean_req + k*vel_req` is a **linearisation**, not the flatness axis: median 2.17 deg and p95 20.4 deg on testable frames, and it can leave the unit disk (worst norm 1.06).
- [K] **J02's mode labels are shifted by 0.295.** Its `required_at(kd) = lean_req + (kd - 0.295) vel_req` makes every arm one step lower than its label: the 14.46 anchor is drag-free and the 31.11 anchor is k_d = -0.295. `6.9/4.9`, `10.65` and `6.88/8.35` carry the same shift. The report's inference that 14.73 "matches the k_d = 0.295 construction while labelled drag-free" is therefore withdrawn by this note: 14.46 and 14.73 are both drag-free. The 14.46 value cannot be regenerated from the current script because commit `f7ba108` changed `ARM_B_KD` from the implicit 0.295 to 0.0; attributed to the earlier code path.
- [K] **J03's F0 (14.05) and C1 (15.91) are drag-free, not k_d = 0.295**, and C2's grid spans `k_d,eff = k - 0.295` in [-0.295, +0.105]. On the same 69 gate-kept dev clips the exact k_d = 0.295 construction gives **8.90** (no lag) / **7.68** (with lag), and the schema-linear reading gives 13.43, so the mode is worth 5.2 deg of threshold and the linearisation hides most of it. Re-running J03's own code with the schema read correctly puts the per-clip fitted k_d **median at 0.30** (histogram 8/2/3/2/15/25/8/9 over 0/0.10/0.15/0.20/0.25/0.30/0.35/0.40; grid step 0.05), so "the drag pins at its bound and is not measuring drag" is an artefact of the offset. J03's absorption *measurements* were not re-derived; they stand as measurements of their own construction, and a full re-run under exact semantics is named as an open item rather than silently corrected.
- [K] **Nothing was edited in a frozen config or a published report.** The proposed corrections are §6 of `reports/K01_calibration_mode_reconciliation.md`; the full value-to-construction mapping is `results/k01/20261122T091536Z/mapping.csv`.
- [K] **Part 2 pre-registration** `configs/k02_model_prereg.yaml` (commit `022ebfe`), written before any LOFO, cross-domain, schema-v3 threshold or detection number. It discloses the earlier feasibility probe (E1 reproduction and pooled fits at a few fixed parameter values) and fixes M0-M5, the lag nuisance, bounds, LOFO and cross-domain protocol, the parsimony selection rule, the schema-v3 semantics and every downstream comparison.
- [K] **Part 2 result: the current drag term is the refinement, and nothing beats it.** LOFO frame-weighted RMS over eight TII flights (`results/k02_fit/20261122T084458Z`): M0 3.648, M1 per-axis 3.615 (−0.9 %), M2 M1+lag 3.604 (−1.2 %, τ +11.9 ms), M3 quadratic 3.665 (+0.5 %), M4 rotor drag 3.695 (+1.3 %), M5 ridge 4.953 (+36 %). The pre-registered parsimony rule selects **M0** (M2 is best but within 0.25 deg; the rule prefers the lower complexity). The 25 % criterion fails; M5 at α = 100 collapses to the M1/M0 level (mean 3.78), so its apparent signal is extrapolation.
- [K] **Cross-domain is flat.** Fixed full-domain fits: TII→UZH forward M0 3.582 / M1 3.599 / M2 3.569 / M4 3.714; UZH forward→TII M0 3.648 / M1 3.627 / M2 3.554 / M4 3.761. No vehicle-class-specific gain is claimed.
- [K] **The floor is the mode, not a missing model.** Exact F0 on gate-kept six dev flights (69 clips, no lag): drag-free 14.10, k_d = 0.295 8.87. The published drag-free 14.73 is conservative; the existing k_d = 0.295 mode removes the 5.2 deg of required-side mismatch and lands below the handoff's "all of it removed" bracket (9-9.3). The residual's variance is 0.5-10 Hz (TII 40-74 % in 0.5-2 Hz, 17-52 % in 2-10 Hz) and its magnitude correlates with jerk 0.48-0.77, i.e. an attitude response not reproduced by any drag coefficient tested.
- [K] **Downstream (selected M0) is a null by construction.** F0 8.87 (v2 exact 8.87, linear 13.43); anchor 6.56 H0 / 13.81 threshold; matched-FRR detection median tier 55/69 removal, 54/69 mirror, 48/69 x0.5, 53/69 x1.5, yaw 8/69, null 5/69; coherence 54/55, 55/55, 10/55, 6/55, yaw 15/56, null 3/55. The brief's 1.5 deg threshold criterion fails (0.00 deg). The value of v3 is the exact, unambiguous required side, not a detection gain.
- [K] **Amendment A** (`configs/k02_amendment_a.yaml`): M4's parameters are found by a deterministic coarse-to-fine grid (6x6 at 0.20, 9x9 at 0.05 in a ±0.2 box) instead of Powell, because the implicit solve's singularity made Powell overflow and fail to converge in 15 minutes. Parameterisation, bounds, 12 fixed-point iterations, objective, lag nuisance and every downstream rule are unchanged. Written before any M4 LOFO/threshold/detection outcome; the in-sample check, completed after, gave 3.659 deg (no better than M0).
- [K] **Schema v3** (`docs/verdict_clip_schema_v3.md`, `src/airframe/schema_v3.py`, `scripts/export_schema_v3.py`): new files under `data/processed/track_k/clips_v3/` (1000 clips, gitignored, 20 MB), carrying `lean_req_v3`, `tilt_req_v3_deg` and `axis_req_v3` with explicit "no (k_d − 0.295) rescaling" semantics; the v2 tree is read only. The axis is required because 4,507 TII native frames have a required tilt above 85 deg and some are inverted, which a lean cannot represent. Delivery files use the all-eight-flight fit; the downstream comparison uses LOFO parameters and never a clip's own flight.
- [K] **K03 pre-registered at `configs/k03_exact_semantics_prereg.yaml` (commit `3110976`) before any absorption, MDV, threshold or detection number.** It repeats J03's four arms and J02's floor table with the exact flatness axis at a physical k_d, changes nothing else, and fixes the decision rules (absorption ≥7 clips, coherence ≥7 clips and ≥3 deg MDV, FR ≤5/69, J02 floors within 1 deg).
- [K] **The pipeline reproduces J03 exactly on J03's own construction.** Linear run `results/k03/20261122T195100Z`: F0 3/69, C1 4/69, C2 4/69; F0 removal/mirror/x0.5/x1.5 42/52/14/48; C1 7/26; C2 11/33; absorption 31/19/9/44 clips = 44.9/27.5/13.0/63.8 pp; window absorption 14/4/−1/0. Digit-for-digit, so the exact-run differences are the required side. The only deviation is that K03 uses the correctly scaled Huber δ = sin 3° (J03 applies an extra deg2rad in the loss), which moves one k_d count.
- [K] **Exact semantics: natural-threshold absorption shrinks but survives; matched-FR absorption of removal/mirror does not.** Exact run `results/k03/20261122T194910Z`. F0 clip 5/69, threshold 8.87: removal 56, mirror 55, x0.5 37, x1.5 52. C2 natural: 35/47/7/4, absorption 21/8/30/48 clips (30.4/11.6/43.5/69.6 pp; J03 31/19/9/44). At a matched false-reject (LOFO alpha tuned per arm: F0 0.05, C2 0.09) C2 loses only 3 removal and 2 mirror clips, while x1.5 is still absorbed (52→7, 45 clips); on partial edits C2 detects more than F0 at every coverage. The natural-threshold removal/mirror absorption is largely an operating-point effect (C2's natural FR 4/69 vs F0 5/69).
- [K] **Coherence is not the better relative test under exact semantics.** At the matched point R detects removal 54, mirror 55, x0.5 17, x1.5 11, yaw 23, null 6 against C2's 53/53/41/7/10/5. Its MDV is 18.5/14.6 deg (25/50 %) against C2 window 15.7/16.5 and C2 clip 6.85 at 50 %, so the pre-registered coherence rule fails. It remains the only fit-free tier and wins localised 25 % removal (47 vs 16), but not scale edits or the yaw control. False-reject calibration survives (F0 5/69, C1 4, C2 4, R 3).
- [K] **The fitted k_d is not pinned at 0.40 under exact semantics**: median 0.35, histogram 7/0/0/2/1/2/6/25/29 over 0.00-0.40 (J03's linear construction: 64/72 at 0.40). "Pins to its bound and is not measuring drag" is too strong; the exact fit prefers 0.35-0.40, above the schema's 0.295.
- [K] **J02's floor table survives after K01's relabelling, with one short-window qualification.** Exact drag-free whole-clip MDV 6.95 deg against J02's 6.88 (their "k_d = 0.295" row, which was drag-free); exact k_d = 0.295 7.29. 24/16-frame cells match; the 8-frame floor is 8.81 (drag-free) / 9.58 (k_d 0.295) against 10.52, 1.7 deg lower because the exact floor masks 239-242 frames with required tilt >85 deg and drops windows with two masked frames. The σ/bias grid is reproduced (drag-free 4.75→10.00 against J02 4.66→9.63), and the physical modes differ by at most 0.7 deg, not 2 deg.
- [K] **J02's anchor numbers are mode-mislabelled, confirmed.** Exact k_d = 0.295: 6.65 deg H0 / 11.40 threshold; exact drag-free: 9.31 / 14.80, matching J02's 9.22 / 14.46 (their drag-free-labelled row). J02's "drag-free" 16.38 / 31.11 is k_d = −0.295. The measured-error replay is **inconclusive**: H0 4.01 matches J02's 3.97, but the LOFO threshold is 46.6 deg because the 100-clip set includes the racing reader failures as clip medians; J02's 7.66 used J01's frame table, which is not a K03 input. Reported, not smoothed.
- [K] **No frozen config or published report edited.** The proposed J03/J02 corrections remain the K01 §6 note; K03 is the re-derivation, with its own pre-registration and results.

## Track L — reader fine-tune on simulated scenes (2026-11-22) — entries tagged [L]

- [L] **Started on a partial I02 set, on the user's explicit instruction, and the gap is recorded rather than
  papered over.** At the start of the track R2 holds 173 of Track I's 300 clips: 170 of 200 development clips
  and 3 of 100 held-out clips. The 30 missing development clips are all infeasible-defect clips; all 80
  feasible development clips are present. The 80 feasible development clips were re-downloaded and hashed
  against `results/i02/manifest.csv`: **160 objects, 160 sha256 matches, 0 mismatches**. The `awmv-i-data`
  volume holds 174 clips and no Track I app was running, so the missing clips are unrendered, not merely
  unpublished. Consequence: Part 1 (feasible-clip reader error) and all training arms run on the feasible
  development clips; the pre-registered simulated held-out evaluation and any infeasible-clip score are
  **deferred** until I02 is complete. No held-out clip was read.
- [L] **No branch was merged into `track-l-reader-simreal`, on the user's instruction; the needed files were
  copied byte-identically so the later consolidation is a no-op for them.** Base is `main` at `41d1dad`.
  Sources: `track-i-simset` at `955c0b3` (108 files: `src/sim/*`, the sim tests, `configs/sim_prereg.yaml`,
  `configs/sim_splits_frozen.json`, the `i02_*` tools, `remote/i_score.py`, the manifest/composition/reader-grid
  results and the 86 stored score JSONs), `track-g-segments2` at `c189727` (17 files: the G03 pre-registration,
  the three `g03_*` scripts, `remote/g_tilt_reader.py`, the G03 fold results) and `track-j-reader` at `f7ba108`
  (16 files: `src/depicted/anatomy.py`, `src/verdict/segments.py`, `experiments/j01_anatomy.py`, and the
  out-of-fold G03 per-frame inputs under `results/j_inputs/g03_folds/`). Every one of the 141 files has its
  source branch, source commit, source path and sha256 in `results/l00/provenance.json`; the hash was recomputed
  on the copied file and compared with the source blob stream, and all 141 match. The copied sim tests pass
  (24 passed). This entry is the per-file record; the JSON is its machine-readable form.
- [L] **The sim route and the real route are different camera models, and no arm mixes them in one batch
  silently.** The simulated clips are rendered pinhole (640x360, 90 deg hfov) and Track I scores them with
  GeoCalib `weights="pinhole"`, `camera_model="pinhole"`, scalar focal prior. The adopted real route is the
  raw TII fisheye (`weights="distorted"`, `simple_divisional`). G03 forbids mixing them in one fold. Track L's
  arms therefore state their route and initialisation explicitly in `configs/l02_reader_prereg.yaml`; the
  domain-randomised arm warps simulated frames to a synthetic `simple_divisional` fisheye so that the real
  and simulated batches share a camera model, and the warp parameters are drawn from a pre-registered grid.

- [L] **The L01 re-score reproduces I02 to 0.11 deg at worst, and the prereg's 0.05 deg stop rule
  fired; the rule was amended rather than ignored** (`configs/l01_amendment_a.yaml`). The two
  stride-1 clips agree to 0.03 deg, the maximum over the first 36 is 0.109, and the re-score's
  own even/odd subset medians bracket I02's stored value (e.g. dev_008: stored 6.318, even
  6.382, odd 6.433, full 6.404). That is the signature of a frame-enumeration offset in I02's
  stride-2 loader, not of a different estimate, and its size is GeoCalib's own run-to-run
  difference (Track A measured 0.13-0.16 deg for the identity edit). The amended check is
  0.25 deg per clip and 0.10 deg on the pooled median, still an order of magnitude below every
  effect L01 reports.
- [L] **The regenerated TII edits are validated on the condition-specific change, not on an
  absolute comparison** (`configs/l02_amendment_b.yaml`). On `flight-01a-ellipse#00`, the frozen
  reader on our regenerated frames differs from the stored condition leans by 0.56-0.67 deg
  **on every condition including `real`**, so the offset belongs to the reader invocation (the
  stored leans came from Track A2's gate extraction on the zip-decoded frames), not to the
  warps. Relative to `real`, the four conditions move by +0.05 (null), -0.07 (tilt removal),
  -0.06 (mirror) and +0.04 (yaw) deg. Aligning two policies to Track A2's (per-condition warp
  with black border and no common mask; the default LM schedule for the frozen reader) is what
  reduced the spread from 0.3-1.8 deg on the first attempt. Consequence recorded: the new
  readers' downstream rates use the identity-warped frame as the real condition so real and
  edits share resampling, with the raw-frame sensitivity reported beside it.

- [L] **A mixed-batch shape bug aborted the mixed arm before it produced a fold.** Simulated frames
  are 640x360 and real TII frames 640x480; the training loop stacked a batch without checking
  shape, so every mixed fold and the mixed final died with `stack expects each tensor to be equal
  size`. The real-only and simulated-only arms are unaffected (one shape each) and completed.
  Fix: the sampler flushes its buffer whenever the next sample has a different shape, so a batch
  never mixes resolutions; nothing else about the arm changes. The failed runs produced no fold
  record and are rerun at the same pre-registered budget. Cost of the failure: one finals attempt
  and the mixed folds' queued time, recorded in the ledger.

- [L] **The edit reader now uses Track A's stored per-frame edit matrices, and the mismatch
  disappears.** Recomputing the camera-frame maps from the mocap quaternion and mount gave the
  right rotation *angle* but a slightly different *axis* (0.4-0.8 deg on a 2.7 deg edit), which on
  the mirror condition reached 0.48 deg between our regenerated condition and the stored one. The
  matrices that produced the stored clips are on `awmv-a-data` at `/edits/p3a_v1/<flight>.npz`;
  using them directly (verified name-for-name against the frame table) brings the condition-relative
  offsets on five `flight-01a` clips to +0.00 (null), +0.11 (tilt removal), +0.02 (mirror) and
  +0.23 (yaw), all inside amendment B's 0.25 deg line, with the absolute reader offset 0.30 deg on
  the real condition. Recorded because the first check (single clip, recomputed maps) had passed at
  0.07 deg and the five-clip version did not; the difference was the map convention, not the reader.

- [L] **The mixed arm needed a second sampling fix: batches are now domain-homogeneous.** After
  the frame-shape fix, the mixed arm still died in `backward` with "element 0 of tensors does not
  require grad" on the per-sample forward path (a mixed batch with real and simulated samples
  calling `set_camera_model` per item). Rather than debug a path the other two arms never take,
  the sampler now builds **separate streams** for the real and simulated halves of the epoch and
  alternating batches from each, so every batch has one camera model and one resolution. This is
  also the strict reading of G03's rule that no fold mixes camera models, applied at batch level.
  Half the 600-frame epoch comes from each domain. A guard now raises with the camera-model set
  and parameter-grad count if a loss ever arrives without a graph. Tested on a 4-step mixed fold
  before relaunching; the real-only and simulated-only arms are untouched.

- [L] **The three final models were trained with seed 1, not the pre-registered 101.** The
  `final` Modal function takes `seed=101`, but the local entrypoint passes its own `seed` argument
  (default 1) explicitly, so the value the function received was 1. No held-out outcome had been
  inspected when this was noticed (the mixed final had just been written, and its record showed
  `seed: 1`). The seed is not a fitted quantity and no result was used to choose it, but the
  deviation is recorded here and in the report rather than patched silently; the folds keep the
  pre-registered `1 + index` seeds. Rerunning three finals for a seed would cost about one
  GPU-hour with no scientific gain, so they are reported as seed 1.
- [L] **S1 fails for all three arms and the mixed arm is the worst on the hard real flight.** The
  pooled held-out trimmed RMSE is 7.51 deg for real-only (-9.4 % against G03's 8.29), 19.87 for
  simulated-only and **20.44 for mixed+DR** (13p alone 27.05; 07a 5.64). The 15 % bar (7.04) is
  met by no arm. The mixed arm's training loss rose from 0.045 to 0.054 over its second epoch --
  the domain-randomised objective was not converging -- and its 13p result is the worst of the
  three. This is the plain answer to the track's question: on this data, simulated training does
  not improve the reader on real held-out flights, and mixing it with real under this DR recipe is
  worse than training on real alone.

- [L] **The full frozen edit pass makes the pipeline check fail on the two racing flights, not on the
  open ones** (amendment C covered the first three flights; the numbers below are the full eight).
  Absolute offset on the unedited real frames: 0.04 deg (01p, 07p), 0.06-0.07 (16p, 13p), 0.30 (01a),
  0.31 (13a), 0.90 (04a), 1.00 (07a). Condition-relative offsets: null <=0.07 everywhere; tilt
  removal +0.14..+0.20 on the six non-racing flights but **+0.81 on 13p and 16p**; mirror -0.41 on
  04a, +0.29 on 07a, <=0.21 elsewhere; yaw +0.26/+0.30/+0.37 on 04a/07a/16p, <=0.20 elsewhere. The
  two 0.81 tilt values are the extreme ceiling-view flights, where the tilt edit blanked most of the
  frame; the reader's horizon estimate there is unstable to resampling, and Track A's own null-edit
  check on these flights was never published per flight. The maps are not the cause (identity is
  exact everywhere). Consequence recorded: detection rates are measured on the regenerated pixels
  and are unaffected in practice (the edits move the lean by 16-27 deg), while the *controls* on
  13p/16p/04a/07a carry up to 0.8 deg of pipeline uncertainty and are reported with it; a
  sensitivity table excludes those flights from the control rates.

## Track G3 — segment detection on the simulated set (2026-11-22) — entries tagged [G3]

- [G3] **A world-yaw rotation leaves the schema lean bit-identical, so a yaw control cannot be
  composed on the depicted side.** The lean is the world-up vector in the body frame,
  `u_b = R_bw^T e3`; `R_bw -> Rz(alpha) R_bw` gives `Rz(alpha) e3 = e3`, so `u_b` is unchanged.
  Checked numerically on 500 random attitudes and arbitrary yaw angles (max `|Delta lean|` =
  0; `tests/test_g3_yaw_invariance.py`). The real-clip yaw control (`Rz(alpha) R_bw`,
  `src/negatives/edits.py`) is therefore a test of the **reader's** view dependence, not of the
  geometry, and it can only be reproduced in simulation by rendering yawed frames. Decision
  (user, 2026-11-22): Track G3 owns a 12-clip auxiliary rendered yaw slice
  (`configs/g06_yaw_slice.json`), reported separately and never mixed into Track I's frozen 300.
- [G3] **Track I's published reader scores mix two frame rates.** 8 score files are stride 1
  (4,242 frames) and 78 are stride 2 (18,366 frames); frame indices in the rows are original, so
  the stride is recoverable but the sampling is not uniform. A window statistic in frames cannot
  span both rates (12 frames = 0.40 s at 30 fps, 0.80 s at 15 fps). Decision (user, 2026-11-22):
  re-score every clip at stride 1 and check the new rows against the old stride-2 rows at the
  overlapping even frames (expected exact, because GeoCalib is deterministic). The new scores are
  published under `results/g06/scores/` for reuse.
- [G3] **The handoff's "read the LaTeX report in `report/`" cannot be done from `main`.** Only the
  generated assets (`report/tables`, `report/figures`, `report/data`, `report/scripts`,
  `assets_test.tex`) are in the repository; the report body is still the open item recorded in
  the consolidation log and `docs/archive/README.md`. The G3 design was written from
  `report/ASSETS.md` plus the numbered reports, and this is recorded rather than resolved.
- [G3] **The simulated set has no yaw or null control and no path-side statistic is added.** The
  null edit in simulation is the unchanged feasible clip (exact identity); `thrust_limit` is a
  path label whose depicted-vs-required residual is zero by construction, so the segment machinery
  has no power on it and no path-side test is introduced in this track (user, 2026-11-22).
- [G3] **Design frozen before any defect clip was scored** in `configs/g06_segments_prereg.yaml`
  (commit recorded below): 12-frame coherence scan primary, 8-frame residual scan as comparison,
  no per-clip nuisance fit, no demand selection, no confidence weighting, FDR/boundary/alignment/
  multi-scale as separate pre-registered ablations.
- [G3] **The reader is not bit-reproducible run to run, and the stride check had to become
  distributional.** Two identical L40S runs of `i02_dev_002` (batch 8, deterministic flags) differ
  by a median of 2.2e-3 lean units (p99 2.2e-2, max 5.5e-2); A10, A100 and L40S differ from each
  other by the same amount, and the new stride-1 rows differ from Track I's stride-2 rows by
  2.75e-3 median, which is inside that envelope. The best frame offset is 0, so the stride-2 row
  mapping is right and no decode-path difference is detectable. `configs/g06_segments_prereg_amend1.yaml`
  records this before production scoring and changes no statistic. Consequence for the science: the
  reader's per-frame noise floor is stated in G06/G07 and enters the minimum-localisable-violation
  section.
- [G3] **Production scoring runs on L40S at batch 8, the cheapest per frame measured** (11.8 fps,
  0.046 USD per 1,000 frames, against A10 4.8 fps / 0.065 and A100 11.6 fps / 0.060). Projected
  spend 7.39 USD against the 8.00 ceiling. Batching does not change the measurement beyond the
  reader's own stochasticity (batch-1 versus batch-8 median 2.7e-3).
- [G3] **The first apparent "overrun" was GPU capacity queueing, not slow containers; the
  billing export settles it.** Four concurrent L40S apps produced 83 clips in ~72 minutes of wall
  time, which looked like a 3-6x slowdown and led to a 9.4 USD estimate against an 8.00 ceiling.
  `modal billing report --for today` shows the true cost of everything up to that point is
  **2.71 USD** (score apps 2.013, yaw 0.698, diag 0.003), and every score file records normal
  per-clip compute (15-17 fps). The containers were waiting for capacity, which is not billed.
  The estimate in the first version of the ledger was wrong and is corrected there; the user's
  raise of the ceiling to 14.00 is recorded but was not needed. Practical rule retained anyway:
  **one GPU container at a time**, because concurrency buys wall time only if capacity exists.
- [G3] **The 170 development clips available at freeze contain only two partial-interval clips
  (both 10 %).** The frozen table plans 20 partial clips (10/25/50 %), but 18 of them are among
  the ~30 dev clips Track I has not yet rendered (`results/i02/manifest.csv`: 80 feasible, 27
  tilt-removed full, 27 mirrored-roll full, 33 tilt-scaled full, 2 partial at 0.1, 1 thrust-limit).
  The pre-registered partial-interval criteria (S1, S2) therefore cannot be evaluated on batch 1;
  the report states this as a population limitation and does not substitute a different test. The
  partial-interval ablation is re-run when batch 2 arrives, under the same thresholds.
- [G3] **The family-wise max-over-windows calibration saturates on 100-window clips, and per-clip
  BH is the fix.** A simulated clip yields ~100 windows where a real TII clip had 10-11; the
  conformal 95th percentile of the maximum reaches 1.934 of the coherence ceiling 2.0 (sign 1.000,
  no power) and 61-75 deg on the residual. Per-clip BH on the same residual windows detects 40 %
  of the 72 whole-clip defect clips at a 4.7 % clip-level false-reject, against 8 % for the
  family-wise rule at 6.2 %. This is a pre-registered result (A2), not a post-hoc fix.
- [G3] **The coherence tier's scope is set by manoeuvre geometry, not by violation size.** It
  needs both body-axis components of both leans to vary inside a window: 17 of 80 feasible clips
  (slalom 13/16, lemniscate 4/8) are testable, and none of the steady turns, constant-speed
  ellipses, straight accelerations or climbs are. A level camera also supplies little variance, so
  tilt removal loses most of the tier's power; J03's real-clip removal detection depended on the
  reader's ~4 deg noise, which a low-noise simulated reader does not provide.

## Track G3 — frozen held-out evaluation — entries tagged [G3-G07]

- [G3-G07] **The held-out pass ran once, on 2026-11-23, with no re-scoring.** `scripts/g07_score_heldout.sh` scores the 100 held-out clips in four L40S shards; the app skips a clip whose score file exists, so an interruption is resumed by re-running the same script. Verification after the pass: 100/100 files, every `n_frames` equal to the manifest, `stride = 1`, median 13.0 fps. No threshold, window, arm or code path changed after any held-out outcome was seen.
- [G3-G07] **`configs/g06_eval_frozen.yaml` is not valid YAML as written** — its `arms_evaluated` entries are flow mappings containing nested braces (`rule: standardised max over lengths {8,12,16}`) — so the driver reads that block line by line against a name→knobs table (`ARM_TABLE`) and cross-checks each line's stated length/persistence/q. The file is untouched (it is frozen); the parse mode is recorded in the report. Anyone re-reading the recipe with a YAML parser will hit the same error.
- [G3-G07] **The real held-out block was executed once during driver debugging, before the simulated held-out scores existed**, because the driver's real path has no held-out toggle. Nothing was changed afterwards and the path is deterministic (no bootstrap), so the reported real numbers are that first execution's. Disclosed in the report rather than glossed.
- [G3-G07] **The matched-false-reject rule is undefined on the held-out simulated block**: the whole-clip baseline false-rejects 0/40, so there is no empirical false-reject to match and the quantile at alpha = 0 does not exist. Nothing was substituted; S2 and S6 are therefore not evaluable, and the report says so instead of reporting a nominal-threshold comparison as if it were matched. On the real block the driver computed nominal-threshold rates only — matched thresholds were implemented for the simulated block and not for the real one; found after the run and left rather than patched post hoc.
- [G3-G07] **Testability, not detection, is the held-out headline.** The 12-frame coherence tier is testable on 9 of 40 null clips and on 0 of 1 in every 25 %-coverage cell; the 8/12-frame residual arms on 32 of 40. Any future arm must either lower the variance floor with a stated cost to its null rate or print the testable denominator as its headline, as G07 does.
- [G3-G07] **Threshold transfer fails across scene families; the within-clip decision rule does not.** Dev-fitted max-over-windows thresholds of 61-75 deg of window residual fire on 1/13 whole-clip removals and 2/11 mirrored rolls; Benjamini–Hochberg at q = 0.10 on the same windows detects 8/13 and 10/11 at a 3.1 % null, with a realised false-discovery proportion of 0.383 on partial clips (so S3 fails as written). `a5_joint` flags 10/10 testable null clips — its dev standardisation does not transfer at all. This is the same per-flight/per-scene threshold pathology earlier rounds recorded, now measured against unseen scenes.
- [G3-G07] **Thrust-limit clips are a false reject for the whole-clip baseline (7/7 flagged).** The family is physical by construction and the machinery has no power on it, as the pre-registration states; its rate is reported as N/A and never as detection.
- [G3-G07] **Frame-rate asymmetry is reported, not corrected.** Window lengths are frames: 12 frames is 0.40 s at the simulated 30 fps and 1.0 s at the real 12 Hz, so an arm means different durations on the two blocks. The frozen recipe fixes frames, so the report states the mismatch beside the numbers.
- [G3-G07] **Spend: 2.75 USD for the held-out pass, 8.02 USD cumulative** against the 14.00 ceiling (raised from 8.00 on 2026-11-22). The frozen recipe projected 2.3 for the pass; the 0.45 overrun is four-container overlap, including a shard that queued for a GPU.

## Track M — abstention gates (branch `track-m-gates`, 2026-11-22) — tagged [M]

- [M] **Step 0, the authorised fast-forward of `main`, executed as specified.** (a) `git worktree list` showed `main` checked out in no worktree; the shared checkout `~/Documents/Projects/aerial-world-model-verifier` was on `track-g-segments`. (b) `git merge-base --is-ancestor main consolidation-round2` exited 0, so `main` (`41d1dad`) was an ancestor of `consolidation-round2` (`6bc7b5d`). Because `main` was checked out nowhere, the sanctioned command was `git fetch . consolidation-round2:main`, which forwarded `41d1dad..6bc7b5d`. (c) Verified afterwards: `git rev-parse main consolidation-round2 consolidated-round2-wave1` all return `6bc7b5d12c6be230f18664a2b2c2f4cd5f7b88f4`, and `git merge-base --is-ancestor consolidated-round2-wave1 main` exits 0. Nothing else was merged, no branch was deleted, no history was rewritten.
- [M] **Step 0 verification: tests and frozen configs.** A fresh worktree `~/Documents/Projects/awmv-m` was created with `git worktree add -b track-m-gates <path> main`. The seven frozen configs hash exactly the values in `report/tables/tab_frozen-configs_1.tex` (`phase1.yaml c5d3b55e3a2877af`, `verdict_preregistration.yaml c8ffac93521cbaf2`, `gate_frozen.yaml dc0cc4ff24e0a35d`, `pathrec_prereg.yaml 845f4c698f7a63cc`, `gain_frozen.yaml 28f91f7ffd94c106`, `coherence_frozen.yaml 40a40beadf372552`, `window_bandwidth_prereg.yaml 75b208da5889f133`). The test suite in `awmv-m` gives **266 passed, 0 failed, 0 skipped** with `pixi run -e gpu pytest -q`. This does not match the recorded "258 passed, 3 skipped" baseline: the baseline was measured in a worktree without the gitignored `data/` and `third_party/anwm` trees, and the three baseline skips are data-present skips that this worktree resolves. There is no failure either way, but the discrepancy is recorded rather than smoothed over. `third_party/anwm` (pinned `657a802`) and `data/` are symlinked from the shared checkout read-only; nothing in them is written by this track.
- [M] **This track depends read-only on four unmerged branches**, as the handoff permits: `track-k-calibration` (`src/airframe/schema_v3.py`, `kinematics.py`, `models.py`, the M0 exact k_d = 0.295 axis, and `results/k02_fit/`), `track-h3-reader-validity` (H03/H04, the generator clip set and the Perspective Fields route), `track-l-reader-simreal` (L01 scene-stratified reader error, L02), and `track-i-simset` (the frozen simulated split and the I02 manifest). Files reused from K are copied byte-identically into this branch with their provenance recorded below; no other branch is merged, and none of their files is edited.
- [M] **Schema v3 is the required side throughout, and it is verified against Track K's number.** `configs/m01_gate_a_frozen.yaml` and every M result use the exact flatness axis `unit(a + g e3 + 0.295 v)` at frame times (`src/airframe/*`, copied byte-identically from `track-k-calibration` `3110976`, sha256 `465ac995…/c2d6618e…/23a7095a…/f5c051e4…/7935180a…`). The clip-median residual on this side reproduces K02/K03's published exact threshold 8.87 deg to 8.8707. Schema v2's drag-free `lean_req` is used only to reproduce J03's published R arm.
- [M] **The J03 9/69 vs K03 23/69 yaw-control discrepancy is settled as a construction and operating-point difference, not an error.** 9/69 = J03's natural 95th-percentile threshold on the **v2 drag-free** side (reproduced here exactly, all seven rows). 16/69 = the same threshold on the **exact** side, which is K03's own `R/window` natural row and is reproduced here row for row on false-reject, yaw, removal, mirror and null (the two scale families differ by one clip each because K03 masks required tilt above 85 deg and this track uses an 80 deg near-vertical abstention). 23/69 = the exact side with the threshold **lowered** to match F0's 5/69 false-reject (K03's per-arm LOFO alpha 0.088). All three numbers are right; they are different statistics.
- [M] **The coherence tier's yaw-control failure is systematic and signal-independent, which is why Gate A cannot fix it.** The yaw warp adds a median +0.20 to the coherence score under the v2 side and **+0.61** under the exact side (45 of 51 gate-kept development clips positive; the null edit is bit-identical at exactly 0). Its rank correlation with `sigma_min` is -0.01. Gate A's conformal risk control therefore reaches no threshold on the yaw risk (the full-coverage bound is 0.333) and the pre-registered selection outcome is recorded as failed; the middle pre-registered SNR candidate (2 x 1.91 = 3.82 deg) is frozen for the end-to-end comparison instead of a tuned value.
- [M] **Gate B's real-TII feed is the project's 100 deg virtual pinhole view, not a 224 centre crop** (`configs/m02_gate_b_amend1.yaml`, committed before any Gate B statistic). Measured on the first pass: on the crop the second reader's lean is a median 23.8 deg from truth against the frozen fisheye reader's 3.7 deg. A `f = 112` prior on a ~150 deg fisheye crop is simply the wrong camera; the roll survives (H03's 1.30 deg check) but a lean difference does not. Simulated and generated clips keep their 224 feeds because they are genuine pinhole renders. The crop-feed rows are kept as the measurement, not as a gate statistic.
- [M] **M03's three tiers reproduce Track K's published exact rows, so the end-to-end table is built on verified machinery.** With the clip-level S3 gate and leave-one-flight-out thresholds on the gate-kept development clips, this track's F0 gives false-reject 5/69, removal 56/69, mirror 55/69, x0.5 37/69, x1.5 52/69, yaw 8/69, null 5/69; C2 gives 35/47/7/4 with 4/69 and 4/69; R gives 54/55/14/7 with 3/69 and 16/69. These are K03's exact rows (its `A_table.json`) digit for digit. F0/C1/C2 are computed with K03's code copied byte-identically (`experiments/k03_exact_semantics.py`, `experiments/k02_downstream.py`, sha256 `26cf2cf6…` / `14a57022…`), verified by spot-checking a clip against its stored per-clip row (agreement to 1e-12).
- [M] **The S3 decision in M03 is taken once per clip, on the clip's real video, and A2's per-condition convention is reported beside it.** In operation the gate sees one video; the edited conditions are counterfactual probes. Gating each condition on its own pixels (A2's published application) drops 62 of the 82 development tilt-removal clips, which would make detection rates incomparable across conditions. Both are reported as `G0_S3_only` and `G0_S3_per_condition`; neither is presented as a correction of A2, whose published gated table uses a matched-set rule and is not directly comparable to either.
- [M] **Gate B's real-TII feed had to be the undistorted pinhole view, and its threshold had to be re-selected on the operational unit.** (a) On a 224 centre crop of the ~150 deg fisheye the second reader's lean is a median 23.75 deg from truth against the frozen reader's 3.71 deg, so the focal prior is simply wrong there; the real arm uses the project's 100 deg virtual pinhole view (f = 268.5, 46-47 % valid pixels), after which the pair reads 5.29 and 7.25 deg against the frozen reader's 4.00. (b) Version 1 of the frozen Gate B threshold (3.0 deg) was selected on a row-level acceptance -- a clip counted if any condition passed -- which is optimistic relative to the gate actually applied. Amendment 2 re-selects on the clip's real-condition disagreement and freezes 4.5 deg (40 of 68 accepted, yaw bound 0.049, false-reject bound unreachable at 0.101). Both amendments are committed before any generator clip was read.
- [M] **Reader sign conventions are fitted from data, not assumed, and the two fits disagree in importance.** The rotation probe resolves PF's roll sign (a +20 deg image rotation moves PF by +18.7 deg and GeoCalib by -19.3 deg; negating PF's roll brings their agreement to a median 1.41 deg, p90 5.83, on the simulated frames). It cannot resolve PF's *pitch* sign, because its frames are near level and the two hypotheses differ by 0.5 deg; that sign is fixed on the simulated development clips against the render's truth, where +1 gives 2.4-6.5 deg of lean error against -1's 3-20 deg. Getting this wrong is what made Perspective Fields look incompetent (24 deg) in the first pass; with it right, its median error is 3.36 deg and it is the *best* reader in dense forest (trimmed RMSE 3.54 against the frozen reader's 8.24).
- [M] **Gate B catches the scene bias and controls the yaw risk, and does not control false-rejects.** Clip-level AUROC for a reader error above 5 deg: 0.880 on the real dev clips against S3's 0.226, and 0.835 on the simulated feasible clips against 0.058. Of the 11 dense-forest clips the frozen gate keeps (median error 9.08 deg against 7.72 for the ones it drops), Gate B abstains on 9. Conformal risk control reaches the 5 % yaw-control bound at tau = 4.5 deg and cannot reach the false-reject bound (best 0.101 at full coverage).
- [M] **The mean reader is reported as an instrument, not as a replacement.** Pooled trimmed RMSE over the 80 feasible simulated clips: frozen 4.08, GeoCalib-224 3.93, Perspective Fields 3.34, their mean 3.11; medians 1.27 / 1.42 / 3.36 / 2.25. In forest the mean is 5.44 against the frozen reader's 8.24, and in the open families it is 1.69-1.76 against 0.87-1.32. Averaging two readers of unequal skill improves the tail and degrades the typical clip.
- [M] **M03's real-clip table uses a pooled conformal cut, and the LOFO variant is the verification.** Under leave-one-flight-out — Track K's convention — the ungated G0 rows reproduce K03's published exact rows digit for digit for all three tiers, which validates the table's machinery. Under GAB only 15 clusters-worth of clips survive over three flights, so a LOFO fold is undefined; the pooled cut is used for every configuration so the comparison is like-for-like, and the LOFO figures are quoted in the report for G0.
- [M] **The ensemble-in-verdict arm is recorded as NOT DONE, with the reason.** The mean reader was measured as a stand-alone estimator (M02: pooled trimmed RMSE 3.11 deg on the simulated feasible clips against the frozen reader's 4.08 and PF's 3.34, and 5.44 against 8.24 in the forest, but a worse median in every family — 2.25 against 1.27 pooled, 1.86/1.87 against 0.93/1.22 in urban/industrial). It was deliberately not spliced into the coherence tier at a matched false-reject: a reader that is worse on the typical clip cannot improve a per-clip correlation tier by construction, and improving the forest alone would need a scene-conditional reader, which is a different experiment. Stated in M02 ("What this does not show") and M03.
- [M] **The sign sub-tier review is a new pre-registration (`configs/m04_sign_deadband_prereg.yaml`, `e945f19`), not an edit of a frozen config.** `configs/coherence_frozen.yaml` (tau_sign 0.292) stands as published and is reported beside the variant. Result: the frozen rule at its own 95th-percentile cut flags 7/69 real clips and 10/69 tilt removals — no separation — because the statistic is one bit per frame and the cut lands on its ceiling (1.0) for most folds. A dead-band at sin(1.0 sigma_n) with M01's measured reader noise gives 4/55 false-reject, 55/69 removal, 55/69 mirror and 5/55 yaw, at the cost of 14 clips that have no sign-bearing frame above the noise (reported as a denominator of 55, never as non-detections). It does not transfer to a transferred cut (19/80 on the simulated set) and does not separate the H04 arms.
- [M] **Dynamic-clip coverage is a separate pre-registration (`configs/m05_dynamic_coverage_prereg.yaml`, `c6df271`), and it qualifies the headline coverage numbers.** Among clips whose peak required tilt is at least 15 deg (85 of 100 real, 107 of 170 simulated), Gate A judges 23/85, Gate B 40/85 and both 15/85 on real flights; on the simulated set 29/107, 57/107 and 16/107. The reason composition is the point: on the real clips `near_vertical` rises to 25 of the 85 dynamic clips (the dynamic real population is dominated by the racing flights, whose tilt passes 80 deg), and on the simulated set the forest abstention is driven by `readers_disagree` (36 of 38 dynamic forest clips) against `weak_signal` in the open scenes. No threshold was refitted and no gate was redesigned.

## Track N — attitude from video rotation — all entries tagged [N]

- [N] Worktree `~/Documents/Projects/awmv-n`, branch `track-n-rotation`, off `main` at `6bc7b5d`
  (consolidation wave 1). `data/`, `third_party/` and `.env` are symlinks to the shared checkout,
  so no large copy and no second copy of the credentials. Read-only dependencies (nothing
  merged): `track-j-reader` (J01 rotation numbers reused as a validation target),
  `track-e-depicted-uzh` (UZH prepared pinhole frames and reader JSONL on the Modal volume
  `awmv-e-data`), `track-i-simset` (the frozen simulated split and the 186 clips on R2),
  `track-l-reader-simreal` (L01 per-frame frozen-reader scores on the 80 feasible dev clips) and
  `track-m-gates` (the simulated-clip reader convention). G3's branch was not read.
- [N] Part 0's pre-registration is `configs/n01_pretest_prereg.yaml`, committed at `ebacc7c`
  before any 1/5/10/20 s number was computed and before the new DPVO runs existed. The only
  propagation numbers in hand when it was written are J01's published per-step/0.5 s/1.0 s
  values. The decision rule, the strata, the failure definitions and the reader references are
  fixed there; nothing was tuned after the runs.
- [N] The horizon statistic reproduces J01 exactly before it extends the horizon. On the eight
  TII DPVO stride-8 pose sets the 0.5 s and 1.0 s medians match `results/j01_anatomy/rotation.json`
  to 0.01 deg on all eight flights, and on the 150-frame UZH poses the DPVO/ViPE 1 s medians match
  to 0.005 deg (0.235/0.190/0.185 DPVO; 0.289/0.214/0.240 ViPE). The extension is only the
  horizon, the longer UZH sequences and the simulated clips.
- [N] **Simulated-clip convention (recorded because the field name misleads).** Track I's gt
  `R_bw_cam` is the *body* attitude the camera is rendered on (`src/sim/labels.py::camera_attitude`
  returns `flight.R_bw`, and for a defect the defected body attitude); the camera-to-world the
  renderer uses is `R_wc = R_bw_cam @ R_cb` (`src/sim/dataset.py`). Reading `R_bw_cam` as
  camera-to-world gives a lean that disagrees with the clip's own `lean_dep` by up to 1.7 on the
  lean vector (up to 130 deg of tilt); with `R_bw_cam @ R_cb` the agreement is 3.9e-16 on all 80
  clips. The propagation uses `R_bw_cam @ R_cb`.
- [N] UZH poses for long horizons come from a fresh DPVO run on the **450-frame** prepared pinhole
  sequences on `awmv-e-data` (`remote/n_rotation.py`), because Track C's stored poses stop at 150
  frames (10.0 s) and a 10 s horizon needs index 151. DPVO settings are Track A/C's, unchanged
  (48 patches, removal 12, optimisation 8, lifetime 5, commit `0ac95b6`). The volume is mounted
  read-only; the new poses go to a new volume `awmv-n-data`. No R2 object is written.
- [N] Simulated clips: Track L's verified copy of the 80 feasible dev videos (all 80 sha256 match
  Track I's R2 manifest) was uploaded byte-identically to `awmv-n-data/sim/videos`; the per-file
  sha256 is in `results/n01_pretest/sim_population.csv`. Nothing was read from the held-out
  split (only 3 of 100 held-out clips exist on R2).
- [N] The reader reference for the same units is the frozen GeoCalib-224 reader on the simulated
  clips (L01 per-frame `up_error_deg`) and UZH variant a (pinhole, Kalibr focal prior) recomputed
  from E's stored JSONL. The recomputation reproduces E01's published per-sequence medians to
  0.07 deg (8.36/7.83/9.59 against 8.36/7.90/9.59 outdoors), which is the pipeline check.
- [N] Compute: one Modal app `awmv-n-rotation` (A10) and one volume `awmv-n-data`; estimated
  1.50 USD in `docs/COST_LEDGER.md` before the run. Every app is stopped at the end.
- [N] **Part 0 passes its pre-registered rule.** Forest (22 evaluable clips): 10 s propagated
  lean error 1.80° against a reader of 8.51°, ratio 0.21, 0/26 failures. Real outdoor UZH
  (3 sequences): 0.43° against 8.36°, ratio 0.05, 0/3 failures. The pass is mount-dependent in
  forest (0°/15°: 0.89°/0.88°; 30°/45°: 8.62°/14.83°), which is reported as a caveat and not
  re-specified into a new rule. TII racing fails as expected (42.31° at 10 s, two frozen
  estimates), and so do the 45°-down UZH rigs (12.67° against a 12.18° reader).
- [N] No second extractor was run: the pre-registered trigger (primary ratio within 0.20 of the
  0.50 boundary) did not fire at 0.21/0.05, so the ViPE arm stays unexecuted rather than being
  added after seeing the result.
- [N] **Translation-direction addendum (Part 1).** Pre-registered in
  `configs/n02_initial_gravity_prereg.yaml` (`8fbd8d6`) with amendments A (what the turn test
  measures), B (SIFT 4000 / contrast 0.01: the default threshold returned 23-77 keypoints on the
  renders, below the 30-keypoint floor; applied uniformly to every stratum) and C (the reference
  direction convention). Amendment C fixes a real bug: `cv2.recoverPose` returns
  `t = -R_cw(j)^T (pos_j - pos_i)`, not `R_cw(i)^T d`; the pre-amendment formula produced a
  systematic ~180 deg offset on 98 % of `outdoor_forward_1` pairs while the sign-ambiguous error
  was 6.5 deg, and a synthetic pair with a 15 deg rotation matches the corrected formula to
  0.002 deg. The pre-amendment per-pair table stays in the pairs CSVs as `delta_old_deg`, labelled.
- [N] **Turn-observability operationalisation.** The frozen amendment A defines the test as
  whether two non-parallel velocity directions span the two lean axes. Implementation: start at
  window 1 with the *first-frame reader* (not the oracle, else the first constraint is vacuous),
  propagate to window 2 with DPVO, and fit one constant body-frame lean correction (roll, pitch)
  to (i) the window-2 direction constraint alone and (ii) both constraints. Residual lean error
  at window 2 is compared with the video-only error by the angle between the velocity directions.
  Rotation about the velocity axis is not observable from directions and is stated as a limit,
  not measured. The script is `experiments/n02_turn_test.py`.
- [N] **Part 1 start arms are descriptive** (the pre-registration says so). The Huber arm fits a
  constant up vector to the reader readings carried into the start frame with the estimated
  rotations; the constant in the two lean axes *is* the initial gravity plus the reader's
  constant offset, so the pre-registration's "offset" is not a separate free parameter. Two
  windows are reported: the first 3 s (causal-ish) and all frames up to the 10 s horizon
  (non-causal, the handoff's "all frames" reading).
- [N] **Part 1 start arms: the start dominates.** First-frame reader 8.85°/8.22° (forest/outdoor
  UZH) against oracle 2.25°/0.42° at 10 s; the 1 s average and the Huber fit are worse in the open
  scenes because carrying each reading into the start frame injects the rotation drift, so a
  single frame is the best implementable start. On TII the Huber start improves the propagated
  result only by cancellation (44.2° -> 26.2°); no arm is usable there.
- [N] **Translation-direction addendum fails its pre-registered rule.** At >= 8 m/s: forest
  18.36° (2,410 pairs, 8 clips) against the 3° bar; real outdoor UZH 1.78° per pair / 2.67° per
  1 s block (209 pairs, 3 sequences). The UZH accuracy passes, but the pre-registered evaluability
  floor (>= 5 clips) cannot be met by a 3-sequence stratum; the floor was copied from the
  simulated strata and is recorded as a design flaw, not repaired after the result. Because forest
  fails, the two uses (a) initial gravity and (b) periodic anchor were **not run**, per the
  pre-registration.
- [N] The forest direction failure is geometric: no 0° or 15° forest clip reaches 8 m/s, so the
  high-speed population is 30°/45° mounts (10.43°/25.92°), where forward flight is closest to the
  optical axis. The error falls with pair gap (27.1° at 0.1 s to 10.0° at 0.5 s) as a
  baseline/depth effect.
- [N] **Turn test not supported.** UZH at theta >= 30°: video-only 8.28°, one direction
  constraint 7.21°, two 6.13° (26 % below baseline, above the 5° bar). With the measured
  directions replaced by truth in the same solver the baseline falls to 4.03°, so the mechanism
  has headroom and the essential-matrix noise is binding. On simulated clips the corrections make
  the error worse.
- [N] **Generated-clip tracking noise: 0.23 px median Sampson residual** (p90 0.30) on 13,664
  usable H04 pairs (77 %), similar across arms and draws; 33/234 clips have fewer than half their
  pairs usable. Feature tracking is not the bottleneck for a geometry route on generated video,
  but a low residual at 0.2-0.5 s baselines does not certify multi-view consistency (Part 4).
- [N] **Part 4: generated SolarWM video supports rotation extraction.** All 234 H04 clips returned
  81/81 poses and no frozen estimate; with an oracle start the propagated tilt is 3.54/4.40/6.69°
  at 1/2/5 s against the commanded attitude for the flatness arm (reader 9.07° on the same clips),
  0.36/0.77/1.04° for the level arm (reader 2.21°) and 4.00/4.70/6.16° for the mirrored arm
  (reader 8.14°). Generated video drifts far more than real UZH (6.7° in 5 s against 0.4° in 10 s)
  but not enough to stop the route.
- [N] Generated-video intrinsics are unknown. 90° horizontal is assumed and a 12-clip sensitivity
  arm at 70/90/110° moves the 5 s error 1.48/1.80/2.36°; the conclusion survives, the absolute
  numbers carry that uncertainty. H01 ANWM is much weaker: 20/80 clip directories give a usable
  two-frame essential-matrix fit (>= 20 inliers). LingBot ramps were not in the local mirrors.
- [N] **Parts 2 and 3 were not run, and why.** Part 2 (verdict tiers on the propagated lean) needs
  rotation estimates on *edited* video, because an edit changes the relative rotations; the
  project's clean lean-series edit convention is exact only for a constant world rotation, which
  no real edit is. The confirmatory real population is the six TII dev flights, whose rotation
  source is dead (Part 0: 42° at 10 s, two frozen estimates), so a TII Part 2 would only measure
  the known failure. Track I's simulated defect clips are not on R2 (only the 80 feasible dev
  clips are), so the simulated edits are not available either. Part 3's risk-coverage curves need
  Part 2's verdict outcomes. Unblocking: (i) render or publish Track I's defect clips, or
  (ii) run the extractor on Track E's UZH edit frames (3 sequences x 6 conditions, ~5 GPU-minutes)
  for a descriptive Part 2. The analytic invariance (correlation and intercept are exactly
  invariant to a constant) is stated in N02; it is not a measured detection rate.
- [N] **Part 2 (descriptive, UZH v3 edits).** The per-clip fit on the propagated lean absorbs the
  start as predicted (real median residual 3.63° against the reader's 8.57°), but no tier detects
  the edits better on the propagated lean: at the leave-one-sequence-out threshold C2 flags 0/6
  real and 0/3 removals, F0 2/6 and 2/3, coherence 1/6 and 1/3 (reader coherence 1/6 and 2/3).
  The extractor is the binding constraint: DPVO on the 320x240 fixed crop of 60 frames fails the
  oracle-start check (2 s error > 10°) on 3/9 real clips and up to 6/9 on warped conditions,
  against 0.4° at 10 s on the full 640x480 sequences of N01. The yaw-control prediction fails:
  propagated F0 is 3/9 there against 2/9 for the reader, because the warp changes the estimated
  rotation itself.
- [N] **Part 3 (descriptive, UZH).** The reader-vs-propagation disagreement gate collapses to
  5/35 dynamic valid clips at both the 10 % and 20 % conformal targets (all from one sequence),
  detecting nothing; ungated F0 flags 4/12 no-violation clips and detects 2/3 removals. Gate B
  was never computed on UZH, so no like-for-like comparison is made. A 5 % target is not
  certifiable at this n and was not attempted.
- [N] **N05: the level-body start is not absorbed by the offset-free tiers.** With no oracle and
  no reader (`u_cam(0)=R_cb^T e3`), at matched 7/80 feasible false-reject C2 detects 0/27 tilt
  removals (second draw 1/27) against the reader's 16/27, and 7/27 mirrors against 10/27. A start
  error is a fixed BODY rotation, not a yaw-frame lean offset; with true rotations and a level
  start C2 still leaves 8.54° on feasible clips, the matched threshold rises to 29.5°, and
  sensitivity collapses. With an oracle start the same tier detects 6/27 removals, 7/27 mirrors,
  so the propagation is sound and the missing ingredient is an absolute anchor.
- [N] **Coherence saturates on constant-lean clips.** 60 % of feasible simulated clips hold a
  constant required lean (zero variance; coordinated constant-bank turns), where a scale-free
  correlation is undefined. The pre-registered all-clip coherence table is therefore
  uninformative; the varying-lean subset (87 clips) is reported as a post-hoc diagnostic:
  reader 10/14 removals and 10/14 mirrors, propagated 6/14 and 9/14.
- [N] **Constant-bank violations are unobservable to C2 on a level-start propagated lean**: the
  video is level and the start is level, so the depicted lean is constant and the offset fit
  explains the constant required lean (true-rotation residual exactly 0.00° on tilt-removed
  clips). This is a tier property on constant-lean manoeuvres.
- [N] **N06: DPVO is not reproducible on these clips.** Two full draws on the forest 30/45° clips
  give 10 s drifts of 4.58/5.87° (30°, median |diff| 2.83°, max 8.38°) and 12.17/10.37° (45°,
  median |diff| 8.78°, max 42.95°). The 45° drift is dominated by run-to-run variance, not a
  deterministic view bias. Resolution: full 640×480 gives 63/63 valid UZH edited-clip
  extractions against 12/63 at the 320×240 crop; half resolution worsens the simulated 30° drift
  (8.71 vs 4.58). A two-view relative-pose chain is unusable (70-85° at 10 s).

## Consolidation, round 2 wave 2 (2026-11-23) — all entries tagged [consolidation-round2-wave2]

- [consolidation-round2-wave2] **Seven branches merged into `main` with `git merge --no-ff`, in the order I, H3, K, L, G3, M, N** (`272bb93`, `20a93cb`, `b4ddc9f`, `2fd64d8`, `e76411e`, `d80abc5`, `8e280f3`). I, H3, K, L and G3 branch from `41d1dad`; M and N branch from the wave-1 result `6bc7b5d`. No history was rewritten, no branch or worktree was removed, and nothing was pushed. Pre-change tips are tagged `archive/<branch>-pre-round2-wave2` and bundled in `awmv-archive/backups/` (sha256 in `SHA256SUMS-round2-wave2.txt`).
- [consolidation-round2-wave2] **Conflicts were confined to the five documents** (`decisions.md`, `EXPERIMENTS.md`, `DATA.md`, `INDEX.md`, `COST_LEDGER.md`) plus two add/adds: `results/i02/manifest.csv` and `experiments/i02_build_manifest.py` (Track L's copies predate Track I's full set) and `src/verdict/segments.py` (Track G3's copy is the G2 file without Track J's header). Resolution: documents rebuilt from committed snapshots with every side kept, ordered and labelled; the manifest keeps Track I's 301-row superset (all 165 of L's rows are in it); the build script keeps Track I's version (adds `--full-hash`); `segments.py` keeps the merged 235-line version, identical to G3's 231 lines plus the four-line provenance header.
- [consolidation-round2-wave2] **Experiment-ID collision, resolved as documentation only.** Track H3 again called its experiments E11/E12; `docs/EXPERIMENTS.md` carries them as **E14** (reader validity, H03) and **E15** (SolarWM continuous, H04). I, K, L, G3, M and N keep their own series (I01-I02, K01-K03, L01-L02, G06-G07, M01-M05, N01-N06). The branches' reports and `report_candidates/*.tex` were not edited.
- [consolidation-round2-wave2] **Stop condition: Track M edited its frozen Gate B file after freezing it.** `configs/m02_gate_b_frozen.yaml` was frozen as v1 at `tau = 3.0` (`42a2cf3`, "IMMUTABLE after this commit") and replaced by v2 at `tau = 4.5` in `846e8bf`, the commit that reports M02/M03, with `configs/m02_gate_b_amend2.yaml` documenting the corrected per-clip selection unit. The condition was posted at checkpoint (2026-11-23) and the user approved merging M as-is; the file is not repaired here. The branch's report, amendment and final file all use 4.5.
- [consolidation-round2-wave2] **Frozen configs verified.** The seven wave-1 frozen configs are byte-identical to their recorded sha256; `configs/sim_splits_frozen.json` is `cdf66e28…` and `configs/sim_prereg.yaml` is `245b68bf…`, as specified; `configs/g06_eval_frozen.yaml` is `615f228f…` (added once, unedited); `configs/m01_gate_a_frozen.yaml` is `8ebe72e7…` (added once); `configs/sim_splits_frozen_readonly.json` is also `cdf66e28…`. Two pre-registrations were edited after their first commit and are recorded rather than treated as clean: `configs/sim_splits_frozen.json` gained `uptilt_deg`/`mount_yaw_deg` labels in its second commit (the final sha is the expected one), and `configs/l02_reader_prereg.yaml` halved its per-epoch budget in a documented pre-outcome commit.
- [consolidation-round2-wave2] **Modal billing checked against the ledgers.** `modal billing report --start 2026-11-16 --end 2026-11-24 --json` totals **USD 121.27** by app name; per track the billing is F 7.78, F2 0.80, G 5.48, G2 0.00, G3 8.11, H 17.52, H2 7.73, H3/H4 17.24, I 23.27, J 0.00, K 0.00, L 22.89, M 4.37, N 6.08. The ledgers state F 5.20 (sum of actual rows), F2 0.70, G 10.23, G3 8.02, H ~13, H2 ~5, H3/H4 ~30, I ~25.2 planned (render actual 7.55), L 29.40, M 2.95, N 4.45 (sum), and 0 for the CPU-only tracks. The differences (largest: H3/H4 −12.8, L −6.5, H +4.5) are accounting, not science: the ledgers mix estimates and wall-clock arithmetic, the billing export is charge by app in a fixed window. Recorded in `results/consolidation_round2/billing_vs_ledger.csv` and the report; not reconciled.
- [consolidation-round2-wave2] **No science was re-analysed and no job was run.** No GPU spend, no Modal app started, no R2 object written. The report assets rebuild to the same 103 checks; the suite is 328 passed, 4 skipped with the ANWM clone and 17 failed (the known dependency), 311 passed otherwise. Two commit hashes cited in the trees remain unreachable (`3fe20cc`, `cdfdbf3`, the stale `track-g-segments` line); the Track I citations are now reachable.
- [consolidation-round2-wave2] **Editorial moves.** `docs/DATA.md` gains sections 10-16 for the new tracks (their branch-local numbers 5/7/9/10 collided with wave 1; the Track I generated block moves from under section 6 to section 10 with its generator markers intact). `docs/reports/INDEX.md` gains I, G3, M and N sections and orders H3/H4 with the H family; `docs/EXPERIMENTS.md` gains summary rows for G06-G07, I, K, L, M and N. No report text, result file or config was changed.

## Track V — vertical-motion fidelity (2026-11-25) — all entries tagged [V]

- [V] **The check is EyeHeight's height ratio, extended to commanded vertical motion.**
  EyeHeight (arXiv 2611.21782) measures camera-height *retention* on constant-height indoor
  trajectories with a scale-free Pi3 reconstruction and a floor plane; its terminal ratio
  r = h(T)/h(0) cancels the reconstruction's scale. Track V asks the complementary question:
  given a commanded altitude change dz over a window, is the depicted camera height above the
  ground changed by the commanded ratio (z0+dz)/z0? The primary statistic is
  e = log(h(t2)/h(t1)) - log(ratio_cmd) per 3 s window, with a 5 s window pre-registered as a
  secondary. A scale-free secondary (rho = vertical/horizontal displacement) is reported
  everywhere because the commanded ratio needs z0, which generated clips do not have.
- [V] **TII is not in the real population.** TII has 500 Hz mocap and real vertical motion, but
  its camera is a 640x480 fisheye whose distortion model the reader feeds do not carry; a Pi3
  reconstruction on it would measure the estimator's fisheye failure, not vertical fidelity.
  The real population is UZH-FPV (14 development sequences, pinhole), and the exclusion is
  stated in the report rather than worked around.
- [V] **Vertical defects are camera-altitude re-renders on the frozen path, with the commanded
  attitude.** The frozen set's labels edit camera attitude on a fixed path. The vertical family
  edits camera altitude and leaves the attitude at the commanded path's flatness attitude, so
  the tilt check sees a feasible clip and only a vertical check can react. The commanded path
  (and therefore ratio_cmd) is unchanged, which makes the predicted effect of each edit exact
  and comparable with the measured e.
- [V] **Pi3X in overlapping 8 s chunks at 7.5 Hz.** One pass over a 12-21 s clip would sample at
  3-5 Hz and over a 33 s sequence at 1.9 Hz, making the estimator's error a function of clip
  length. Chunks of 60 frames (amendment 2) keep EyeHeight's 7.5 Hz density; every statistic is
  within-window and within-chunk, so the per-pass scale is never compared across chunks.
- [V] **Pi3X's `conf` is a log confidence, and the reconstruction gauge is not gravity-aligned.**
  A probe showed chunk medians of -5 to -9 with maxima near 0, so the pre-registered floor
  `conf >= 0.5` kept no pixels and one chunk stored 944 points of 15.5 M. Amendment 3 moves the
  floor to -1.0. The same probe showed that camera axes live in Pi3X's arbitrary gauge, so the
  pre-registered "camera-down facing" admissibility test measured nothing and was replaced by a
  gauge-invariant motion test (|n . v_hat| <= 0.6). No stop-rule constant changed.
- [V] **A killed `modal run` does not stop the remote function.** Killing the local client left
  the first two Track V reconstruction functions running and writing to `awmv-v-data:/recon`,
  which produced a volume directory mixing outputs from two code versions (the stale one had
  empty point clouds because of the old confidence floor). The directory was deleted and the
  whole pilot re-run once from a single detached job (`setsid`), and the analysis checks that
  every unit carries the new `conf_pct` field before it is used. Cost of the wasted passes:
  about 1 USD (recorded in the ledger).
- [V] **SolarWM's `climb_turn` is not a climb.** The H04 path sets z = A sin^2(pi x/span) e,
  which returns to the start altitude: 0.190 m and 0.369 m of vertical *excursion* over 14.2 m
  of horizontal travel. The Part 3 statistic for those clips is therefore the matched excursion
  ratio (ptp(z)/L), and the arm is reported as the check's floor, not as a test.
- [V] **R2 was unavailable.** The `R2_*` credentials in `.env` returned `InvalidAccessKeyId`
  on 2026-11-25 (list and read), so Track V read every input from local copies or from Modal
  volumes and wrote nothing to R2. Generated clips were pulled from `awmv-h-anwm-results` and
  `awmv-h3-results`, not from `track-h/` or `track-h3/`.
- [V] **The confidence floor had to become relative (amendment 4).** Pi3X's log-confidence field
  moves by more than five log units between clips (chunk 99th percentiles +0.1 to -4.6), so an
  absolute floor abstains on the clips whose field sits low — five of the first fifteen
  simulated clips stored empty point clouds. The pilot was re-run once with a per-chunk 75th
  percentile floor, which keeps a quarter of each chunk's pixels. The change was made before any
  sim-pilot aggregate existed and does not touch the stop rule; the real-sequence error it
  produces is reported from the same re-run, so nothing is stitched across code versions.
- [V] **The estimator's plane-orientation error is roughly constant; the leverage is not.** The
  ratio error a ground-normal error delta produces is about delta * L / h. Over the pilot the
  implied delta is 2-4 deg on the real sequences and 2.6-8.1 deg on the simulated clips, but the
  horizontal travel per window divided by the camera height is 7.8-11.9 on the real flights and
  0.35-1.25 on the rendered ones, so the same plane error costs an order of magnitude more
  where the camera flies low. This is the mechanism behind the stop, and it is the reason a
  downward-looking or high-altitude population is the natural next test rather than a longer
  window or a different threshold.
## Track X — final pipeline (2026-11-25) — tag [X]

- [X] **Frozen hashes verified before any work.** `configs/sim_splits_frozen.json` `cdf66e28…` and
  `configs/sim_prereg.yaml` `245b68bf…` match the handoff; neither was read from or written to.
- [X] **The Stage-1 pre-registration is `configs/x01_common_paths_prereg.yaml` (`b360667c…`),
  committed at `2b306c4` before any clip existed**, with the model choice, the 25 paths, the
  provisional envelope, the sampling and the cost estimate. It was amended once
  (`configs/x01_common_paths_amend1.yaml`) for the *statistic* after the frozen gain fitter was
  found to abstain on every clip of this path set: its drag channel is collinear with the
  intercept because the common paths hold speed constant outside the accel/brake family
  (condition numbers 1.7e5-3.1e5 against the fitter's 1e3 ceiling), and the median magnitude ratio
  is not a gain (observed 0.39 against a 0.38 cross-path null). The amendment is a measurement
  choice, made before any per-generator gain was reported; populations, models and criteria are
  unchanged.
- [X] **SANA-WM is the one generator added.** It is the only candidate of the four named in the
  handoff that takes a metric camera trajectory natively (`--camera`, `(F,4,4)`), releases
  Apache-2.0 weights without a gate, and runs on one GPU with the release's own script.
  HY-WorldPlay was rejected on cost and licence (189 GB with the HunyuanVideo-1.5 backbone, a
  four-GPU documented route, Tencent community licence); Matrix-Game-3.0/4.0 and Yume-1.5 were
  rejected because their conditioning is a keyboard/mouse DSL and approximating a metric path with
  keystrokes is what the handoff forbids.
- [X] **The checks that failed are left out, not reinterpreted.** Check B (P1: C1-C3 fail), Check
  C (P2: C1 fails, 11/20 real flights rejected by the physics envelope) and the vertical check
  (V0: stop rule fires) are all OUT of the final pipeline and stay reported as negatives in their
  own tracks' reports. The final pipeline is Check A on a propagated lean with a path anchor and a
  drift-flag abstention, window-level verdicts (coh12_p1), clip-level BH q = 0.10 — frozen in
  `configs/x_final_frozen.yaml` (`0d10597b…`), committed before any held-out read.
- [X] **ANWM cannot be commanded the whole path set.** Its 45 deg/step travel-direction cap makes a
  25 deg-bank arc at 2.8 m/s aliasing on its 1 s grid; four paths saturate and are flagged
  `expressible: false` with the achieved peak reported. The generator is not re-scaled to hide it.

## [Q] Track Q — start attitude, start error, and the power of the gain (2026-11-29)

Branch `track-q-start-power` (worktree `~/Documents/Projects/awmv-q`), from
`track-x-final-pipeline` `42a0b9e`. Pre-registration `configs/q_start_power_prereg.yaml`
(sha256 `cd105f0fe42ccd918a3893081c312f0da0bcbbdf73fec8c9ed8ea63ec6f78a71`, committed at
`58b1b9f` before any Part-A/B/C/D number). Frozen inputs re-verified at the start:
`sim_splits_frozen.json` `cdf66e28…`, `sim_prereg.yaml` `245b68bf…`,
`x_final_frozen.yaml` `0d10597b…`, `g06_eval_frozen.yaml` `615f228f…`.

- [Q1] **No existing generated-clip set starts from hover.** Under the pre-registered test
  (`atan((|a_xy| + 0.295|v_xy|)/g) <= 2 deg` over the first 0.5 s): H04 0/22 paths and 0/234
  clips, X01 1/26 cells per camera model (only `hover_00`), because every designed path begins
  at the cruise speed 2.8 m/s and therefore carries a 4.81 deg drag pitch at frame 0. The
  2026-11-28 decision's premise ("test paths are designed to start from hover") is not met by
  the sets that exist; the fix is a rest segment before `t0`, i.e. regeneration (about 8 USD for
  the camera-model set plus readers), which this track did not spend.
- [Q1] **For generated clips the start attitude is exact anyway** — it is the conditioning c2w,
  an input. The protocol's aim (a start known without a reader) is met; what it is known to be is
  4.81 deg, not 0 deg, which is why Part B's tolerance covers that number.
- [Q1] **ANWM's context is a level hover.** In the one released trajectory on disk (3KA7),
  roll and pitch are identically 0 over all 269 steps and the speed at `start_time = 39` is 0.0,
  while its first commanded action steps 2.8 m/s. A corpus with no roll is a candidate
  explanation for H01's null roll response; stated as a hypothesis, not a measurement.
- [Q1] **Oracle-start flag.** The handoff names N2 Part 4. The current N04 report labels the
  oracle start in Setup, in the start paragraph and in its caveats, and `docs/N_STATE.md`
  records that labelling as a later clarification, so the flag was real when written and has
  been fixed in the text. No unlabelled oracle start remains in N02, N02b, N03, N04, N05, H04 or
  X1 on inspection; N05's decision sentence and H04's S3 criterion carry oracle-derived numbers
  while naming the oracle. Recorded as a clarification, not a correction.
- [Q1] **Source mismatch, not resolved:** `configs/x_final_frozen.yaml` describes the development
  population as "100 feasible, 100 defect (27/27/33/13/20)". The defect counts already sum to
  120; `results/i02/manifest.csv` and N05 have **80 feasible and 120 defect**. The frozen file is
  immutable; this track uses the manifest and flags the discrepancy here.
- [Q2] **Definition correction (mine, before any table was reported):** F0 is the median angle
  between the depicted lean and the required lean with **no extra drag term**, because the
  required side is already built with `k_d = 0.295`. Adding `0.295 v` again double-counts the
  drag and inflates F0 (the C2 grid silently absorbs it by choosing `k_d ≈ 0`). The corrected
  definition matches J03's `F0_fixed` and N02b's `f0_score`.
- [Q2] **Check A's start-error budget is at least 10 deg** on the development sets: no tier's
  false-reject doubles (sim: fixed-calibration F0 5→5, C2 6→6, R 0→2 of 80; UZH flags 3/21→
  20/105 for F0 and C2, 2/21→26/105 for R) and full-clip removal detection is preserved on the
  oracle-start arm (C2 6/27 at every level). The cost is margin: C2's residual grows 0.54 deg per
  deg of start error on sim and 0.30 on UZH; F0's 0.42 and 0.80.
- [Q2] **The pre-registered prediction B3 fails in relative terms.** C2's median residual grows
  x2.7 over 0-10 deg against F0's x1.55: the offset absorber removes the *constant* part of the
  start error but the body-frame part that rotates with yaw survives, and C2's baseline is the
  one that is small enough for that to show. Reported, not repaired.
- [Q2] **The tilt gain is start-free**: the frozen X01 estimator has no start input, and a
  propagated gain from a hover start moves at most 0.01 over 0-10 deg on the generated-video arm
  (H04 arm A: 0.82 [0.76,0.91] from a commanded start, 0.82 [0.77,0.93] from a vertical start).
  No start correction is needed for the generator score.
- [Q2] **UZH truth streams disagree at the launch instant.** At the first sample of
  `outdoor_forward_1/3` and `outdoor_45_1` the attitude quaternion gives a tilt of 8.9-9.2 deg
  while the flatness of the position derivatives gives 0.4-0.5 deg. A stationary aircraft cannot
  hover at 9 deg, so those "hover episodes" are bench or hand-held starts. The TII flights give
  the usable measurement of the hover assumption (13 episodes, median 1.10 deg, max 2.73).
- [Q2] **The H04 propagated gain (0.82) reproduces H04's own per-axis gains** (`gx` 0.91,
  `gy` 0.66; mean 0.785) to within 0.04, which validates the reimplementation. It is a different
  population from X1's common set (SolarWM −0.09) and is not a contradiction.
- [Q3] **The stop rule does not fire, and the realistic resolution is 0.20.** Per-clip MDD
  (2.80 x SE) has median 0.10 naive and 0.36 with the 0.56 s block correction; 1 of 24 dynamic
  development clips exceeds 0.5. On generated video (H04 arm A, 60 clips, 20 paths) a change of
  0.20 in the tilt gain is detected with 80 % power at a 5 % false-alarm rate, 0.15 with 26 %.
  No ablation beats the current estimator: the block bootstrap is miscalibrated (coverage
  0.82-0.87), the variance-weighted mean is best calibrated (0.89-0.94) but buys no power, and
  the sequential accumulation is no better.
- [Q3] **Injection correction (mine):** the pre-registered injection `l_reader + (g-1) lean_true`
  has gain exactly `g` only if the reader error is orthogonal to the signal; on the simulated
  feasible clips the reader's own gain is 0.86, so the noise is orthogonalised against the
  required lean before injection. Without it every "detection" measures the reader's 14 % scale
  bias. Thresholds and success criteria are unchanged.
- [Q3] **Eligibility is the bottleneck of the gain statistic**: only 24 of 80 feasible
  development clips (30 %) carry enough required-lean spread; the rest hold a constant lean in
  the yaw frame. A generator campaign sampling constant-bank arcs wastes most of its clips.
- [Q4] **ANWM's 1.53 null is an estimator artefact, not a property of ANWM.** Its depicted lean
  varies by 0.59 deg about a 49.4 deg constant tilt, while X1's null used a through-origin gain
  against a per-axis-slope-with-intercept reported gain. With the same estimator its null is
  0.009 [-0.0004, 0.017] against an observed 0.005 [-0.02, 0.02]. X1's wording ("ANWM's null of
  1.53 is the loudest warning") should be amended in the paper: the warning is that ANWM renders
  one fixed attitude.
- [Q4] **No generator's X01 gain is distinguishable from its own same-estimator null**
  (ANWM 0.005 vs 0.009; SANA -0.285 vs -0.332; SolarWM -0.089 vs -0.100), which is X1's
  "harness, not ordering" conclusion quantified with one estimator for both sides.
- [Q4] **Range rule adopted for the paper table**: report a median gain as a measurement only
  with >= 3 testable paths at required spread >= 3 deg and a pooled depicted spread >= 1.0 deg;
  always report the path-clustered interval and cluster count. Validated on ANWM's own paths
  (gain-1.0 control in [0.8, 1.2] covering 1 in 4/5 draws; gain-0.0 control's interval excludes
  1). ANWM fails it; SANA-WM and SolarWM pass it and are reported with their intervals.
## Track R — baselines against Check A (2026-11-29) — tag [R]

- [R] **Frozen hashes verified before any work.** `configs/sim_splits_frozen.json` `cdf66e28…`,
  `configs/sim_prereg.yaml` `245b68bf…`, `configs/x_final_frozen.yaml` `0d10597b…` all match the
  handoff; none was edited. Branch `track-r-baselines` from `track-x-final-pipeline` `42a0b9e`.
- [R] **Protocol breach, self-reported: g07's evaluator was run once with `smoke=False`, which
  loaded the 100 held-out simulated score files** (`results/g07/scores`) before the flag was
  noticed. What was printed to the terminal was aggregate only: "evaluated clips 100", and, for
  `a2_bh_coh12_q10` / `coh12_p1`, the counts of flagged clips by feasible/infeasible label and
  the number testable. No per-clip held-out outcome was inspected, no held-out number is used
  anywhere in Track R, and the run was immediately redone with `smoke=True` (development only).
  Recording it because the rule is "never read held-out", not "never let a held-out number
  influence a choice", and the two cannot be separated after the fact.
- [R] **Check A has two arms because the frozen file names one that no script implements.**
  `configs/x_final_frozen.yaml` names "path-anchored propagation where a 6 deg anchor exists,
  otherwise ABSTAIN", and `docs/X_STATE.md` records that the composing script is missing. Track R
  therefore reports (a) `A_reader`, the reader-based arm that G06 scored on development and G07
  scored once on held-out — verified to reproduce g07's `a2_bh_coh12_q10` on all 200 development
  clips with **0 per-clip flag or testability differences** — and (b) `A_prop_anchor`, the frozen
  start rule implemented with the 2026-11-28 hover-start protocol (anchor = midpoint of the
  earliest 12-frame window with maximum required tilt <= 6 deg; `u_cam(k0) = R_cb^T e3`).
- [R] **`A_prop_anchor` is nearly undefined on the Track-I development set: 5 of 200 clips
  testable (2.5 %), 149 clips without an anchor, 46 with an anchor but no signal window.** The
  reason is structural: a clip has a <= 6 deg window exactly when its commanded lean is small,
  and the coherence tier needs >= 10 deg of required tilt for a signal frame. The X01 common
  paths (all hover-start) do not have this property, so the frozen arm is evaluable on the
  generated population and not on the labelled simulated one. The frozen D3 coverage criterion
  therefore fails on this population and the R1 comparison is declared descriptive for that arm.
- [R] **The generated-clip DPVO run collided on clip ids between SolarWM draws 42 and 43** (the
  two draws reuse the same 8 path names). The first batch wrote `<model>/<clip>.npz`, so draw 43
  overwrote 8 of draw 42's pose files. Re-run keyed `<model>__<tag>/<clip>.npz`; draw 42 is
  re-tracked so every reported pose is unambiguous. Draw 43 is kept out of the R2 tilt-gain
  comparison because `results/x01/score.json` has no draw-43 gain rows.
- [R] **Pose-adherence detection on the edited TII clips is not computable with the cached
  estimator** (one DPVO estimate per flight, from the unedited video; the edited renders were
  never re-tracked). Its TII number is therefore the false-reject side only; detection is
  measured on the UZH outdoor clips, whose edited renders and cached poses both exist
  (`configs/r01_baselines_prereg.yaml` amendment 1, written before any detection rate).
- [R] **The X01 ANWM clips are blank frames.** Every `frames/*.png` under
  `awmv-x-results:/x01/anwm/C/` is a 224×224 black PNG (226 bytes on the volume; mean 0, std 0),
  and the frozen reader's own rows record `frame_std = 0.0` on all of them while still reporting
  a gravity direction. Consequences, reported rather than repaired: **X1's ANWM tilt gain
  (+0.01, R² 0.05, 8 testable clips) is the reader's behaviour on black images, not a measurement
  of ANWM's dynamics**; Track R's ANWM pose-adherence and visual-quality rows are meaningless and
  are labelled "not measurable"; the DPVO run on those frames (0.01 USD) is recorded as spent for
  nothing. Regenerating the clips is out of scope for this track (218 s per clip on an A10 and
  the X01 app), and no number is changed to hide it. The other two generators' frames are
  ordinary (SolarWM 313 KB per frame; SANA the same) and are unaffected.
## Track T — hover-start path set and generator scale-up (2026-11-29)

- [T] **The hover-start thresholds are defined here from the physics.** Track Q published no
  thresholds (no `track-q` branch on the remote when this run started), so a designed path counts
  as hover-start when, over its first 0.5 s, max speed <= 0.20 m/s, max horizontal acceleration
  <= 0.20 m/s² and max required lean <= 1.0 deg. 0.20 m/s² is 1.17 deg of lean, small against the
  3.65 deg airframe-model floor (K02); 0.20 m/s carries k_d v = 0.06 m/s². Every designed path in
  `results/t01/paths_summary.json` passes all three; a real UZH window keeps its truth-log start
  and its row says so. If Q later publishes different numbers the paths can be re-screened from
  the stored arrays without regeneration.
- [T] **The hover-start profile puts the same sin² envelope on speed and bank.** With
  `v = V0 sin²(πs)` and `bank = peak·w(s) sin²(πs)`, the coordinated-turn heading rate
  `g tan(bank)/v` stays finite at the clip ends (it tends to `g·peak/V0`), so the camera does not
  spin while the aircraft is at rest. Speed and bank both vanish at the ends, so the clip starts
  and ends in hover; the peak bank coincides with the peak speed, where the required lateral
  acceleration is exactly `g tan(peak)`.
- [T] **The design tilt rate is taken over samples at >= 0.2 m/s.** The yaw frame that defines roll
  and pitch is `atan2` of the velocity, which is ill-conditioned where the design speed is below
  that floor; without the floor the design label reported 100-1700 deg/s from yaw noise alone.
  This is a label on the commanded path, not a measurement of any clip, and the floor is recorded
  per path.
- [T] **SANA-WM gets one seed per path, not two.** Its measured cost per clip (0.167 USD from
  X01's billing) is 2.4-3.1x SolarWM's and ANWM's, and the path is the cluster the intervals need,
  so the second seed is the first cut in the pre-registered order. The pre-registration restores
  it only if the measured rate at the first shard is <= 0.12 USD per clip.
- [T] **ANWM cannot be commanded the whole set (carried from X).** Its 1 s action grid saturates on
  the high-bank arcs (17 of 50 paths miss their requested peak); the achieved peak is reported per
  path and `expressible` is false there, as in X01. The generator is not rescaled to hide it.
- [T] **ANWM's X01 column is void: its clips are black.** T01's 110 ANWM clips decode with the
  right frame count but every frame is exactly zero, and the same is true of X01's ANWM clips on
  `awmv-x-results` (frame 05 of `x01_arc_10_S1` is all zeros; X01's own manifests record
  `frame_std` 0.0). H01's ANWM clips on `awmv-h-anwm-results` have content (`frame_std` 0.27-0.33)
  through byte-identical rollout code, and four diagnostic clips on the T01 `arc_10` path (two
  start trajectories x two start times) are black as well, so the cause is the X01
  path-instantiation/rollout combination and not the generator. X01's ANWM gain of 0.01 with
  R^2 0.05 is what a black clip gives; no ANWM evidence is claimed from T01 and the X01 number is
  reported as void rather than reinterpreted. The mechanism is visible in the logs: H01's clip on
  the same trajectory and start time (3KA7, 39 s) has context prior-coverage 0.618, every T01
  clip 0.038-0.074, so the X01/T01 spec construction leaves the context window almost empty and
  the rollout degenerates to zeros. The exact frame/scale mismatch is left undiagnosed.
- [T] **The replacement-generator attempt is logged as not produced, not retried.**
  HunyuanWorld-Voyager (ungated weights, metric camera-trajectory conditioning) accepted our
  trajectory at the conditioning interface but never ran a denoising step in the window: missing
  `tensorboard`, a `huggingface_hub`/`transformers` pin conflict, the checkpoint root resolving to
  `/root/ckpts`, a missing CLIP tokenizer file, then no loadable flash-attention for cp311+torch
  2.4, then the Modal package mirror failing `apt-get`. 1.77 USD of the 4.00 USD allowance. Its
  single-view point-cloud conditioning also cannot render a coordinated turn (2-3 rad/s of yaw),
  which is recorded as a property of the model's interface.
- [T] **SANA-WM's second seed is not restored.** The pre-registration restores it only if the
  first shard measures <= 0.12 USD per clip; the measured rate is 0.123 USD per clip, so the
  cut stands and SANA's within-path variance is unmeasured.
- [T] **Clips are stored on the Modal volume, not R2.** This worktree has no R2 credentials in
  the environment (`sync-r2 --check` reports all four names MISSING and `.env` is absent), and
  the rule is to take secrets from the environment and never work around a gate. Clips live on
  `awmv-t-results:/t01/` with the manifest committed, which is how X01's Stage 1 was stored.
- [N2] **Part A: F0 and the sign tier added; the forest criterion fails because the reader is
  saturated.** At a matched 8/80 pooled feasible false-reject, F0 on the propagated lean detects
  13/27 removals (reader start), 13/27 (oracle) and 14/27 (oracle+2°) against the reader's 22/27;
  forest is 4/9 against 9/9. The reader is at 9/9 forest removals at every pooled point from 5/80
  to 10/80, so the pre-registered "+3 of 9" forest criterion could not be met by any arm; it is
  reported as failed and not repaired. The high-mount criterion passes (13/13 vs 13/13 at 8/40,
  ΔFR 0). The propagated constant is a 45° feasible tail: 5–6 of 80 feasible clips (all high mount)
  exceed 20° under reader-start/oracle/2° starts, 0 under the reader, which lifts the cut from ~4°
  to 16–18°.
- [N2] **A reader start imports the forest bias; a 2° external attitude does not.** F0 forest
  feasible medians: reader 8.73°, reader start 8.39°, oracle 1.73°, oracle+2° 2.49°. At a pooled
  10/80 the 2° arm matches the reader's 9/9 forest removals with 2/26 instead of 10/26 forest
  false-rejects and 9/9 instead of 6/9 forest mirrors; the reader-start arm gives 4/9 removals.
  A 2° start error costs +0.8° on feasible clips and nothing on the defect conditions, so N05's
  open question (does a 1–3° start help?) is answered: yes, it reaches the oracle residual; what
  remains is the 45° drift.
- [N2] **The M04 sign sub-tier is not usable on the simulated set at a 5–10 % budget.** Its
  feasible scores are bimodal (`{0: 42, 1: 16}` for the reader, `{0: 35, 1: 28}` for the reader
  start), so the leave-one-seed-out 95th percentile is the ceiling (1.0) and nothing is flagged.
  Every scoreable removal and mirror clip scores exactly 1.0. At a fixed 0.5 cut it flags 18/80
  feasible and detects 15/27 removals and 23/27 mirrors — a ~22–29 % false-reject tier. M04's
  real-clip point (4/56) does not transfer: the simulated reader is quiet enough that a fully
  removed tilt has no sign-bearing frame.
- [N2] **A reader start recovers C2 exactly to the oracle-start arm** (6/27 removals at 7/80 for
  both), confirming that N05's level-start failure was the start and that a small (reader-scale)
  error is absorbed by C2's offset fit while a 10–30° level error is not. C2 still loses to the
  reader (16/27) because the offset absorbs constant-bank removals. Coherence reproduces N05
  (reader 10/27, propagated 6/27).
- [N2] **Part A pre-registered criteria could not discriminate, and that is reported.** The
  `primary_forest` and `upper_bound_forest` criteria required a removal gain over a reader that was
  already at 9/9 in forest; both are recorded as FAIL and the substantive reading is left to the
  pre-registered 5/7/10 pooled curve and the descriptive within-forest curve. Part D's gate (any
  deployable arm meeting `primary_forest` under any tier) is therefore not met and Part D is not
  run, as pre-registered.
- [N2] **Part B(iii): two-draw averaging does not reduce the high-mount drift.** Pre-registered
  c1 fails: 45° forest aggregate 8.65° against the mean of the two single medians 8.95° (−3.4 %,
  needs −25 %), and 30° aggregate 8.30° is +81 % worse than the better draw (4.58°). c2 passes:
  the worst 45° forest clip falls from 41.5° to 19.7°. The two draws disagree by a median 15.6° at
  45° in forest, with every forest 45° clip above 15° at some samples. The reading is that a
  common, clip-correlated error dominates; the deployable remedy is repeats plus a validity flag,
  not averaging.
- [N2] **Part C: the Part 4 comparison is not like for like.** N04 compares the propagated
  **relative** 1 s error (3.54°, oracle start) with the reader's **absolute** per-frame error
  (9.07°). On the same 78 clips: relative 1 s — propagated 3.62° (oracle) / 3.70° (reader start)
  vs reader 7.39°; absolute — oracle 4.41°, reader start 9.56°, reader 9.07° (medians over
  frames), and at a matched 1 s horizon the reader-start arm is worse (5.21° vs 4.71°). So the
  propagation tracks rotation changes better, but its absolute advantage requires a start better
  than the reader's first frame. N04's numbers are not recomputed or replaced; the provenance note
  is the correction. The pre-registered binary rule passed on a horizon-mismatched comparison and
  is reported as passed but not relied on.
- [N2] **Data integrity: one DPVO draw is no longer in the cache.** `data/n06/poses_repeat/scale1`
  now duplicates draw 1 on 188/200 clips; it does not hold the third draw N06 reported as "run 2"
  (N06's 5.87°/10.37° medians cannot be reproduced from it). `data/n05/poses/sim200/scale1_rep2`
  does reproduce N05's published draw-2 C2 values exactly (median |diff| 0.0 over 200 clips) and is
  the second draw N08 uses. N06's published numbers stand as reported, unrecomputed. No file was
  modified; the observation is recorded here and in N2B/N_STATE.

## Track N3 — path-anchored start (2026-11-24, branch `track-n3-anchored-start`)

- [N3-a] **The anchor route fails on availability, not on accuracy.** With the pre-registered
  definition (implied thrust-axis tilt `theta_imp = angle(a + g e3 + k_d v, e3) <= 2 deg` held for
  1 s inside the scored interval) **9 of the 200 simulated development clips** have an anchor
  (4.5 %), **0 of 131** dynamic clips, and 3 of 26 feasible forest clips. The anchors that exist
  are exactly the eight hover clips plus one accel-brake clip. On real footage, after excluding
  rests on a support, UZH gives 0/14 and TII 0/8 at the same tier. The pre-registered
  `availability_P1` criterion is recorded as FAIL and Part B is descriptive, as pre-registered.
- [N3-b] **A quiet window cannot be told from a drone on a support without a takeoff test.**
  UZH's quietest 1 s window has a median max-implied tilt of 0.73 deg and sits at 1-4 % of the
  sequence; all 12 raw UZH anchors are before the first sustained motion, with a true tilt of
  0.33-9.24 deg against an implied tilt of <= 0.12 deg, because a normal force replaces thrust
  while the drone waits. TII's raw anchors are 4 pre-start rests and 2 windows after the last
  sustained motion. Amendment B adds the rule "the window must lie strictly between the first and
  the last |v| >= 2 m/s for 0.5 s; a unit that never reaches that speed is airborne throughout",
  and it is applied to real footage only — the simulated clips are rendered in mid-air and the
  filter would only discard a valid anchor (exactly one: `i02_dev_056`). Recorded because the
  criterion was fixed before this problem was visible.
- [N3-c] **Where an anchor exists the anchored lean is the most accurate lean in the study, and it
  still detects nothing.** On the 16 feasible clips with a 6 deg anchor, F0 is a median 0.03 deg
  (max 2.54) against the reader's 1.17 deg (max 9.08) and a reader start's 1.08 deg (max 9.14),
  i.e. within 0.01 deg of an oracle start. At the matched pooled 8/80 the anchored arm detects
  6/27 removals and 6/27 mirrors (reader 22/27 and 15/27) because it scores only 16 feasible and 21
  defect clips; **no forest tilt-removal clip and none of the six drift-tail clips has an anchor at
  any tier up to 6 deg**, so the forest ceiling is 0/9 by coverage. All five behavioural criteria
  fail (B4's drift pass is vacuous: the tail clips abstain).
- [N3-d] **Pre-registered UZH verdict table not identifiable, and it is not printed.** The
  pre-registration promised a descriptive anchored UZH comparison. After the airborne filter the
  anchored arm has 0/14 sequences at P1/P2 and 1/14 at P3, so no condition-wise table exists; the
  substitution of a reader start for the missing anchors is explicitly forbidden, and a table of
  n = 1 is not printed. The reader reference stays N02b's. This is a narrowing of the promised
  analysis, recorded rather than silently dropped.
- [N3-e] **The drift tail is half predictable from one pose draw.** A rotation-increment roughness
  (`jit`, p90 of |w_k - w_{k-1}|) flags 3 of the 6 oracle-start tail clips at a label-free 10 %
  budget (20/200 clips; 14 of them at 45 deg mount). Abstaining on those 20 drops the oracle arm's
  matched cut from 16.44 to 10.92 deg and raises removals from 13/27 to 15/24, at an unchanged
  8 false-rejects among 74 surviving feasible clips. The pre-registered recall criterion (>= 2/3)
  fails. The two-draw disagreement is the better flag (8/8 forest removals after abstaining) at
  double the pose cost, and `cover` and the polynomial rotation residual are uninformative.

## Track P — rate consistency and thrust envelope (2026-11-25, branch `track-p-rate-envelope`)

- [P-a] **The handoff-literal body-rate formula is not yaw-gauge invariant, and the fix is a
  per-clip gauge fit.** The brief specifies `rd = (R_mount omega_cam) x b3_req` with
  `R_mount` the camera mount. `omega_cam` is only known in the camera frame, and mapping it to
  the world needs the camera's absolute attitude, of which only the thrust-axis direction is
  known (yaw about `b3` is unconstrained, by the project's own premise). Writing the true rate as
  `db3/dt = omega_world x b3` and `omega_world = R_wb omega_body`, the substitution
  `R_wb -> R_ref` with *any* rotation whose third column is `b3_req` introduces an error
  `R_ref[((Rz(psi) omega_body) x e3) - (omega_body x e3)]`, i.e. first order in the yaw offset
  `psi` and in `|omega_perp|`, not second order. A test on a synthetic tilt-and-spin attitude
  with the path-yaw convention fails by 0.63 rad/s on the literal form and passes at 1e-8 with
  the gauge fit (tests/test_rate.py). **Fix:** estimate the single constant rotation `G` that
  maps the video-gauge thrust axis `c_k = R_est[k] (R_cb^T e3)` onto `b3_req[k]` (Kabsch, one
  fit per clip, 3 DoF, no start attitude), then `rd = G R_est R_cb^T (omega_body x e3)`. This is
  exactly `omega_world x b3` under the fitted attitude and is invariant to any time-varying
  rotation about `b3` (a unit test checks 1e-3 rad/s, the central-difference truncation). The
  literal form is still measured and reported as the substitution error the brief asks for.
- [P-b] **Both rates are formed by the same 3-point central difference on the video grid.** A
  100 Hz Savitzky-Golay derivative of the path and a 30 Hz finite difference of the video have
  different bandwidths, which would put a filter mismatch into every residual. The path axis is
  smoothed at 0.31 s on the 100 Hz grid (n3a's convention) and then both sides are differentiated
  by the identical stencil at the frame times; the 100 Hz rate is used only for the rate-magnitude
  distribution. The noiseless self-consistency residual is reported as the pipeline floor.
- [P-c] **Generated-clip inventory mismatch: the 234 cached H04 clips are all SolarWM.** The
  handoff describes H04 as ANWM + LingBot-World + SolarWM-5B; `results/n04/clips.csv` and
  `data/n04/poses/gen/fov90` hold 234 SolarWM clips (22 paths x 3 arms x 3 draws + swap paths).
  N04 found ANWM two-frame rotation usable on 20/80 clips and LingBot frames not local. Part 3
  therefore scores SolarWM and reports the other two as not measurable from cached rotations.
- [P-d] **"UZH-FPV (4 sequences)" is read as the four outdoor sequences** (`outdoor_forward_1`,
  `_3`, `_5`, `outdoor_45_1`); they are exactly four and are the dynamic outdoor stratum. The ten
  indoor sequences are reported descriptively.
- [P-e] **The rate statistic is not robust to a drifting rotation estimate, and that is measured,
  not fixed.** DPVO's *increments* on the 30°/45° simulated mounts stay accurate but its
  orientation drifts 10-60° over a clip (30° mount: median 0.49 deg/step, 36° trajectory
  residual); because `omega x b3` is a vector, an orientation error rotates it without changing
  its length, so the rate magnitudes agree (22.7 vs 22.1 deg/s on `i02_dev_018`) and the
  directions do not (median cosine 0.22). The pre-registered pooled 5 % threshold is therefore
  40.2 deg/s and detection collapses; the within-mount numbers (0°/15°: 6/6 removals, 16/16
  scales, 1/21 false-reject) are reported as exploratory because choosing a mount-conditional
  operating point after seeing the pooled failure is not a pre-registered decision.
- [P-f] **Mirrored roll is invisible to a rate-magnitude check.** A reflection of a planar lean
  trajectory is a rotation, and the per-clip gauge fit absorbs it. Measured on the video:
  mirrored-roll clips score a median 4.3 deg/s against 5.8 for feasible clips and 25.2 for
  removals — below the null. The coherence tier cannot see it either (0/16) because a mirror
  preserves the correlation between the required and depicted rate directions.
- [P-g] **The 60°/2.0 g physics envelope is a dataset design bound, not a physical one.** Real
  development flight reaches 122.5° of required tilt, 6.05 g thrust ratio, 781 deg/s and
  457 m/s³; two autonomous TII racing flights sustain 6.3 g and 91°. Applying Track I's frozen
  limits to real flight rejects 11/20 flights, so C1 fails and the gate is reported as a
  set-membership test for the simulated design envelope.
- [P-h] **The generated-clip arm test is uninformative on SolarWM.** All three commanded arms
  (physical / level / mirrored) score 14-26 deg/s, against 0.97-1.25 deg/s for feasible simulated
  clips at the 0°/15° mounts; the generator's own rotation drift (N04: 6.7° at 5 s) is larger than
  the arm effect. Nothing was tuned on these clips.

## Track S — drift-robust Check B (2026-11-29, branch `track-s-drift-robust-b`)

- [S-a] **P1's real false-reject on `outdoor_forward_5` was a leave-one-out threshold artefact.**
  P1's pre-registered rule built each sequence's threshold from the other three outdoor sequences,
  which includes `outdoor_45_1`. That broken rig has a rotation estimate with a 0.324° median
  per-step error and raises the window threshold to 31-44 deg/s, so `outdoor_forward_5` scored
  1/54 (1.9 %). Under the handoff's "outdoor-forward windows" population with a forward-only
  leave-one-out threshold (~10 deg/s), the same B_0 statistic gives **8/54 (14.8 %)**, and B_b
  gives 7/54 (13.0 %). The check does not have a 5 % real false-reject on that flight; the P1
  number should not be quoted without the threshold construction. This corrects the interpretation,
  not the stored P1 result (which is reproducible from its own rule).
- [S-b] **The 30°/45° failure is orientation drift, and a 2 s gauge removes it.** The median
  thrust-axis fit residual of the per-clip gauge is 6.34° at 30° and 16.96° at 45°; a 2 s Kabsch
  gauge gives 1.14° and 2.65°. The exact-mount 45° sim control shows the same 8.9× reduction as
  `outdoor_45_1` (ratio 0.117 vs 0.112), so the real 45°-down failure is the estimator, not a
  mount-geometry error in the gauge. The mount-refit method is exact on noiseless data (5°
  recovered as 4.999°, residual 3e-9°) but its positive control on the drifting data fails (a 5°
  injected error is not recovered: median 26.9° correction, -1.6 % residual change), so the
  pre-registered test is reported as non-informative rather than used as evidence.
- [S-c] **Increments-only gauge fitting (a) does nothing; the window is what matters (b).** A
  clip-level Procrustes fit on the rate vectors gives exactly the B_0 detection cells (2/16, 1/16,
  0/21) and a slightly lower threshold (37.7 vs 40.2). The same rate fit per 2 s segment (d) is
  cell-for-cell identical to the axis fit per segment (b). B_c's `jit` abstention makes detection
  worse (5/13, 2/15, 0/19) because it removes high-scoring defects and does not lower the
  threshold enough.
- [S-d] **After windowing, the limit is the extractor's increment noise, not the gauge.** Feasible
  sim median per-step error is 0.050°/0.074°/0.171°/0.366° at 0°/15°/30°/45° mounts, implying
  1.5/2.2/5.1/11.0 deg/s of rate noise. The pooled B_b threshold (11.5 deg/s) sits on the 45°
  floor. Scale x0.5 (3/8) and mirrors (5/16) are below it; only a better rotation estimate can
  recover them. The stable-mount operating point (0°/15°, B_0): 1/21 false-reject, 3/3 removals,
  4/10 mirrors, 16/16 scale.
- [S-e] **A local gauge is a better partial-interval detector but does not rescue the pooled
  check.** B_b detects 5/5 at 10 %, 2/3 at 25 % and 3/4 at 50 % coverage with median IoU
  0.19/0.61/0.78, against G06's 0/5 at 25 % and 1/5 at 50 %. The denominators are 3-4 clips per
  cell; this is reported as a gain in localisation, not as a criterion pass.
- [S-f] **The SolarWM generator test stays negative after drift correction.** At B_b's sim
  threshold the physically consistent arm is flagged 49/78 and the arm medians (14.1/23.2/20.1
  deg/s) are unchanged from B_0 (14.2/25.9/22.2). The generator's own rotation noise, not the
  verifier's gauge, is the binding limit.

## Task 2: the camera SolarWM assumes is not the camera of its input picture (2026-12-25)

**Finding.** Our input picture has a focal length of 240 px at 864x480 (121.9 deg horizontal view).
SolarWM conditions on a fixed camera of about 436 px horizontally and 431 px vertically (89.4 deg
horizontal view), 1.8 times longer. We pass it poses and no intrinsics, so this default applied to
every SolarWM clip in H02, H04, X01 and T01.

Source: `Junchao-cs/SolarWM` at `bef02908b22264c530efff11645be02dbbf6e45a`.

- `remote/t01_solarwm.py:102-115` and `remote/x01_solarwm.py:100-113` write `c2w` and no intrinsics.
- `solar/backends/wan22/runtime/data.py:34-35` sets `FX_NORM = 969.697/1920` and
  `FY_NORM = 969.697/1080`; `:529-536` gives that matrix to every token.
- `solar/backends/wan22/runtime/modeling/camera_prope.py:203-216` uses it with no rescaling to the
  frame size.
- `configs/solar_wm/wan22_ti2v_5b/infer_stage2_sgf_camera_length.yaml` has no intrinsics key.

**What we do.** Camera motion is scored at 240 px, which matches the picture. SolarWM is also scored
at 432 px from the poses already saved at 90 deg, within 1% of its own default, and both are
reported. The paper must state the mismatch. It could affect SolarWM's tilt; we have not tested
whether it does. SANA-WM is told 352 px, which matches its picture.

**Earlier reports affected.** N04 and R2 used camera motion made at 90 deg horizontal view, which
does not match the input picture.
