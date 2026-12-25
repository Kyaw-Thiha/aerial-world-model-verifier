#!/usr/bin/env bash
# T01: the exact commands of the Track T generation campaign, in the order they are run.
# Everything runs on Modal; nothing here writes outside the awmv-t-* volume, results/t01/ and
# data/t01/.
#
# Note: there is no .env in this worktree (the HF token lives only in this shell when needed), so
# this script does not source one; the weights it uses are already on the Modal volumes.
set -euo pipefail
cd "$(dirname "$0")/.."

# 0. the path set (local, CPU)
pixi run python experiments/t01_paths.py

# 1. probes (one clip per model, to price the campaign before committing)
pixi run modal run remote/t01_solarwm.py::main --tag probe42 --ids arc_10__S1 \
  --chunks 1 --sub 1 --seed 42 --wait
pixi run modal run remote/t01_sana.py::main --mode run --tag probe --ids arc_10__S1 \
  --shard 0 --shards 1 --step 20
pixi run modal run remote/t01_anwm.py::smoke

# 2. generation
# SolarWM: seed 42 on all 55 samples, seed 43 on the 50 S1 paths (the scene swaps are one seed)
pixi run modal run remote/t01_solarwm.py::main --tag s42 --chunks 6 --sub 7 --seed 42 --wait
pixi run modal run remote/t01_solarwm.py::main --tag s43 --chunks 5 --sub 7 --seed 43 --wait \
  --ids "$(python -c 'import json;d=json.load(open("data/t01/paths_summary.json"));print(",".join(r["path"]+"__S1" for r in d if r["model"]=="solarwm" and r.get("scene")=="S1"))')"
# SANA-WM: seed 42, 4 shards
for k in 0 1 2 3; do
  pixi run modal run remote/t01_sana.py::main --mode run --tag s42 --shard $k --shards 4 --step 20
done
# ANWM: two seeds, three shards each
for k in 0 1 2; do
  pixi run modal run remote/t01_anwm.py::main --seed 0 --shard $k --shards 3 \
    --out-root /r/t01/anwm/s0
done
for k in 0 1 2; do
  pixi run modal run remote/t01_anwm.py::main --seed 1 --shard $k --shards 3 \
    --out-root /r/t01/anwm/s1
done

# 3. the frozen reader and DPVO on every delivered clip
bash scripts/t01_read.sh
pixi run modal run --detach remote/t01_rotations.py::main --model solarwm --tag s42
pixi run modal run --detach remote/t01_rotations.py::main --model solarwm --tag s43
pixi run modal run --detach remote/t01_rotations.py::main --model sana --tag s42
pixi run modal run --detach remote/t01_rotations.py::main --model anwm --tag s0
pixi run modal run --detach remote/t01_rotations.py::main --model anwm --tag s1

# 4. the manifest, the small artefacts and the report tables
pixi run modal run remote/t01_collect.py::main
bash scripts/t01_pull.sh
pixi run python experiments/t01_manifest.py
