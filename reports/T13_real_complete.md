# T13 real flights (UZH-FPV forward windows) with measured tilt

This is the complete run. The first run (`reports/T13_real.md`, `results/t13/real/`) was started while 2 of the 32 readings (outdoor_forward_5_000 at 5 and 10 degrees) were still missing, and counted them as missed. Same script, check and limits; nothing else changed. Use this file.

Frozen check: **S3** (effective statistic S3); reader input: whole; camera runs: 1. Windows: 8 from 6 flights; 0, 2, 5, 10 degrees. Start attitude given: camera motion is propagated from the measured truth attitude of the window's first frame (moved by the exact re-tilt of each version).

Limits: {"reader_input": "whole", "S0": {"lo": 0.5, "hi": 1.5}, "S1": {"m": 0.970323522356786, "w": 0.40834798251537097}, "S2": {"a": 0.5269169775289356, "m": 0.8463384807042431, "w": 0.30924582488160945}, "S3": {"m": 0.8104684988368249, "w": 0.2600507310152309}, "S4": {"L": 7.503524632062173}, "S5": {"m": 0.8104684988368249, "q3": 0.2174421494479046, "q4": 6.412798012354269, "limit": 1.6511012690388223}}.

Rows are required-tilt bands: gentle 5 to 10 degrees, medium 10 to 20, steep 20 to 30. Cells are caught / total with 95% intervals from resampling windows (5000 draws, seed 1).

## Table A. Frozen check by required tilt (start attitude given)

| Required tilt | 0 deg | 2 deg | 5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|
| gentle | — | — | — | — | — | over 10 |
| medium | 0/4 (0–0%) | 1/4 (0–75%) | 3/4 (25–100%) | 4/4 (100–100%) | 0/4 (0–0%) | 6.0 [2.6, 8.7] |
| steep | 1/4 (0–75%) | 1/4 (0–75%) | 0/4 (0–0%) | 2/4 (0–100%) | 1/4 (0–75%) | over 10 |
| all | 1/8 (0–38%) | 2/8 (0–62%) | 3/8 (12–75%) | 6/8 (38–100%) | 1/8 (0–38%) | over 10 |

## Table B. Today's rule S0 beside it (start attitude given)

| Required tilt | 0 deg | 2 deg | 5 deg | 10 deg | Wrongly rejected at 0 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|---|
| gentle | — | — | — | — | — | over 10 |
| medium | 1/4 (0–75%) | 1/4 (0–75%) | 2/4 (0–100%) | 3/4 (25–100%) | 1/4 (0–75%) | over 10 |
| steep | 1/4 (0–75%) | 1/4 (0–75%) | 1/4 (0–75%) | 1/4 (0–75%) | 1/4 (0–75%) | over 10 |
| all | 2/8 (0–62%) | 2/8 (0–62%) | 3/8 (12–75%) | 4/8 (12–88%) | 2/8 (0–62%) | over 10 |

## Table C. Per level, caught / total (start attitude given)

| Level | Size (deg) | Kind | Frozen caught | S0 caught |
|---|---|---|---|---|
| zero_0 | 0 | zero | 1/8 | 2/8 |
| little_2 | 2 | little | 1/4 | 1/4 |
| much_2 | 2 | much | 1/4 | 1/4 |
| little_5 | 5 | little | 2/4 | 2/4 |
| much_5 | 5 | much | 1/4 | 1/4 |
| little_10 | 10 | little | 4/4 | 4/4 |
| much_10 | 10 | much | 2/4 | 0/4 |

## Table D. Measured attitude against required lean (start attitude given)

The measured truth attitude is fed in as the shown attitude.

| Window | Flight | Start | Required tilt (deg) | Spread (deg) | Band | Gain |
|---|---|---|---|---|---|---|
| indoor_forward_10_000 | indoor_forward_10 | 0 | 27.33 | 9.69 | steep | 0.938 |
| indoor_forward_5_000 | indoor_forward_5 | 0 | 17.91 | 5.61 | medium | 0.944 |
| indoor_forward_5_162 | indoor_forward_5 | 162 | 18.37 | 5.98 | medium | 0.944 |
| indoor_forward_9_000 | indoor_forward_9 | 0 | 29.98 | 8.85 | steep | 0.952 |
| outdoor_forward_1_000 | outdoor_forward_1 | 0 | 15.26 | 5.13 | medium | 0.822 |
| outdoor_forward_1_324 | outdoor_forward_1 | 324 | 21.97 | 4.78 | steep | 0.988 |
| outdoor_forward_3_000 | outdoor_forward_3 | 0 | 18.90 | 6.52 | medium | 0.858 |
| outdoor_forward_5_000 | outdoor_forward_5 | 0 | 26.62 | 9.38 | steep | 0.989 |

Median measured gain: 0.944 over 8 windows.

## Table E. Decisions per window (start attitude given)

| Window | Kind | Frozen caught (0, 2, 5, 10) | S0 caught (0, 2, 5, 10) |
|---|---|---|---|
| indoor_forward_10_000 | little | no, no, no, yes | no, no, no, yes |
| indoor_forward_5_000 | much | no, no, yes, yes | no, no, no, no |
| indoor_forward_5_162 | little | no, no, no, yes | no, no, no, yes |
| indoor_forward_9_000 | much | no, no, no, yes | no, no, no, no |
| outdoor_forward_1_000 | little | no, yes, yes, yes | yes, yes, yes, yes |
| outdoor_forward_1_324 | much | yes, yes, no, no | yes, yes, yes, no |
| outdoor_forward_3_000 | little | no, no, yes, yes | no, no, yes, yes |
| outdoor_forward_5_000 | much | no, no, no, no | no, no, no, no |
