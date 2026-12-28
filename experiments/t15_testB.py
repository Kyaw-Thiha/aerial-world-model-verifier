"""T15 test B: draw 20 generated clips and write their frames under random names, then score marks.

Rules in configs/t15_quick_prereg.yaml.
"""
import argparse, csv, glob, json, random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from src.depicted.camera_tilt import (GAP_LIMIT_DEG, load_frames, rotations, self_check_deg,
                                      up_series)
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


def mark_bank(row):
    """Bank in degrees from two marked points; positive means right wing down."""
    if row["kind"] == "none" or not row["x1"]:
        return np.nan
    x1, y1, x2, y2 = (float(row[k]) for k in ("x1", "y1", "x2", "y2"))
    if row["kind"] == "horizon":
        return float(np.degrees(np.arctan2(y1 - y2, x2 - x1)))
    return float(np.degrees(np.arctan2(x2 - x1, y2 - y1)))  # upright: top point first


def bank_gain(required, shown):
    """Gain of shown on required bank (lean components); NaN under 2 deg of required spread."""
    a, b = required - required.mean(), shown - shown.mean()
    return float((a * b).sum() / (a * a).sum()) if np.degrees(a.std()) >= 2 else float("nan")


def read_marks(name):
    out = {}
    for r in csv.DictReader(open(f"results/t15/{name}.csv")):
        out.setdefault(r["clip"], {})[int(r["frame"])] = mark_bank(r)
    return out


def score_marks():
    key = json.loads(KEY.read_text())
    first, second = read_marks("marks_pass1"), read_marks("marks_pass2")
    diffs = [abs(v - first[key[c]["repeat_of"]][k]) for c, m in second.items() for k, v in m.items()
             if np.isfinite(v) and np.isfinite(first[key[c]["repeat_of"]][k])]
    repeat = float(np.median(diffs))
    rows = []
    for cid, c in key.items():
        if c["repeat_of"]:
            continue
        req = np.asarray(c["required"], float)
        frames = load_frames(c["video"])
        h, w = frames.shape[1:3]
        R, _ = rotations(frames, c["f_px"], w / 2, h / 2)
        up0 = (0, -1, 0)
        new = depicted_lean_from_gravity(up_series(R, up0), R_CB)
        old = reader_leans(c["reading"])["whole"]
        gap = self_check_deg(frames, R, up0, c["f_px"], w / 2, h / 2)
        n = min(len(old), len(new), len(req))
        ok = np.isfinite(old[:n]).all(1)
        old = np.column_stack([np.interp(np.arange(n), np.arange(n)[ok], old[:n][ok, k]) for k in (0, 1)])
        new, req_lean = new[:n], req[:n]
        g_old = bank_gain(req_lean[:, 1], old[:, 1])
        g_new = bank_gain(req_lean[:, 1], new[:, 1])
        mean = (old + new) / 2
        marks = np.array([first[cid].get(k, np.nan) for k in range(8)])
        use = np.isfinite(marks)
        at = np.asarray(c["frames"])[use]
        hand = read = float("nan")
        if use.sum() >= 5:
            hand = bank_gain(req_lean[at, 1], -np.sin(np.radians(marks[use])))
            read = bank_gain(req_lean[at, 1], mean[at, 1])
        why = []
        if not gap <= GAP_LIMIT_DEG:
            why.append("self-check")
        if abs(g_old - g_new) > 0.25:
            why.append("readers disagree")
        rows.append(dict(id=cid, model=c["model"], clip=c["clip"], tag=c["tag"], marks=int(use.sum()),
                         hand_gain=hand, read_gain=read, gain_old=g_old, gain_camera=g_new,
                         self_check_gap_deg=gap, refused="; ".join(why),
                         marked_frame_error_deg=float(np.median(np.abs(
                             np.degrees(-np.arcsin(mean[at, 1])) - marks[use]))) if use.any() else None))
    out = dict(repeat_median_deg=repeat, repeat_frames=len(diffs), clips=rows)
    for name in ("all", "solarwm", "sana"):
        sub = [r for r in rows if name in ("all", r["model"])]
        markable = [r for r in sub if np.isfinite(r["hand_gain"])]
        read = [r for r in markable if not r["refused"]]
        within = sum(abs(r["read_gain"] - r["hand_gain"]) <= 0.25 for r in read)
        out[name] = dict(clips=len(sub), markable=len(markable), refused=len(markable) - len(read),
                         within_025=within, read=len(read),
                         under_half_by_hand=sum(r["hand_gain"] < 0.5 for r in markable))
    with open("results/t15/testB.json", "x") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["prepare", "score"])
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    prepare(a.out) if a.step == "prepare" else score_marks()
