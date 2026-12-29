"""Build the second marking page. Needs OpenCV, Pillow, numpy and pandas (the `vision` environment).

python make_page.py sheet --data data --out OUT
    Numbered contact sheets of the candidate moments, with no verdicts. Look only at these sheets
    and list the numbers where no far horizon can be seen.
python make_page.py build --data data --out OUT --no-horizon 3,17,40
    Writes OUT/mark-the-horizon-2.html (for Kevin) and OUT/key.json (nobody opens it before marking).
"""
import argparse
import base64
import io
import json
import random
from pathlib import Path

import cv2
import pandas as pd
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
QUOTA = {("sana", "reject"): 8, ("sana", "approve"): 6, ("solarwm", "reject"): 4, ("solarwm", "approve"): 2}
REPEATS = 5
MAX_TURN = 8.0
CROP = (700, 375)  # pixels in an 864-wide picture; larger pictures scale


def load(data):
    m = pd.read_csv(HERE / "moments.csv").reset_index(drop=True)
    m["number"] = m.index + 1
    m["file"] = [str(Path(data) / r.night / "clips" / r.model / r.tag / r.clip / "clip.mp4") for r in m.itertuples()]
    return m


def picture(row, turn=0.0):
    cap = cv2.VideoCapture(row.file)
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(row.frame))
    ok, im = cap.read()
    cap.release()
    if not ok:
        raise SystemExit(f"cannot read frame {row.frame} of {row.file}")
    im = Image.fromarray(im[:, :, ::-1])
    s, cx, cy = im.width / 864, im.width / 2, im.height / 2
    w, h = CROP[0] * s / 2, CROP[1] * s / 2
    box = tuple(round(v) for v in (cx - w, cy - h, cx + w, cy + h))
    return im.rotate(turn, Image.BICUBIC).crop(box).resize((1120, 600), Image.LANCZOS)


def sheet(m, out):
    for s in range(0, len(m), 24):
        page = Image.new("RGB", (4 * 420, 6 * 225))
        for j, r in enumerate(m.iloc[s : s + 24].itertuples()):
            im = picture(r).resize((420, 225))
            ImageDraw.Draw(im).text((8, 6), str(r.number), fill=(255, 255, 0), stroke_width=2, stroke_fill=(0, 0, 0))
            page.paste(im, ((j % 4) * 420, (j // 4) * 225))
        page.save(out / f"sheet-{s // 24 + 1}.jpg", quality=88)


def build(m, out, skip):
    if (out / "key.json").exists():
        raise SystemExit("a key is already there; use a new folder")
    left, chosen = dict(QUOTA), []
    for _, g in m.groupby("order"):
        k = (g.model.iloc[0], g.verdict.iloc[0])
        if left[k] and not set(g.number) & skip:
            left[k] -= 1
            chosen.append(g)
    rows = [r for g in chosen for r in g.itertuples()]
    rng = random.SystemRandom()
    todo = [(r, False) for r in rows] + [(r, True) for r in rng.sample(rows, min(REPEATS, len(rows)))]
    rng.shuffle(todo)
    turns, frames, key = {}, [], []
    for i, (r, _) in enumerate(todo, 1):
        turn = rng.uniform(-MAX_TURN, MAX_TURN)
        while r.number in turns and abs(turn - turns[r.number]) < 4:
            turn = rng.uniform(-MAX_TURN, MAX_TURN)
        turns[r.number] = turn
        b = io.BytesIO()
        picture(r, turn).save(b, "JPEG", quality=85)
        frames.append(base64.b64encode(b.getvalue()).decode())
        key.append(dict(picture=i, hidden_deg=turn, **{k: v for k, v in r._asdict().items() if k not in ("Index", "file")}))
    (out / "key.json").write_text(json.dumps(key, default=lambda v: v.item()))
    html = (HERE / "page_template.txt").read_text().replace("__F__", json.dumps(frames))
    (out / "mark-the-horizon-2.html").write_text(html)
    print(len(frames), "pictures from", len(chosen), "clips; places not filled:", {" ".join(k): v for k, v in left.items() if v})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["sheet", "build"])
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-horizon", default="")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    m = load(a.data)
    missing = sorted({f for f in m.file if not Path(f).exists()})
    if missing:
        print(len(missing), "clips missing, left out, for example", missing[0])
        m = m[~m.order.isin(m[m.file.isin(missing)].order)]
    sheet(m, out) if a.step == "sheet" else build(m, out, {int(v) for v in a.no_horizon.split(",") if v})
