# Q2 machine tables

Regenerate with `PYTHONPATH=. pixi run python experiments/q2_tables.py`. Populations, thresholds and the injection rule are fixed in `configs/q_start_power_prereg.yaml`.
## Sim: matched-threshold verdicts (per-cell calibration, primary)

One row per (arm, tau). The counts are from draw 1 for tau>0 and the single draw at tau=0; the across-draw range is in `sim.json`.

| arm | tau | tier | feasible | tilt_removed | mirrored_roll | tilt_scaled | partial | median score |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| reader | -1 | F0 | 8/80 | 22/27 | 15/27 | 15/33 | 5/20 | 7.57 |
| reader | -1 | C2 | 7/80 | 16/27 | 10/27 | 12/33 | 5/20 | 3.63 |
| reader | -1 | R | 0/80 | 10/27 | 10/27 | 0/33 | 1/20 | 1.00 |
| level_dpvo | 0 | F0 | 7/80 | 1/27 | 8/27 | 3/33 | 3/20 | 16.45 |
| level_dpvo | 0 | C2 | 7/80 | 0/27 | 7/27 | 3/33 | 4/20 | 10.69 |
| level_dpvo | 0 | R | 0/80 | 6/27 | 9/27 | 1/33 | 2/20 | 1.00 |
| level_dpvo | 2 | F0 | 6/80 | 1/27 | 8/27 | 3/33 | 2/20 | 16.24 |
| level_dpvo | 2 | C2 | 6/80 | 0/27 | 7/27 | 3/33 | 4/20 | 10.64 |
| level_dpvo | 2 | R | 0/80 | 7/27 | 8/27 | 1/33 | 2/20 | 1.00 |
| level_dpvo | 5 | F0 | 7/80 | 1/27 | 8/27 | 3/33 | 2/20 | 16.82 |
| level_dpvo | 5 | C2 | 6/80 | 0/27 | 6/27 | 3/33 | 4/20 | 10.82 |
| level_dpvo | 5 | R | 0/80 | 6/27 | 9/27 | 1/33 | 2/20 | 1.00 |
| level_dpvo | 10 | F0 | 5/80 | 1/27 | 6/27 | 3/33 | 4/20 | 19.99 |
| level_dpvo | 10 | C2 | 4/80 | 0/27 | 4/27 | 1/33 | 3/20 | 13.08 |
| level_dpvo | 10 | R | 0/80 | 8/27 | 8/27 | 2/33 | 2/20 | 1.00 |
| oracle_dpvo | 0 | F0 | 5/80 | 12/27 | 16/27 | 4/33 | 5/20 | 7.62 |
| oracle_dpvo | 0 | C2 | 6/80 | 6/27 | 7/27 | 3/33 | 6/20 | 3.17 |
| oracle_dpvo | 0 | R | 0/80 | 6/27 | 9/27 | 1/33 | 2/20 | 1.00 |
| oracle_dpvo | 2 | F0 | 4/80 | 12/27 | 14/27 | 3/33 | 5/20 | 7.93 |
| oracle_dpvo | 2 | C2 | 6/80 | 6/27 | 7/27 | 3/33 | 6/20 | 3.47 |
| oracle_dpvo | 2 | R | 0/80 | 7/27 | 9/27 | 1/33 | 1/20 | 1.00 |
| oracle_dpvo | 5 | F0 | 6/80 | 13/27 | 19/27 | 12/33 | 7/20 | 8.97 |
| oracle_dpvo | 5 | C2 | 6/80 | 6/27 | 7/27 | 4/33 | 7/20 | 5.14 |
| oracle_dpvo | 5 | R | 0/80 | 6/27 | 9/27 | 1/33 | 1/20 | 1.00 |
| oracle_dpvo | 10 | F0 | 7/80 | 14/27 | 15/27 | 8/33 | 4/20 | 12.32 |
| oracle_dpvo | 10 | C2 | 5/80 | 6/27 | 7/27 | 3/33 | 4/20 | 8.82 |
| oracle_dpvo | 10 | R | 2/80 | 8/27 | 9/27 | 2/33 | 2/20 | 1.00 |

## Sim: false-reject against the tau=0 calibration (fixed threshold, exploratory)

LOSSO thresholds fitted on the tau = 0 arm of the same kind, then applied unchanged to every tau.

| arm | tier | base | tau 2 | tau 5 | tau 10 | doubling |
| --- | --- | --- | --- | --- | --- | --- |
| level_dpvo | F0 | 7/80 | 7.0/80 | 6.0/80 | 5.0/80 | >10 deg |
| level_dpvo | C2 | 7/80 | 7.0/80 | 7.0/80 | 8.0/80 | >10 deg |
| level_dpvo | R | 0/80 | 0.0/80 | 0.0/80 | 0.0/80 | >10 deg |
| oracle_dpvo | F0 | 5/80 | 5.0/80 | 5.0/80 | 5.0/80 | >10 deg |
| oracle_dpvo | C2 | 6/80 | 6.0/80 | 6.0/80 | 6.0/80 | >10 deg |
| oracle_dpvo | R | 0/80 | 0.0/80 | 0.0/80 | 2.0/80 | 5.0 |

## Sim: strata at the oracle start (draw 1)

