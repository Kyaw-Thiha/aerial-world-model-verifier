# Q3 — What gain deviation can the tilt estimator actually detect?

Track Q, Part C, 2026-11-29. Branch `track-q-start-power` from `track-x-final-pipeline`
(`42a0b9e`). Pre-registration `configs/q_start_power_prereg.yaml` (sha256 `cd105f0f…`,
`58b1b9f`), part_C. Code `experiments/q3_gain_power.py`, `experiments/q3b_generated_power.py`;
results `results/q/q3/` (`budget.json`, `power.json`, `generated_power.json`). CPU only,
USD 0.00.

## Decision

The pre-registered stop rule **does not fire** — with the block correction the per-clip minimum
detectable deviation has median 0.13 and exceeds 0.5 on 1 of 24 dynamic development clips — so
the ablations were run, and **none beats the current estimator**: the block bootstrap is
miscalibrated (coverage 0.82-0.87 against a nominal 0.95, because resampling blocks of one clip
does not capture the between-path scatter), the variance-weighted mean is the best-calibrated
variant (0.89-0.94) but buys no power, and the sequential accumulation is no better. The
decision-relevant number is the resolution on **generated video**: with 20 path clusters a change
of 0.20 in the tilt gain is detected with 80 % power at a 5 % false-alarm rate, a change of 0.15
with 26 % power, so the campaign can say "this generator depicts 0.8x the commanded tilt" but
cannot resolve a 10-15 % deviation.

## Question

At a matched 5 % false-reject, what gain deviation `depicted tilt = g x required tilt` can the
current tilt-gain estimator detect, and do block-bootstrap, sequential or variance-weighted
variants do better?

## Setup

**Estimator (current).** Per clip, per axis, the OLS slope of depicted on required lean **with an
intercept** (X01 amendment 1); eligibility `>= 24` frames (10 for ANWM), required-lean principal
spread `>= 2 deg`, `>= 12` frames with required tilt `>= 10 deg` and `>= 20 %` of frames above it.
Clip gain = mean of the two slopes; campaign gain = median over clusters with a path-clustered
percentile bootstrap (5,000).

**Injection.** `l_dep(g) = g * lean_true + noise`, with `lean_true` the truth attitude's lean and
`noise` the reader's error `l_reader - lean_true` orthogonalised against the required lean per
axis. The pre-registration asserted that the constructed series has gain exactly `g`; that holds
only if the reader error is orthogonal to the signal, and on the simulated feasible clips it is
not — the reader's own gain against the required lean is **0.86 median** (range 0.32-1.06) — so
the noise term is orthogonalised before injection. Without that correction every "detection"
is a detection of the reader's own 14 % scale bias; the correction is recorded in
`docs/decisions.md`.

**Populations.** Sim: the 80 feasible development clips, reader lean, 9 clusters
(`family|maneuver`); 24 are eligible, the rest have a constant required lean (see §1). UZH: the
9 `real` v3 clips (3 sequences), reader lean, descriptive. Generated: H04 arm A, 60 clips,
20 paths, gain from `results/q/q2/generated_gain.csv` (the representative-noise arm; §4).

**Variants and success rule (pre-registered).** (i) current; (ii) circular block bootstrap with
17-frame blocks (0.56 s at 30.13 Hz, the measured lean-noise correlation time — a shorter block
would understate the SE); (iii) CUSUM-style accumulation `Z_k = sum_{w<=k} (gain_w - 1)/SE_w`
over 24-frame windows with hop 8, decision on the maximum standardised path, boundary at the 95th
percentile of the same statistic over `g = 1` replicate campaigns; (iv) inverse-variance
weighting by required-lean magnitude. A variant beats the current estimator only if its coverage
is in [0.90, 0.98] **and** its power at |g-1| = 0.3 exceeds (i)'s by at least 15 percentage points
at the same false-reject.

## Results

### 1. Error budget: how much required-lean signal exists, and what the noise costs

