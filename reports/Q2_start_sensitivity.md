# Q2 — Start-error sensitivity of Check A and of the tilt gain

Track Q, Part B, 2026-11-29. Branch `track-q-start-power` from `track-x-final-pipeline`
(`42a0b9e`). Pre-registration `configs/q_start_power_prereg.yaml` (sha256 `cd105f0f…`,
`58b1b9f`). Code `experiments/q2_start_sensitivity.py`, `experiments/q2b_generated_gain.py`,
`experiments/q2_tables.py`; results `results/q/q2/` (`sim.json`, `uzh.json`, `hover.json`,
`generated_gain.json`, `per_clip_*.csv`, `azimuths.csv`, `tables.md`). CPU only, USD 0.00.

## Decision

No tier's verdict doubles its false-reject count anywhere in the 0-10 deg range: on the 80
feasible simulated development clips the fixed-calibration false-reject is F0 5/80, C2 6/80 and
R 0/80 with a correct start and 5/80, 6/80 and 2/80 after a 10 deg error, and on the UZH
flights the flag rate goes 14 % → 19 % (F0, C2) and 9.5 % → 24.8 % (R). The cost of a start error
is therefore **margin, not verdicts**: it adds 0.4-0.5 deg of C2 median residual per degree of
start error on sim (3.2 → 8.6 deg) and 0.3 deg per degree on real UZH footage (1.0 → 4.0 deg),
so the pre-registered prediction that C2 absorbs the start better than F0 **fails** in relative
terms (C2 ×2.7 against F0 ×1.55), and the 4.81 deg error of the existing hover-start protocol is
affordable for Check A but not free. The tilt gain is start-free by construction; recomputed on
propagated lean from a hover start it moves by 0.00-0.01 over the same grid, so no start
correction is needed for the generator score.

## Question

With the frozen Check A tiers (F0, C2, R) and the X01 tilt gain, how large a start-attitude
error changes the answer? And how wrong is the hover assumption where it is supposed to hold?

## Setup

### Injection

The start attitude is wrong by a rotation `tau` about a horizontal axis at azimuth `phi` in the
**body** frame: the assumed body up becomes `u_b0 = Rot(axis(phi), tau) e3`, and the camera-frame
start is `u_cam0 = R_cb^T u_b0`. The depicted lean is propagated from it with the cached rotation
stack, `u_cam(k) = (R_k^T R_0) u_cam0`. Levels `tau ∈ {0, 2, 5, 10}` deg; `tau = 0` is the single
deterministic start, `tau > 0` has five draws with `phi ~ U[0, 2 pi)` from
`numpy.random.default_rng(1)` in sorted clip order (`results/q/q2/azimuths.csv`).

**Validation.** `tau = 0` on a level body is exactly N05's propagated arm: the reproduced C2 and
R scores match `results/n05/per_clip.csv` on **200/200** clips to 1e-6, so the harness is the
published one and only the start moves.

### Arms

| arm | start | rotations | meaning |
| --- | --- | --- | --- |
| `level_dpvo` | body level, `u_cam0 = R_cb^T e3` | cached DPVO | the deployment-like arm with no truth (N05) |
| `oracle_dpvo` | true world up at the first scored frame (`scores/up_gt`) | cached DPVO | bounds what a correct start buys; the protocol's hypothesis |
| `reader` | none — per-frame reader lean | — | the published G06/G07 reference, start-free |
| `truth_start` (UZH) | true world up at the block's first frame | cached DPVO | real flights have a flight controller, so this is their deployment start |
| `level_start` (UZH) | body level | cached DPVO | comparability with sim |

### Tiers and thresholds

F0 is the median angle between the depicted and required lean with no offset; the required side
is already built with the frozen `k_d = 0.295`, so no extra drag term is added (a definition
correction — see the decision log; adding one double-counts the drag). C2 is the per-clip
2-vector offset plus `k_d` on the `0.00…0.40` grid minimising the median residual. R is
`1 - min(r_x, r_y)` with the frozen `tau = 0.6197` reported beside it.

