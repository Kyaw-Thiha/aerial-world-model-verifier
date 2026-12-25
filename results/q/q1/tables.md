# Q1 start-attitude audit — machine tables

hover test: max tilt_equiv over the first 0.5 s <= 2.0 deg, tilt_equiv = atan((|a_xy| + 0.295|v_xy|)/g)

## H04 paths

| path | family | request | tilt@f0 | tilt_eq max | hover |
| --- | --- | --- | --- | --- | --- |
| arc_5 | arc | 5 | 4.81 | 4.81 | NO |
| arc_10 | arc | 10 | 4.81 | 4.81 | NO |
| arc_20 | arc | 20 | 4.81 | 4.81 | NO |
| s_5 | s | 5 | 4.81 | 4.81 | NO |
| s_10 | s | 10 | 4.81 | 4.81 | NO |
| s_20 | s | 20 | 4.81 | 4.81 | NO |
| slalom_5 | slalom | 5 | 4.81 | 4.81 | NO |
| slalom_10 | slalom | 10 | 4.81 | 4.81 | NO |
| slalom_20 | slalom | 20 | 4.81 | 4.81 | NO |
| fig8_5 | fig8 | 5 | 4.81 | 4.81 | NO |
| fig8_10 | fig8 | 10 | 4.81 | 4.81 | NO |
| fig8_20 | fig8 | 20 | 4.81 | 4.81 | NO |
| arc_8 | arc | 8 | 4.81 | 4.81 | NO |
| s_8 | s | 8 | 4.81 | 4.81 | NO |
| slalom_8 | slalom | 8 | 4.81 | 4.81 | NO |
| fig8_8 | fig8 | 8 | 4.81 | 4.81 | NO |
| climb_turn_10 | climb_turn | 10 | 4.81 | 4.81 | NO |
| climb_turn_20 | climb_turn | 20 | 4.81 | 4.81 | NO |
| accel_brake_10 | accel_brake | 10 | 4.81 | 4.81 | NO |
| accel_brake_12 | accel_brake | 12 | 4.81 | 4.81 | NO |
| s_12 | s | 12 | 4.81 | 4.81 | NO |
| slalom_12 | slalom | 12 | 4.81 | 4.81 | NO |

H04 paths satisfying hover: 0/22; clips: 0/234

## X01 paths by model

