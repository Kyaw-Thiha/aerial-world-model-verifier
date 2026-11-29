# Q1 — Start-attitude audit: what the sets actually start from

Track Q, Part A, 2026-11-29. Branch `track-q-start-power` from `track-x-final-pipeline`
(`42a0b9e`). Pre-registration `configs/q_start_power_prereg.yaml` (sha256
`cd105f0f…`, committed at `58b1b9f` before any number here). Code
`experiments/q1_start_audit.py`; results `results/q/q1/` (`summary.json`, `tables.md`). CPU
only, USD 0.00.

## Decision

None of the existing generated-clip sets starts from hover: **0 of 22 H04 paths and 0 of 234
H04 clips, and 1 of 26 X01 cells per camera model** satisfy the pre-registered hover test,
because every designed path begins at the cruise speed 2.8 m/s and therefore carries a 4.81 deg
drag pitch at frame 0 — the 2026-11-28 hover-start protocol's physical premise is not met by
the sets that exist. The protocol's *purpose* (a start attitude that is known without a reader)
is still met for generated clips, because the start attitude there is the conditioning
c2w — an input, not a measurement — but it is known to be 4.81 deg, not vertical, so the
tolerated start error has to cover that number rather than 0 deg.

## Question

For H04's 234 clips and the X01 25-path set: how was the conditioning frame and the start
attitude set, does the commanded path start from hover, and what start attitude did each earlier
analysis assume (and did any use an oracle start without saying so)?

## Setup

**Hover test (pre-registered).** A path starts from hover when at every sample of its first
0.5 s

```
tilt_equiv(t) = atan( (|a_xy(t)| + k_d |v_xy(t)|) / g )  <= 2.0 deg,   k_d = 0.295 /s
```

Only horizontal acceleration and horizontal velocity enter, because a vertical acceleration
changes the thrust magnitude and not the thrust direction. A secondary, literal reading
(`|thrust|/g` within 0.10 of 1) is reported beside it. The 2 deg bar is the smallest start error
Part B injects and sits below the 6-10 deg smallest violation the check is expected to see.

**Populations and sources.**

| population | clips | commanded / measured path | rotations |
| --- | --- | --- | --- |
| H04 SolarWM | 234 (22 paths x 3 arms x 3 draws + 36 swaps + 2 probes) | `experiments/h04_paths.py`, regenerated deterministically (22 x 81 frames) | reader only |
| X01 common set | 26 cells per model (25 paths + 1 swap) | `results/x01/paths.npz` | reader only |
| X01 ANWM | same 26 cells | same arrays, 1 s action grid | none usable (N04: 20/80 clips) |
| UZH outdoor | 4 sequences (3 forward, 45-down) | `data/uzh/<seq>/truth.npz` (500 Hz) | cached DPVO (N01) |
| TII dev | 6 flights | `data/raw/tii/**/mocap_*.csv` (274.7 Hz) | none usable (N01) |

## Results

### 1. How the conditioning frame and the start attitude are set

