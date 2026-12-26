"""Build the plain-language video page and the highlight reel for the tilt check.

    OMP_NUM_THREADS=4 PYTHONPATH=. pixi run -e gpu python experiments/viz_page.py

Writes ``data/viz/index.html`` (relative links, inline CSS/JS, works from file://) and
``data/viz/highlights.mp4`` (title cards, half-speed clips).
"""
from __future__ import annotations

import argparse
import html
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT))

from experiments.viz_overlay import (ROOT as _R, _h04_clips, _h04_scores, _heldout_table,
                                     _split_rows, _t01_table, _t12_table, fits_text,
                                     format_gain, h04_token)

GROUP_TEXT = {
    "1_correct_level_mirrored": (
        "Right, flat, and roll the wrong way",
        "One path flown three ways. The needed tilt is the same in each clip."),
    "2_suspected_own_mistakes": (
        "A possible mistake by the model itself",
        "One path, three near copies. Too little roll. Development clips; the list was fixed before watching."),
    "3_typical": (
        "A usual flight for each model",
        "The clip whose whole-clip gain is closest to that model's middle value."),
    "4_where_check_fails": (
        "Where the check fails",
        "Right flights it rejects, and wrong flights it lets pass."),
    "5_methods_disagree": (
        "Where the two tilt methods disagree most",
        "The reader and camera motion give the most different whole-clip gains."),
    "6_same_path": (
        "Two models on the same path",
        "SANA-WM and SolarWM flying one clean T12 path, side by side and each alone."),
    "7_t12_own_mistakes": (
        "Own mistakes in the clean test",
        "No own mistakes were found in the clean test."),
    "8_held_out": (
        "Flights kept back until the end",
        "Held-out clips: caught, accepted, and misses."),
}