| arm | tau | tier | forest feasible | forest removals | mount 30/45 feasible | mount 30/45 removals |
| --- | --- | --- | --- | --- | --- | --- |
| oracle | 0 | F0 | 1/26 | 4/9 | 5/40 | 12/13 |
| oracle | 0 | C2 | 2/26 | 1/9 | 6/40 | 6/13 |
| oracle | 0 | R | 0/26 | 0/9 | 0/40 | 5/13 |
| oracle | 5 | F0 | 2/26 | 4/9 | 6/40 | 13/13 |
| oracle | 5 | C2 | 2/26 | 1/9 | 6/40 | 6/13 |
| oracle | 5 | R | 0/26 | 0/9 | 0/40 | 4/13 |
| oracle | 10 | F0 | 2/26 | 5/9 | 6/40 | 13/13 |
| oracle | 10 | C2 | 2/26 | 1/9 | 5/40 | 6/13 |
| oracle | 10 | R | 0/26 | 0/9 | 0/40 | 5/13 |

## UZH 60-frame blocks: residual and flag rate vs start error

| start | tau | tier | median deg | p90 deg | LOSSO flags (per-level threshold) | flags (tau=0 threshold) |
| --- | --- | --- | --- | --- | --- | --- |
| truth_start | 0 | F0 | 2.11 | 17.64 | 3/21 | 3/21 |
| truth_start | 0 | C2 | 1.04 | 7.89 | 3/21 | 3/21 |
| truth_start | 0 | R | 0.04 | 0.67 | 2/21 | 2/21 |
| truth_start | 2 | F0 | 3.18 | 16.42 | 15/105 | 19/105 |
| truth_start | 2 | C2 | 1.50 | 8.11 | 15/105 | 17/105 |
| truth_start | 2 | R | 0.07 | 0.69 | 10/105 | 10/105 |
| truth_start | 5 | F0 | 5.43 | 18.04 | 15/105 | 18/105 |
| truth_start | 5 | C2 | 2.35 | 8.18 | 15/105 | 18/105 |
| truth_start | 5 | R | 0.20 | 0.90 | 10/105 | 10/105 |
| truth_start | 10 | F0 | 10.11 | 17.98 | 13/105 | 20/105 |
| truth_start | 10 | C2 | 4.01 | 9.82 | 10/105 | 20/105 |
| truth_start | 10 | R | 0.41 | 1.23 | 6/105 | 26/105 |
| level_start | 0 | F0 | 26.72 | 45.16 | 2/21 | 2/21 |
| level_start | 0 | C2 | 12.22 | 18.98 | 3/21 | 3/21 |
| level_start | 0 | R | 0.72 | 1.57 | 2/21 | 2/21 |
| level_start | 2 | F0 | 26.45 | 45.52 | 6/105 | 13/105 |
| level_start | 2 | C2 | 11.34 | 18.22 | 10/105 | 15/105 |
| level_start | 2 | R | 0.71 | 1.58 | 10/105 | 10/105 |
| level_start | 5 | F0 | 25.62 | 45.21 | 10/105 | 12/105 |
| level_start | 5 | C2 | 11.51 | 17.36 | 8/105 | 16/105 |
| level_start | 5 | R | 0.78 | 1.57 | 11/105 | 12/105 |
| level_start | 10 | F0 | 26.88 | 43.03 | 7/105 | 11/105 |
| level_start | 10 | C2 | 11.54 | 21.29 | 4/105 | 24/105 |
| level_start | 10 | R | 0.82 | 1.60 | 11/105 | 11/105 |

## Hover reality: true tilt at the start of a detected hover episode

| population | episodes | median deg | p90 deg | max deg |
| --- | --- | --- | --- | --- |
| uzh | 3 | 8.90 | 9.13 | 9.18 |
| tii | 13 | 1.10 | 2.37 | 2.73 |
| sim | 8 | 0.00 | 0.00 | 0.00 |

| flight | episodes | lean at episode start (deg) |
| --- | --- | --- |
| outdoor_forward_1 | 1 | 9.18 |
| outdoor_forward_3 | 1 | 8.90 |
| outdoor_forward_5 | 0 | - |
| outdoor_45_1 | 1 | 4.78 |
| flight-01a-ellipse | 3 | 2.73, 2.20, 1.05 |
| flight-04a-ellipse | 3 | 0.70, 2.40, 0.75 |
| flight-13a-trackRATM | 4 | 0.36, 1.10, 1.40, 1.22 |
| flight-01p-ellipse | 1 | 2.24 |
| flight-07p-lemniscate | 2 | 0.53, 0.33 |
| flight-16p-trackRATM | 0 | - |

## Generated video (H04 arm A): tilt gain vs start attitude

| arm | tau | clips | paths | median gain | 95% CI | median SE | median R2 | required spread deg |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| reader | nan | 66 | 22 | +0.72 | 0.55 to 0.91 | 0.05 | 0.76 | 9.3 |
| truth_start | 0 | 60 | 20 | +0.82 | 0.76 to 0.91 | 0.03 | 0.89 | 9.4 |
| hover_start | 0 | 60 | 20 | +0.82 | 0.77 to 0.93 | 0.04 | 0.88 | 9.4 |
| truth_plus_error | 2 | 300 | 20 | +0.82 | 0.76 to 0.91 | 0.04 | 0.90 | 9.4 |
| truth_plus_error | 5 | 300 | 20 | +0.81 | 0.77 to 0.90 | 0.04 | 0.89 | 9.4 |
| truth_plus_error | 10 | 300 | 20 | +0.82 | 0.77 to 0.89 | 0.04 | 0.87 | 9.4 |