| population | conditioning image | start attitude supplied | category |
| --- | --- | --- | --- |
| X01 SolarWM / SANA-WM / LingBot | one **static** still (an ANWM release frame or a Track I render's first frame), edge-padded to the model's size | commanded c2w per frame, `R_cw = body_rotation(yaw, roll, pitch) @ R_bc`; **frame 0 carries a 4.81 deg pitch** | `level_image` + truth pose |
| X01 ANWM | 16 **real AirVLN** context frames of released trajectory 3KA7 at `start_time = 39`, plus its own projected feature targets | released trajectory's pose; camera roll/pitch are identically 0 in that trajectory and its speed at step 39 is 0.0 m/s | `real_frame_with_log` |
| X01 real paths (of1, of3) | the same static still — not the real flight's frame | the **real** UZH window's attitude at its first frame: 22.30 deg (of1), 13.56 deg (of3) of required tilt | `level_image` + real pose |
| H04 | 6 first frames (3 ANWM release, 3 Track I renders), path i uses F(1 + i mod 6) | commanded c2w per arm: A flatness, B level, C mirrored roll; frame 0 is 4.81 deg (A, C) or 0 deg (B) | `level_image` + truth pose |
| real UZH flights | real first frame | truth log (or the reader, in G06/G07) | `real_frame_with_log` |
| real TII flights | real first frame | truth log (mocap) | `real_frame_with_log` |

Two consequences follow directly. First, for generated clips the start attitude is **exact by
construction** — it is the conditioning input — but it is not vertical, so a start-error budget
for this protocol must be read as "how much does a wrong conditioning pose hurt", not "how wrong
is vertical". Second, the ANWM clips are the only ones whose *image* content is real, and their
context is a stationary, zero-roll segment of a released trajectory: a generator trained on
data whose roll is identically zero cannot be expected to depict commanded roll, which is a
plausible mechanism for H01's null roll response rather than a separate bug.

### 2. Does the commanded path start from hover? No.

| population | satisfying hover | notes |
| --- | --- | --- |
| H04 paths | **0/22** | every designed path starts at 2.8 m/s: `tilt_equiv` = 4.81 deg at frame 0 and over the first 0.5 s |
| H04 clips | **0/234** | same, all three arms (arm B is level by construction but is the *wrong* attitude arm) |
| X01 SolarWM | **1/26** (`hover_00`) | all others 4.81 deg; real paths 13.6-29.4 deg |
| X01 SANA-WM | **1/26** (same) | same arrays |
| X01 LingBot | **1/26** (same) | same arrays |
| X01 ANWM | **2/26** (`hover_00`, `real_uzh_of3`) | ANWM's real window of3 is scaled by 4.5/step cap and ends up nearly stationary |
| UZH outdoor recordings | **3/4** start at rest | of1 0.42, of3 0.24, 45-down 0.51 deg; of5 is already accelerating (8.85 deg within 0.5 s) |
| TII dev flights | **5/6** start at rest | 16p starts at 12.8 deg and reaches 69.2 deg within 0.5 s |

The 4.81 deg is exactly `atan(k_d V0 / g)` with `V0 = 2.8 m/s`: the paths' speed profile is
`V0 (1 + 0.35 sin(2 pi x / span) e(t))` and both the modulation and the active-window envelope
are zero before `t0`, so the *speed* is V0 from t = 0 while the *attitude activity* is zero until
`t0`. **The path design starts in cruise, not in hover.** The fix is a design change, not a
measurement: hold the aircraft at rest for about 0.5 s before `t0` (equivalently start the speed
ramp with the attitude envelope). That is a regeneration of the common set and its readers —
76 clips at the measured 0.08-0.10 USD per clip plus reader passes, about 8 USD — which this
CPU-only track does not spend.

### 3. What start did each earlier analysis assume?

| analysis | start | stated? | what it means for its numbers |
| --- | --- | --- | --- |
| G06 / G07 verdicts | per-frame reader (absolute attitude), no propagation | yes | no start error by construction; inherits the reader's scene bias (N02) |
| N02 Part 1 arms | oracle, reader-first-frame, first-1 s, Huber | yes (table headed "oracle") | the oracle column is a diagnostic and is used as the lower bound |
| N02b (UZH v3 edits) | reader first-frame lean, propagated | yes | the start error is the reader's, 8.2 deg on outdoor UZH |
| N05 (200 dev clips) | level body, `u_cam(0) = R_cb^T e3` | yes ("no truth attitude and no reader") | the start is wrong by the clip's actual initial tilt (10-30 deg on dynamic manoeuvres) |
| N3B | 6 deg path anchor where one exists, else abstain | yes | residual 0.03 deg on 16 feasible clips; coverage is the cost |
| N04 / H04 propagated arm | true commanded c2w at frame 0 | yes, in Setup and in the caveats | measures relative-rotation fidelity only |
| X01 tilt gain | none — reader absolute lean, free per-axis intercept | yes | the statistic has no start input at all; a start offset is absorbed exactly |
| X01 real-path cells | the real window's own attitude (22.3 / 13.6 deg) | implicitly, in `real_path` | those cells' conditioning pose is not a hover |

**The oracle-start flag.** The handoff names "N2 Part 4" as an oracle start used without
saying so. The current N04 report labels it in three places (Setup, the start-attitude
paragraph, and the "No absolute attitude" caveat), and `docs/N_STATE.md` records that labelling
as a *later clarification* ("N04 clarification (done)"), so the flag was real when written and
has since been fixed in the text; **no unlabelled oracle start remains in N02, N02b, N03, N04,
N05, H04 or X1** on inspection of the reports and the scripts that produced them. Two places
carry an oracle-derived number next to a headline without pricing the start's deployment error:
N05's decision sentence (2.02 deg with an oracle start) and H04's S3 criterion ("oracle
best-of-3"). Both name the oracle; neither is a verdict. Recorded in `docs/decisions.md` as a
clarification, not a correction.

### 4. ANWM's context is a level hover — measured, not assumed

From the one released trajectory present locally
(`3KA7IJSNXE3LKLTL2ARA5RQP4ACBP0_processed/traj_data.pkl`): `roll` and `pitch` are identically
0.0 rad over all 269 steps, and the speed at `start_time = 39` is 0.0 m/s (steps 34-46 are all
stationary). So ANWM is conditioned on a **level, stationary** real segment, and its first
commanded action is a 2.8 m step, i.e. an instantaneous 2.8 m/s from rest. That combination —
a training corpus with no roll and a first action that jumps — is worth reporting beside its
null roll response (H01); it is a hypothesis about the data, not a measurement of the model.

## What it supports

1. **The hover-start protocol, as written on 2026-11-28, is not satisfied by any set in the
   repo.** Any report that says "the paths start from hover" must be read as a design intention,
   not a measured property, until the paths are regenerated with a rest segment.
2. **For generated clips the start is nevertheless known exactly** — it is the conditioning
   c2w. That is a stronger guarantee than the hover protocol gives (no measurement at all), and
   it is what Part B's injected-error grid should be calibrated against: the *existing* protocol
   error is 4.81 deg for every camera-model path and 0 deg only for `hover_00`.
3. **The real-flight populations are the ones that do start from hover** (3/4 UZH recordings,
   5/6 TII flights), so the hover assumption is measurable where it matters.

## What it does not show

* Nothing about how accurately any generator renders its conditioning pose at frame 0. That is
  the quantity the video would have to be read for, and it is not measured here.
* No verdict or detection number; this part reads path arrays and truth, not video.
* Only one of ANWM's five released trajectories is local, so the "no roll in the corpus" claim
  rests on one trajectory (the one X01's S1 cells use). The other four were not read.

## Caveats

* The hover test is on the *commanded* path for generated clips and on the *measured* path for
  real flights; the two are not the same quantity (one is a design, the other a flight).
* ANWM is on a 1 s grid, so "the first 0.5 s" is one sample for it; its frame-0 tilt is undefined
  in the per-step estimator (`nan`), which is a property of the second-difference estimator, not
  a missing value to be filled.
* `results/h04/paths/paths.npz` is not in this branch; the H04 path table was regenerated with
  `experiments/h04_paths.py` (deterministic, same code and constants). The regenerated frame-0
  tilt (4.81 deg) is consistent with H04's own text ("the 4.8 deg drag pitch at 2.8 m/s"), which
  is the check that the regeneration matches the campaign's paths.
* Source mismatch recorded in `docs/decisions.md`: `configs/x_final_frozen.yaml` describes the
  dev population as "100 feasible, 100 defect (27/27/33/13/20)", whose defect counts already sum
  to 120; the manifest and N05 have **80 feasible and 120 defect**. The frozen file is
  immutable; the mismatch is logged and the manifest is used everywhere in this track.

## Provenance

* Run directory `results/q/q1/` (`summary.json`, `tables.md`), script
  `experiments/q1_start_audit.py`, commit `HEAD` of `track-q-start-power` at the time of the run.
* Inputs read only: `results/n04/clips.csv`, `results/x01/paths.npz`,
  `results/x01/paths_summary.json`, `data/x01/` (not needed), `data/uzh/*/truth.npz`,
  `data/raw/tii/**/mocap_*.csv`, `data/raw/anwm_full/3KA7…/traj_data.pkl`.
* No held-out clip, no held-out flight, no GPU, USD 0.00.
