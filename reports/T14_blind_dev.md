# T14 blind spots: late tilt and constant offset

Development clips only. Rule: configs/t14_blind_prereg.yaml.

## Counts

Correct zero_0 clips: 96, paths: 48.
- sana: 29 clips; gentle 7, medium 15, steep 7.
- solarwm: 67 clips; gentle 15, medium 31, steep 21.

## Findings

Joint rules that meet at most 5% wrong rejections: 15 of 27 variants.
- s3+late+offset: meets in 3 of 9 variants; alphas 0.01.
- s3+late: meets in 9 of 9 variants; alphas 0.015, 0.02.
- s3+offset: meets in 3 of 9 variants; alphas 0.02.
- shared reading: late_camera added; late_s3 added; late_reader added; offset limit.
- per_model reading: late_camera note; late_s3 note; late_reader note; offset limit.
- centre_per_model reading: late_camera note; late_s3 note; late_reader note; offset limit.

## Solo checks at 5%

| variant | check | correct rejected | rate |
|---|---|---|---|
| shared | s3 | 6 of 96 | 0.062 |
| shared | late_camera | 6 of 96 | 0.062 |
| shared | late_s3 | 6 of 96 | 0.062 |
| shared | late_reader | 6 of 96 | 0.062 |
| shared | offset | 6 of 96 | 0.062 |
| per_model | s3 | 6 of 96 | 0.062 |
| per_model | late_camera | 7 of 96 | 0.073 |
| per_model | late_s3 | 7 of 96 | 0.073 |
| per_model | late_reader | 7 of 96 | 0.073 |
| per_model | offset | 7 of 96 | 0.073 |
| centre_per_model | s3 | 5 of 96 | 0.052 |
| centre_per_model | late_camera | 6 of 96 | 0.062 |
| centre_per_model | late_s3 | 6 of 96 | 0.062 |
| centre_per_model | late_reader | 6 of 96 | 0.062 |
| centre_per_model | offset | 7 of 96 | 0.073 |

## Late tilt rates

Rates are held-out by path at alpha 0.05. Early and late signs are together. Each population cell is caught of n (rate).

