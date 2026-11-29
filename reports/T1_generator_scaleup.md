# T1 — A hover-start path set with enough clusters for real intervals, and what the three generators actually delivered

**Decision.** The hover-start path set works and is large enough: 50 designed paths give **43
(SolarWM-5B), 43 (SANA-WM) and nominally 45 (ANWM) independent in-envelope testable path
clusters**, against X01's 8-9, with 25 of them at a requested peak lean of at least 15 deg, at
**25.11 USD of the 35 USD ceiling**. Two of the three generators delivered usable clips —
SolarWM 105/105 and SANA-WM 55/55, both decodable, 81 frames, correct conditioning. **ANWM
delivered 110/110 clips that are entirely black**, and the same defect is present in X01's ANWM
clips on `awmv-x-results`, so **ANWM is reported as not usable and X01's ANWM column is not
evidence about the generator**; the one-attempt LingBot-World replacement (HunyuanWorld-Voyager)
produced no clip and stopped on its own build, which is logged rather than retried.

Report `reports/T1_generator_scaleup.md`. Pre-registration `configs/t01_prereg.yaml`
(committed `2d88e2b`, before any clip existed). Path set `results/t01/paths_summary.json`. Clip
manifest `results/t/manifest.csv`, cost table `results/t/cost_table.md`, billing snapshot
`results/t/billing.json`. Branch `track-t-generator-scaleup`, worktree `~/Documents/Projects/awmv-t`.

## Question

X01 put three generators on one 25-path set and measured 8-9 testable in-envelope paths per
generator: fewer than the 10 clusters a path-clustered interval needs, and descriptive only. Its
paths also began at the cruise speed, so frame 0 carried the pitch the acceleration phase demands
and the start attitude was not the mount rotation applied to vertical. Can one hover-start path
set give >= 40 testable clusters per generator, on the same three generators, with the same
harness, at a measured cost?

## Setup

### The hover-start protocol (pre-registered, and where it came from)

A designed path counts as hover-start when, over its first 0.5 s, max speed <= 0.20 m/s, max
horizontal acceleration <= 0.20 m/s² and max required lean <= 1.0 deg. Track Q published no
thresholds — there is **no `track-q` branch on the remote** (the local `track-q-start-power` is a
stale copy of `track-x-final-pipeline` with no Q files) — so the three numbers are derived from
the physics in the pre-registration: 0.20 m/s² is 1.17 deg of required lean, small against the
3.65 deg airframe-model floor (K02) and the 6-10 deg per-clip detectability floor, and 0.20 m/s
carries k_d v = 0.06 m/s². Every designed path passes all three on its model's own frame grid
(`hover.pass` in `results/t01/paths_summary.json`); the real UZH windows keep the truth-log start
and their rows say so.

The profile puts the same sin² envelope on speed and bank:

```
v(t)      = V0 sin^2(pi s)                  s = (t - 0.6) / (T - 0.6)
bank(t)   = peak w(s) sin^2(pi s)           w = the family's lobe shape, normalised to max 1
heading   = -(g / v) tan(bank)              coordinated turn
```

Because speed and bank vanish together, the heading rate `g tan(bank)/v` stays finite at the clip
ends (it tends to `g·peak/V0`), so the camera does not spin while the aircraft is at rest, and the
peak bank coincides with the peak speed, where the required lateral acceleration is exactly
`g tan(peak)`. The design tilt rate is taken over samples at >= 0.2 m/s, because the yaw frame is
`atan2` of the velocity and is ill-conditioned below that floor (without the floor the label read
100-1700 deg/s from yaw noise alone).

### The path set

50 paths on each model's native grid (camera models: 81 frames at 16 fps, 5.06 s; ANWM: 17 steps
at 1 s), plus 5 scene swaps (one seed each) and 2 real UZH windows:

| family | requested peaks (deg) | paths |
| --- | --- | --- |
| banked arc | 10, 12, 14, 16, 18, 20, 22, 24, 26, 28 | 10 |
| mirrored arc | 10, 15, 20, 25 | 4 |
| two-lobe S | 6, 8, 12, 16, 20, 24 | 6 |
| three-lobe slalom | 6, 8, 12, 16, 20, 24 | 6 |
| figure eight | 10, 15, 20, 25 | 4 |
| accelerate-brake (pitch) | 8, 10, 12, 15, 18, 20 | 6 |
| bank plus climb | 10, 15, 20, 25 | 4 |
| hover, cruise (controls) | - | 2 |
| vertical probes (0.2 / 0.4 g, descriptive) | - | 4 |
| out-of-design-envelope arcs (descriptive) | 35, 42 | 2 |
| real UZH outdoor windows (truth-log start) | - | 2 |

