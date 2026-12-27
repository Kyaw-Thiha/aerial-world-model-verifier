"""Pull T13 clips, readings, motion and quality from awmv-t-results (skip local files).

    pixi run python scripts/t13_pull.py --tag t13_dev --model solarwm
    pixi run python scripts/t13_pull.py --job dev_read --what read,motion
"""
from __future__ import annotations

import argparse
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
VOL_NAME = "awmv-t-results"


def _drain(it) -> bytes:
    import asyncio

    if hasattr(it, "__aiter__"):
        async def _go():
            return b"".join([c async for c in it])
        return asyncio.run(_go())
    return b"".join(list(it))


def _entries(vol, path: str, recursive: bool = False) -> list:
    try:
        return list(vol.listdir(path, recursive=recursive))
    except Exception:
        return []


def _is_file(entry) -> bool:
    return entry.type == modal.volume.FileEntryType.FILE or \
        not entry.path.endswith("/")


def _pull_one(vol, remote: str, local: Path, dry: bool) -> str:
    if local.exists() and local.stat().st_size > 0:
        return "skip"
    if dry:
        return "todo"
    local.parent.mkdir(parents=True, exist_ok=True)
    data = _drain(vol.read_file(remote))
    tmp = local.with_name(local.name + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, local)
    return "done"


def _parse_job_file(stem: str) -> tuple[str, str, str] | None:
    parts = stem.split("__")
    if len(parts) < 4:
        return None
    return parts[0], parts[1], "__".join(parts[2:-1])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--job", default="")
    ap.add_argument("--what", default="clips,read,motion,quality")
    ap.add_argument("--ids", default="")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args(argv)
    what = {s.strip() for s in args.what.split(",") if s.strip()}
    ids = [s for s in args.ids.split(",") if s]
    vol = modal.Volume.from_name(VOL_NAME)
    tasks: list[tuple[str, Path]] = []

    def _keep_clip(cid: str) -> bool:
        return not ids or cid in ids or cid.split("__")[0] in ids

    def _add_clip(model: str, tag: str, cid: str):
        if not _keep_clip(cid):
            return
        remote = f"/t13/{model}/{tag}/{cid}/clip.mp4"
        local = ROOT / "data/t13/clips" / model / tag / cid / "clip.mp4"
        tasks.append((remote, local))

    if args.tag:
        tag = args.tag
        if "clips" in what:
            models = [args.model] if args.model else ["solarwm", "sana"]
            for model in models:
                for entry in _entries(vol, f"/t13/{model}/{tag}"):
                    if entry.type == modal.volume.FileEntryType.DIRECTORY:
                        _add_clip(model, tag, entry.path.rsplit("/", 1)[-1])

    for kind in ("read", "motion"):
        if kind not in what:
            continue
        local_root = ROOT / ("results/t13/read" if kind == "read" else "data/t13/motion")
        if args.job:
            for j in [s for s in args.job.split(",") if s]:
                for entry in _entries(vol, f"/t13/{kind}/{j}", recursive=True):
                    if not _is_file(entry):
                        continue
                    name = entry.path.rsplit("/", 1)[-1]
                    parts = name.rsplit(".", 1)[0].split("__")
                    if args.tag and len(parts) >= 2 and parts[1] != args.tag:
                        continue
                    if args.model and len(parts) >= 2 and parts[0] != args.model:
                        continue
                    if kind == "read" and not name.endswith(".json"):
                        continue
                    if kind == "motion" and not name.endswith(".npz"):
                        continue
                    tasks.append((entry.path, local_root / j / name))
                    if "clips" in what:
                        parsed = _parse_job_file(name.rsplit(".", 1)[0])
                        if parsed:
                            _add_clip(*parsed)
        elif args.tag:
            for entry in _entries(vol, f"/t13/{kind}", recursive=True):
                if not _is_file(entry):
                    continue
                name = entry.path.rsplit("/", 1)[-1]
                if kind == "read" and not name.endswith(".json"):
                    continue
                if kind == "motion" and not name.endswith(".npz"):
                    continue
                parts = name.rsplit(".", 1)[0].split("__")
                if len(parts) < 3 or parts[1] != args.tag:
                    continue
                if args.model and parts[0] != args.model:
                    continue
                rel_path = entry.path.lstrip("/")
                prefix = f"t13/{kind}/"
                if not rel_path.startswith(prefix):
                    raise SystemExit(f"unexpected {kind} path {entry.path!r}")
                rel = rel_path[len(prefix):]
                tasks.append((entry.path, local_root / rel))

    if "quality" in what:
        local_root = ROOT / "results/t13/quality"
        jobs = [s for s in args.job.split(",") if s] if args.job else []
        if jobs:
            for j in jobs:
                tasks.append((f"/t13/quality/{j}.json", local_root / f"{j}.json"))
        elif args.tag:
            for entry in _entries(vol, "/t13/quality"):
                if entry.type == modal.volume.FileEntryType.DIRECTORY:
                    continue
                name = entry.path.rsplit("/", 1)[-1]
                if not name.endswith(".json"):
                    continue
                parts = name[:-5].split("__")
                if len(parts) < 3 or parts[-1] != args.tag:
                    continue
                if args.model and parts[-2] != args.model:
                    continue
                tasks.append((entry.path, local_root / name))

    # dedupe while keeping order
    seen = set()
    uniq = []
    for r, l in tasks:
        if (r, str(l)) in seen:
            continue
        seen.add((r, str(l)))
        uniq.append((r, l))
    if args.dry:
        for r, l in uniq:
            print(("skip " if l.exists() else "todo ") + r + " -> " + str(l.relative_to(ROOT)))
        print(f"{len(uniq)} files: "
              f"{sum(1 for _, l in uniq if l.exists())} present, "
              f"{sum(1 for _, l in uniq if not l.exists())} to pull")
        return 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [pool.submit(_pull_one, vol, r, l, False) for r, l in uniq]
        states = [f.result() for f in futs]
    n_done = states.count("done")
    n_skip = states.count("skip")
    print(f"{len(uniq)} files: {n_done} pulled, {n_skip} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
