#!/usr/bin/env bash
# Pull every small T01 artefact off awmv-t-results into results/t01/.
set -euo pipefail
cd "$(dirname "$0")/.."
pixi run python - <<'PY'
import json
from pathlib import Path
import modal

fn = modal.Function.from_name("awmv-t-collect", "collect")
files = fn.remote()
root = Path("results/t01")
n = 0
for rel, text in files.items():
    dst = root / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text)
    n += 1
print(f"wrote {n} files under {root}")
PY
