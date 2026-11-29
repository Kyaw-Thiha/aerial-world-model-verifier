"""Pull only clip.mp4 + manifest.json for the X01 clips (Track R).

    python scripts/r_pull_x01.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import modal

VOL = "awmv-x-results"
SPECS = [("x01/solarwm/d42", "solarwm/d42"), ("x01/solarwm/d43", "solarwm/d43"),
         ("x01/sana/full", "sana/full"), ("x01/anwm/C", "anwm/C")]
KEEP = ("clip.mp4", "manifest.json")


def _read(vol, path: str) -> bytes:
    data = vol.read_file(path)
    if hasattr(data, "__aiter__"):
        async def go():
            return b"".join([c async for c in data])
        return asyncio.run(go())
    return data if isinstance(data, bytes) else b"".join(list(data))


def main() -> int:
    vol = modal.Volume.from_name(VOL)
    root = Path("data/r/x01_clips")
    n = 0
    for remote, local in SPECS:
        for entry in vol.listdir(remote):
            if entry.type != modal.volume.FileEntryType.DIRECTORY:
                continue
            clip = entry.path.rsplit("/", 1)[-1]
            for name in KEEP:
                rp = f"{entry.path}/{name}"
                out = root / local / clip / name
                if out.exists():
                    continue
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(_read(vol, rp))
                n += 1
        print(remote, "done", flush=True)
    print("wrote", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
