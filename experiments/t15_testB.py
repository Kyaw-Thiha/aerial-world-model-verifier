"""T15 test B: draw 20 generated clips and write their frames under random names, then score marks.

Rules in configs/t15_quick_prereg.yaml.
"""
import argparse, csv, glob, json, random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from src.depicted.camera_tilt import (GAP_LIMIT_DEG, load_frames, rotations, self_check_deg,
                                      start_ratio, up_series, START_LIMIT, START_MIN_PX)
from src.verdict.lean import depicted_lean_from_gravity, lean_to_roll_pitch
from experiments.t13_score import R_CB, reader_leans

JOBS = [("t13", "testA"), ("t13", "testA43"), ("t13", "testB"), ("t14", "testA"),
        ("t14", "testA43"), ("t14", "testB"), ("t14", "own_seed44")]
KEY = Path("results/t15/testB_key.json")


def pool():
    """Correct clips with saved readings, 5 deg peak bank, not used before by hand."""
    seen = {(r["path"], r["seed"]) for r in csv.DictReader(
        open("results/t15/kit/horizon_marks_12_long_turns.csv"))}
    out = []
    for night, job in JOBS:
        for j in json.loads(Path(f"data/{night}/jobs/{job}_read.json").read_text()):
            cid, model, tag = j["clip_id"], j["model"], j["tag"]
            if not cid.endswith("__correct"):
                continue
            name = cid.split("__")[0]
            seed = "44" if "44" in tag else "43" if "43" in tag else "42"
            if model == "solarwm" and (name in ("m1", "s2") or (name, seed) in seen):
                continue
            reads = glob.glob(f"results/{night}/read/*/{model}__{tag}__{cid}__zero_0.json")
            video = Path(f"data/{night}/clips/{model}/{tag}/{cid}/clip.mp4")
            if not reads or not video.exists():
                continue
            req = np.nan_to_num(np.asarray(j["lean_req"], float))
            bank = np.degrees(lean_to_roll_pitch(req)[0])
            if np.abs(bank).max() < 5:
                continue
            out.append(dict(model=model, tag=tag, clip=cid, path=cid.rsplit("__", 1)[0], seed=seed,
                            video=str(video), reading=reads[0], f_px=j["f_px"],
                            required=req.tolist()))
    return out


def draw():
    rng = random.Random(0)
    clips = pool()
    chosen = []
    for model in ("solarwm", "sana"):
        sub = sorted((c for c in clips if c["model"] == model), key=lambda c: (c["path"], c["tag"]))
        rng.shuffle(sub)
        paths = set()
        for c in sub:
            if c["path"] not in paths and len(paths) < 10:
                paths.add(c["path"])
                chosen.append(c)
        print(model, "pool", len(sub), "paths", len({c["path"] for c in sub}), "drawn", len(paths))
    return chosen, rng


def write_frames(clip, folder):
    """Eight frames from 1 s to the end, with pixel ticks in a white margin."""
    fr = load_frames(clip["video"])
    idx = np.linspace(16, len(fr) - 1, 8).round().astype(int)
    folder.mkdir(parents=True)
    for k, i in enumerate(idx):
        h, w = fr.shape[1:3]
        im = Image.new("RGB", (w + 40, h + 20), "white")
        im.paste(Image.fromarray(fr[i]), (40, 0))
        d = ImageDraw.Draw(im)
        for x in range(0, w + 1, 100):
            d.line([(40 + x, h), (40 + x, h + 6)], fill="black")
            d.text((40 + x - 8, h + 8), str(x), fill="black")
        for y in range(0, h, 100):
            d.line([(34, y), (40, y)], fill="black")
            d.text((8, max(y - 5, 0)), str(y), fill="black")
        im.save(folder / f"f{k}.png")
    return idx.tolist()


def prepare(out):
    chosen, rng = draw()
    ids = rng.sample(range(100, 1000), 25)
    repeat = rng.sample(range(20), 5)
    key = {}
    for c, i in zip(chosen, ids):
        key[f"c{i}"] = dict(c, frames=write_frames(c, out / "pass1" / f"c{i}"), repeat_of=None)
    for n, i in zip(repeat, ids[20:]):
        first = f"c{ids[n]}"
        key[f"c{i}"] = dict(key[first], repeat_of=first,
                            frames=write_frames(chosen[n], out / "pass2" / f"c{i}"))
    KEY.parent.mkdir(parents=True, exist_ok=True)
    with KEY.open("x") as fh:
        json.dump(key, fh)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["prepare"])
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    prepare(a.out)
