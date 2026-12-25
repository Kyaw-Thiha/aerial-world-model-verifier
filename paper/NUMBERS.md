# Numbers in the paper and where they come from

Every measured or definitional number in `paper/` is listed below with the file it comes from and
how it is obtained. Equation, table, and section numbers; task labels (Tasks 2-6); seed labels
42/43; scene/arm labels such as H04 and A/B/C; frame indices; metric names such as AUC@30; and
symbols such as $e_3$ are labels, not measurements. Numbers drawn inside figures are computed
directly from the source files listed in the figure rows. All paths are relative to the
repository root unless shown as absolute, and every source file listed here exists.

| Number / value in paper | Paper location | Source file | How obtained |
| --- | --- | --- | --- |
| 160 hover-start clips; 55 SANA-WM; 105 SolarWM-5B; 81 frames | Abstract; Sec. V | `docs/scoring_rule_t01.md` | First paragraph: 160 clips in T01 (55 SANA-WM, 105 SolarWM-5B, 81 frames each). |
| 105 eligible T01 clips; 33 paths; 36 SANA-WM; 69 SolarWM-5B | Sec. V; Table `tab:t01prov` | `results/t3/agreement.json` | `n_clips` and `n_paths` per model in `results/t3/agreement.json` (36 + 69 = 105; both on 33 paths). |
| k_d = 0.295 | Sec. II | `experiments/h04_paths.py`; `experiments/t01_paths.py` | Constant `K_D = 0.295` in `experiments/h04_paths.py`; `experiments/t01_paths.py` uses `x01.K_D = 0.295`. |
| H04 start: V0 = 2.8 m/s; T0 = 1.0 s; frame 0 drag pitch about 4.8 degrees | Sec. II; Sec. VII | `experiments/h04_paths.py`; `src/physics/flatness.py` | Constants `V0 = 2.8`, `T0 = 1.0`; `G0 = 9.81`; start drag pitch is `degrees(atan(k_d V0 / g))` = 4.8129 deg with `k_d` = 0.295. |
| H04 control: 72 clips, 20 paths per arm | Abstract; Sec. V; Table `tab:h04`; Fig. `fig:h04arms` | `results/t3/control.json` | `arms.*.n_clips` = 72 and `n_paths` = 20 for A_flatness, B_level, C_mirrored_roll. |
| Fig. `fig:h04arms`: per-clip gain by arm, 72 eligible clips per arm | Sec. V; Fig. `fig:h04arms` | `results/t3/control.csv`; `paper/figures/make_figures.py` | `eligible == True` rows grouped by `arm`; scatter of `gain`, horizontal bar = median, annotations = medians. |
| Fig. `fig:t01methods`: reader vs camera gain, 105 eligible clips | Sec. V; Fig. `fig:t01methods` | `results/t01/tilt_gain.csv`; `results/t3/t01_detail.csv`; `paper/figures/make_figures.py` | Join on `model,tag,clip_id` where both files have `eligible == True`; scatter of reader `gain` against camera `gain`. |
| H04 A correct: median gain 0.889 [0.842, 1.064]; roll 0.819 | Abstract; Sec. V; Table `tab:h04` | `results/t3/control.json` | `arms.A_flatness`: `median_gain` 0.8887, `lo` 0.8417, `hi` 1.0643, `median_roll_gain` 0.8189. |
| H04 B level: median gain -0.0004 [-0.024, 0.029]; roll -0.003 | Abstract; Sec. V; Table `tab:h04` | `results/t3/control.json` | `arms.B_level`: `median_gain` -0.00037, `lo` -0.02432, `hi` 0.02875, `median_roll_gain` -0.00283. |
| H04 C mirrored roll: median gain 0.373 [0.173, 0.518]; roll -0.786 | Abstract; Sec. V; Table `tab:h04` | `results/t3/control.json` | `arms.C_mirrored_roll`: `median_gain` 0.3733, `lo` 0.1726, `hi` 0.5176, `median_roll_gain` -0.7863. |
| H04 control limit: level below 0.2; mirrored-roll roll gain below 0 | Sec. V | `reports/T3_second_method.md` | Section "Question and pre-registered rule", control limit copied from the handoff. |
| T01 command fault: one-frame about 180-degree yaw flip, between frames 6 and 10 | Abstract; Sec. I; Sec. V; Sec. VII | `/home/kevin/.local/state/coordinate/awmv-20261225-002628/briefs/t3b.md` | Coordinator's command-fault brief: one-frame yaw flip of about 180 deg at frame 6 (back by frame 10), delivered to both generators; H04 clean. |
| T01 provisional: SANA-WM reader 0.672 [0.620, 0.812]; camera motion 0.481 [0.381, 0.547]; difference 0.190; Spearman -0.065 | Sec. V; Table `tab:t01prov` | `results/t3/agreement.json` | First entry: `reader_median` 0.67185, `reader_lo` 0.61965, `reader_hi` 0.8115, `camera_median` 0.48136, `camera_lo` 0.38086, `camera_hi` 0.54679, `abs_diff` 0.19049, `spearman` -0.0651. |
| T01 provisional: SolarWM-5B reader 0.619 [0.554, 0.681]; camera motion 0.684 [0.562, 0.924]; difference 0.065; Spearman 0.386 | Sec. V; Table `tab:t01prov` | `results/t3/agreement.json` | Second entry: `reader_median` 0.619, `reader_lo` 0.5543, `reader_hi` 0.68073, `camera_median` 0.68402, `camera_lo` 0.56239, `camera_hi` 0.92401, `abs_diff` 0.06502, `spearman` 0.38582. |
| T01 path following: none of the eligible clips passes the R2 rule | Sec. IV; Sec. V; Sec. VII | `results/t3/path_following.json` | Both models: `following_clips` = 0; listed eligible counts 36 and 69. |
| Gain 1 = right, 0 = none, below 0 = wrong direction | Sec. III | `docs/scoring_rule_t01.md` | Section "Main score": "1 is the right amount of tilt, 0 is none, below 0 is tilt the wrong way." |
| 24 frames; 2 degrees spread; 12 frames; 20%; 10 degrees | Sec. III | `docs/scoring_rule_t01.md` | Section "Fixed in advance", eligibility rule. |
| 0.5 to 1.5 clip band | Sec. III | `docs/scoring_rule_t01.md` | Section "Fixed in advance": "fits" if gain is 0.5 to 1.5. |
| 5,000 resamples; seed 1; 95% interval | Sec. III; Table captions | `docs/scoring_rule_t01.md` | Section "Fixed in advance": unit path; 95% interval from 5,000 resamples of paths, seed 1. |
| 0.7 under-tilt threshold; 0.7 to 1.3 about-right band | Sec. III | `docs/scoring_rule_t01.md` | Section "Fixed in advance", model verdict words. |
| 25-path set | Sec. III; Sec. VI; Sec. VII | `docs/ERRATA.md` | Errata items 1 and 2 name the earlier 25-path set. |
| 224 px centre crop; 112 px focal prior | Sec. IV | `reports/X1_generator_breadth.md` | Section "Setup", line 86: GeoCalib 224 px centre crop, f = 112 px. |
| 0.86 reader on correct simulated flights; 1 target | Sec. IV; Sec. VII | `docs/scoring_rule_t01.md` | Section "Limits known now": reader reads about 0.86 on correct simulated flights, so 0.86 rather than 1 is what a correct model would score. |
| 240 px SolarWM; 352 px SANA-WM | Sec. IV; Sec. V; Sec. VII | `docs/decisions.md` | Section "Task 2: the camera SolarWM assumes...": input picture focal 240 px at 864x480; SANA-WM told 352 px. |
| 436 px SolarWM default; 240 px input; 1.8x mismatch; 352 px SANA-WM | Sec. V; Sec. VII | `docs/decisions.md` | Task 2 section: fixed camera about 436 px horizontally against 240 px input picture, 1.8 times longer; SANA-WM 352 px. |
| Existing metrics: accepts 19 of 21 measurable SolarWM/SANA clips; 16 of those 19 under old score | Sec. VI | `docs/ERRATA.md` | Item 2 quotes `reports/R2_generated_pass_fail.md`, lines 11-15 (19 of 21, 16 of 19). |
| Existing metrics: 8 of 19 accepted measurable clips fail corrected band; 1 SANA-WM, 7 SolarWM-5B; tags full and d42 (seed 42) | Sec. VI | `results/x01/tilt_gain.csv`; `results/r/r2_clips.csv` | Join on model and `clip_id`; R2 measurable (`testable == true`) SolarWM/SANA clips; accepted = `B1_pass` (19 of 21); SANA tag `full`, SolarWM tag `d42`; count corrected gain outside [0.5, 1.5] (8 of 19). Details and clip list in `docs/ERRATA.md` item 2. |
| Search through December 2026; no published check found | Sec. VI | `docs/related_work_2026-12.md` | Opening paragraph: search through 25 December 2026, result "SAME CHECK PUBLISHED: NO". |
