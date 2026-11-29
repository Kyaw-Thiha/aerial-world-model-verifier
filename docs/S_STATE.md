# Track S state — drift-robust Check B

Branch `track-s-drift-robust-b`, worktree `~/Documents/Projects/awmv-s`, branched from
`track-p-rate-envelope` at `24b5eb8` (the handoff's base). Nothing merged to `main`.

## Status

| item | state |
| --- | --- |
| Frozen inputs verified | **done** — `configs/sim_splits_frozen.json` sha256 `cdf66e28…`, `configs/sim_prereg.yaml` sha256 `245b68bf…`, both matching the handoff. Read from `main` (not an ancestor of this branch); neither edited or added under those names. |
| S1 pre-registration | **done** — `configs/s1_drift_robust_b_prereg.yaml` (`a983e49`), before any variant score |
| S1 five variants + controls + real + generated | **done** — 63/63 machine checks pass |
| 45°-down diagnosis | **done** — decision: drift; the mount-refit positive control failed and is reported as non-informative |
| Report / docs / LaTeX | **done** — `reports/S1_drift_robust_b.md`, `report_candidates/s_drift_robust_b.tex` |
| Held-out material | **never opened** — 100 held-out sim clips, TII 13p and 07a |

## One-line result

Check B stays **stable-mount-only**. The 2 s windowed gauge lifts pooled dynamic detection at the
matched 4/80 from 2/16 removals, 1/16 mirrors and 0/21 scale defects to **14/16, 5/16 and 10/21**,
but fails the pre-registered 70 % scale and 40 % mirror bars, and the real forward-only false-reject
is 13.0 % on `outdoor_forward_5` (7/54), so the stop rule applies. The 30°/45° failure is drift; a
2 s gauge cuts the 45° axis residual from 17.0° to 2.7° and the UZH 45°-down rig from 24.4° to
2.9°. What remains is the extractor's increment noise (11.0 deg/s at 45°), not the gauge.

## Spend

Ceiling 3 USD. Spend: **0.00 USD** (CPU only; no Modal app, volume or R2 write). Main run about
3 min 20 s, secondary about 35 s.

## Resume

```
cd ~/Documents/Projects/awmv-s
PYTHONPATH=. pixi run python experiments/s1_drift_robust_b.py
PYTHONPATH=. pixi run python experiments/s1_secondary.py
PYTHONPATH=. pixi run python experiments/s_checks.py
PYTHONPATH=. pixi run pytest -q tests/test_rate_drift.py tests/test_rate.py
```

## Readings taken (user unavailable)

1. Variants B_0/B_a/B_b/B_c/B_d, all reported; B_0 is the P1 reference.
2. Segment 2.0 s primary; 1.0 s and 4.0 s descriptive only.
3. Real criterion on the three outdoor-forward sequences only; the 45°-down rig is descriptive and
   excluded from threshold construction. This is stricter than P1 and changes `outdoor_forward_5`
   from 1/54 to 8/54 for B_0 (see `docs/decisions.md` [S-a]).
4. Detection on dynamic whole-clip defects; static clips untestable by construction.
5. B_c abstention is simulation-only; on UZH/TII it is B_0.

## Open items

1. The single measurement that would change the verdict is a better rotation estimator on the
   30°/45° mounts: after windowing, the check is at the extractor's 11.0 deg/s increment-noise
   floor.
2. A leave-one-window-out local gauge (rather than midpoint segment) might retain more scale
   power; not pre-registered and not run.
3. `outdoor_forward_5` is the real-flight boundary case; a fourth or fifth forward sequence would
   say whether it is one aggressive flight or the population.
4. The mount-error positive control failed, so the 45° diagnostic cannot exclude a small mount
   error; a better mount estimand is an open methodological question.
