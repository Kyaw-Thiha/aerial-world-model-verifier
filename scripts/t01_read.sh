#!/usr/bin/env bash
# The frozen reader on every T01 clip, one call per (model, tag), 4 shards.
set -euo pipefail
cd "$(dirname "$0")/.."
for spec in "solarwm s42" "solarwm s43" "sana s42" "anwm s0" "anwm s1"; do
  set -- $spec
  pixi run modal run remote/t01_readers.py::main --model "$1" --tag "$2" --shards 4
done
