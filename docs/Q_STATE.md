# Track Q state — start attitude, start error and the gain's power

Branch `track-q-start-power` (worktree `~/Documents/Projects/awmv-q`), from
`track-x-final-pipeline` `42a0b9e`. Handoff 33. Ceiling **3 USD**; actual spend **0.00 USD**
(CPU only, cached rotations only).

## Status: complete (2026-11-29)

All four parts are done, with reports, results and the decision log. Nothing is left running;
no Modal app, volume job or generation was started in this track.

## Done

* Frozen hashes verified at the start: `sim_splits_frozen.json` `cdf66e28…`,
  `sim_prereg.yaml` `245b68bf…`, `x_final_frozen.yaml` `0d10597b…`, `g06_eval_frozen.yaml`
  `615f228f…`. All match.
* Pre-registration `configs/q_start_power_prereg.yaml` (sha256 `cd105f0f…`) committed at
  `58b1b9f` **before** any Part-A/B/C/D number.
* **Q1** `reports/Q1_start_audit.md` — no existing generated set starts from hover (H04 0/22
  paths, 0/234 clips; X01 1/26 per camera model); the start attitude of generated clips is the
  conditioning pose (4.81 deg, an input); ANWM's context is a level hover in the released
  trajectory; the handoff's oracle-start flag was real and has been fixed in N04.
* **Q2** `reports/Q2_start_sensitivity.md` — start errors 0-10 deg do not double any tier's
  false-reject (sim F0 5→5, C2 6→6, R 0→2 of 80; UZH F0/C2 3/21→20/105, R 2/21→26/105); the cost
  is margin (C2 residual +0.54 deg/deg on sim, +0.30 on UZH); the tilt gain is start-free
  (shift ≤ 0.01); TII hover reality 1.10 deg median.
* **Q3** `reports/Q3_gain_power.md` — stop rule does not fire (1/24 dynamic clips above MDD 0.5
  with the block correction); eligibility 24/80; **MDD 0.20 at 80 % power on generated video**;
  no ablation beats the current estimator.
* **Q4** `reports/Q4_anwm_null.md` — ANWM's 1.53 null is an estimator artefact (same-estimator
  null 0.009); the range rule is validated and applied; no generator's gain is distinguishable
  from its own null on the X01 set.
* Docs: `docs/decisions.md` (`[Q]`/`[Q1]`-`[Q4]` block), `docs/EXPERIMENTS.md` (Track Q table),
  `docs/DATA.md` (§8), `docs/COST_LEDGER.md` (Track Q line, 0.00 USD).
* Candidate section `report_candidates/q_start_power.tex`.

## Next (for the wave, not this track)

1. **Regenerate the common path set with a 0.5 s rest segment** so the hover-start protocol's
   premise holds (about 8 USD for 76 camera-model clips plus readers). Until then, generated
   clips must be scored with the conditioning pose as the start, and the residual 4.81 deg must be
   quoted beside every clip-level rate.
2. **Do not quote X1's ANWM null of 1.53**; use the same-estimator null (`results/q/q4`) and the
   range rule for the generator table.
3. Every future generator campaign should report the block-corrected SE and the 0.20 resolution:
   a 10-15 % gain deviation is below the design's power.
4. SANA-WM's and ANWM's propagated gains need DPVO on their 46 X01 clips (an A10 job of N04's
   size, not run here).

## Exact resume

```
cd ~/Documents/Projects/awmv-q && \
  PYTHONPATH=. pixi run python experiments/q1_start_audit.py && \
  PYTHONPATH=. pixi run python experiments/q2_start_sensitivity.py --part sim && \
  PYTHONPATH=. pixi run python experiments/q2_start_sensitivity.py --part uzh && \
  PYTHONPATH=. pixi run python experiments/q2_start_sensitivity.py --part hover && \
  PYTHONPATH=. pixi run python experiments/h04_paths.py --out results/q/cache/h04_paths && \
  PYTHONPATH=. pixi run python experiments/q2b_generated_gain.py && \
  PYTHONPATH=. pixi run python experiments/q2_tables.py && \
  PYTHONPATH=. pixi run python experiments/q3_gain_power.py --part budget && \
  PYTHONPATH=. pixi run python experiments/q3_gain_power.py --part power && \
  PYTHONPATH=. pixi run python experiments/q3b_generated_power.py && \
  PYTHONPATH=. pixi run python experiments/q4_anwm_null.py
```
About four minutes on CPU. Inputs live in the main repository's gitignored `data/` (this worktree
symlinks it); nothing needs re-downloading.

## Spend

Ceiling 3.00 USD. Actual **0.00 USD**: no GPU, no Modal app, no R2 write. The two priced-not-run
items are in `docs/COST_LEDGER.md` (yaw averaging ≈ 8.5 USD; rest-segment regeneration ≈ 8 USD).
