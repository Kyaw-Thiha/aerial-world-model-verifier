# Q4 — Why ANWM's cross-path null is 1.53, and what rule makes the generator table honest

Track Q, Part D, 2026-11-29. Branch `track-q-start-power` from `track-x-final-pipeline`
(`42a0b9e`). Pre-registration `configs/q_start_power_prereg.yaml` (sha256 `cd105f0f…`,
`58b1b9f`), part_D. Code `experiments/q4_anwm_null.py`; results
`results/q/q4/anwm_null.json`. Existing X01 artefacts only — no generation, no image re-scoring,
CPU only, USD 0.00.

## Decision

ANWM's null of 1.53 is **not a property of ANWM**: it is what X1's through-origin null statistic
returns on a depicted-lean series that barely varies (principal spread 0.59 deg) about a large
constant tilt (49.4 deg), paired with required leans whose *mean* is small — and, separately, it
was computed with a different estimator (through-origin) from the reported gain (per-axis slope
with an intercept). With the same estimator, ANWM's cross-path null is **0.009 [−0.0004, 0.017]**
against an observed gain of **0.005 [−0.02, 0.02]**, so the honest statement is that ANWM's tilt
gain is not a measurement at all: its depicted lean is a fixed camera attitude, and the
pre-registered range rule marks it so (SANA-WM and SolarWM pass the rule, but their observed
gains also coincide with their own corrected nulls, −0.33 vs −0.29 and −0.10 vs −0.09).

## Question

Why is ANWM's cross-path null 1.53 when SolarWM's is 0.00 and SANA-WM's 0.50, and what estimator
rule makes the three-generator table honest on the clips that exist?

## Setup

Population: the X01 clips already on disk — ANWM 24 read / 8 testable, SANA-WM 22 / 10 (8
in-envelope), SolarWM 26 / 11 (9 in-envelope). Per clip: the reader lean (frozen GeoCalib feed),
the required lean and tilt from `results/x01/paths.npz` (the path table the generators were
conditioned on), the two-parameter per-axis slope with an intercept (X01 amendment 1) and its
analytic SE, the required- and depicted-lean principal spreads, and the abstention reason.

Reimplementation check: the recomputed medians and cluster-bootstrap intervals reproduce X1's
published values exactly (SolarWM −0.09 [−4.73, +1.39] on 9 paths; SANA-WM −0.28 [−7.09, +0.80]
on 8), so the diagnosis below is of X1's statistic, not of a different one.

## Results

### 1. The four candidate causes

| hypothesis | statistic | verdict |
| --- | --- | --- |
| H1 depicted-lean variance collapse | depicted principal spread: ANWM **0.59 deg**, SANA 7.56, SolarWM 3.97; depicted tilt magnitude ANWM **49.4 deg** | **confirmed** |
| H2 small regressor range | required spread: ANWM median 8.11 deg, 8/8 paths >= 3 deg; `corr(required spread, SE) = -0.36` | rejected |
| H3 draw instability | H01's measured seed-to-seed range of the clip median is 0.11-0.16 deg on five paths (H01, not re-measured here) | no material effect |
| H4 a bug | synthetic controls on ANWM's own required side recover the injected gain (1.0 -> 0.995-0.999; 0.0 -> -0.00); X1's numbers reproduce exactly | rejected for the gain; **confirmed for the null** |

So ANWM does not "ignore the command" in the way the other generators do — it renders one
attitude. That attitude is 49.4 deg of tilt (the AirVLN camera frame it inherits points down),
and the variation about it is 0.6 deg, an order of magnitude below the required lean's own range
(8.1 deg). A per-axis slope with an intercept therefore finds essentially nothing (0.005) with a
very small SE (0.015), because the *residual* is tiny: the model is a constant, and a constant is
a perfect fit with zero slope.

### 2. The null statistic is the wrong one, and that is where 1.53 comes from

X1's null pairs one clip's depicted lean with another path's required lean and computes
`clip_stats`, a **through-origin** gain `sum(dep . req) / sum(req . req)`. The reported gain is a
per-axis slope **with an intercept**. For a nearly constant depicted vector `c` and a required
series with mean `mu` and spread `s`, the through-origin gain is `c . mu / (|mu|^2 + s^2)` — it
divides by the *mean* signal, which is small on constant-bank paths, and it does not take out the
49.4 deg constant. The result is a number of order `|c| / |mu|`, not a slope. ANWM's median
through-origin ratio of 9.03 (`median_ratio` in X1) is the same artefact seen from the other side.