| variant | method | size s | mean deg | share % | all | solarwm | sana | gentle | medium | steep |
|---|---|---|---|---|---|---|---|---|---|---|
| shared | camera | 0.12 | 2.97 | 17.6 | 32 of 192 (0.167) | 23 of 134 (0.172) | 9 of 58 (0.155) | 9 of 44 (0.205) | 16 of 92 (0.174) | 7 of 56 (0.125) |
| shared | camera | 0.25 | 6.11 | 36.2 | 154 of 192 (0.802) | 105 of 134 (0.784) | 49 of 58 (0.845) | 34 of 44 (0.773) | 71 of 92 (0.772) | 49 of 56 (0.875) |
| shared | camera | 0.5 | 11.75 | 69.6 | 190 of 192 (0.990) | 132 of 134 (0.985) | 58 of 58 (1.000) | 44 of 44 (1.000) | 92 of 92 (1.000) | 54 of 56 (0.964) |
| shared | s3 | 0.12 | 2.97 | 17.6 | 10 of 192 (0.052) | 8 of 134 (0.060) | 2 of 58 (0.034) | 5 of 44 (0.114) | 2 of 92 (0.022) | 3 of 56 (0.054) |
| shared | s3 | 0.25 | 6.11 | 36.2 | 73 of 192 (0.380) | 52 of 134 (0.388) | 21 of 58 (0.362) | 22 of 44 (0.500) | 33 of 92 (0.359) | 18 of 56 (0.321) |
| shared | s3 | 0.5 | 11.75 | 69.6 | 186 of 192 (0.969) | 130 of 134 (0.970) | 56 of 58 (0.966) | 41 of 44 (0.932) | 91 of 92 (0.989) | 54 of 56 (0.964) |
| shared | reader | 0.12 | 2.97 | 17.6 | 11 of 192 (0.057) | 9 of 134 (0.067) | 2 of 58 (0.034) | 5 of 44 (0.114) | 4 of 92 (0.043) | 2 of 56 (0.036) |
| shared | reader | 0.25 | 6.11 | 36.2 | 24 of 192 (0.125) | 20 of 134 (0.149) | 4 of 58 (0.069) | 10 of 44 (0.227) | 8 of 92 (0.087) | 6 of 56 (0.107) |
| shared | reader | 0.5 | 11.75 | 69.6 | 156 of 192 (0.812) | 105 of 134 (0.784) | 51 of 58 (0.879) | 32 of 44 (0.727) | 77 of 92 (0.837) | 47 of 56 (0.839) |
| per_model | camera | 0.12 | 2.97 | 17.6 | 33 of 192 (0.172) | 23 of 134 (0.172) | 10 of 58 (0.172) | 10 of 44 (0.227) | 16 of 92 (0.174) | 7 of 56 (0.125) |
| per_model | camera | 0.25 | 6.11 | 36.2 | 155 of 192 (0.807) | 105 of 134 (0.784) | 50 of 58 (0.862) | 34 of 44 (0.773) | 72 of 92 (0.783) | 49 of 56 (0.875) |
| per_model | camera | 0.5 | 11.75 | 69.6 | 190 of 192 (0.990) | 132 of 134 (0.985) | 58 of 58 (1.000) | 44 of 44 (1.000) | 92 of 92 (1.000) | 54 of 56 (0.964) |
| per_model | s3 | 0.12 | 2.97 | 17.6 | 12 of 192 (0.062) | 8 of 134 (0.060) | 4 of 58 (0.069) | 6 of 44 (0.136) | 3 of 92 (0.033) | 3 of 56 (0.054) |
| per_model | s3 | 0.25 | 6.11 | 36.2 | 83 of 192 (0.432) | 52 of 134 (0.388) | 31 of 58 (0.534) | 22 of 44 (0.500) | 41 of 92 (0.446) | 20 of 56 (0.357) |
| per_model | s3 | 0.5 | 11.75 | 69.6 | 189 of 192 (0.984) | 131 of 134 (0.978) | 58 of 58 (1.000) | 43 of 44 (0.977) | 92 of 92 (1.000) | 54 of 56 (0.964) |
| per_model | reader | 0.12 | 2.97 | 17.6 | 13 of 192 (0.068) | 9 of 134 (0.067) | 4 of 58 (0.069) | 5 of 44 (0.114) | 5 of 92 (0.054) | 3 of 56 (0.054) |
| per_model | reader | 0.25 | 6.11 | 36.2 | 50 of 192 (0.260) | 19 of 134 (0.142) | 31 of 58 (0.534) | 15 of 44 (0.341) | 23 of 92 (0.250) | 12 of 56 (0.214) |
| per_model | reader | 0.5 | 11.75 | 69.6 | 165 of 192 (0.859) | 108 of 134 (0.806) | 57 of 58 (0.983) | 36 of 44 (0.818) | 81 of 92 (0.880) | 48 of 56 (0.857) |
| centre_per_model | camera | 0.12 | 2.97 | 17.6 | 30 of 192 (0.156) | 23 of 134 (0.172) | 7 of 58 (0.121) | 9 of 44 (0.205) | 14 of 92 (0.152) | 7 of 56 (0.125) |
| centre_per_model | camera | 0.25 | 6.11 | 36.2 | 153 of 192 (0.797) | 105 of 134 (0.784) | 48 of 58 (0.828) | 34 of 44 (0.773) | 71 of 92 (0.772) | 48 of 56 (0.857) |
| centre_per_model | camera | 0.5 | 11.75 | 69.6 | 190 of 192 (0.990) | 132 of 134 (0.985) | 58 of 58 (1.000) | 44 of 44 (1.000) | 92 of 92 (1.000) | 54 of 56 (0.964) |
| centre_per_model | s3 | 0.12 | 2.97 | 17.6 | 10 of 192 (0.052) | 8 of 134 (0.060) | 2 of 58 (0.034) | 5 of 44 (0.114) | 2 of 92 (0.022) | 3 of 56 (0.054) |
| centre_per_model | s3 | 0.25 | 6.11 | 36.2 | 71 of 192 (0.370) | 52 of 134 (0.388) | 19 of 58 (0.328) | 21 of 44 (0.477) | 32 of 92 (0.348) | 18 of 56 (0.321) |
| centre_per_model | s3 | 0.5 | 11.75 | 69.6 | 186 of 192 (0.969) | 130 of 134 (0.970) | 56 of 58 (0.966) | 41 of 44 (0.932) | 91 of 92 (0.989) | 54 of 56 (0.964) |
| centre_per_model | reader | 0.12 | 2.97 | 17.6 | 10 of 192 (0.052) | 9 of 134 (0.067) | 1 of 58 (0.017) | 5 of 44 (0.114) | 3 of 92 (0.033) | 2 of 56 (0.036) |
| centre_per_model | reader | 0.25 | 6.11 | 36.2 | 25 of 192 (0.130) | 19 of 134 (0.142) | 6 of 58 (0.103) | 9 of 44 (0.205) | 10 of 92 (0.109) | 6 of 56 (0.107) |
| centre_per_model | reader | 0.5 | 11.75 | 69.6 | 163 of 192 (0.849) | 108 of 134 (0.806) | 55 of 58 (0.948) | 36 of 44 (0.818) | 80 of 92 (0.870) | 47 of 56 (0.839) |