| model | path | family | tilt@f0 | tilt_eq max | thrust band | hover |
| --- | --- | --- | --- | --- | --- | --- |
| solarwm | hover_00 | hover | 0.00 | 0.00 | ok | yes |
| solarwm | cruise_00 | cruise | 4.81 | 4.81 | ok | NO |
| solarwm | s_5 | s | 4.81 | 4.81 | ok | NO |
| solarwm | slalom_5 | slalom | 4.81 | 4.81 | ok | NO |
| solarwm | fig8_5 | fig8 | 4.81 | 4.81 | ok | NO |
| solarwm | s_10 | s | 4.81 | 4.81 | ok | NO |
| solarwm | slalom_10 | slalom | 4.81 | 4.81 | ok | NO |
| solarwm | arc_10 | arc | 4.81 | 4.81 | ok | NO |
| solarwm | arc_15 | arc | 4.81 | 4.81 | ok | NO |
| solarwm | arc_20 | arc | 4.81 | 4.81 | ok | NO |
| solarwm | arc_25 | arc | 4.81 | 4.81 | ok | NO |
| solarwm | climb_02 | climb | 4.81 | 4.81 | ok | NO |
| solarwm | climb_04 | climb | 4.81 | 4.81 | ok | NO |
| solarwm | descend_02 | descend | 4.81 | 4.81 | ok | NO |
| solarwm | descend_04 | descend | 4.81 | 4.81 | ok | NO |
| solarwm | climb_turn_10 | climb_turn | 4.81 | 4.81 | ok | NO |
| solarwm | climb_turn_20 | climb_turn | 4.81 | 4.81 | ok | NO |
| solarwm | accel_brake_10 | accel_brake | 4.81 | 4.81 | ok | NO |
| solarwm | accel_brake_20 | accel_brake | 4.81 | 4.81 | ok | NO |
| solarwm | arc_35 | arc | 4.81 | 4.81 | ok | NO |
| solarwm | slalom_25_fast | slalom_fast | 4.81 | 4.81 | ok | NO |
| solarwm | climb_turn_30 | climb_turn | 4.81 | 4.81 | ok | NO |
| solarwm | real_uzh_of1 | real | 22.30 | 29.38 | out | NO |
| solarwm | real_uzh_of3 | real | 13.56 | 16.33 | out | NO |
| sana | hover_00 | hover | 0.00 | 0.00 | ok | yes |
| sana | cruise_00 | cruise | 4.81 | 4.81 | ok | NO |
| sana | s_5 | s | 4.81 | 4.81 | ok | NO |
| sana | slalom_5 | slalom | 4.81 | 4.81 | ok | NO |
| sana | fig8_5 | fig8 | 4.81 | 4.81 | ok | NO |
| sana | s_10 | s | 4.81 | 4.81 | ok | NO |
| sana | slalom_10 | slalom | 4.81 | 4.81 | ok | NO |
| sana | arc_10 | arc | 4.81 | 4.81 | ok | NO |
| sana | arc_15 | arc | 4.81 | 4.81 | ok | NO |
| sana | arc_20 | arc | 4.81 | 4.81 | ok | NO |
| sana | arc_25 | arc | 4.81 | 4.81 | ok | NO |
| sana | climb_02 | climb | 4.81 | 4.81 | ok | NO |
| sana | climb_04 | climb | 4.81 | 4.81 | ok | NO |
| sana | descend_02 | descend | 4.81 | 4.81 | ok | NO |
| sana | descend_04 | descend | 4.81 | 4.81 | ok | NO |
| sana | climb_turn_10 | climb_turn | 4.81 | 4.81 | ok | NO |
| sana | climb_turn_20 | climb_turn | 4.81 | 4.81 | ok | NO |
| sana | accel_brake_10 | accel_brake | 4.81 | 4.81 | ok | NO |
| sana | accel_brake_20 | accel_brake | 4.81 | 4.81 | ok | NO |
| sana | arc_35 | arc | 4.81 | 4.81 | ok | NO |
| sana | slalom_25_fast | slalom_fast | 4.81 | 4.81 | ok | NO |
| sana | climb_turn_30 | climb_turn | 4.81 | 4.81 | ok | NO |
| sana | real_uzh_of1 | real | 22.30 | 29.38 | out | NO |
| sana | real_uzh_of3 | real | 13.56 | 16.33 | out | NO |
| lingbot | hover_00 | hover | 0.00 | 0.00 | ok | yes |
| lingbot | cruise_00 | cruise | 4.81 | 4.81 | ok | NO |
| lingbot | s_5 | s | 4.81 | 4.81 | ok | NO |
| lingbot | slalom_5 | slalom | 4.81 | 4.81 | ok | NO |
| lingbot | fig8_5 | fig8 | 4.81 | 4.81 | ok | NO |
| lingbot | s_10 | s | 4.81 | 4.81 | ok | NO |
| lingbot | slalom_10 | slalom | 4.81 | 4.81 | ok | NO |
| lingbot | arc_10 | arc | 4.81 | 4.81 | ok | NO |
| lingbot | arc_15 | arc | 4.81 | 4.81 | ok | NO |
| lingbot | arc_20 | arc | 4.81 | 4.81 | ok | NO |
| lingbot | arc_25 | arc | 4.81 | 4.81 | ok | NO |
| lingbot | climb_02 | climb | 4.81 | 4.81 | ok | NO |
| lingbot | climb_04 | climb | 4.81 | 4.81 | ok | NO |
| lingbot | descend_02 | descend | 4.81 | 4.81 | ok | NO |
| lingbot | descend_04 | descend | 4.81 | 4.81 | ok | NO |
| lingbot | climb_turn_10 | climb_turn | 4.81 | 4.81 | ok | NO |
| lingbot | climb_turn_20 | climb_turn | 4.81 | 4.81 | ok | NO |
| lingbot | accel_brake_10 | accel_brake | 4.81 | 4.81 | ok | NO |
| lingbot | accel_brake_20 | accel_brake | 4.81 | 4.81 | ok | NO |
| lingbot | arc_35 | arc | 4.81 | 4.81 | ok | NO |
| lingbot | slalom_25_fast | slalom_fast | 4.81 | 4.81 | ok | NO |
| lingbot | climb_turn_30 | climb_turn | 4.81 | 4.81 | ok | NO |
| lingbot | real_uzh_of1 | real | 22.30 | 29.38 | out | NO |
| lingbot | real_uzh_of3 | real | 13.56 | 16.33 | out | NO |
| anwm | hover_00 | hover | nan | 0.00 | ok | yes |
| anwm | cruise_00 | cruise | nan | 4.81 | ok | NO |
| anwm | s_5 | s | nan | 4.81 | ok | NO |
| anwm | slalom_5 | slalom | nan | 4.81 | ok | NO |
| anwm | fig8_5 | fig8 | nan | 4.81 | ok | NO |
| anwm | s_10 | s | nan | 4.81 | ok | NO |
| anwm | slalom_10 | slalom | nan | 4.81 | ok | NO |
| anwm | arc_10 | arc | nan | 4.81 | ok | NO |
| anwm | arc_15 | arc | nan | 4.81 | ok | NO |
| anwm | arc_20 | arc | nan | 4.81 | ok | NO |
| anwm | arc_25 | arc | nan | 4.81 | ok | NO |
| anwm | climb_02 | climb | nan | 4.81 | ok | NO |
| anwm | climb_04 | climb | nan | 4.81 | ok | NO |
| anwm | descend_02 | descend | nan | 4.81 | ok | NO |
| anwm | descend_04 | descend | nan | 4.81 | ok | NO |
| anwm | climb_turn_10 | climb_turn | nan | 4.81 | ok | NO |
| anwm | climb_turn_20 | climb_turn | nan | 4.81 | ok | NO |
| anwm | accel_brake_10 | accel_brake | nan | 4.81 | ok | NO |
| anwm | accel_brake_20 | accel_brake | nan | 4.81 | ok | NO |
| anwm | arc_35 | arc | nan | 4.81 | ok | NO |
| anwm | slalom_25_fast | slalom_fast | nan | 4.81 | ok | NO |
| anwm | climb_turn_30 | climb_turn | nan | 4.81 | ok | NO |
| anwm | real_uzh_of1 | real | nan | 23.77 | ok | NO |
| anwm | real_uzh_of3 | real | nan | 1.44 | ok | yes |
| solarwm | arc_20__S2 | arc | 4.81 | 4.81 | ok | NO |
| sana | arc_20__S2 | arc | 4.81 | 4.81 | ok | NO |
| lingbot | arc_20__S2 | arc | 4.81 | 4.81 | ok | NO |
| anwm | arc_20__S2 | arc | nan | 4.81 | ok | NO |
| solarwm | slalom_10__S2 | slalom | 4.81 | 4.81 | ok | NO |
| sana | slalom_10__S2 | slalom | 4.81 | 4.81 | ok | NO |
| lingbot | slalom_10__S2 | slalom | 4.81 | 4.81 | ok | NO |
| anwm | slalom_10__S2 | slalom | nan | 4.81 | ok | NO |

