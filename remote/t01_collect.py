"""Track T: manifest and small-artefact collection for the T01 clips.

``manifest`` walks the ``t01`` prefixes of ``awmv-t-results``, and for every generated clip
returns the decodable frame count, the frame rate, the frame size, the sha256 of the mp4 and of
its first frame, and the per-clip JSON the generator wrote (which carries the wall seconds).
``collect`` returns the small (JSON/JSONL/log) artefacts so the scoring side can be rebuilt
locally without moving video.

Nothing is written by ``manifest``; it is a read of the volume.

    pixi run modal run remote/t01_collect.py::main
"""
from __future__ import annotations

import json
from pathlib import Path

import modal

vol = modal.Volume.from_name("awmv-t-results", create_if_missing=True)

app = modal.App("awmv-t-collect")

image = (modal.Image.debian_slim(python_version="3.11")
         .pip_install("numpy<2", "opencv-python-headless==4.10.0.84", "imageio[ffmpeg]"))


@app.function(image=image, cpu=4, memory=8192, timeout=3600, volumes={"/r": vol})
def manifest(models: str = "solarwm,sana,anwm") -> dict:
    import hashlib

    import imageio.v2 as imageio
    import numpy as np

    root = Path("/r/t01")
    out: list[dict] = []
    for model in [m for m in models.split(",") if m]:
        base = root / model
        if not base.exists():
            continue
        for mp4 in sorted(base.rglob("clip.mp4")):
            rel = mp4.relative_to(base)
            parts = rel.parts
            rec = {"model": model, "tag": parts[0], "clip_dir": str(mp4.parent.relative_to(base)),
                   "mp4": str(rel), "mp4_bytes": int(mp4.stat().st_size),
                   "mp4_sha256": _sha(mp4)}
            mf = mp4.parent / "manifest.json"
            if mf.exists():
                try:
                    doc = json.loads(mf.read_text())
                    rec["generator_manifest"] = {k: doc.get(k) for k in
                                                 ("seconds", "frames", "seed", "path",
                                                  "family", "step", "num_frames", "ok",
                                                  "sample_id")}
                    rec["seconds"] = doc.get("seconds")
                except Exception as exc:  # noqa: BLE001
                    rec["manifest_error"] = str(exc)
            try:
                rd = imageio.get_reader(mp4)
                meta = rd.get_meta_data() if hasattr(rd, "get_meta_data") else {}
                n, first, size = 0, None, None
                for fr in rd:
                    arr = np.asarray(fr)
                    if first is None:
                        first, size = arr, [int(arr.shape[1]), int(arr.shape[0])]
                    n += 1
                rd.close()
                rec.update({"frames_decoded": n, "size": size,
                            "first_frame_sha256": hashlib.sha256(
                                np.ascontiguousarray(first).tobytes()).hexdigest()
                            if first is not None else None,
                            "first_frame_mean_rgb": [round(float(v), 2) for v in
                                                     first.reshape(-1, 3).mean(axis=0)]
                            if first is not None else None,
                            "last_frame_mean_rgb": None})
                rec["fps"] = float(meta.get("fps") or 0.0) if isinstance(meta, dict) else 0.0
            except Exception as exc:  # noqa: BLE001
                rec["decode_error"] = f"{type(exc).__name__}: {exc}"
                rec["frames_decoded"] = 0
            out.append(rec)
        # ANWM writes PNG frames and no mp4; record it from the frame directory
        for fr_dir in sorted(base.rglob("frames")):
            if (fr_dir.parent / "clip.mp4").exists():
                continue
            pngs = sorted(fr_dir.glob("*.png"))
            if not pngs:
                continue
            rel = fr_dir.parent.relative_to(base)
            rec = {"model": model, "tag": rel.parts[0],
                   "clip_dir": str(fr_dir.parent.relative_to(base)),
                   "mp4": None, "mp4_bytes": None, "mp4_sha256": None}
            mf = fr_dir.parent / "manifest.json"
            if mf.exists():
                try:
                    doc = json.loads(mf.read_text())
                    rec["generator_manifest"] = {k: doc.get(k) for k in
                                                 ("seconds", "frames", "seed", "path",
                                                  "family", "step", "num_frames", "ok",
                                                  "sample_id")}
                    rec["seconds"] = doc.get("seconds")
                except Exception as exc:  # noqa: BLE001
                    rec["manifest_error"] = str(exc)
            try:
                first = np.asarray(imageio.imread(pngs[0]))
                rec.update({"frames_decoded": len(pngs),
                            "size": [int(first.shape[1]), int(first.shape[0])], "fps": 1.0,
                            "first_frame_sha256": hashlib.sha256(
                                np.ascontiguousarray(first).tobytes()).hexdigest(),
                            "first_frame_mean_rgb": [round(float(v), 2) for v in
                                                     first[..., :3].reshape(-1, 3).mean(axis=0)]})
            except Exception as exc:  # noqa: BLE001
                rec["decode_error"] = f"{type(exc).__name__}: {exc}"
                rec["frames_decoded"] = 0
            out.append(rec)
    dest = root / "manifest"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "clips.json").write_text(json.dumps(out, indent=1))
    vol.commit()
    return {"n": len(out), "by_model": {m: sum(1 for r in out if r["model"] == m)
                                        for m in models.split(",") if m}}


def _sha(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


@app.function(image=image, cpu=2, memory=4096, timeout=1800, volumes={"/r": vol})
def collect(prefixes: str = "depicted,runs,manifest") -> dict:
    """Return every small artefact (not png/mp4/npz) under the given subtrees of t01."""
    root = Path("/r/t01")
    out: dict[str, str] = {}
    for sub in prefixes.split(","):
        base = root / sub
        if not base.exists():
            continue
        for p in sorted(base.rglob("*")):
            if p.is_file() and p.suffix in (".json", ".jsonl", ".md", ".log", ".txt", ".csv"):
                if p.stat().st_size > 8_000_000:
                    continue
                out[str(p.relative_to(root))] = p.read_text(errors="replace")
    return out


@app.local_entrypoint()
def main(models: str = "solarwm,sana,anwm"):
    print(json.dumps(manifest.remote(models), indent=1))
