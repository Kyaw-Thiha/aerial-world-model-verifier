# Track R state — baselines against Check A

Branch `track-r-baselines` (worktree `~/Documents/Projects/awmv-r`), from
`track-x-final-pipeline` `42a0b9e`. Handoff 34. Ceiling **12 USD**; spent **0.323 USD**.

Pre-registration `configs/r01_baselines_prereg.yaml` (sha256 `dc791e68…`, commit `8a79aa3`)
committed **before any baseline was scored**, plus two amendments: (1) TII edited-clip detection
not computable with the cached estimator, UZH instead — written before any detection rate;
(2) B3 frame sampling (16 simulated, 8 real/generated) — written after the run began under
machine load. Frozen hashes verified at start: `cdf66e28…`, `245b68bf…`, `0d10597b…`.

## Done

* **R1** `reports/R1_baselines_sim.md`. Check A's three arms (`results/r/checka_sim.csv`,
  `checka_real.csv`); `A_reader` reproduces g07's `a2_bh_coh12_q10` with 0 per-clip differences.
  Frozen `A_prop_anchor` testable on 5/200 clips; `A_reader` 38/200.
* **B1** `results/r/pose_{sim,sim_oracle,real,uzh,gen}.csv`. Oracle ceiling: a 5.9 deg attitude
  defect moves the published AUC@30 by 0.0015 (1.000 → 0.9985) while the rotation channel
  carries 5.9 deg. DPVO's heading drift (58.8 deg on feasible sim clips) makes the estimator
  row a lower bound.
* **B3** `results/r/quality_{sim,real,gen}.csv`. MUSIQ flags 13/27 removals and 5/5 where Check A
  is defined but 10/80 feasible; the pre-registered S1 fails for MUSIQ and passes for both LPIPS
  variants.
* **R2** `reports/R2_generated_pass_fail.md`: B1 accepts 19/21 measurable SolarWM+SANA clips,
  16 of them outside the [0.5, 1.5] tilt band. **ANWM's X01 clips are black frames** — logged in
  `docs/decisions.md`; no ANWM evidence is claimed.
* **R3** `reports/R3_quality_vs_dynamics.md`: within-generator Spearman −0.53 (SolarWM), +0.16
  (SANA), 10-11 paths, descriptive.
* VLM judge slot: `results/r/vlm_judge_slot/` (README + empty CSV with the agreed columns).
* `report_candidates/r_baselines.tex`; `docs/EXPERIMENTS.md`, `docs/DATA.md`,
  `docs/reports/INDEX.md`, `docs/COST_LEDGER.md`, `docs/decisions.md` updated.

## Spend

`awmv-r-dpvo` 0.140 + `awmv-r-quality` 0.183 = **0.323 USD** of 12. Every Modal app is stopped
(`modal app list` shows only stopped `awmv-r-*` apps). Nothing was written to R2.

## Next (if this track is resumed)

1. Regenerate the ANWM X01 clips (218 s/clip on an A10) and re-run `remote/r_dpvo.py` and the
   quality batch for them; the ANWM column of R2 and X1's ANWM gain both need that.
2. Re-track the edited TII renders so B1's detection can be measured on real footage (the UZH
   substitute is 9 clips per condition).
3. Optionally repeat the simulated B3 pass at 16 frames for real/generated clips (amendment 2).

## Exact resume

```
cd ~/Documents/Projects/awmv-r
PYTHONPATH=. pixi run python experiments/r01_checka.py
PYTHONPATH=. pixi run python experiments/r02_pose_adherence.py --which sim
PYTHONPATH=. pixi run python experiments/r02_pose_adherence.py --which sim_oracle
PYTHONPATH=. pixi run python experiments/r02_pose_adherence.py --which real
PYTHONPATH=. pixi run python experiments/r02_pose_adherence.py --which uzh
PYTHONPATH=. pixi run python experiments/r02_pose_adherence.py --which gen
PYTHONPATH=. pixi run python experiments/r04_tables.py
```
