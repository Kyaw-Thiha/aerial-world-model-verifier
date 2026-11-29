# Track R state — baselines against Check A

Branch `track-r-baselines` (worktree `~/Documents/Projects/awmv-r`), from
`track-x-final-pipeline` `42a0b9e`. Handoff 34. Ceiling **12 USD**; estimate 0.6.

Pre-registration `configs/r01_baselines_prereg.yaml` (sha256 `dc791e68…`, commit `8a79aa3`)
committed **before any baseline was scored**, plus amendment 1 (TII edited-clip detection not
computable; UZH instead, before any detection rate existed).

Frozen hashes verified at start: `sim_splits_frozen.json` `cdf66e28…`, `sim_prereg.yaml`
`245b68bf…`, `x_final_frozen.yaml` `0d10597b…`. None edited.

## Done

* `experiments/r01_checka.py` → `results/r/checka_sim.csv`, `checka_real.csv`. `A_reader`
  reproduces g07's `a2_bh_coh12_q10` on all 200 dev clips with **0 per-clip differences**.
  `A_prop_anchor` (frozen start rule, hover protocol) is testable on **5/200** clips;
  `A_prop_level` (N05) 38/200.
* `experiments/r02_pose_adherence.py` → `pose_sim.csv` (DPVO, cached), `pose_sim_oracle.csv`
  (perfect-estimator ceiling), `pose_real.csv` (TII feasible only), `pose_uzh.csv` (63 UZH
  edited clips), `pose_gen.csv` (DPVO on the X01 clips, Modal `awmv-r-dpvo`).
* `remote/r_dpvo.py` — DPVO on 84 X01 clip dirs keyed `<model>__<tag>`; poses on
  `awmv-r-data:/r/poses/gen2`. d42, d43, sana, anwm.
* `remote/r_quality.py` — MUSIQ + LPIPS on GPU (the local CPU run was killed after 20 clips in
  45 min on a contended machine).
* `scripts/r_pull_x01.py`, `scripts/r_pull_anwm_frames.py`, `scripts/r_upload_real_frames.py`.
* `experiments/r04_tables.py` → `results/r/r1_rates.csv`, `r1_detection.csv`, `r1_agreement.csv`,
  `r2_clips.csv`, `r2_table.csv`, `r2_summary.json`, `r3_quality_vs_gain.csv`.
* VLM judge slot: `results/r/vlm_judge_slot/`.

## Running / pending at the cut-off

* `awmv-r-quality` sim batch (200 clips) submitted; real (820 clip dirs) and gen (84) next.
* d42 DPVO re-run (clip-id collision with d43) finishing; 21/26 pose files at the cut-off.

## Next (exact resume)

```
cd ~/Documents/Projects/awmv-r
modal run remote/r_quality.py --which sim
modal run remote/r_quality.py --which real
modal run remote/r_quality.py --which gen
python scripts/pull_volume.py awmv-r-data r/poses/gen2/solarwm__d42 data/r/r_vol_d42
PYTHONPATH=. pixi run python experiments/r02_pose_adherence.py --which gen
PYTHONPATH=. pixi run python experiments/r04_tables.py
```

Then write `reports/R1_baselines_sim.md`, `R2_generated_pass_fail.md`,
`R3_quality_vs_dynamics.md`, `report_candidates/r_baselines.tex`, update `docs/EXPERIMENTS.md`,
`docs/DATA.md`, `docs/COST_LEDGER.md`, stop every Modal app, push.

## Spend

Billing so far (`modal billing report --start 2026-11-29`): `awmv-r-dpvo` 0.024 USD in two
apps, `awmv-r-quality` pending. Estimate 0.6, ceiling 12.