Measured on the design grid (`results/t01/paths_summary.json`, `data/t01/manifest.json`):
**48 of 50** paths inside X01's Stage-1 design envelope (30 deg tilt, 1.8 thrust ratio, 200 deg/s)
— the two 35/42 deg arcs are the descriptive controls, inside Track P's real-flight data envelope
(122.5 deg / 6.05 g / 781 deg/s, recorded per path as `p2_envelope_ok`) — 50 of 50 hover-start
passes, and for the camera models **43 testable paths** (in envelope, not a pure vertical probe,
peak required lean >= 3 deg) spanning 8.0-28.2 deg, of which **25 request >= 15 deg** (26 achieve
it). ANWM cannot express the whole ladder on its 1 s action grid: 17 of 50 paths miss their
requested peak and are flagged `expressible: false` with the achieved peak reported, exactly as
in X01; 45 of its paths are still testable.

### Generation design and spend

The X01 apps, copied with their input directory, output prefix and app name changed and nothing
else (`remote/t01_solarwm.py`, `remote/t01_sana.py`, `remote/t01_anwm.py`), so a T01 clip is
generated by the same code path as an X01 clip. Seeds: SolarWM two (42 on all 55 samples, 43 on
the 50 S1 paths), SANA-WM one, ANWM two. One deliberate cut was pre-registered: SANA-WM's second
seed, because its measured cost per clip is 2.4-3.1x the others and the path is the cluster; the
pre-registration restores it only if the first shard measures <= 0.12 USD per clip. It measured
**0.123 USD per clip**, so the cut stands.

Cost per delivered clip from `modal billing report` (authoritative), with the wall-time estimate
in parentheses: SolarWM **0.044 USD** (0.054 from X01), SANA-WM **0.123** (0.167), ANWM **0.076**
(0.070). Caches: GeoCalib reader 270 clips, DPVO 270 clips.

## Results

### 1. Delivered clips (pre-registered criterion T1a)

| generator | requested | delivered | decodable, correct frame count | usable pixels | USD | USD/clip |
| --- | --- | --- | --- | --- | --- | --- |
| SolarWM-5B (seeds 42, 43) | 105 | 105 | 105/105 | 105/105 | 4.60 | 0.044 |
| SANA-WM (seed 42) | 55 | 55 | 55/55 | 55/55 | 6.76 | 0.123 |
| ANWM (seeds 0, 1) | 110 | 110 | 110/110 | **0/110** | 8.39 | 0.076 |

Every SolarWM and SANA clip decodes to 81 frames at 16 fps in the model's native geometry
(864x480 and 1280x704), carries a recorded mp4 sha256, first-frame sha256, the conditioning frame
id and the start-attitude rule that applies to it (hover for designed paths, truth log for the
real windows), and its first-frame mean colour sits within a few units of the conditioning
frame's (S1 conditioning 124.7/143.6/159.3; SolarWM first frames 114.7/128.5/143.9, SANA
115.0/129.6/144.6, per-channel spread <= 4.8 across clips) — so the conditioning reached the model and the clip
started from it. SolarWM's release does not emit per-clip wall seconds, so its cost is the
app-level billing divided by 105 clips; this makes T1d (every clip with its own wall time)
**partially met**, and it is recorded that way rather than estimated.

### 2. Cluster counts — the point of the exercise (T1b, T1c)

| generator | testable paths with a clip | testable paths in the set | with two seeds | requested peak >= 15 deg | achieved peak >= 15 deg | families |
| --- | --- | --- | --- | --- | --- | --- |
| SolarWM-5B | **43** | 43 | 43 | 25 | 26 | 9 |
| SANA-WM | **43** | 43 | 0 | 25 | 26 | 9 |
| ANWM | 45 (nominal) | 45 | 45 | 27 | 21 | 9 |