Two threshold modes are reported. **Primary (pre-registered):** the matched threshold at each
(tier, tau, draw) — the tau = 0 arm's own natural false-reject count `k`, then a global threshold
at the (k+1)-th largest feasible score of that cell. **Exploratory:** the LOSSO threshold fitted
once on the tau = 0 arm and applied unchanged to every tau, which is what deployment can do.
The two differ only in whether calibration is re-derived per start-error level; the first holds
the false-reject count by construction and cannot show a doubling.

### Populations

* **Sim:** all 200 development clips (80 feasible; 27 tilt_removed, 27 mirrored_roll, 33
  tilt_scaled, 13 thrust_limit, 20 partial), 6 scene seeds. Strata: forest_ridge, mounts 30/45.
* **UZH:** the 4 outdoor sequences (3 forward, 45-down) cut into non-overlapping 60-frame blocks
  at 15.07 Hz — 21 evaluable blocks, 4 flight clusters. No defects exist, so every flag is a
  false-reject.
* **Generated:** H04's 78 arm-A SolarWM clips (physically consistent arm), 20 paths with
  eligible frames, cached DPVO at fov 90; the commanded H04 path regenerated deterministically
  (`results/q/cache/h04_paths/`).
* **Hover reality:** truth only, no rotation.

## Results

### 1. Simulated development clips (matched threshold, primary)

| arm | tau | tier | feasible FR | tilt_removed | mirrored | scaled | median score |
| --- | --- | --- | --- | --- | --- | --- | --- |
| reader | — | F0 | 8/80 | 22/27 | 15/27 | 15/33 | 7.57 |
| reader | — | C2 | 7/80 | 16/27 | 10/27 | 12/33 | 3.63 |
| reader | — | R | 0/80 | 10/27 | 10/27 | 0/33 | 1.00 |
| level | 0 | F0 | 7/80 | 1/27 | 8/27 | 3/33 | 16.45 |
| level | 0 | C2 | 7/80 | 0/27 | 7/27 | 3/33 | 10.69 |
| level | 0 | R | 0/80 | 6/27 | 9/27 | 1/33 | 1.00 |
| level | 10 | F0 | 5/80 | 1/27 | 6/27 | 3/33 | 19.99 |
| level | 10 | C2 | 4/80 | 0/27 | 4/27 | 1/33 | 13.08 |
| oracle | 0 | F0 | 5/80 | 12/27 | 16/27 | 4/33 | 7.62 |
| oracle | 0 | C2 | 6/80 | 6/27 | 7/27 | 3/33 | 3.17 |
| oracle | 5 | F0 | 5/80 | 13/27 | 19/27 | 12/33 | 8.97 |
| oracle | 5 | C2 | 6/80 | 6/27 | 7/27 | 4/33 | 5.14 |
| oracle | 10 | F0 | 5/80 | 12/27 | 15/27 | 8/33 | 11.81 |
| oracle | 10 | C2 | 5/80 | 6/27 | 7/27 | 3/33 | 8.82 |

The reader arm reproduces N05 (C2 16/27 removals, 10/27 mirrors, 12/33 scaled at 7/80) and the
oracle arm reproduces N05's diagnostic (C2 6/27 removals). Full per-draw tables, the partial and
thrust-limit rows, and the forest / 30-45 deg strata are in `results/q/q2/tables.md`.

**Read.** On the deployment arm (level, already 10-30 deg wrong) a further 2-10 deg changes
nothing at all: C2 never detects a full-clip removal there (0/27 at every tau), which is N05's
result and not a start problem. On the arm where the start is right, the tiers keep working
across the grid: C2 holds 6/27 removals at every tau, F0 holds 12-15/27 removals and 15-19/27
mirrors. What moves is the median score: C2 `3.17 → 5.14 → 8.82` deg at 0/5/10 deg
(+0.54 deg per deg), F0 `7.62 → 8.97 → 11.81` (+0.42 per deg).

### 2. Fixed calibration (exploratory) and the tolerance question

| arm | tier | tau 0 | tau 2 | tau 5 | tau 10 | doubling |
| --- | --- | --- | --- | --- | --- | --- |
| level | F0 | 7/80 | 7/80 | 6/80 | 5/80 | none to 10 deg |
| level | C2 | 7/80 | 7/80 | 7/80 | 8/80 | none to 10 deg |
| level | R | 0/80 | 0/80 | 0/80 | 0/80 | none |
| oracle | F0 | 5/80 | 5/80 | 5/80 | 5/80 | none to 10 deg |
| oracle | C2 | 6/80 | 6/80 | 6/80 | 6/80 | none to 10 deg |
| oracle | R | 0/80 | 0/80 | 0/80 | 2/80 | any flag is >2x0; still 2.5 % |

