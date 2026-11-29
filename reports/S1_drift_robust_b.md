# S1 — Drift-robust Check B: a 2 s gauge fixes the high-mount residual but not the check

**Decision.** Check B remains a **stable-mount-only check**. A 2 s windowed Kabsch gauge is a
large, real improvement on the 30°/45° mounts — at the pre-registered matched 4/80 it lifts pooled
dynamic detection from **2/16 removals, 1/16 mirrors and 0/21 scale defects** to **14/16, 5/16 and
10/21** — but it misses the pre-registered **70 % scale** and **40 % mirror** bars and the **5 %
per-sequence real false-reject** bar (`outdoor_forward_5` 13.0 %, 7/54), so no variant passes and
the stop rule applies.

Pre-registration `configs/s1_drift_robust_b_prereg.yaml` (`a983e49`), committed before any variant
was scored. Code `src/verdict/rate_drift.py`, `experiments/s1_drift_robust_b.py`,
`experiments/s1_secondary.py`; tests `tests/test_rate_drift.py` (6 pass); machine checks
`experiments/s_checks.py` (63/63 pass). Results `results/s/s1/` at code commits `a23515d`/`91173e9`. CPU only,
**USD 0.00**. Development data only: no held-out sim clip and no held-out TII flight was opened.

## Reading of the brief (user unavailable)

Five readings, all fixed before scoring:

1. **Variants are called B_0, B_a, B_b, B_c, B_d.** B_0 is the exact P1 implementation (reference,
   not an ablation); B_a is design-space (a), increments-only rates; B_b is (b), a 2 s axis gauge;
   B_c is (c), N3C's `jit` abstention on B_0; B_d is (d), (a)+(b). All five are reported; none is
   dropped because another looks better.
2. **The segment is 2.0 s.** At 30 fps that is 60 frames, enough for a 3-DoF Procrustes on a
   curved lean trajectory, and one fifth of the ~10 s drift timescale N06 measured, so the drift
   within a segment is close to a constant rotation the gauge can absorb. 1.0 s and 4.0 s are
   reported as pre-registered sensitivity and are never used for the confirmatory call.
