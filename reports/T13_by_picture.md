# Which test pictures are hard?

Descriptive only. Nothing here changes the frozen check, and nothing here is a claim.

## Per test picture

| Picture | Place | Correct flights | Wrongly rejected | Caught at 5 deg | Caught at 10 deg | Smallest error in 80% (deg) | Median S3 gain at size 0 | Median reader uncertainty |
|---|---|---|---|---|---|---|---|---|
| p03 | Hiouchi, Del Norte County, California, USA | 4 | 1 | 2/4 | 2/2 | 9.0 | 0.84 | 0.072 |
| p04 | Battery Point Beach, Crescent City, California, USA | 6 | 2 | 3/6 | 4/6 | over 10 | 0.88 | 0.054 |
| p05 | Imerovigli, Santorini, Greece | 2 | 0 | 2/2 | 1/1 | 2.8 | 0.90 | 0.073 |
| p08 | Sotteville-sur-Mer, Normandy, France | 6 | 1 | 3/6 | 4/6 | over 10 | 0.79 | 0.047 |
| p10 | Kitt Peak National Observatory, Arizona, USA | 4 | 1 | 4/4 | 2/2 | 2.2 | 0.99 | 0.058 |
| p12 | Cerro Pachón and the Vera C. Rubin Observatory, Chile | 5 | 0 | 4/5 | 4/5 | 5.0 | 0.91 | 0.066 |
| p16 | Guadalajara from the Hospicio Cabañas, Jalisco, Mexico | 4 | 1 | 4/4 | 2/2 | 4.2 | 0.99 | 0.036 |
| p17 | Santa María Huatulco, Oaxaca, Mexico | 5 | 0 | 3/5 | 5/5 | 7.5 | 0.82 | 0.066 |

Each picture has only 3 paths per model: single pictures are too few for conclusions.

## Counts per picture and model

| Picture | Model | Correct flights | Wrongly rejected | Caught at 5 deg | Caught at 10 deg |
|---|---|---|---|---|---|
| p03 | solarwm | 3 | 1 | 1/3 | 2/2 |
| p03 | sana | 1 | 0 | 1/1 | 0/0 |
| p04 | solarwm | 3 | 2 | 1/3 | 1/3 |
| p04 | sana | 3 | 0 | 2/3 | 3/3 |
| p05 | solarwm | 2 | 0 | 2/2 | 1/1 |
| p05 | sana | 0 | 0 | 0/0 | 0/0 |
| p08 | solarwm | 3 | 1 | 1/3 | 2/3 |
| p08 | sana | 3 | 0 | 2/3 | 2/3 |
| p10 | solarwm | 3 | 1 | 3/3 | 2/2 |
| p10 | sana | 1 | 0 | 1/1 | 0/0 |
| p12 | solarwm | 3 | 0 | 2/3 | 2/3 |
| p12 | sana | 2 | 0 | 2/2 | 2/2 |
| p16 | solarwm | 3 | 1 | 3/3 | 2/2 |
| p16 | sana | 1 | 0 | 1/1 | 0/0 |
| p17 | solarwm | 2 | 0 | 1/2 | 2/2 |
| p17 | sana | 3 | 0 | 2/3 | 3/3 |

## Rank correlation

Spearman rank correlation over the 48 test clips (24 paths; path bootstrap 5000 resamples, seed 1): median reader uncertainty (unc.whole at size 0) against the size-0 deviation.

| Target | Spearman rho | 95% path-bootstrap interval |
|---|---|---|
| \|S3 gain - 0.81\| | -0.01 | [-0.27, 0.23] |
| \|S3 gain - 1\| | 0.11 | [-0.20, 0.43] |

## Post hoc: shift from development to test

On the development pictures at size 0 (correct flights), median reader gain (whole picture) is 0.74 for SolarWM and 0.65 for SANA-WM; median S3 gain is 0.84 and 0.78. On the test pictures the same medians are 0.96 and 0.85 for reader gain, and 0.99 and 0.83 for S3 gain. This upward shift on the test pictures is the likely reason for the wrong rejections at size 0; this is post hoc and nothing was refitted.

## Post hoc variant: middle 1.0, width 0.26

**POST HOC: not a result of the frozen check.** S3 with middle 1.0 and the same width 0.26 (limits 0.74 to 1.26):

| Variant | False rejections at 0 deg | Caught 5 deg (medium+steep) | Caught 7.5 deg (medium+steep) | Caught 10 deg (medium+steep) | Caught 5 deg (all) | Caught 7.5 deg (all) | Caught 10 deg (all) |
|---|---|---|---|---|---|---|---|
| S3, middle 1.0, width 0.26 | 7/36 | 12/21 | 15/21 | 18/21 | 27/36 | 27/33 | 26/29 |
