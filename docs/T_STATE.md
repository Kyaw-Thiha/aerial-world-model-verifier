# Track T state — generator scale-up on a hover-start path set

Branch `track-t-generator-scaleup` (worktree `~/Documents/Projects/awmv-t`), from
`track-x-final-pipeline` at `42a0b9e`. Handoff 36. Ceiling **35 USD**.

## Read this first

* Frozen hashes verified at start: `configs/sim_splits_frozen.json` `cdf66e28…` and
  `configs/sim_prereg.yaml` `245b68bf…` — both match the handoff. `configs/x_final_frozen.yaml`
  `0d10597b…` also matches.
* There is **no `track-q` branch on the remote** (the local `track-q-start-power` is a stale copy of
  `track-x-final-pipeline` at `42a0b9e`, no Q files). Track Q has published no hover-start
  thresholds, so the thresholds in `configs/t01_prereg.yaml` are derived from the physics there
  (0.2 m/s, 0.2 m/s², 1.0 deg) and the paths satisfy them by construction. Recorded in
  `docs/decisions.md`.
* No `.env` in this worktree; `HF_TOKEN` is not needed because every weight this track uses is
  already on a Modal volume (`awmv-h2-weights/solarwm`, `awmv-x-weights/sana`, `awmv-b-weights/slim`).

## Done

* `configs/t01_prereg.yaml` — pre-registration (paths, protocol, statistics, costs, cut order,
  stop rules), committed at `2d88e2b` **before any clip existed**.
* `experiments/t01_paths.py` → `results/t01/paths_summary.json` (committed) and
  `results/t01/paths.npz` (gitignored); per-model inputs under `data/t01/` (gitignored).
  50 paths, 43 testable camera / 45 testable ANWM, 26 testable at >= 15 deg, 48/50 in X01's design
  envelope (the two 35/42 deg arcs are descriptive controls inside Track P's real-flight envelope),
  0 hover failures.
* Apps (copies of X01's with the input dir, output prefix and app name changed):
  `remote/t01_solarwm.py`, `remote/t01_sana.py`, `remote/t01_anwm.py`, `remote/t01_readers.py`,
  `remote/t01_rotations.py`, `remote/t01_collect.py`. Scripts `scripts/t01_run.sh`,
  `scripts/t01_read.sh`, `scripts/t01_pull.sh`.
* Probes: SolarWM 1 clip 179 s (with load), SANA 1 clip 145.7 s, ANWM load smoke ok. All three
  write to `awmv-t-results/t01/<model>/<tag>/`.

## Generation: complete

| app | run | requested | delivered | usable |
| --- | --- | --- | --- | --- |
| awmv-t-solarwm | `s42` (55 samples, 6 containers) | 55 | 55 | 55 |
| awmv-t-solarwm | `s43` (50 S1 paths, 5 containers) | 50 | 50 | 50 |
| awmv-t-sana | `s42` (4 shards, shard 0 relaunched after the foreground client was killed) | 55 | 55 | 55 |
| awmv-t-anwm | `/r/t01/anwm/s0` seed 0 (3 shards) | 55 | 55 | **0 (all frames black)** |
| awmv-t-anwm | `/r/t01/anwm/s1` seed 1 (3 shards) | 55 | 55 | **0 (all frames black)** |
| awmv-t-readers | 5 (model, tag) pairs x 4 shards | 270 clips | 270 | - |
| awmv-t-rotations | solarwm s42/s43, sana s42, anwm s0/s1 | 270 clips | 270 | - |
| awmv-t-voyager | `smoke1`-`smoke11` | 3 | **0** | Part 2, one attempt, stopped |

## Superseded: launch table (kept for the app IDs)

| app | run | shards | started |
| --- | --- | --- | --- |
| awmv-t-solarwm | tag `s42`, all 55 samples | 6 | 2026-11-29 02:02 EST |
| awmv-t-solarwm | tag `s43`, the 50 S1 paths | 5 | 02:02 |
| awmv-t-sana | tag `s42`, all 55 | 4 | 02:03 |
| awmv-t-anwm | `/r/t01/anwm/s0`, seed 0, 55 specs | 3 | 02:05 |
| awmv-t-anwm | `/r/t01/anwm/s1`, seed 1, 55 specs | 3 | 02:06 |

## Next (for whoever picks this up)

1. **ANWM's black clip** is the open defect: root cause is in the X01 spec/rollout construction,
   not in ANWM (H01's clips on the same rollout have content). Four diagnostic start states are in
   `awmv-t-results:/t01/anwm/diag/`; compare `context_inputs` with H01's spec shape next.
2. The confirmatory Check A run over this set belongs to Track U. Clips, reader rows and DPVO
   poses are all in place under `awmv-t-results:/t01/`.
3. If Track Q later publishes hover-start thresholds, re-screen the stored arrays
   (`results/t01/paths.npz` fields `hover`); no regeneration is needed.
4. The Voyager attempt would need a flash-attn that matches torch 2.4 on cp311 (build from source
   with clang) and a path family that does not yaw (single-view point-cloud conditioning).

## Spend

Estimate posted in the pre-registration: 30.0 USD including the 4.0 replacement attempt; ceiling
35. **Actual: 25.11 USD** (SolarWM 4.60, SANA 6.76, ANWM 8.39, readers 2.24, rotations 1.33,
Voyager 1.77, collect 0.02) from `modal billing report`, snapshot in `results/t/billing.json`.

## Exact resume command

```
cd ~/Documents/Projects/awmv-t && \
  pixi run modal app list | grep awmv-t && \
  pixi run modal volume ls awmv-t-results t01/solarwm/s42 | wc -l && \
  pixi run modal billing report --start 2026-11-29 --json | tail -20
```