X01 had 8-9. The gain slope now has 43 independent path clusters per usable cell, and 25 of them
request at least 15 deg of lean; the slope's leverage over the 8-28 deg range is five times X01's,
which is what turns X01's descriptive cell into something a path-clustered bootstrap can put an
interval on. ANWM's 45 are nominal: its clips are black (below).

### 3. The ANWM defect (a correction to X01, reported not reinterpreted)

ANWM's 110 clips decode, have 16 frames, and every frame is exactly zero: mean pixel 0, per-frame
std 0.0, temporal delta 0.0, in the per-clip manifests and in the PNGs themselves. Three checks
establish that this is not a T01 regression:

1. **X01's ANWM clips are black too — all 26 of them.** `awmv-x-results:/x01/anwm/C/x01_arc_10_S1/frames/05.png`
   is all zeros, and all 26 per-clip manifests under `results/x01/runs/anwm/C/` record
   `frame_std: 0.0` and `temporal_delta: 0.0`. X1 read them with the frozen reader and reported
   gain 0.01 with R² 0.05 — a near-zero slope and near-zero explained variance, which is what a
   black clip gives.
2. **H01's ANWM clips are not black.** On `awmv-h-anwm-results:/clips/`, the same checkpoint
   through the same rollout code (`remote/h01_anwm.py` is byte-identical to `remote/x01_anwm.py`
   in the rollout) gives `frame_std` 0.27-0.33 and temporal deltas of 0.17.
3. **The start state is not the cause, and the conditioning is nearly empty.** Four diagnostic
   clips on the T01 `arc_10` path (`results/t01/anwm/diag/`, 2 trajectories x 2 start times: 3KA7
   at 39 s and 20 s, 30EMX at 39 s and 20 s) are all black. H01's clip on the *same* trajectory
   and the *same* start time (3KA7, 39 s) has a context prior-coverage of 0.618 (min 0.461),
   while every T01 clip has 0.038-0.074 — the X01/T01 spec construction
   (`pose_from_position_yaw` on the commanded positions and yaw) leaves the context window
   almost entirely uncovered, and the rollout degenerates to zeros. That is the defect: the
   generator was conditioned on an empty view. The exact frame/scale mismatch is left
   undiagnosed rather than patched blind.

So the blackness belongs to the X01 path-instantiation/rollout combination (the T01 specs inherit
its `start_traj`/`start_time` and its `pose_from_position_yaw` construction), not to ANWM. The
root cause is **not diagnosed here**, and no ANWM number is claimed from this set. X01's ANWM
column should be read as "the harness fed black frames", not as "ANWM ignores the commanded lean".
This is the largest single finding of the track and it is a correction to a published table.

### 4. The LingBot-World replacement attempt (Part 2, one attempt, no clip)

**Chosen model: HunyuanWorld-Voyager** (Tencent, `tencent/HunyuanWorld-Voyager`, ungated on HF
per its API, Tencent community licence, code pinned in `remote/t01_voyager.py`). It is the one
candidate whose conditioning is a *metric per-frame camera trajectory* — its
`data_engine/create_input.py` renders the conditioning cache from a camera list — which is the
same interface LingBot-World had and the reason the keyboard/action-DSL models (Matrix-Game,
Yume) and the four-GPU HY-WorldPlay were rejected in X01.

What happened, in order, all logged in `results/t01/voyager/smoke*/`:

* the 80.9 GB of weights downloaded in 246 s and the conditioning cache rendered (mask coverage
  median 0.94 on `lat_20`);
* the arc-shaped smoke inputs could **not** be conditioned: Voyager reprojects a single-view
  point cloud, and a T01 coordinated turn yaws 2-3 rad/s, so most frames of a 49-frame turn
  render empty and the release code divides by an empty mask. The smoke inputs were therefore
  rebuilt as the *lateral-acceleration* form of the same ladder (`lat_20`, `lat_10`, `hover_00`:
  same required roll, no yaw rate), which renders at 0.86-1.0 coverage;
* the model then never ran a denoising step in this window: missing `tensorboard`, a
  `huggingface_hub`/`transformers` pin conflict, the checkpoint root resolving to `/root/ckpts`,
  a missing CLIP tokenizer file, then `flash_attn_varlen_func is None` (no prebuilt flash-attn
  wheel for cp311 + torch 2.4 at the release's 2.6.x pin; the 2.7.0.post2 wheel loads but its
  symbols do not match this torch), and finally the Modal package mirror failing `apt-get` on
  every package for the source build.

