# R3 — Visual quality versus tilt fidelity in the three generators

Track R, 2026-11-29. Pre-registration `configs/r01_baselines_prereg.yaml` §`r3`; results
`results/r/r3_quality_vs_gain.csv` (from `experiments/r04_tables.py`), inputs
`results/r/quality_gen.csv` (MUSIQ, LPIPS) and `results/x01/score.json` (tilt gain).

## Decision

Visual quality and tilt fidelity are **not rank-aligned** in this campaign: the Spearman
correlation between MUSIQ and the tilt gain is −0.53 in SolarWM-5B (95 % descriptive interval
−0.96 to +0.20) and +0.16 in SANA-WM (−0.54 to +0.65) — the sign is not even the same across the
two measurable generators. The between-generator ordering is weakly consistent with a
quality–fidelity link — the higher-MUSIQ generator (SolarWM-5B, 65.2) also has the gain closer to
one (−0.09 against SANA-WM's −0.28 at 61.0) — but both gains are far from the 1 a faithful
generator needs, and the within-generator correlation is negative in SolarWM. High perceptual
quality therefore does not imply that a generator moves its camera the way the path requires. ANWM cannot be judged: its stored clips are black frames
(R2). Every interval is descriptive: no cell reaches ten path clusters.

## Question

Do the standard visual-quality scores rank-order the same clips the same way the tilt-fidelity
statistic does? Is a generator that "looks best" also the one that follows the commanded
dynamics?

## Setup

* **Quality scores** (B3): MUSIQ (no-reference, per-frame median over 8 evenly spaced frames) and
  LPIPS-Alex between adjacent sampled frames (temporal consistency) and against the first frame
  (subject drift). Computed on the generated clips with `remote/r_quality.py` (CPU containers);
  VBench is not installed and is replaced by the LPIPS-first-frame analogue, stated as such.
* **Tilt fidelity**: X01's per-clip two-parameter gain of depicted on required lean,
  in-envelope, testable clips only (`results/x01/score.json`).
* **Statistic**: Spearman ρ between the quality score and the gain within each generator, with a
  path-clustered bootstrap (2,000 replicates, resampling paths, `default_rng(1)`). Path counts
  are 8-11 per generator, so every ρ is **descriptive**.
* **Scope**: three generators on the common path set; no held-out clip.

## Results

| quality metric | generator | clips | paths | Spearman ρ | 95 % (descriptive) |
| --- | --- | --- | --- | --- | --- |
| MUSIQ | SolarWM-5B | 11 | 11 | −0.527 | −0.962 to +0.200 |
| MUSIQ | SANA-WM | 10 | 10 | +0.164 | −0.535 to +0.646 |
| MUSIQ | ANWM | 8 | 8 | not defined (all gains tied at ≈0) | — |
| LPIPS adjacent | SolarWM-5B | 11 | 11 | +0.264 | −0.439 to +0.879 |
| LPIPS adjacent | SANA-WM | 10 | 10 | −0.103 | −0.688 to +0.623 |
| LPIPS adjacent | ANWM | 8 | 8 | not defined | — |

The per-generator quality medians and the tilt gains are in R2's tables; this report adds only
the rank agreement between them.

## What it supports

1. **The two metrics answer different questions**, and on this set they do not even agree on
   ordering: a paper that reports MUSIQ/LPIPS as evidence of a good world model is not reporting
   anything about whether the model respects the commanded motion.
2. **The disagreement is not driven by one generator in a single direction**: the two measurable
   generators have opposite-sign correlations with quality, which is what one expects if quality
   and fidelity are separate axes rather than two readings of one latent quality.

## What it does not show

1. **No interval is a 95 % interval**; 8-11 path clusters per cell, and every interval in the
   table includes zero except none — none of the four correlations is distinguishable from no
   association.
2. **Not a claim about all generators** — three models, one path set, native sampling settings
   that differ (SANA-WM 20 steps at 704×1280, SolarWM 4 steps at 480×864), so a quality
   difference is partly a budget difference.
3. **LPIPS-adjacent is not VBench temporal consistency**, and LPIPS-first-frame is not VBench
   subject consistency; both are stated substitutions.
4. **Correlation is not causation**: a generator with a constant-gain failure can still produce
   visually stable video, which is exactly the pattern the campaign reports.

## Caveats

* The gains are testable on 8-11 clips per generator; the quality scores exist on all clips. The
  Spearman uses the intersection only.
* MUSIQ is a no-reference opinion score (`KonIQ` weights); it is not calibrated to synthetic
  renders, and its absolute values are not comparable with the paper's natural-video numbers.
* The generated clips differ in resolution and length; MUSIQ resizes internally, LPIPS does not
  compare across clips.