## Constant offset rates

Rates are held-out by path at alpha 0.05. Both signs are together.

| variant | axis | size deg | share % | all | solarwm | sana | gentle | medium | steep |
|---|---|---|---|---|---|---|---|---|---|
| shared | roll | 3 | 21.9 | 17 of 192 (0.089) | 17 of 134 (0.127) | 0 of 58 (0.000) | 0 of 44 (0.000) | 8 of 92 (0.087) | 9 of 56 (0.161) |
| shared | roll | 5 | 36.5 | 30 of 192 (0.156) | 27 of 134 (0.201) | 3 of 58 (0.052) | 2 of 44 (0.045) | 17 of 92 (0.185) | 11 of 56 (0.196) |
| shared | roll | 8 | 58.5 | 102 of 192 (0.531) | 73 of 134 (0.545) | 29 of 58 (0.500) | 24 of 44 (0.545) | 49 of 92 (0.533) | 29 of 56 (0.518) |
| shared | roll | 10 | 73.1 | 155 of 192 (0.807) | 103 of 134 (0.769) | 52 of 58 (0.897) | 39 of 44 (0.886) | 73 of 92 (0.793) | 43 of 56 (0.768) |
| shared | pitch | 3 | 21.9 | 11 of 192 (0.057) | 11 of 134 (0.082) | 0 of 58 (0.000) | 0 of 44 (0.000) | 3 of 92 (0.033) | 8 of 56 (0.143) |
| shared | pitch | 5 | 36.5 | 13 of 192 (0.068) | 13 of 134 (0.097) | 0 of 58 (0.000) | 0 of 44 (0.000) | 5 of 92 (0.054) | 8 of 56 (0.143) |
| shared | pitch | 8 | 58.5 | 20 of 192 (0.104) | 20 of 134 (0.149) | 0 of 58 (0.000) | 2 of 44 (0.045) | 8 of 92 (0.087) | 10 of 56 (0.179) |
| shared | pitch | 10 | 73.1 | 36 of 192 (0.188) | 34 of 134 (0.254) | 2 of 58 (0.034) | 9 of 44 (0.205) | 12 of 92 (0.130) | 15 of 56 (0.268) |
| per_model | roll | 3 | 21.9 | 40 of 192 (0.208) | 15 of 134 (0.112) | 25 of 58 (0.431) | 4 of 44 (0.091) | 22 of 92 (0.239) | 14 of 56 (0.250) |
| per_model | roll | 5 | 36.5 | 67 of 192 (0.349) | 22 of 134 (0.164) | 45 of 58 (0.776) | 13 of 44 (0.295) | 33 of 92 (0.359) | 21 of 56 (0.375) |
| per_model | roll | 8 | 58.5 | 125 of 192 (0.651) | 67 of 134 (0.500) | 58 of 58 (1.000) | 27 of 44 (0.614) | 63 of 92 (0.685) | 35 of 56 (0.625) |
| per_model | roll | 10 | 73.1 | 154 of 192 (0.802) | 96 of 134 (0.716) | 58 of 58 (1.000) | 39 of 44 (0.886) | 74 of 92 (0.804) | 41 of 56 (0.732) |
| per_model | pitch | 3 | 21.9 | 36 of 192 (0.188) | 13 of 134 (0.097) | 23 of 58 (0.397) | 5 of 44 (0.114) | 15 of 92 (0.163) | 16 of 56 (0.286) |
| per_model | pitch | 5 | 36.5 | 62 of 192 (0.323) | 15 of 134 (0.112) | 47 of 58 (0.810) | 11 of 44 (0.250) | 29 of 92 (0.315) | 22 of 56 (0.393) |
| per_model | pitch | 8 | 58.5 | 78 of 192 (0.406) | 20 of 134 (0.149) | 58 of 58 (1.000) | 16 of 44 (0.364) | 37 of 92 (0.402) | 25 of 56 (0.446) |
| per_model | pitch | 10 | 73.1 | 88 of 192 (0.458) | 30 of 134 (0.224) | 58 of 58 (1.000) | 21 of 44 (0.477) | 39 of 92 (0.424) | 28 of 56 (0.500) |
| centre_per_model | roll | 3 | 21.9 | 17 of 192 (0.089) | 17 of 134 (0.127) | 0 of 58 (0.000) | 0 of 44 (0.000) | 8 of 92 (0.087) | 9 of 56 (0.161) |
| centre_per_model | roll | 5 | 36.5 | 27 of 192 (0.141) | 25 of 134 (0.187) | 2 of 58 (0.034) | 0 of 44 (0.000) | 16 of 92 (0.174) | 11 of 56 (0.196) |
| centre_per_model | roll | 8 | 58.5 | 96 of 192 (0.500) | 69 of 134 (0.515) | 27 of 58 (0.466) | 20 of 44 (0.455) | 47 of 92 (0.511) | 29 of 56 (0.518) |
| centre_per_model | roll | 10 | 73.1 | 148 of 192 (0.771) | 98 of 134 (0.731) | 50 of 58 (0.862) | 38 of 44 (0.864) | 69 of 92 (0.750) | 41 of 56 (0.732) |
| centre_per_model | pitch | 3 | 21.9 | 13 of 192 (0.068) | 13 of 134 (0.097) | 0 of 58 (0.000) | 0 of 44 (0.000) | 3 of 92 (0.033) | 10 of 56 (0.179) |
| centre_per_model | pitch | 5 | 36.5 | 15 of 192 (0.078) | 15 of 134 (0.112) | 0 of 58 (0.000) | 0 of 44 (0.000) | 5 of 92 (0.054) | 10 of 56 (0.179) |
| centre_per_model | pitch | 8 | 58.5 | 22 of 192 (0.115) | 22 of 134 (0.164) | 0 of 58 (0.000) | 2 of 44 (0.045) | 8 of 92 (0.087) | 12 of 56 (0.214) |
| centre_per_model | pitch | 10 | 73.1 | 42 of 192 (0.219) | 38 of 134 (0.284) | 4 of 58 (0.069) | 10 of 44 (0.227) | 15 of 92 (0.163) | 17 of 56 (0.304) |