def _entry_info(entry: dict) -> dict:
    """Model, path, gains and result shown on the page for one config entry."""
    if "info" in entry:
        return entry["info"]
    src = entry["source"]
    if src == "h04":
        clip = entry["clip"]
        meta = _h04_clips()[clip]
        sc = _h04_scores()[clip]
        path = h04_token(meta["path"])
        arm = {"A_flatness": "correct command", "B_level": "flown flat",
               "C_mirrored_roll": "roll turned the wrong way"}.get(meta["arm"], meta["arm"])
        flight = f"{arm}, draw {meta['draw']}"
        if meta["path"].startswith("swap_"):
            flight += f", scene {meta['path'].split('_F')[-1]}"
        eligible = sc["eligible"] == "True"
        gains = [("reader", float(sc["reader_gain"])),
                 ("camera motion", float(sc["cam_gain"]))]
        result = fits_text(eligible, gains[0][1])
        result_label = result + " (wrong answer)" if entry.get("row") == 4 else result
        note = entry.get("note", "")
        if path == "s_20":
            note = (note + "; " if note else "") + "reader pitch unreliable here"
        if entry.get("row") == 4:
            if meta["arm"] == "C_mirrored_roll" and result == "fits":
                note = ("Wrong roll only: the up-down tilt (pitch) is right and only the "
                        "side-to-side tilt (roll) is backwards. The gain adds both together, "
                        "so it still lands between 0.5 and 1.5 and the check accepts it.")
            elif meta["arm"] == "A_flatness" and result != "fits":
                note = ("Right flight, but its whole-clip gain lands outside 0.5 to 1.5, "
                        "so the check rejects it.")
        out = {"model": "SolarWM", "path": path, "flight": flight, "gains": gains,
               "result": result, "result_label": result_label, "note": note,
               "title": entry.get("title", "")}
        if path == "s_20":
            out["head"] = f"SolarWM &middot; s_20 - correct command, draw {meta['draw']}"
        return out
    if src == "heldout":
        cid = entry["clip"]
        sc = _heldout_table()[cid]
        row = _split_rows()[cid]
        gain = float(sc["gain"])
        plain = {"feasible": "right tilt", "tilt_removed": "tilt removed",
                 "mirrored_roll": "roll mirrored", "tilt_scaled": "tilt wrong size",
                 "partial": "tilt wrong for part of the clip"}.get(sc["condition"],
                                                                  sc["condition"])
        res = fits_text(sc["eligible"] == "True", gain)
        note = entry.get("note", "")
        if entry.get("name", "").startswith("heldout_miss_") and \
                sc["condition"] in ("tilt_scaled", "partial"):
            note = (note + "; " if note else "") + "the rule was not built to catch this"
        return {"model": "Simulated", "path": cid,
                "flight": f"{row['family']} | {row['maneuver']} | {plain}",
                "gains": [("reader", gain)], "result": res, "result_label": res,
                "note": note, "title": entry.get("title", "")}
    if src == "t12_pair":
        path = entry["path"]
        sw = _t12_table()[("solarwm", entry.get("tag_solarwm", "t12f_own_s42"),
                           f"{path}__S1")]
        sa = _t12_table()[("sana", entry.get("tag_sana", "t12f_sana_s42"),
                           f"{path}__S1")]
        gains = [("SolarWM reader", float(sw["reader_gain"])),
                 ("SANA-WM reader", float(sa["reader_gain"]))]
        res = fits_text(sw["eligible"] == "True" and sa["eligible"] == "True",
                        float(sw["reader_gain"])) if \
            fits_text(sw["eligible"] == "True", float(sw["reader_gain"])) == "fits" and \
            fits_text(sa["eligible"] == "True", float(sa["reader_gain"])) == "fits" \
            else "doesn't fit"
        return {"model": "Both models", "path": path,
                "flight": "clean path, seed 42, side by side", "gains": gains,
                "result": res, "result_label": "both fit" if res == "fits" else res,
                "note": entry.get("note", "clean path, T12"),
                "title": entry.get("title", "")}
    if src == "t12":
        row = _t12_table()[(entry["model"], entry["tag"], entry["clip"])]
        model = {"solarwm": "SolarWM", "sana": "SANA-WM"}.get(entry["model"], entry["model"])
        res = fits_text(row["eligible"] == "True", float(row["reader_gain"]))
        seed = entry["tag"].rsplit("s", 1)[-1]
        return {"model": model, "path": row["path"],
                "flight": f"clean path, seed {seed}",
                "gains": [("reader", float(row["reader_gain"])),
                          ("camera motion", float(row["cam_gain"]))],
                "result": res, "result_label": res,
                "note": entry.get("note", "clean path, T12"),
                "title": entry.get("title", "")}
    if src == "t01":
        tg = _t01_table("tilt_gain")[(entry["model"], entry["tag"], entry["clip"])]
        sm = _t01_table("second_method")[(entry["model"], entry["tag"], entry["clip"])]
        model = {"solarwm": "SolarWM", "sana": "SANA-WM"}.get(entry["model"], entry["model"])
        scene = entry["clip"].split("__")[-1]
        flight = f"scene {scene}, seed {entry['tag'][1:]}"
        gains = [("reader", float(tg["gain"])), ("camera motion", float(sm["gain"]))]
        res = fits_text(tg["eligible"] == "True", gains[0][1])
        return {"model": model, "path": tg["path"], "flight": flight, "gains": gains,
                "result": res, "result_label": res,
                "note": entry.get("note", "faulty command, development"),
                "title": entry.get("title", "")}
    res = entry.get("result", "")
    return {"model": entry.get("model", ""), "path": entry.get("path", ""),
            "flight": "", "gains": entry.get("gains", []),
            "result": res, "result_label": res, "note": entry.get("note", "")}


def _result_class(result: str) -> str:
    return "fits" if result == "fits" else ("no" if result == "doesn't fit" else "other")