| generator | through-origin null (X1) | same-estimator null | observed gain | observed interval | 8-9 path clusters |
| --- | --- | --- | --- | --- | --- |
| ANWM | **1.53** | **0.009** [−0.0004, 0.017] | 0.005 | −0.02 to +0.02 | 8 |
| SANA-WM | 0.50 | **−0.332** [−7.09, +0.95] | −0.285 | −7.09 to +0.80 | 8 |
| SolarWM | 0.00 | **−0.100** [−4.15, +0.02] | −0.089 | −4.73 to +1.39 | 9 |

The last two columns are the point that survives the fix: for all three generators the observed
gain sits on top of its own same-estimator null, with intervals of the order of the statistic
itself. On this path set the X01 gain does not distinguish a generator from chance — which is
what X1 already said in words ("a null-shaped gain plus a working harness"), now quantified with
one estimator for both sides.

### 3. The pre-registered range rule, and its controls

Rule: report a generator's median gain as a measurement only when at least 3 of its testable
paths have required-lean principal spread >= 3 deg **and** the generator's pooled depicted-lean
principal spread is >= 1.0 deg; otherwise report "not a measurement" with the interval and the
cluster count. Intervals are always path-clustered percentile bootstraps (5,000,
`default_rng(1)`), labelled descriptive below 10 clusters.

| generator | paths with required spread >= 3 deg | depicted spread | rule | median gain | 95 % interval | clusters |
| --- | --- | --- | --- | --- | --- | --- |
| SolarWM-5B | 9/9 | 3.97 deg | measurement | −0.09 | −4.73 to +1.39 | 9 |
| SANA-WM | 8/8 | 7.56 deg | measurement | −0.28 | −7.09 to +0.80 | 8 |
| ANWM | 8/8 | **0.59 deg** | **not a measurement** | (0.005) | −0.02 to +0.02 | 8 |

Controls on ANWM's own required side (5 independent noise draws from ANWM's own residual series,
block-resampled, applied to 22 paths):

| control | estimate | interval | criterion | result |
| --- | --- | --- | --- | --- |
| gain 1.0 | 0.995-0.999 | covers 1 in 4 of 5 draws | in [0.8, 1.2] and covers 1 in >= 4/5 | **passes** |
| gain 0.0 | -0.00 | upper bound <= +0.01 | interval excludes 1 | **passes** |

The rule passes its own validation and is therefore applied to the table above. The one place
the rule is coarse: ANWM's interval is *narrow and centred on zero*, so a reader could mistake it
for a precise null; the rule exists to prevent exactly that reading, and the report should say
"one fixed attitude" rather than "gain 0".

## What it supports

1. **ANWM's 1.53 null is an estimator artefact.** It should not be quoted as a warning about
   ANWM's response; the correct warning is that ANWM's depicted lean has no variation to regress.
   X1's wording should be amended in the paper to say so, and the null column must be computed
   with the same estimator as the gain.
2. **The generator table on the existing clips is a harness result, not an ordering.** No
   generator's gain is distinguishable from its own same-estimator null, and Q3 says the design
   resolves only changes of about 0.20 with 20 path clusters.
3. **A reporting rule with a validation.** The range rule is simple, pre-registered, and passes a
   positive and a negative control on the path set where the original statistic failed.

## What it does not show

* Whether ANWM would respond if its input frame were not a fixed downward camera — that is a
  generator-interface question (H01/H02), not a statistic one.
* A better estimator for a low-variance generator; the rule abstains instead of repairing.
* Anything about paths that are not in the X01 common set (H04's continuous ramps give SolarWM a
  propagated gain of 0.82, where the *depicted variation* is real).

## Caveats

* Eight or nine path clusters: every interval here is descriptive, and the two "measurement"
  rows are measurements of "no detectable response", not of a response.
* The controls use ANWM's own residual series as the noise; a generator whose noise has different
  autocorrelation would give a different control width.
* The corrected null uses a fixed cyclic pairing (+7) like X1's; with 8-9 paths that is one
  realisation of the pairing distribution, not an average over pairings.
* Only the in-envelope, testable clips enter; ANWM's 24 clips give 8, so the rule's first
  condition is decided by 8 paths, not 24.

## Provenance

* Run directory `results/q/q4/`, script `experiments/q4_anwm_null.py`.
* Inputs read only: `results/x01/depicted/**`, `results/x01/paths.npz`,
  `results/x01/paths_summary.json`, `results/x01/score.json`. No GPU, USD 0.00.