Early and late signs apart, and every population, are in late_rates.csv; offset signs apart in offset_rates.csv.


## Joint rules

| variant | late method | members | alpha | correct rejected | rate | S3 share at 80 before | after | meets 5% |
|---|---|---|---|---|---|---|---|---|
| shared | camera | s3+late+offset | 0.01 | 3 of 96 | 0.031 | 75.1 | 123.4 | True |
| shared | camera | s3+late | 0.02 | 3 of 96 | 0.031 | 75.1 | 85.9 | True |
| shared | camera | s3+offset | 0.02 | 4 of 96 | 0.042 | 75.1 | 85.9 | True |
| shared | s3 | s3+late+offset | 0.01 | 3 of 96 | 0.031 | 75.1 | 123.4 | True |
| shared | s3 | s3+late | 0.02 | 3 of 96 | 0.031 | 75.1 | 85.9 | True |
| shared | s3 | s3+offset | 0.02 | 4 of 96 | 0.042 | 75.1 | 85.9 | True |
| shared | reader | s3+late+offset | 0.01 | 4 of 96 | 0.042 | 75.1 | 123.4 | True |
| shared | reader | s3+late | 0.02 | 3 of 96 | 0.031 | 75.1 | 85.9 | True |
| shared | reader | s3+offset | 0.02 | 4 of 96 | 0.042 | 75.1 | 85.9 | True |
| per_model | camera | s3+late+offset | 0 | 8 of 96 | 0.083 | 65.4 | none | False |
| per_model | camera | s3+late | 0.015 | 3 of 96 | 0.031 | 65.4 | none | True |
| per_model | camera | s3+offset | 0 | 7 of 96 | 0.073 | 65.4 | none | False |
| per_model | s3 | s3+late+offset | 0 | 7 of 96 | 0.073 | 65.4 | none | False |
| per_model | s3 | s3+late | 0.015 | 3 of 96 | 0.031 | 65.4 | none | True |
| per_model | s3 | s3+offset | 0 | 7 of 96 | 0.073 | 65.4 | none | False |
| per_model | reader | s3+late+offset | 0 | 8 of 96 | 0.083 | 65.4 | none | False |
| per_model | reader | s3+late | 0.015 | 4 of 96 | 0.042 | 65.4 | none | True |
| per_model | reader | s3+offset | 0 | 7 of 96 | 0.073 | 65.4 | none | False |
| centre_per_model | camera | s3+late+offset | 0 | 5 of 96 | 0.052 | 65.4 | none | False |
| centre_per_model | camera | s3+late | 0.02 | 3 of 96 | 0.031 | 65.4 | 84.4 | True |
| centre_per_model | camera | s3+offset | 0 | 5 of 96 | 0.052 | 65.4 | none | False |
| centre_per_model | s3 | s3+late+offset | 0 | 5 of 96 | 0.052 | 65.4 | none | False |
| centre_per_model | s3 | s3+late | 0.02 | 3 of 96 | 0.031 | 65.4 | 84.4 | True |
| centre_per_model | s3 | s3+offset | 0 | 5 of 96 | 0.052 | 65.4 | none | False |
| centre_per_model | reader | s3+late+offset | 0 | 6 of 96 | 0.062 | 65.4 | none | False |
| centre_per_model | reader | s3+late | 0.02 | 3 of 96 | 0.031 | 65.4 | 84.4 | True |
| centre_per_model | reader | s3+offset | 0 | 5 of 96 | 0.052 | 65.4 | none | False |

