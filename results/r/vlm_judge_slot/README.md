# VLM-judge interface slot (out of scope for Track R)

A VLM-judge baseline is owned by another person. This directory is the merge point: drop their
per-clip scores into `vlm_judge_scores.csv` and they join the Track R tables on `clip_id`.

Columns (fixed; do not rename):

| column | meaning |
| --- | --- |
| `clip_id` | the clip id used everywhere else: `i02_dev_###` (simulated), `<path>__S<k>` with `generator` set (generated), `<clip>#NN` with `generator=TII` (real) |
| `generator` | `sim`, `solarwm`, `sana`, `anwm`, or the real flight name |
| `path_id` | the commanded path (generated clips only) |
| `seed` | the scene seed or draw, if the judge used one |
| `score` | the judge's anomalous-ness score, oriented HIGH = anomalous (state the orientation in `notes` if it is the opposite) |
| `judge_model` | model id and checkpoint |
| `prompt_id` | the prompt template id |
| `notes` | anything needed to interpret the score |

The file is empty on purpose: nothing in Track R fabricates a VLM score. Track R's thresholds
are set from real feasible development clips, so a judge with an acceptance rule of its own
should supply its threshold in `notes` for the R2 acceptance table.