3. **The real criterion uses the forward sequences only.** The leave-one-out threshold for each
   forward sequence is the 95th percentile of the other **two** forward sequences' windows; the
   broken 45°-down rig is excluded from threshold construction and reported descriptively. This is
   a stricter reading than P1 and it changes one real number materially (see §"A correction to
   P1").
4. **Detection is on dynamic whole-clip defects** (peak required tilt ≥ 15°), as in P0/P1; static
   clips are below the rate floor by construction and are reported as untestable, not as passes.
5. **B_c abstains only on simulation.** A per-step jitter threshold does not transfer across frame
   rates, so on UZH/TII B_c is B_0 and that is stated wherever it appears.

## Question

Check B compares the required thrust-axis rate with the video-derived rate after a per-clip Kabsch
gauge. It works at the 0°/15° mounts but fails pooled because DPVO's world attitude drifts at the
30°/45° mounts while its frame-to-frame increments stay accurate. Can a gauge that is local in
time, or fitted on increments instead of axis positions, make the check work pooled without a
reader or a start attitude — and what does it cost in detection?

## Setup

**Data.** The 200 simulated development clips (80 feasible, 120 defect: 27 tilt-removed, 27
mirrored-roll, 33 tilt-scaled, 20 partial-interval, 13 thrust-limit), DPVO draw 1 at 30 fps; draw 2
as the null edit. Four outdoor UZH sequences at 15.07 fps (`outdoor_forward_1/3/5`,
`outdoor_45_1`). Six TII development flights, descriptive only. The 234 cached SolarWM clips,
exploratory. Frozen inputs verified before work:
`configs/sim_splits_frozen.json` sha256 `cdf66e28…` and `configs/sim_prereg.yaml` sha256
`245b68bf…`, matching the handoff (read from `main`, neither edited).

**Statistic.** Exactly P0/P1: 100 Hz Savitzky-Golay path (0.31 s, poly 3), the same 3-point central
difference on both sides, 0.5 s windows with 0.25 s hop, window statistic `median |rb − rd|` in
deg/s, clip score the median over testable windows. Testable: ≥ 60 % finite frames and median
`|rb|` ≥ 3 × the P0 null residual (sim 6.60, UZH 3.21, TII 75.45 deg/s).

**Variants.**

- **B_0** — one Kabsch fit on the axes `c_k = R_est[k] R_cb^T e3 → b3_req[k]` over the clip;
  `rd = G R_est (omega_cam × e3)`. This reproduces P1.
- **B_a** — one orthogonal-Procrustes fit on the rate vectors `u_k = dc/dt → rb_k` over the clip;
  `rd = G u_k`. The rate is built only from per-pair relative rotations.
- **B_b** — one Kabsch fit per 2.0 s segment on the axes; the whole 0.5 s window uses the gauge of
  the segment containing its midpoint.
- **B_c** — B_0 plus N3C's `jit` (p90 of the change in per-frame increment angle); the worst 20 of
  200 development clips (10 %) are abstained whole.
- **B_d** — one Procrustes fit per 2.0 s segment on the rate vectors.

**Operating point.** For every variant, τ is the 4th largest clip score among testable feasible
clips (B_c: among judged feasible); flags are counted over all 80 feasible clips, with untestable
or abstained clips counted as not flagged, and the `k/n_testable` count printed beside every rate.
This is the handoff's "matched 4/80".

## Results

### 1. The high-mount residual is drift, and a 2 s gauge removes most of it

Median thrust-axis fit residual (degrees), feasible clips, by camera mount:

| mount | B_0 clip gauge | B_b 2 s gauge |
| --- | --- | --- |
| 0° | 0.38 | 0.61 |
| 15° | 0.91 | 0.34 |
| 30° | 6.34 | 1.14 |
| 45° | 16.96 | 2.65 |

At 0°/15° the clip gauge is already exact (0.4-0.9°) and the short segment is slightly noisier. At
30°/45° the clip gauge is wrong by 6-17° and the 2 s gauge cuts that to 1.1-2.7°, a factor of
5.6-6.4. This is the mechanism the handoff proposed, measured directly.

### 2. Pooled operating point and detection (confirmatory)

| variant | τ (deg/s) | feasible | removal | mirror | scale | x0.5 | x1.5 | partial |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B_0 | 40.18 | 4/57 | 2/16 | 1/16 | 0/21 | 0/8 | 0/13 | 0/12 |
| B_a | 37.66 | 4/57 | 2/16 | 1/16 | 0/21 | 0/8 | 0/13 | 0/12 |
| **B_b** | **11.52** | **4/57** | **14/16** | **5/16** | **10/21** | **3/8** | **7/13** | **5/12** |
| B_c | 28.07 | 4/51 | 5/13 | 2/15 | 0/19 | 0/8 | 0/11 | 1/10 |
| **B_d** | **12.06** | **4/57** | **14/16** | **5/16** | **10/21** | **3/8** | **7/13** | **5/12** |

Every variant spends exactly 4 flagged feasible clips of 80. B_b and B_d are identical in every
detection cell. Fitting the gauge on increments at the clip level (B_a) changes nothing:
the rate-gauge rotation is not better conditioned than the axis gauge, and the residual is
dominated by the time-varying drift, which a single rotation cannot absorb. Combining abstention
with B_0 (B_c) makes detection worse: it removes six dynamic clips, including several high-scoring
defects, and the threshold does not fall enough to compensate.

**B_b does not meet the pre-registered criteria.** Removal passes (87.5 %), but scale x0.5 is
3/8 (37.5 %), scale x1.5 is 7/13 (53.8 %), and mirrored roll is 5/16 (31.3 %), against the 70 %,
70 % and 40 % bars.

### 3. Why the remaining cells fail: the increment-noise floor

Median DPVO per-step rotation error against the truth camera attitude, feasible sim clips, and the
rate noise it implies at 30 fps:

| mount | step error (deg) | implied rate noise (deg/s) | B_b feasible median (deg/s) |
| --- | --- | --- | --- |
| 0° | 0.050 | 1.49 | 0.96 |
| 15° | 0.074 | 2.23 | 1.11 |
| 30° | 0.171 | 5.13 | 3.80 |
| 45° | 0.366 | 10.97 | 7.30 |

The 2 s gauge removes the *orientation* drift, but a rate built from increments still carries the
per-step rotation error divided by the frame interval. At 45° that floor is **11.0 deg/s**, which
is where the pooled threshold lands (11.5 deg/s). The high-mount residual is therefore no longer
drift-limited; it is extractor-noise-limited. This is why B_b can see a large removal (a 20-40
deg/s change) but not a factor-0.5 lean scaling or a mirror whose signature is smaller than the
noise. A better rotation estimator, not another gauge, is the only route past this.

The budget curve makes the same point. For B_b:

| flagged feasible (of 57) | 2 | 4 | 6 | 8 | 10 |
| --- | --- | --- | --- | --- | --- |
| removal | 14/16 | 14/16 | 14/16 | 15/16 | 16/16 |
| scale | 9/21 | 10/21 | 10/21 | **17/21** | **19/21** |
| mirror | 5/16 | 5/16 | 5/16 | 5/16 | 5/16 |

At an 8/57 (14 %) false-reject the scale cell passes at 81 %, but the handoff's operating point is
4/80 and the mirror cell never rises above 5/16. Post-hoc movement of the operating point is not
used for the verdict.

### 4. Controls (confirmatory)

| variant | yaw (feasible) | null edit | feasible |
| --- | --- | --- | --- |
| B_0 | 4/57 | 2/57 | 4/57 |
| B_a | 4/57 | 2/57 | 4/57 |
| B_b | 4/57 | 3/57 | 4/57 |
| B_c | 4/51 | 3/51 | 4/51 |
| B_d | 3/57 | 2/57 | 4/57 |

The yaw rotation about the depicted thrust axis is invisible to B_b/B_d by construction: it leaves
`c_k` and `u_k` exactly unchanged. The null edit is at the feasible rate. C6 passes for every
variant.

### 5. Real flight, and a correction to P1

Window false-reject at a forward-only leave-one-sequence-out threshold:

| sequence | windows | B_0 | B_b | B_d |
| --- | --- | --- | --- | --- |
| outdoor_forward_1 | 107 / 101 / 101 | 1/107 (0.9 %) | 3/101 (3.0 %) | 4/101 (4.0 %) |
| outdoor_forward_3 | 109 / 107 / 107 | 5/109 (4.6 %) | 5/107 (4.7 %) | 3/107 (2.8 %) |
| outdoor_forward_5 | 54 | **8/54 (14.8 %)** | **7/54 (13.0 %)** | **7/54 (13.0 %)** |
| outdoor_45_1 (descriptive) | 58 / 56 / 56 | 54/58 (93.1 %) | 31/56 (55.4 %) | 35/56 (62.5 %) |

B_b/B_d fail C7 on `outdoor_forward_5`, and B_0 fails it too. The 95 % binomial interval for
B_b's 7/54 is 5.4-24.9 %, so this is not a one-window accident; the clip-level score (7.06 deg/s)
is also above the forward clip threshold (4.43 deg/s).

**A correction to P1.** P1 reported `outdoor_forward_5` at 1/54 (1.9 %) and no forward sequence
rejected. That number used P1's pre-registered leave-one-out threshold pooled over **all four**
outdoor sequences, and the broken 45°-down sequence raises the window threshold to 31-44 deg/s.
With the handoff's "outdoor-forward" population and a forward-only threshold (~10 deg/s), the same
B_0 statistic gives 8/54. The check does not have a 5 % false-reject on that flight; P1's number
was a threshold-construction artefact, not a property of the forward footage. This is logged in
`docs/decisions.md` [S-a].

For completeness, the P1-compatible all-four threshold gives B_b 0/101, 0/107 and 0/54 on the
forward sequences, i.e. it would pass — but only because the broken rig is three times noisier
than the flights being tested. We do not use that as the confirmatory number.

The clip-level story is consistent: B_0 clip scores are 3.63, 4.60 and 6.76 deg/s; B_b scores are
3.58, 4.48 and 7.06. All three forward flights are below the sim threshold, but `forward_5` is
above the leave-one-out forward clip threshold. The check is close to the real-flight boundary,
not comfortably below it.

### 6. The 45°-down rig: drift, not mount geometry

On `outdoor_45_1` the per-clip gauge is wrong by a median **24.4°** (p90 40.8°) of thrust-axis
angle; the 2 s gauge reduces that to **2.9°** (p90 15.1°), a ratio of **0.117**. The 20 feasible
45° sim clips, whose mount is exact by construction, show the same ratio: median **0.112**. The
45°-down rig therefore behaves like an exact-mount 45° flight whose estimate drifts, not like a
rig with a mount error. The window false-reject falls from 93.1 % to 55.4 % and the clip score from
25.7 to 11.7 deg/s, but it is not rescued: the DPVO increments on that rig are also poor (median
step error 0.324°, p90 7.9°, versus 0.06-0.09° on the forward sequences), so after the drift is
removed the residual is still above the forward threshold.

The pre-registered mount-refit test was run and is reported but is **not used as evidence**,
because its positive control on the drifting data fails. The method itself is exact when the
attitude is exact: on a noiseless synthetic arc a 5° camera-mount error is recovered as 4.999°
with a residual of 3e-9°. Injected into the exact-mount sim 45° clips, the same 5° error is not
recovered (the 3-DoF fit returns a median 26.9° correction and changes the clip residual by
-1.6 %), because the drift is a larger, time-varying confound. The data therefore exclude a
*large* mount error but do not exclude a small (≲ 5°) one; no mount correction is needed to
explain the failure, and the exact-mount control already shows the same drift signature.

### 7. Partial intervals: the one place the windowed gauge is clearly better

Detection of partial-interval defects and localisation IoU, B_b versus the G06 residual scan:

| coverage | B_b | G06 res8/res12 (from G06) |
| --- | --- | --- |
| 10 % | **5/5, IoU 0.19** | 2/7 (29 %), IoU low |
| 25 % | **2/3, IoU 0.61** | 0/5 (0 %) |
| 50 % | **3/4, IoU 0.78** | 1/5 (20 %), IoU 0.09 |

This is a genuine gain: a 2 s local gauge acts as a local baseline, so a defect confined to part of
the clip is not absorbed by a global fit. It is not enough to change the pooled verdict, and the
denominators are small (3-4 clips per cell). B_0 detects 0/12 partials and B_d matches B_b.

### 8. Generated SolarWM clips (exploratory, never a threshold)

At B_b's sim threshold (11.5 deg/s) the physically consistent arm is flagged almost everywhere:

| arm | median B_0 (deg/s) | B_0 flags | median B_b (deg/s) | B_b flags |
| --- | --- | --- | --- | --- |
| A flatness | 14.21 | 2/78 | 14.07 | **49/78** |
| B level | 25.94 | 4/78 | 23.17 | 75/78 |
| C mirrored | 22.20 | 7/78 | 20.12 | 72/78 |

The arm ordering is unchanged (A < C < B), and the absolute scores are unchanged from P1: B_b's
lower threshold does not reveal the generator's attitude error, it just flags the generator's own
rotation noise. The SolarWM rotation estimate is simply too noisy for this statistic at 81 frames,
and the drift-robust gauge does not fix that. This remains a negative result for the generator use
case, as in P1.

### 9. Lag and segment-length sensitivity (exploratory)

Lag at the peak cross-correlation of `|rb|` and `|rd|` for B_b (median, 10th-90th percentile):

| population | n | lag (s) |
| --- | --- | --- |
| sim feasible | 72 | 0.00 (−0.26, +0.36) |
| UZH outdoor | 4 | +0.031 (−0.016, +0.031) |
| SolarWM | 232 | −0.062 (−0.25, +0.25) |
| TII dev | 6 | +0.267 (+0.067, +0.434) |

No attitude-loop lag is resolvable on real flight; the UZH spread is the tightest. TII's +0.27 s
is the rotation noise, as in P1. The 1 s and 4 s sensitivity does not change the verdict: at 1 s
B_b gives 14/16, 5/16, 10/21; at 4 s 14/16, 5/16, 6/21. The 2 s choice is not load-bearing for
removal, and a longer segment loses scale defects as expected.

### 10. Abstention and the post-hoc combination

B_c abstains on 20 clips (`jit` cut 1.731 deg), including three of the six known drift-tail clips
(003, 019, 059); coverage of dynamic clips is 44/50 (88 %), which passes C8, but detection falls to
5/13 removals, 2/15 mirrors and 0/19 scale. The flag is largely a proxy for "this clip rotates a
lot", as N3C found. A post-hoc combination of B_c's abstention with B_b (threshold 9.43 deg/s)
gives 12/13 removals, 4/15 mirrors and **15/19 scale** at 4/74 feasible, i.e. it would meet the
scale bar but still miss mirror. It is labelled exploratory and does not change the verdict.

## Criteria, scored

| criterion | B_0 | B_a | B_b | B_c | B_d |
| --- | --- | --- | --- | --- | --- |
| C1 4/80 false-reject | pass | pass | pass | pass | pass |
| C2 removal ≥ 70 % | fail 2/16 | fail 2/16 | **pass 14/16** | fail 5/13 | **pass 14/16** |
| C3 scale ≥ 70 % each | fail | fail | fail 3/8, 7/13 | fail | fail 3/8, 7/13 |
| C4 mirror ≥ 40 % | fail 1/16 | fail 1/16 | fail 5/16 | fail 2/15 | fail 5/16 |
| C6 controls | pass | pass | pass | pass | pass |
| C7 real ≤ 5 % each | fail | fail | fail | fail | fail |
| C8 coverage ≥ 70 % | pass | pass | pass | pass | pass |
| **overall** | fail | fail | **fail** | fail | **fail** |

C5 (partial) is report-only as pre-registered. No variant passes; the stop rule therefore applies.

## What this supports

- **The high-mount failure really is drift, and a local gauge fixes the drift.** The thrust-axis
  residual at 30°/45° falls from 6.3/17.0° to 1.1/2.7° with a 2 s gauge, and the exact-mount sim
  control matches the 45°-down rig's 8.5× reduction. The 30°/45° removals become detectable
  (13/13 at per-mount thresholds) where the clip gauge found 3/13.
- **The remaining limit is the rotation estimator, not the gauge.** After windowing, the 45° rate
  floor is 11.0 deg/s, exactly the pooled threshold. Scale and mirror defects are below that floor
  and cannot be recovered by another gauge design.
- **The stable-mount check survives.** Pooled over the 0°/15° mounts, B_0 gives 1/21 false-reject,
  3/3 removals, 4/10 mirrors and 16/16 scale defects; B_b gives 1/21, 3/3, 3/10, 16/16. This is
  the operating point to deploy.
- **A local gauge localises partial defects far better than the global one** (2/3 at 25 % and 3/4
  at 50 %, IoU 0.61/0.78, against G06's 0/5 and 1/5). This is the check's strongest new result.
- **The 45°-down UZH failure is drift plus a poor increment estimate**, not a mount-geometry error
  in the gauge; a 5° synthetic mount error is absorbed and does not reproduce the signature.

## What this does not show

- Nothing about held-out sim clips or TII 13p/07a (never opened).
- No claim that the 30°/45° mounts can support scale or mirror detection with this extractor; the
  measured noise floor says they cannot at the required magnitudes.
- No generator-level verdict: SolarWM's own rotation noise buries the arm differences, and the
  windowed gauge flags the physical arm at a sim-calibrated threshold.
- The mount-error positive control failed, so the 45° diagnostic cannot exclude a small mount
  error; it only excludes one large enough to explain the residual.

## Caveats

- Four real outdoor sequences, three forward; the leave-one-out threshold has two clusters and is
  descriptive, not a 95 % interval. The forward_5 binomial interval is 5.4-24.9 %.
- The detection denominators are 16 removal, 16 mirror, 21 scale, 12 partial; a one-clip change
  moves a cell by 5-8 points.
- The 2 s segment is a design choice justified by N06's drift timescale; 1 s and 4 s do not
  reverse the verdict, but a different drift model could.
- The IoU calculation uses overlapping 0.5 s windows and the same union convention as P1/G06; it
  is comparable to those numbers, not an independent segmentation score.
- B_c's abstention is simulation-only; its real numbers are B_0's by construction.

## Provenance

- Pre-registration `configs/s1_drift_robust_b_prereg.yaml` (`a983e49`).
- Code `src/verdict/rate_drift.py`, `experiments/s1_drift_robust_b.py`,
  `experiments/s1_secondary.py`, `experiments/s_checks.py`; tests `tests/test_rate_drift.py`.
- Results `results/s/s1/{per_clip.csv,windows.csv,segments.csv,uzh_45_diagnosis.json,secondary.json,summary.json}`
  at commits `a23515d` (main pass) and `91173e9` (secondary/noiseless mount control); rebuild
  with the three commands in `docs/S_STATE.md` (about 4 minutes).
- Inputs: the shared read-only `data/` tree (`data/n05/{gt,scores,poses/sim200/{scale1,scale1_rep2}}`,
  `data/n01/poses/uzh`, `data/uzh/<seq>/{truth.npz,meta.json}`, `data/raw/tii`,
  `data/raw/dpvo`, `data/n04/poses/gen/fov90`) and, read-only, `awmv-h3/results/h04/paths/paths.npz`.
- Spend: **USD 0.00** of the 3 USD ceiling; CPU only, no Modal app, volume or R2 write.