## Reading

| variant | check | late method | size at 80% | joint alpha | joint wrong | category |
|---|---|---|---|---|---|---|
| shared | late_camera | camera | 0.25 | 0.01 | 3 of 96 | added |
| shared | late_s3 | s3 | 0.5 | 0.01 | 3 of 96 | added |
| shared | late_reader | reader | 0.5 | 0.01 | 4 of 96 | added |
| shared | offset | camera | none | 0.01 | 3 of 96 | limit |
| shared | offset | s3 | none | 0.01 | 3 of 96 | limit |
| shared | offset | reader | none | 0.01 | 4 of 96 | limit |
| per_model | late_camera | camera | 0.25 | 0 | 8 of 96 | note |
| per_model | late_s3 | s3 | 0.5 | 0 | 7 of 96 | note |
| per_model | late_reader | reader | 0.5 | 0 | 8 of 96 | note |
| per_model | offset | camera | none | 0 | 8 of 96 | limit |
| per_model | offset | s3 | none | 0 | 7 of 96 | limit |
| per_model | offset | reader | none | 0 | 8 of 96 | limit |
| centre_per_model | late_camera | camera | 0.5 | 0 | 5 of 96 | note |
| centre_per_model | late_s3 | s3 | 0.5 | 0 | 5 of 96 | note |
| centre_per_model | late_reader | reader | 0.5 | 0 | 6 of 96 | note |
| centre_per_model | offset | camera | none | 0 | 5 of 96 | limit |
| centre_per_model | offset | s3 | none | 0 | 5 of 96 | limit |
| centre_per_model | offset | reader | none | 0 | 6 of 96 | limit |

## Confirmation on real frames

| level | method | axis | within | median signed diff | median abs diff | max abs diff |
|---|---|---|---|---|---|---|
| constp_5 | reader | pitch | 3 of 10 | -0.0763 | 0.6301 | 2.4458 |
| constp_8 | reader | pitch | 1 of 10 | -0.5798 | 0.8346 | 4.7151 |
| constr_5 | reader | roll | 5 of 10 | -0.3583 | 0.3583 | 1.9426 |
| constr_8 | reader | roll | 4 of 10 | -0.4260 | 0.4260 | 2.9074 |
| late_4 | camera |  | 1 of 10 | -0.0425 | 0.0725 | 0.5600 |
| late_4 | reader |  | 0 of 10 | -0.0600 | 0.0650 | 0.3150 |
| late_4 | s3 |  | 2 of 10 | -0.0550 | 0.0600 | 0.1250 |

Differences are measured minus expected. Per clip numbers are in results/t14/blind/confirmation.csv.

## Files

- results/t14/blind/solo_checks.csv
- results/t14/blind/late_rates.csv
- results/t14/blind/offset_rates.csv
- results/t14/blind/joint.csv
- results/t14/blind/reading.csv
- results/t14/blind/confirmation.csv
- results/t14/blind/summary.json
- reports/T14_blind_dev.md
