"""Pull the 16 frames of each X01 ANWM clip (no clip.mp4 exists on the volume)."""
from __future__ import annotations
import asyncio
from pathlib import Path
import modal

def _read(vol, path):
    d = vol.read_file(path)
    if hasattr(d, "__aiter__"):
        async def go(): return b"".join([c async for c in d])
        return asyncio.run(go())
    return d if isinstance(d, bytes) else b"".join(list(d))

vol = modal.Volume.from_name("awmv-x-results")
root = Path("data/r/x01_clips/anwm/C")
n = 0
for entry in vol.listdir("x01/anwm/C"):
    if entry.type != modal.volume.FileEntryType.DIRECTORY:
        continue
    clip = entry.path.rsplit("/", 1)[-1]
    for sub in vol.listdir(entry.path):
        if sub.type != modal.volume.FileEntryType.DIRECTORY:
            continue
        for fe in vol.listdir(sub.path):
            out = root / clip / "frames" / fe.path.rsplit("/", 1)[-1]
            if out.exists():
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(_read(vol, fe.path))
            n += 1
print("wrote", n)