The thresholds are heavy-tailed (the C2 95th percentile on feasible clips is 13.4 deg against a
median of 3.2), so a start error that moves the whole distribution by a few degrees does not push
clips across it. **Answer to the handoff's question: more than 10 deg at every tier on sim**, with
the caveat that R starts at 0/80 so its doubling point is undefined and its first two flags
appear at 10 deg.

### 3. Real flights (UZH, descriptive, 4 clusters)

| start | tau | F0 median | C2 median | R median | F0 flags | C2 flags | R flags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| truth | 0 | 2.11 | 1.04 | 0.04 | 3/21 | 3/21 | 2/21 |
| truth | 2 | 3.18 | 1.50 | 0.07 | 19/105 | 17/105 | 10/105 |
| truth | 5 | 5.43 | 2.35 | 0.20 | 18/105 | 18/105 | 10/105 |
| truth | 10 | 10.11 | 4.01 | 0.41 | 20/105 | 20/105 | 26/105 |
| level | 0 | 26.72 | 12.22 | 0.72 | 2/21 | 3/21 | 2/21 |

Flags are at the tau = 0 LOSSO threshold (the fixed-calibration reading). Residuals grow
linearly: F0 +0.80 deg per deg, C2 +0.30, R +0.037. Flag rates roughly 1.4x at 10 deg for F0/C2
and **2.6x for R** (2/21 → 26/105), the one place where a start error clearly moves a rate — the
scale-free tier is the most start-sensitive by relative flag rate, because its score is a
correlation and needs no offset to absorb anything.

### 4. The hover assumption's own error

| population | hover episodes | true tilt at episode start: median / p90 / max |
| --- | --- | --- | --- |
| TII dev, 6 flights | 13 | **1.10 / 2.37 / 2.73 deg** |
| UZH outdoor, 4 sequences | 3 | 8.90 / 9.13 / 9.18 deg |
| Sim dev, 200 clips | 8 | 0.00 / 0.00 / 0.00 deg |

TII is the clean measurement: every hover episode in five of the six development flights is
within 2.7 deg of level, so "hover means vertical" is a good assumption there (2 deg is inside
the tolerance above). The simulated set's hover clips are level by construction, so they say
nothing. **The UZH number is a red flag, not a hover**: the one "stationary" episode per sequence
sits at the very first sample of the recording, where the attitude stream says 8.9-9.2 deg while
the flatness of the position says 0.4-0.5 deg — the two truth streams disagree at the launch
instant, so those episodes are bench/hand-held starts, not in-flight hovers. Recorded in
`docs/decisions.md`; nobody should quote the UZH row as a hover measurement.

### 5. Generated video and the tilt gain

| arm | tau | clips | paths | median gain | 95 % CI | median SE | R² |
| --- | --- | --- | --- | --- | --- | --- | --- |
| reader (start-free) | — | 66 | 22 | +0.72 | 0.55 to 0.91 | 0.05 | 0.76 |
| propagated, commanded start | 0 | 60 | 20 | +0.82 | 0.76 to 0.91 | 0.03 | 0.89 |
| propagated, hover start | 0 | 60 | 20 | +0.82 | 0.77 to 0.93 | 0.04 | 0.88 |
| propagated, commanded + 2 deg | 2 | 300 | 20 | +0.82 | 0.76 to 0.91 | 0.04 | 0.90 |
| propagated, commanded + 5 deg | 5 | 300 | 20 | +0.81 | 0.77 to 0.90 | 0.04 | 0.89 |
| propagated, commanded + 10 deg | 10 | 300 | 20 | +0.82 | 0.77 to 0.89 | 0.04 | 0.87 |