By model: anwm 2/26, lingbot 1/26, sana 1/26, solarwm 1/26

## Real flights (start of the recording)

| flight | fs Hz | start tilt-equiv | max tilt-equiv 0.5 s | speed max | hover |
| --- | --- | --- | --- | --- | --- |
| outdoor_forward_1 | 500.0 | 0.42 | 0.42 | 0.01 | yes |
| outdoor_forward_3 | 500.0 | 0.24 | 0.24 | 0.01 | yes |
| outdoor_forward_5 | 500.0 | 1.98 | 8.85 | 0.43 | NO |
| outdoor_45_1 | 500.0 | 0.51 | 0.51 | 0.03 | yes |
| flight-01a-ellipse | 274.7 | 0.50 | 0.50 | 0.01 | yes |
| flight-04a-ellipse | 274.7 | 0.59 | 0.59 | 0.02 | yes |
| flight-13a-trackRATM | 274.7 | 0.01 | 0.09 | 0.00 | yes |
| flight-01p-ellipse | 274.7 | 0.02 | 0.02 | 0.00 | yes |
| flight-07p-lemniscate | 274.7 | 0.10 | 1.45 | 0.07 | yes |
| flight-16p-trackRATM | 274.7 | 12.80 | 69.16 | 7.43 | NO |