def write_index(config_path: Path, viz_root: Path, out_path: Path) -> None:
    cfg = yaml.safe_load(config_path.read_text())
    entries = cfg.get("entries", [])
    groups = []
    for e in entries:
        if e["group"] not in groups:
            groups.append(e["group"])
    for g in ("7_t12_own_mistakes",):
        if g not in groups:
            groups.append(g)
    groups.sort()
    by_group = {g: [e for e in entries if e["group"] == g] for g in groups}

    cards = []
    for g in groups:
        title, caption = GROUP_TEXT.get(g, (g, cfg.get("groups", {}).get(g, "")))
        body = []
        for e in by_group[g]:
            info = _entry_info(e)
            src = f"{e['group']}/{e['name']}.mp4"
            half = f"{e['group']}/{e['name']}_half.mp4"
            gains = "; ".join(f"{name} {format_gain(v)} (whole clip)"
                              for name, v in info.get("gains", []))
            note = info.get("note", "")
            kind = info.get("title", "")
            kind_html = (f'<div class="kind">{html.escape(kind)}</div>' if kind else "")
            note_html = (f'<div class="note">{html.escape(note)}</div>' if note else "")
            body.append(f'''
      <article class="card" data-model="{html.escape(info['model'])}"
               data-result="{html.escape(info['result'])}">
        <video controls playsinline preload="metadata" src="{html.escape(src)}"></video>
        <div class="meta">
          <div class="head">{info.get('head') or (html.escape(info['model']) + ' &middot; ' + html.escape(info['path']) + ' &middot; ' + html.escape(info.get('flight', '')))}</div>
          {kind_html}
          <div class="gains">{html.escape(gains)}</div>
          <div class="result {_result_class(info['result'])}">{html.escape(info.get('result_label', info['result']))}</div>
          {note_html}
          <div class="links"><a href="{html.escape(src)}">video</a>
            &middot; <a href="{html.escape(half)}">half speed</a></div>
        </div>
      </article>''')
        if not body:
            empty = (f'<p class="caption">{html.escape(caption)}</p>'
                     if g == "7_t12_own_mistakes" else "")
            cards.append(f'''
    <section class="group" id="{html.escape(g)}">
      <h2>{html.escape(title)}</h2>
      {empty}
    </section>''')
            continue
        cards.append(f'''
    <section class="group" id="{html.escape(g)}">
      <h2>{html.escape(title)}</h2>
      <p class="caption">{html.escape(caption)}</p>
      <div class="grid">{''.join(body)}
      </div>
    </section>''')

    page = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Does the tilt fit the motion?</title>