Of the 80 feasible development clips only **24 are eligible** (30 %): the rest hold a
constant required lean (a coordinated constant-bank turn has zero lean variance in the yaw frame,
so no slope is identifiable). The 24 sit in 9 clusters of 1-6 clips.

| quantity | naive OLS | block bootstrap (0.56 s) |
| --- | --- | --- |
| median SE of the clip gain | 0.036 | **0.127** |
| MDD = 2.80 x SE, median | 0.10 | **0.36** |
| dynamic clips (peak required tilt >= 10 deg) | 24 | 24 |
| dynamic clips with MDD > 0.5 | 0/24 | **1/24 (4 %)** |
| stop rule | does not fire | **does not fire** |

The block correction multiplies the SE by 3-6x: the per-frame lean noise is strongly
autocorrelated, so the naive OLS SE is optimistic by a factor that matters. **The regressor range
does not explain the block SE**: across the 24 clips `corr(required spread, SE_block) = -0.06`
(against +0.45 for the naive SE), with median block SE 0.038 / 0.065 / 0.047 in the 5-10 / 10-20 /
20-60 deg spread bands. The binding noise is correlated drift, not a short regressor.

UZH, descriptive: the 9 `real` v3 clips give per-clip gains 1.19, -0.05, 1.28, 0.56, 1.27, 0.61,
0.46, 0.14, 0.21 with block MDD 0.48-2.51 (median 0.72). Three sequence clusters, so this is a
warning about per-clip stability on real footage, not an interval.

### 2. The pre-registered ablations on the simulated population

Campaign simulation: 200 replicate campaigns per `g`, resampling clips within the fixed 9
clusters; detection = the nominal 95 % interval excludes 1.

| variant | FR at g = 1 | coverage (range over g) | power at |g-1| = 0.1 | power at 0.3 | MDD at 80 % |
| --- | --- | --- | --- | --- | --- | --- |
| (i) current | 0.12 | 0.88-0.95 | 1.00 | 1.00 | 0.10 |
| (ii) block bootstrap | 0.17 | **0.82-0.87** | 0.94-0.99 | 1.00 | 0.10 |
| (iv) variance weighted | 0.07 | 0.89-0.94 | 1.00 | 1.00 | 0.10 |
| (iii) sequential | 0.04 | — (a test, not an interval) | 0.56-0.97 | 1.00 | 0.10 |

Read with care: **the simulated population saturates the power curve.** Its noise is the reader's
own error on renders that follow the truth (median C2 residual 0.7 deg), so any deviation above
0.01 is already detected and MDD80 = 0.1 for every variant. What the table does say is about
calibration: (i) is mildly anti-conservative (12 % false-alarm at a nominal 5 %), (ii) is worse
(coverage 0.82-0.87 — resampling *within* clips cannot represent the between-path variation that
dominates the cluster median, so it narrows the interval wrongly), (iv) is the best calibrated,
and (iii) is conservative at the null (4 %) but its power is asymmetric (-0.1: 0.56, +0.1: 0.97)
because the statistic standardises against a fixed `g = 1` and negative deviations shrink the
variance with the mean.

**Success rule: no variant passes.** (ii) fails the coverage criterion outright; (iv) passes
coverage but its power at 0.3 is 1.00 against (i)'s 1.00, i.e. +0 points, far short of the +15
required; (iii) has no interval and no power advantage. The estimator is unchanged.

### 3. What the paper can actually resolve: generated video

The realistic-noise arm is H04 arm A (60 generated clips, 20 paths, per-clip scatter measured on
generated video). Detection here is of a **change from the population's own baseline gain**
(0.818, CI 0.769-0.922) — the question a generator comparison asks — at a 5 % false-alarm rate.