Spend on the attempt: **1.77 USD** of the 4.00 USD allowance. Per the handoff this is the one
attempt: it is reported as **not produced**, with the failure at the environment, not at the
conditioning interface (which accepted a metric trajectory), and it is not retried.

### 5. Caches for the confirmatory run (no scoring here)

GeoCalib (`1dedb29`, 224 centre crop, f = 112 px) per-frame rows on 270 delivered clips and DPVO
c2w poses (N04's settings, 90 deg horizontal field assumption) on the same 270, both on
`awmv-t-results:/t01/`. No lean, gain or verdict is computed in this track: Track U owns the
confirmatory run, and a T01 clip is a drop-in replacement for an X01 clip in that pipeline
(same apps, same frame grid, same conditioning frames).

## What this supports

* **A hover-start path set with 43 usable clusters per cell**, which is what the generator
  comparison's intervals need; the 8-9 cluster ceiling of X01 is fixed, at a measured
  0.044-0.123 USD per clip.
* **SolarWM and SANA-WM accept the whole hover-start ladder**, including exact-rest starts, and
  deliver every requested clip; the hover-start protocol costs nothing in delivery.
* **ANWM's X01 column is void**: black frames, in X01 and in T01, with the same code and a
  different start state not curing it. Any statement about ANWM from X01's table must be retired
  or re-run.

## What this does not show

* **No verdict, no detection rate, no generator quality claim.** Per-clip Check A scoring, the
  tilt gain and its interval are Track U's confirmatory run over this set; nothing here says
  whether the generators depict the commanded lean.
* **No ANWM evidence at all.** 45 nominal clusters are not 45 clusters.
* **Nothing about the held-out material.** No held-out simulated clip and no held-out real flight
  was read.
* **Nothing about Voyager beyond "it did not run here".** Its conditioning interface accepted the
  metric trajectory; whether its samples are physically consistent is untested.
* **The hover-start assumption's own error is not quantified here.** Track Q owns how wrong the
  start can be; this track shows the designed paths satisfy the threshold by construction.

## Caveats

* **ANWM's blackness is reported, not fixed.** Four start-state variants were tried; the root
  cause is in the X01 spec/rollout construction and is left to a future track rather than guessed
  at here.
* **SolarWM has no per-clip wall time** (the release does not emit it), so its per-clip cost is
  app-level billing divided by clip count; the other two have per-clip seconds.
* **The real UZH paths** (two of the fifty) start from the truth log, not from hover, and are
  labelled as such; `outdoor_forward_5` has no admissible window at this clip length, as in X01.
* **SANA-WM has one seed per path.** Its measured cost (0.123 USD/clip) missed the 0.12
  restoration threshold in the pre-registration by 0.003, so the second seed is not restored; the
  within-path variance is therefore unmeasured for SANA.
* **R2 was not written**: this worktree has no R2 credentials in the environment (`.env` is
  absent; `sync-r2 --check` reports all four R2 names MISSING). The clips live on
  `awmv-t-results:/t01/` with the manifest committed, which is how X01's Stage 1 was stored as
  well.
* **Scene swaps are one seed each** and are descriptive scene controls, not clusters.

## Reproduction

```
cd ~/Documents/Projects/awmv-t
pixi run python experiments/t01_paths.py              # the path set and per-model inputs
bash scripts/t01_run.sh                                # probes, generation, caches, manifest
pixi run modal run remote/t01_collect.py::main         # the volume-side manifest
pixi run modal volume get awmv-t-results t01/manifest/clips.json results/t01/manifest/clips.json
pixi run python experiments/t01_manifest.py            # results/t/manifest.csv + cost_table.md
```

Run artefacts: `results/t01/paths_summary.json` (design), `results/t01/manifest/clips.json` (every
clip's decode, sha256, colour, seconds), `results/t01/depicted/` (GeoCalib rows, 18 shard files),
`results/t/manifest.csv`, `results/t/cost_table.md`, `results/t/billing.json`,
`results/t01/voyager/smoke*/` (the replacement attempt's logs). Codes: this branch, tip as of the
commit that adds this report.