<style>
  body {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif; margin: 0;
         background: #14161a; color: #e9e9e9; line-height: 1.45; }}
  main {{ max-width: 1200px; margin: 0 auto; padding: 24px 18px 60px; }}
  h1 {{ font-size: 30px; margin: 0 0 8px; }}
  h2 {{ font-size: 22px; margin: 34px 0 4px; }}
  .caption {{ color: #b9c0c8; margin: 0 0 12px; }}
  .intro {{ max-width: 850px; color: #d6dbe1; }}
  .legend {{ margin: 12px 0 18px; }}
  .legend span {{ display: inline-block; margin-right: 18px; }}
  .sw {{ display: inline-block; width: 34px; height: 0; border-top: 4px solid; vertical-align: middle; margin-right: 6px; }}
  .cyan {{ border-color: #00e5ff; }}
  .orange {{ border-color: #ffa500; border-top-style: dashed; }}
  .filters {{ display: flex; gap: 18px; flex-wrap: wrap; padding: 12px 14px;
              background: #1e2228; border-radius: 8px; position: sticky; top: 0; z-index: 2; }}
  .filters label {{ font-size: 16px; }}
  .filters select {{ font-size: 16px; padding: 4px 8px; margin-left: 6px; background: #2a2f37;
                     color: #e9e9e9; border: 1px solid #4a515c; border-radius: 4px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 16px; }}
  .card {{ background: #1e2228; border-radius: 10px; overflow: hidden; display: flex;
           flex-direction: column; }}
  .card video {{ width: 100%; display: block; background: #000; }}
  .meta {{ padding: 10px 12px 12px; font-size: 15px; }}
  .head {{ font-weight: 600; }}
  .kind {{ color: #ffd27a; margin-top: 2px; }}
  .gains {{ color: #cfd6dd; margin-top: 2px; }}
  .result {{ margin-top: 4px; font-weight: 700; }}
  .result.fits {{ color: #7ee787; }}
  .result.no {{ color: #ff8a80; }}
  .note {{ margin-top: 4px; color: #ffd27a; font-size: 14px; }}
  .links {{ margin-top: 6px; font-size: 13px; }}
  .links a {{ color: #8ab4f8; }}
</style>
</head>
<body>
<main>
  <h1>Does the tilt fit the motion?</h1>
  <p class="intro">Each video shows a generated flight. The cyan solid line is the horizon the
  path needs. The orange dashed line is the horizon the video shows. The gain compares the tilt
  the path needs with the tilt in the video: 1 means they agree. A clip <b>fits</b> when the check
  can score it and the gain is between 0.5 and 1.5. The strip below each picture shows the tilt
  over the whole clip. The gauge and dot use the same colours. The map shows the commanded path.</p>
  <div class="legend">
    <span><i class="sw cyan"></i>cyan solid: the path needs this</span>
    <span><i class="sw orange"></i>orange dashed: the video shows this</span>
    <span>grey thin: camera motion</span>
  </div>
  <div class="filters">
    <label>Model
      <select id="model_filter">
        <option value="all">All models</option>
        <option value="SolarWM">SolarWM</option>
        <option value="SANA-WM">SANA-WM</option>
        <option value="Simulated">Simulated</option>
        <option value="Both models">Both models</option>
      </select>
    </label>
    <label>Result
      <select id="result_filter">
        <option value="all">Any result</option>
        <option value="fits">fits</option>
        <option value="doesn't fit">doesn't fit</option>
        <option value="not eligible">can't be scored</option>
      </select>
    </label>
    <span id="count" style="align-self:center;color:#b9c0c8"></span>
  </div>
  {''.join(cards)}
</main>
<script>
(function () {{
  var mf = document.getElementById('model_filter');
  var rf = document.getElementById('result_filter');
  var count = document.getElementById('count');
  function apply() {{
    var shown = 0;
    document.querySelectorAll('.card').forEach(function (c) {{
      var ok = (mf.value === 'all' || c.dataset.model === mf.value) &&
               (rf.value === 'all' || c.dataset.result === rf.value);
      c.style.display = ok ? '' : 'none';
      if (ok) shown++;
    }});
    document.querySelectorAll('section.group').forEach(function (s) {{
      var any = Array.prototype.some.call(s.querySelectorAll('.card'),
        function (c) {{ return c.style.display !== 'none'; }});
      s.style.display = any ? '' : 'none';
    }});
    count.textContent = shown + ' videos shown';
  }}
  mf.addEventListener('change', apply);
  rf.addEventListener('change', apply);
  apply();
}})();
</script>
</body>
</html>
'''
    out_path.write_text(page)


# ------------------------------------------------------------------ highlights
HL_W, HL_H = 1734, 700


def _title_frames(lines: list[str], width: int = HL_W, height: int = HL_H, fps: int = 16,
                  dur_s: float = 3.0):
    """Yield BGR frames for a dark title card with centred plain text."""
    import cv2
    sc = width / 864.0 * 0.85
    head = lines[0]
    body = lines[1:]
    head_fs = 1.15 * sc
    body_fs = 0.78 * sc
    head_th = max(2, int(round(2 * sc)))
    body_th = max(1, int(round(1 * sc)))
    img = np.empty((height, width, 3), dtype=np.uint8)
    img[:] = (32, 28, 24)
    y = int(round(200 * sc))
    (w, h), _ = cv2.getTextSize(head, cv2.FONT_HERSHEY_SIMPLEX, head_fs, head_th)
    cv2.putText(img, head, ((width - w) // 2, y), cv2.FONT_HERSHEY_SIMPLEX, head_fs,
                (245, 245, 245), head_th, cv2.LINE_AA)
    y += int(round(80 * sc))
    for line in body:
        (w, h), _ = cv2.getTextSize(line, cv2.FONT_HERSHEY_SIMPLEX, body_fs, body_th)
        cv2.putText(img, line, ((width - w) // 2, y), cv2.FONT_HERSHEY_SIMPLEX, body_fs,
                    (210, 215, 220), body_th, cv2.LINE_AA)
        y += int(round(52 * sc))
    n = int(round(dur_s * fps))
    return [img.copy() for _ in range(n)]


def _make_title_video(path: Path, lines: list[str], dur_s: float) -> None:
    W, H, fps = HL_W, HL_H, 16
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264",
           "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-threads", "4", str(path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    for fr in _title_frames(lines, W, H, fps, dur_s):
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    err = proc.stderr.read().decode(errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(f"title card encode failed: {err}")


def _normalise_clip(src: Path, dst: Path) -> None:
    vf = (f"scale={HL_W}:{HL_H}:force_original_aspect_ratio=decrease,"
          f"pad={HL_W}:{HL_H}:(ow-iw)/2:(oh-ih)/2:color=black,fps=16,format=yuv420p")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", vf, "-an",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-threads", "4", str(dst)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"clip normalise failed for {src}: {res.stderr}")


def _pick_highlights(entries: list[dict]) -> list[tuple[str, list[str], float, str | None]]:
    """Segments: (kind, text lines, seconds, clip path)."""
    by_name = {e["name"]: e for e in entries}
    row2 = [e for e in entries if e["row"] == 2]
    row4 = [e for e in entries if e["row"] == 4]
    fail = next((e for e in row4 if e["name"].startswith("accepted_wrong")), None)
    fail2 = next((e for e in row4 if e["name"].startswith("rejected_correct")), None)
    segs = [("title", ["The idea",
                       "A flight path needs the camera to tilt.",
                       "Cyan solid line: the tilt the path needs.",
                       "Orange dashed line: the tilt the video shows.",
                       "Gain near 1 means the two agree."], 4.5, None)]
    if "h04_s_10_correct" in by_name:
        e = by_name["h04_s_10_correct"]
        segs.append(("title", ["A correct flight",
                               "The orange line follows the cyan line.",
                               "Whole-clip gain between 0.5 and 1.5: fits"], 3.0, None))
        segs.append(("clip", [], 0.0, f"{e['group']}/{e['name']}_half.mp4"))
    if "h04_s_10_level" in by_name and "h04_s_10_mirrored" in by_name:
        segs.append(("title", ["Flown flat, then roll the wrong way",
                               "Same path, same needed tilt.",
                               "The orange line does not follow the cyan line."], 3.0, None))
        for nm in ("h04_s_10_level", "h04_s_10_mirrored"):
            e = by_name[nm]
            segs.append(("clip", [], 0.0, f"{e['group']}/{e['name']}_half.mp4"))
    pair = by_name.get("same_path_accel_brake_15_side_by_side")
    if pair is not None:
        segs.append(("title", ["A clean path",
                               "A clean path: both models tilt the right way"], 3.0, None))
        segs.append(("clip", [], 0.0, f"{pair['group']}/{pair['name']}_half.mp4"))
    if row2:
        e = row2[0]
        segs.append(("title", ["A flight the model may have got wrong",
                               "Too little roll. One path only."], 3.0, None))
        segs.append(("clip", [], 0.0, f"{e['group']}/{e['name']}_half.mp4"))
    if fail is not None:
        segs.append(("title", ["Where the check fails",
                               "A wrong flight the check lets pass."], 3.0, None))
        segs.append(("clip", [], 0.0, f"{fail['group']}/{fail['name']}_half.mp4"))
    if not row2 and fail2 is not None:
        segs.append(("clip", [], 0.0, f"{fail2['group']}/{fail2['name']}_half.mp4"))
    return segs


def build_highlights(config_path: Path, viz_root: Path, out_path: Path) -> float:
    """Assemble the highlight reel from title cards and half-speed clip copies."""
    cfg = yaml.safe_load(config_path.read_text())
    segs = _pick_highlights(cfg.get("entries", []))
    W, H, fps = HL_W, HL_H, 16
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        parts = []
        for i, (kind, lines, dur, rel) in enumerate(segs):
            dst = td / f"seg_{i:02d}.mp4"
            if kind == "title":
                _make_title_video(dst, lines, dur)
            else:
                src = viz_root / rel
                if not src.exists():
                    continue
                _normalise_clip(src, dst)
            parts.append(dst)
        list_path = td / "list.txt"
        list_path.write_text("".join(f"file '{p}'\n" for p in parts))
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
               "-i", str(list_path), "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "20", "-pix_fmt", "yuv420p", "-r", "16", "-threads", "4",
               "-movflags", "+faststart", "-an", str(out_path)]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"highlight concat failed: {res.stderr}")
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(out_path)], capture_output=True, text=True)
    return float(probe.stdout.strip() or 0.0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=str(ROOT / "configs/viz_clips.yaml"))
    ap.add_argument("--viz-root", default=str(ROOT / "data/viz"))
    ap.add_argument("--page-only", action="store_true")
    args = ap.parse_args()
    viz_root = Path(args.viz_root)
    viz_root.mkdir(parents=True, exist_ok=True)
    write_index(Path(args.config), viz_root, viz_root / "index.html")
    print(viz_root / "index.html")
    if not args.page_only:
        dur = build_highlights(Path(args.config), viz_root, viz_root / "highlights.mp4")
        print(viz_root / "highlights.mp4", f"{dur:.1f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