| change in gain | power | coverage | mean estimate | mean CI width |
| --- | --- | --- | --- | --- |
| 0 (null) | 0.00 | 0.97 | 0.822 | 0.187 |
| ±0.05 | 0.00 / 0.00 | 0.99 / 0.98 | 0.876 / 0.771 | 0.20 / 0.19 |
| ±0.10 | 0.01 / 0.05 | 0.99 / 0.98 | 0.929 / 0.724 | 0.19 / 0.19 |
| ±0.15 | 0.26 / 0.22 | 1.00 / 0.99 | 0.979 / 0.678 | 0.19 / 0.20 |
| ±0.20 | **0.86 / 0.84** | 0.98 / 0.98 | 1.024 / 0.622 | 0.19 / 0.19 |
| ±0.30 | 0.97 / 1.00 | 0.99 / 0.96 | 1.119 / 0.525 | 0.20 / 0.21 |

The CI half-width is about 0.10, so **MDD at 80 % power = 0.20**, and the curve is symmetric.
This is the honest resolution of the generator table: a generator depicting 0.7x or 1.3x the
commanded tilt (the handoff's example) is detected; one depicting 0.85x is not. Twenty path
clusters is what buys this; X1's published intervals (for example SolarWM -4.7 to +1.4 on 9
paths) are wide because those clips carry heavy-tailed per-clip gains, not because the estimator
is inefficient.

### 4. Not run, with its cost

**Test-time yaw averaging** (average the depicted lean over a +-20 deg world-yaw warp) needs the
clips regenerated at the warped poses: 76 camera-model clips at the measured 0.08-0.10 USD per
clip plus reader passes, about **8-10 USD and 2-4 GPU-hours**, and it cannot help the estimator's
*slope* unless the noise it removes is yaw-dependent — which the Q2 generated-video result (a
0.01 shift under a 10 deg start rotation) suggests is a second-order effect. Not run.

## What it supports

1. **A stated resolution for the generator score**: 0.20 at 80 % power with 20 path clusters on
   generated video; 0.10 on the simulated set. Any claim that a generator is "off by 10-15 %" is
   below this design's resolution.
2. **The block correction is not optional**: the naive SE understates by 3-6x. Every interval in
   the paper should use the block SE or a cluster bootstrap that includes between-path variation.
3. **Eligibility is the real bottleneck**: only 30 % of feasible development clips carry enough
   required-lean variation for a slope at all. A generator campaign that samples constant-bank
   arcs wastes most of its clips on this statistic.
4. **The current estimator stays**; the alternatives are reported as tried and not better.

## What it does not show

* Anything about a gain deviation that is *partial in time* (a defect over part of a clip): the
  injection is a whole-clip scale.
* A real generator's noise beyond H04 arm A; SANA-WM and ANWM have no cached rotations, and their
  own X01 gains come from reader-lean series whose per-clip scatter is far heavier (X1's
  intervals), so their resolution is worse than 0.20 and is not computed here.
* Whether a 0.2 deviation is *physically* meaningful: the handoff's 6-10 deg smallest detectable
  violation corresponds to a much larger gain error on small-tilt paths.

## Caveats

* The noise orthogonalisation changes the injection from the pre-registration's literal formula;
  it is required for "true gain = g" to be a fact, and it is logged in `docs/decisions.md`.
* Nine clusters on the simulated arm is below the ten-cluster bar; the bootstrap intervals are
  labelled descriptive there, and the generated-video arm (20 paths) carries the power claim.
* The generated-video arm reuses the propagated gains of Q2, which reproduce H04's published
  per-axis gains to 0.04; it does not inject a new gain into the pixels, it shifts the measured
  per-clip slopes.
* `power.json` stores the sequential replicate statistics (200 per g); the boundary is the 95th
  percentile of the `g = 1` replicates, not of the observed path maxima — calibrating on the
  observed data alone cannot give a 5 % false-alarm rate.

## Provenance

* Run directory `results/q/q3/`, scripts `experiments/q3_gain_power.py`,
  `experiments/q3b_generated_power.py`; inputs `data/n05/*`, `results/n02b/clips.csv`,
  `data/clips_v3`, `results/q/q2/generated_gain.csv`. No GPU, USD 0.00.