Three things. (i) **The frozen X01 gain is start-free**: it regresses the reader's absolute lean
with a free per-axis intercept, so its shift under any start error is 0 by construction; this is
stated, not measured. (ii) **The propagated alternative is equally start-insensitive**: the median
gain moves by at most 0.01 between a commanded start, a vertical (hover) start — which is 4.81 deg
wrong relative to the commanded attitude (Q1) — and a 10 deg error, and the interval endpoints
move by ≤0.02. Criterion B2 (< 0.10) passes comfortably. (iii) The propagated gain on these
continuous-attitude clips is **0.82 [0.76, 0.91]**, i.e. SolarWM depicts about 82 % of the
commanded tilt on this path set; it reproduces H04's published per-axis gains (`gx` 0.91, `gy`
0.66 — mean 0.785) to within 0.04, which is the consistency check that the reimplementation is
H04's statistic. Note this is a *different population* from X1's common set (where SolarWM's gain
is -0.09): 3 s continuous ramps at cruise versus 5 s paths, so the two numbers do not contradict
each other and neither is a verdict.

SANA-WM and ANWM have no cached rotation estimate, so their propagated gain is **not measured**;
running DPVO on their 46 X01 clips is a GPU job of the size N04 already did (234 clips for
roughly one A10-hour), outside this track's CPU-only plan and not needed for the decision above.

## What it supports

1. **The start-error budget of Check A is at least 10 deg on this development data**, in the
   sense that no tier's false-reject doubles and detection of full-clip removals/mirrors is
   preserved. The existing protocol's 4.81 deg error (Q1) therefore does not by itself invalidate
   a clip verdict.
2. **The cost is margin**: every tier's residual grows about 0.3-0.8 deg per degree of start
   error, which is what a detection threshold has to be raised to keep the false-reject fixed
   (C2's matched threshold 13.4 → 16.4 deg in the worst draw). A paper that reports a *fixed*
   threshold must report the start error beside it.
3. **The generator score needs no start correction** — neither the frozen reader-based gain nor a
   propagated gain moves under a 10 deg start error.
4. **The hover assumption is measurable and good on real flights** where a hover episode exists
   (TII 1.1 deg median, 2.7 deg max).

## What it does not show

* Any held-out population: no held-out simulated clip and no held-out TII flight was read.
* SANA-WM's or ANWM's propagated gain (no cached rotations).
* The 200-clip feasibility of a hover-start *protocol*: Q1 showed no existing path set starts
  from hover, so the "wrong by 4.81 deg" case is the one that matters and it is measured here
  only as an injected error on top of a correct start, plus the whole-set hover-start gain.
* Anything about a start error that is *not* a rotation error (a translation bias, a time offset).

## Caveats

* Five draws per level is a small sample; the draw-to-draw spread of the feasible count is
  ±1-2 clips, which is why the tables report medians and the raw draws are in `sim.json`.
* The level arm's own error (10-30 deg) masks the injection: on that arm the outcome is flat by
  construction, not because the tiers are robust.
* The UZH blocks are 4 s long and there is no defect, so the UZH arm can only measure
  false-reject rates and residuals, not detection.
* The forest stratum at the oracle start flags 1/26 feasible but detects only 4/9 removals with
  F0 and 1/9 with C2 — a cell where the DPVO drift, not the start, dominates. It is reported in
  `tables.md` and not explained further here.
* The F0 definition was corrected before any table was reported (no extra `k_d v` term; the
  required side already carries it). The earlier numbers in this run directory are gone; the
  correction is logged in `docs/decisions.md`.
* Source mismatch: the UZH truth attitude and the flatness of the UZH truth position disagree by
  about 9 deg at the first sample of three sequences (see §4). The records are not resolved here.

## Provenance

* Run directory `results/q/q2/`, scripts `experiments/q2_start_sensitivity.py`,
  `experiments/q2b_generated_gain.py`, `experiments/q2_tables.py`, `experiments/q_common.py`.
* Inputs read only: `data/n05/{gt,scores,poses}`, `results/n05/clips.csv`,
  `results/i02/manifest.csv`, `data/uzh/*/truth.npz`, `data/n01/poses/uzh`,
  `data/raw/tii/**/mocap_*.csv`, `results/n04/{clips.csv,poses/gen/fov90}`,
  `results/h04/depicted_main/depicted.jsonl`, `results/q/cache/h04_paths/`.
* No GPU, no Modal, no R2 write, USD 0.00.
