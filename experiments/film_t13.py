"""Build the night 3 film, its overlay clips, GIF and video page.

    pixi run -e gpu python experiments/film_t13.py videos
    pixi run -e gpu python experiments/film_t13.py film
    pixi run -e gpu python experiments/film_t13.py gif
    pixi run -e gpu python experiments/film_t13.py index
    pixi run -e gpu python experiments/film_t13.py --plan <json> --out-dir <dir>
"""
from __future__ import annotations

import argparse
import html
import csv
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import yaml
from scipy.ndimage import gaussian_filter1d

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import make_showcase  # noqa: E402
from experiments import viz_t13  # noqa: E402
from experiments.t13_score import SIGMA_FRAMES, camera_lean, reader_leans  # noqa: E402
from src.depicted.retilt import retilt_frames, retilt_maps, safe_crop  # noqa: E402

FONT_BOLD = "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"
CLIPS_YAML = ROOT / "configs/t13_film_clips.yaml"
VERSIONS = ROOT / "results/t13/test/versions.csv"
PATHS = ROOT / "results/t13/paths.npz"
PICTURES = ROOT / "configs/t13_pictures.yaml"
FROZEN = ROOT / "configs/t13_test_frozen.yaml"
SUMMARY = ROOT / "results/t13/test/summary.json"
VISION = ROOT / "data/viz/night3"
FINAL_FILM_NAME = "film_v2.mp4"
FINAL_GIF_NAME = "film_v2.gif"

MODEL_NAMES = {"solarwm": "SolarWM", "sana": "SANA-WM"}
FOCAL = {"solarwm": 432.0, "sana": 640.0}
GROUP_ORDER = {"gentle": 0, "medium": 1, "steep": 2}


def _resolve(path: str | Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


# ------------------------------------------------------------------ generic plan film
def _main_chart_png(spec: dict, png: Path) -> None:
    """Line chart of the main test table's share caught, with false rejections named below."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    summary = json.loads(SUMMARY.read_text())["A"]["main"]
    fig = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor="#12141a")
    ax = fig.add_axes([0.09, 0.27, 0.86, 0.58], facecolor="#12141a")
    colours = {"gentle": "#7fbfff", "medium": "#ffb066", "steep": "#ff7a7a", "all": "#eef0f4"}
    markers = {"gentle": "o", "medium": "s", "steep": "^", "all": "D"}
    for group in ("gentle", "medium", "steep", "all"):
        cells = [c for c in summary[group]["cells"] if c["total"]]
        xs = [c["size"] for c in cells]
        ys = [c["caught"] / c["total"] for c in cells]
        ax.plot(xs, ys, color=colours[group], marker=markers[group], linewidth=3, markersize=9,
                label=group if group != "all" else "all together")
    ax.axhline(0.8, color="#9aa3b0", linestyle="--", linewidth=2)
    ax.text(0.15, 0.825, "80% caught", color="#bac1cc", fontsize=24)
    ax.set_xlim(-0.4, 10.4)
    ax.set_ylim(0, 1.05)
    ax.set_xticks([0, 1, 2, 3, 5, 7.5, 10])
    ax.set_xticklabels(["0", "1", "2", "3", "5", "7.5", "10"], fontsize=24, color="#eef0f4")
    ax.set_xlabel("Tilt error put in (degrees)", fontsize=28, color="#eef0f4", labelpad=10)
    ax.set_ylabel("Share of clips caught", fontsize=28, color="#eef0f4", labelpad=12)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"], fontsize=24, color="#bac1cc")
    ax.grid(axis="y", color="#3a3f4a", linewidth=1)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color("#3a3f4a")
    ax.legend(fontsize=23, loc="lower right", ncol=2, frameon=False, labelcolor="#eef0f4")
    fig.text(0.5, 0.94, "Share of clips caught, by tilt error put in", ha="center", va="center",
             fontsize=36, color="#eef0f4", fontweight="bold")
    fr = {g: summary[g]["false_rejections"] for g in ("gentle", "medium", "steep", "all")}
    parts = [f"{g} {fr[g]['caught']} of {fr[g]['total']}" for g in ("gentle", "medium", "steep", "all")]
    fig.text(0.5, 0.145, "Correct flights wrongly rejected at size 0:", ha="center", va="center",
             fontsize=26, color="#ffb066", fontweight="bold")
    fig.text(0.5, 0.095, ", ".join(parts) + f" ({fr['all']['share'] * 100:.0f}%)",
             ha="center", va="center", fontsize=26, color="#ffb066", fontweight="bold")
    fig.text(0.5, 0.04, "Correct test flights; the number of clips falls at larger sizes where a "
             "gentle flight cannot take that error.", ha="center", va="center", fontsize=21,
             color="#9aa3b0")
    fig.savefig(png, facecolor=fig.get_facecolor())
    plt.close(fig)


def _concat_clips(clips: list[Path], out: Path) -> float:
    """Join clips one after another at 1920x1080, 30 fps; returns the total duration."""
    infos = [make_showcase._probe(c) for c in clips]
    for clip, info in zip(clips, infos):
        if (info["w"], info["h"]) != (make_showcase.W, make_showcase.H):
            raise SystemExit(f"{clip}: {info['w']}x{info['h']}, need {make_showcase.W}x{make_showcase.H}")
        if abs(info["fps"] - make_showcase.FPS) > 0.01:
            raise SystemExit(f"{clip}: {info['fps']:.2f} frames a second, need {make_showcase.FPS}")
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for clip in clips:
        cmd += ["-i", str(clip)]
    chain = "".join(f"[{i}:v]" for i in range(len(clips)))
    filt = f"{chain}concat=n={len(clips)}:v=1:a=0[v]"
    cmd += ["-filter_complex", filt, "-map", "[v]", "-an", "-c:v", "libx264", "-crf", "18",
            "-preset", "veryfast", "-threads", "4", "-pix_fmt", "yuv420p", "-r",
            str(make_showcase.FPS), "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    return sum(info["duration"] for info in infos)


def _chapter_clip(chapter: dict, index: int, work: Path) -> tuple[Path, float]:
    """Materialise one chapter's body clip; returns (clip path, duration)."""
    if "main_chart" in chapter:
        png = work / f"chapter_{index}_chart.png"
        _main_chart_png(chapter["main_chart"], png)
        seconds = float(chapter["main_chart"].get("seconds", 14.0))
        clip = work / f"chapter_{index}_body.mp4"
        make_showcase._card_clip(png, clip, seconds)
        return clip, seconds
    if "text_card" in chapter:
        spec = chapter["text_card"]
        png = work / f"chapter_{index}_card.png"
        make_showcase._card(png, number="", title=spec["title"], desc=spec.get("desc", ""),
                            background=None)
        seconds = float(spec.get("seconds", 8.0))
        clip = work / f"chapter_{index}_body.mp4"
        make_showcase._card_clip(png, clip, seconds)
        return clip, seconds
    paths = [_resolve(c) for c in (chapter.get("clips") or
                                   ([chapter["clip"]] if chapter.get("clip") else []))]
    if chapter.get("photo"):
        photo = _resolve(chapter["photo"])
        photo_clip = work / f"chapter_{index}_photo.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(photo),
                        "-t", f"{float(chapter.get('photo_seconds', 3.5)):.2f}",
                        "-vf", f"scale={make_showcase.W}:{make_showcase.H}:force_original_aspect_ratio=decrease,"
                               f"pad={make_showcase.W}:{make_showcase.H}:(ow-iw)/2:(oh-ih)/2:color=black,"
                        "format=yuv420p", "-r", str(make_showcase.FPS), "-c:v", "libx264",
                        "-crf", "18", "-preset", "veryfast", "-threads", "4", str(photo_clip)],
                       check=True)
        paths = [photo_clip] + paths
    if not paths:
        raise SystemExit(f"chapter {index} ({chapter.get('title', '')}) has no clip, clips, chart or text_card")
    for path in paths:
        if not path.is_file():
            raise SystemExit(f"chapter {index}: missing clip {path}")
    if chapter.get("durations"):
        durs = [float(d) for d in chapter["durations"]]
        if len(durs) != len(paths):
            raise SystemExit(f"chapter {index}: durations do not match clips")
        trimmed = []
        for j, (path, dur) in enumerate(zip(paths, durs)):
            seg = work / f"chapter_{index}_part_{j}.mp4"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-t", f"{dur:.2f}", "-i", str(path),
                            "-an", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                            "-threads", "4", "-pix_fmt", "yuv420p", "-r", str(make_showcase.FPS),
                            str(seg)], check=True)
            trimmed.append(seg)
        paths = trimmed
    if len(paths) == 1:
        clip = paths[0]
        total = make_showcase._probe(clip)["duration"]
    else:
        clip = work / f"chapter_{index}_body.mp4"
        total = _concat_clips(paths, clip)
    duration = float(chapter.get("duration", total))
    return clip, min(duration, total)


def build_film(plan_path: Path, out_path: Path) -> dict:
    plan = json.loads(Path(plan_path).read_text())
    chapters = plan.get("chapters") or []
    if len(chapters) != 6:
        raise SystemExit(f"plan needs six chapters plus the credits end card, got {len(chapters)}")
    if Path(out_path).exists():
        raise SystemExit(f"refusing to overwrite existing film: {out_path}")
    work = Path(tempfile.mkdtemp(prefix="film_t13_"))
    try:
        mc_chapters = []
        for index, chapter in enumerate(chapters, start=1):
            for key in ("title", "desc"):
                if not str(chapter.get(key, "")).strip():
                    raise SystemExit(f"chapter {index} needs {key!r}")
            clip, duration = _chapter_clip(chapter, index, work)
            mc_chapters.append({"clip": str(clip), "title": chapter["title"],
                                "desc": chapter.get("desc", ""),
                                "caption": chapter.get("caption", ""),
                                "start": 0.0, "duration": duration})
        mc_plan = {"title": plan.get("title", "Tilt check film"),
                   "subtitle": plan.get("subtitle", ""),
                   "credits": plan.get("credits", []),
                   "timing": plan.get("timing", {}),
                   "chapters": mc_chapters}
        if plan.get("title_background"):
            bg = _resolve(plan["title_background"])
            if bg.suffix.lower() in (".png", ".jpg", ".jpeg"):
                bg_clip = work / "title_bg.mp4"
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(bg), "-t", "2",
                                "-r", str(make_showcase.FPS), "-vf",
                                f"scale={make_showcase.W}:{make_showcase.H}:force_original_aspect_ratio=decrease,"
                                f"pad={make_showcase.W}:{make_showcase.H}:(ow-iw)/2:(oh-ih)/2:color=black,"
                                "format=yuv420p", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                                "-threads", "4", str(bg_clip)], check=True)
                bg = bg_clip
            mc_plan["title_background"] = str(bg)
        result = make_showcase.build(mc_plan, work / "out")
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(result["film"], out_path)
        result["out"] = str(out_path)
        result["plan"] = mc_plan
        return result
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ------------------------------------------------------------------ night 3 clips from the table
def _version_rows() -> dict[tuple, dict]:
    with open(VERSIONS, newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {(r["model"], r["tag"], r["clip_id"], r["level"], r["arm"]): r for r in rows}


def _verdict(row: dict) -> str:
    rejected = row["frozen_rejected"] == "True"
    if row["part"] == "A" and row["level"] == "zero_0":
        return "wrongly rejected" if rejected else "accepted"
    return "caught" if rejected else "missed"


def _size_words(row: dict) -> str:
    if row["part"] == "B":
        return f"commanded: {row['arm']}"
    if row["level"] == "zero_0":
        return "none"
    size = float(row["size"])
    return f"{size:g} degree" if size == 1.0 else f"{size:g} degrees"


def _error_text(row: dict) -> str:
    if row["part"] == "B":
        return "Commanded tilt: none" if row["arm"] == "none" else "Commanded tilt: mirrored"
    if row["level"] == "zero_0":
        return "Tilt error put in: none"
    word = "too little" if row["kind"] == "little" else "too much"
    return f"Tilt error put in: {float(row['size']):g} degrees {word}"


def _bottom_label(row: dict) -> str:
    word = "too little" if row["kind"] == "little" else "too much"
    return f"with {float(row['size']):g} degrees {word} tilt"


def clip_entries(yaml_path: Path = CLIPS_YAML) -> list[dict]:
    """All night 3 overlay videos (film clips first, then the extra page clips)."""
    plan = yaml.safe_load(Path(yaml_path).read_text())
    rows = _version_rows()
    tests = plan["tests"]
    entries: dict[tuple, dict] = {}

    def add(model, tag, path, picture, clip_id, level, arm, role):
        key = (model, tag, clip_id, level, arm)
        row = rows.get(key)
        if row is None:
            raise SystemExit(f"no row in versions.csv for {key}")
        if key in entries:
            entries[key]["roles"].append(role)
            return
        entries[key] = {
            "name": f"{model}_{tag}_{clip_id}_{level}",
            "model": model, "model_name": MODEL_NAMES[model], "tag": tag, "part": row["part"],
            "path": path, "picture": picture, "clip_id": clip_id, "level": level,
            "arm": arm, "kind": row["kind"],
            "size_deg": None if row["size"] == "" else float(row["size"]),
            "tilt_group": row["tilt_group"],
            "required_tilt_deg": float(row["required_tilt_deg"]),
            "verdict": _verdict(row), "roles": [role],
            "error_text": _error_text(row),
            "bottom_label": _bottom_label(row) if (row["part"] == "A" and level != "zero_0") else None,
            "size_words": _size_words(row),
            "s3_gain": None if row["s3_gain_whole"] == "" else float(row["s3_gain_whole"]),
        }

    for model in ("solarwm", "sana"):
        info = tests["chapter3"].get(model)
        if not info:
            continue
        for level in info["levels"]:
            add(model, "testA", info["path"], info["picture"], info["clip_id"], level,
                "correct", "chapter 3")
    for model in ("solarwm", "sana"):
        info = tests["chapter4"][model]
        for arm in ("none", "mirrored"):
            add(model, "testB", info["path"], info["picture"], info[arm]["clip_id"],
                info[arm]["level"], arm, "chapter 4")
    for role in ("miss", "false_rejection"):
        info = tests["chapter6"][role]
        arm = "correct"
        add(info["model"], "testA", info["path"], info["picture"], info["clip_id"],
            info["level"], arm, "chapter 6")
    for item in tests["extra"]:
        add(item["model"], "testA", item["path"], item["picture"], item["clip_id"],
            item["level"], "correct", "video page")
    return sorted(entries.values(),
                  key=lambda e: (min(_role_rank(r) for r in e["roles"]),
                                 GROUP_ORDER.get(e["tilt_group"], 9), e["model"], e["path"],
                                 e["name"]))


def _role_rank(role: str) -> int:
    return {"chapter 3": 0, "chapter 4": 1, "chapter 6": 2, "video page": 3}[role]


def _s3_series(model: str, tag: str, clip_id: str, level: str, n: int) -> np.ndarray | None:
    """The frozen check's own S3 lean series; None when a reading or pose run is missing."""
    stem = f"{model}__{tag}__{clip_id}__{level}"
    read_path = ROOT / f"results/t13/read/{tag}/{stem}.json"
    motion_path = ROOT / f"data/t13/motion/{tag}/{stem}.npz"
    if not read_path.is_file() or not motion_path.is_file():
        return None
    reader = reader_leans(read_path).get("whole")
    cam = camera_lean(motion_path)
    if reader is None or cam is None:
        return None
    m = min(len(reader), len(cam))
    rd = np.array(reader[:m], dtype=float, copy=True)
    cam_a = np.array(cam[:m], dtype=float, copy=True)
    idx = np.arange(m)
    ok = np.isfinite(rd).all(1) & np.isfinite(cam_a).all(1)
    if ok.sum() < 2:
        return None
    if not ok.all():
        for col in range(2):
            rd[:, col] = np.interp(idx, idx[ok], rd[ok, col])
            cam_a[:, col] = np.interp(idx, idx[ok], cam_a[ok, col])
    series = cam_a + gaussian_filter1d(rd - cam_a, sigma=SIGMA_FRAMES, axis=0, mode="reflect")
    if len(series) < n:
        series = np.vstack([series, np.repeat(series[-1:], n - len(series), axis=0)])
    return series[:n]


def render_videos(yaml_path: Path = CLIPS_YAML, out_dir: Path = VISION / "clips") -> list[Path]:
    """Render every overlay video listed in the yaml; refuses to overwrite."""
    entries = clip_entries(yaml_path)
    out_dir = Path(out_dir)
    if out_dir.exists() and any(out_dir.iterdir()):
        raise SystemExit(f"refusing to overwrite existing clips in {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    paths_npz = np.load(PATHS)
    written = []
    orig_cache: dict[tuple, np.ndarray] = {}
    zero_cache: dict[tuple, np.ndarray] = {}
    for entry in entries:
        model, tag, clip_id, level = entry["model"], entry["tag"], entry["clip_id"], entry["level"]
        f_px = FOCAL[model]
        key = (model, tag, clip_id)
        if key not in orig_cache:
            orig_cache[key] = viz_t13._read_video(
                ROOT / f"data/t13/clips/{model}/{tag}/{clip_id}/clip.mp4")
        orig = orig_cache[key]
        n, h, w = orig.shape[:3]
        lean_req = np.asarray(paths_npz[f"{entry['path']}__lean_req"], dtype=float)
        pos = np.asarray(paths_npz[f"{entry['path']}__pos"], dtype=float)[:, :2]
        if len(lean_req) != n or len(pos) != n:
            raise SystemExit(f"{entry['name']}: path arrays do not match {n} frames")
        if tag == "testA":
            crop = safe_crop(w, h, f_px)
            # path edges carry NaN outside the smoothing mask; the re-tilt job treats them as level
            retilt_lean = np.where(np.isfinite(lean_req), lean_req, 0.0)
            if key not in zero_cache:
                zero_cache[key] = retilt_frames(orig, retilt_maps(retilt_lean, "zero_0"), f_px, crop)
            if level == "zero_0":
                frames, base_frames, labels = zero_cache[key], None, None
            else:
                frames = retilt_frames(orig, retilt_maps(retilt_lean, level), f_px, crop)
                base_frames = zero_cache[key]
                labels = ("as generated", entry["bottom_label"])
        else:
            frames, base_frames, labels = orig, None, None
        row = _version_rows()[(model, tag, clip_id, level, entry["arm"])]
        shown = _s3_series(model, tag, clip_id, level, n)
        if shown is None:
            raise SystemExit(f"{entry['name']}: missing readings for the shown tilt")
        base_shown = None
        if base_frames is not None:
            base_shown = _s3_series(model, tag, clip_id, "zero_0", n)
            if base_shown is None:
                raise SystemExit(f"{entry['name']}: missing readings for the zero error clip")
        out = out_dir / f"{entry['name']}.mp4"
        viz_t13.render_overlay(
            frames, f_px, lean_req, shown, _error_text(row), _verdict(row), MODEL_NAMES[model],
            ROOT / f"data/t13/inputs/{tag}/{model}/{clip_id}/image.png", pos, fps=16.0, out=out,
            base_frames=base_frames, base_shown_lean=base_shown, labels=labels)
        written.append(out)
        print(f"rendered {out.name}")
    return written


def _clip_path(entry: dict) -> Path:
    return VISION / "clips" / f"{entry['name']}.mp4"


SHORT_PLACES = {"p03": "Hiouchi, California", "p04": "Battery Point Beach, California",
                "p08": "Sotteville-sur-Mer, France", "p12": "Cerro Pachon, Chile"}


def _credit_lines(entries: list[dict]) -> list[str]:
    """Credits for the models, tools and only the photos shown in the film."""
    pictures = yaml.safe_load(PICTURES.read_text())["pictures"]
    shown = sorted({e["picture"] for e in entries if any(r != "video page" for r in e["roles"])})
    by_id = {p["id"]: p for p in pictures}
    lines = ["Models: SolarWM and SANA-WM",
             "Photos (Wikimedia Commons drone panoramas, 90 degree views):"]
    for pid in shown:
        p = by_id[pid]
        place = SHORT_PLACES.get(pid, p["place"])
        lines.append(f"{pid} {place}: {p['author']}, {p['licence']}")
    lines.append("Tools: GeoCalib reader, DPVO camera motion, ffmpeg")
    return lines


def real_plan(entries: list[dict]) -> dict:
    """The plan for the real film, with durations that keep it between 75 and 100 seconds."""
    by_name = {e["name"]: e for e in entries}

    def clip(model, tag, clip_id, level):
        return str(_clip_path(by_name[f"{model}_{tag}_{clip_id}_{level}"]))

    ch3_names = [f"solarwm_testA_m3__p12__correct_{lv}" for lv in
                 ("zero_0", "little_2", "little_5", "little_10")]
    ch3_names += [f"sana_testA_m3__p12__correct_{lv}" for lv in ("zero_0", "little_10")]
    ch4_names = ["solarwm_testB_m1__p08__none_zero_0", "solarwm_testB_m1__p08__mirrored_zero_0",
                 "sana_testB_m1__p08__none_zero_0", "sana_testB_m1__p08__mirrored_zero_0"]
    ch6_names = ["solarwm_testA_m7__p04__correct_little_10",
                 "solarwm_testA_g1__p03__correct_zero_0"]
    photo = ROOT / "data/t13/inputs/testA/solarwm/m3__p12__correct/image.png"
    p12 = next(p for p in yaml.safe_load(PICTURES.read_text())["pictures"] if p["id"] == "p12")

    chapters = [
        {"title": "A drone must tilt to turn",
         "desc": "The idea in one sentence",
         "text_card": {"title": "A drone must tilt to turn",
                       "desc": "Its thrust pushes it sideways as well as up.",
                       "seconds": 7.5}},
        {"title": "A starting photo becomes a flight",
         "desc": "One drone photo, then the flight SolarWM makes from it",
         "photo": str(photo), "photo_seconds": 3.8,
         "clips": [clip("solarwm", "testA", "m3__p12__correct", "zero_0")],
         "duration": 8.0,
         "caption": f"Starting photo {SHORT_PLACES['p12']}: {p12['author']}, {p12['licence']}"},
        {"title": "The same flight with four tilt errors",
         "desc": "0, 2, 5 and 10 degrees put in, with each verdict",
         "clips": [str(_clip_path(by_name[name])) for name in ch3_names],
         "durations": [4.0, 4.0, 4.0, 4.0, 2.5, 2.5]},
        {"title": "None and mirrored",
         "desc": "A turn commanded with no tilt, and with the tilt mirrored",
         "clips": [str(_clip_path(by_name[name])) for name in ch4_names],
         "durations": [4.0, 4.5, 4.0, 4.5]},
        {"title": "Caught by error size",
         "desc": "Share of clips the check catches as the error grows",
         "main_chart": {"seconds": 14.0}},
        {"title": "One miss and one false rejection",
         "desc": "A 10 degree error missed, and a correct flight wrongly rejected",
         "clips": [str(_clip_path(by_name[name])) for name in ch6_names],
         "durations": [4.5, 4.5]},
    ]
    credits = _credit_lines(entries)
    subtitle = "A test on generated flights from new drone photos"
    return {"title": "How small a tilt error can our check catch?",
            "subtitle": subtitle, "credits": credits,
            "title_background": str(photo),
            "timing": {"title_s": 3.5, "card_s": 1.4, "end_s": 6.0, "fade": 0.5},
            "chapters": chapters}


def build_real_film(yaml_path: Path = CLIPS_YAML, out_path: Path = VISION / FINAL_FILM_NAME) -> dict:
    entries = clip_entries(yaml_path)
    work = Path(tempfile.mkdtemp(prefix="film_real_"))
    try:
        plan = real_plan(entries)
        plan_path = work / "plan.json"
        plan_path.write_text(json.dumps(plan, indent=2))
        result = build_film(plan_path, out_path)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return result


def _chapter3_start(result: dict) -> float:
    """Start time of chapter 3's card in the finished film, for the GIF."""
    plan = result["plan"]
    timing = plan.get("timing") or {}
    fade = float(timing.get("fade", 0.5))
    lengths = [float(timing.get("title_s", 4.0))]
    for chapter in plan["chapters"]:
        lengths.append(float(timing.get("card_s", 2.0)))
        lengths.append(float(chapter["duration"]))
    # segment 5 is chapter 3's card; fades overlap each join
    return sum(lengths[:5]) - fade * 5


def build_gif(film: Path = VISION / FINAL_FILM_NAME, gif: Path = VISION / FINAL_GIF_NAME,
              start: float | None = None, seconds: float = 8.0) -> dict:
    """About 8 seconds of the film as a GIF of at most 8 MB."""
    film, gif = Path(film), Path(gif)
    if gif.exists():
        raise SystemExit(f"refusing to overwrite existing gif: {gif}")
    if start is None:
        # chapter 3's card begins at 19.3 s in the 87.9 s film
        start = 19.3
    work = Path(tempfile.mkdtemp(prefix="film_gif_"))
    try:
        palette = work / "palette.png"
        h = make_showcase.H
        vf = "fps=10,scale=480:-1:flags=lanczos"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.2f}",
                        "-t", f"{seconds:.2f}", "-i", str(film),
                        "-vf", f"{vf},palettegen=max_colors=96", "-threads", "4", str(palette)],
                       check=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.2f}",
                        "-t", f"{seconds:.2f}", "-i", str(film), "-i", str(palette),
                        "-lavfi", f"{vf}[x];[x][1:v]paletteuse=dither=bayer",
                        "-threads", "4", str(gif)], check=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    size = gif.stat().st_size
    if size > 8 * 1024 * 1024:
        raise SystemExit(f"gif is {size} bytes, over 8 MB")
    return {"gif": str(gif), "bytes": size, "seconds": seconds, "start": start}


# ------------------------------------------------------------------ index page
SIZE_OPTIONS = [("all", "All"), ("none", "0 degrees (no error)"), ("1", "1 degree"),
                ("2", "2 degrees"), ("3", "3 degrees"), ("5", "5 degrees"),
                ("7.5", "7.5 degrees"), ("10", "10 degrees"),
                ("commanded: none", "No tilt commanded"), ("commanded: mirrored", "Mirrored tilt commanded")]
VERDICT_OPTIONS = [("all", "All"), ("accepted", "accepted"), ("wrongly rejected", "wrongly rejected"),
                   ("caught", "caught"), ("missed", "missed")]


def _index_html(entries: list[dict], film_name: str = FINAL_FILM_NAME, gif_name: str = FINAL_GIF_NAME) -> str:
    cards = []
    for entry in entries:
        tilt = entry["tilt_group"]
        size = entry["size_words"]
        verdict = entry["verdict"]
        role = ", ".join(sorted(set(r for r in entry["roles"] if r != "video page"))) or "video page only"
        if size == "none":
            size_label = "no error"
        elif size == "commanded: none":
            size_label = "no tilt commanded"
        elif size == "commanded: mirrored":
            size_label = "mirrored tilt commanded"
        elif size.endswith("degree"):
            size_label = f"{size}s of error"
        else:
            size_label = f"{size} of error"
        gain = "" if entry["s3_gain"] is None else f" · tilt gain {entry['s3_gain']:.2f}"
        css = "good" if verdict in ("accepted", "caught") else "bad"
        cards.append(f'''      <article class="card" data-tilt="{tilt}" data-size="{html.escape(size)}" data-verdict="{html.escape(verdict)}">
        <video controls playsinline preload="metadata" src="clips/{entry['name']}.mp4"></video>
        <div class="meta">
          <div class="head">{html.escape(entry['model_name'])} &middot; path {entry['path'].upper()} &middot; photo {entry['picture']} &middot; {tilt} flight ({entry['required_tilt_deg']:.1f} degrees required tilt)</div>
          <div class="kind">Tilt error: {html.escape(size_label)}</div>
          <div class="result {css}">{html.escape(verdict)}</div>
          <div class="gains">{html.escape(entry['error_text'])}{gain}</div>
          <div class="note">Shown in: {html.escape(role)}</div>
        </div>
      </article>''')
    tilt_opts = [("all", "All"), ("gentle", "Gentle (5 to 10 degrees)"),
                 ("medium", "Medium (10 to 20 degrees)"), ("steep", "Steep (20 to 30 degrees)")]
    def options(items):
        return "\n".join(f'        <option value="{html.escape(v)}">{html.escape(t)}</option>' for v, t in items)
    html_text = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Night 3: the tilt check on new flights</title>
<style>
  body {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif; margin: 0;
         background: #14161a; color: #e9e9e9; line-height: 1.45; }}
  main {{ max-width: 1240px; margin: 0 auto; padding: 24px 18px 60px; }}
  h1 {{ font-size: 30px; margin: 0 0 8px; }}
  .intro {{ max-width: 900px; color: #d6dbe1; }}
  .legend {{ margin: 10px 0 14px; }}
  .legend span {{ display: inline-block; margin-right: 18px; }}
  .sw {{ display: inline-block; width: 34px; height: 0; border-top: 4px solid; vertical-align: middle; margin-right: 6px; }}
  .cyan {{ border-color: #00d2ff; }}
  .orange {{ border-color: #ff8c28; }}
  .filters {{ display: flex; gap: 18px; flex-wrap: wrap; padding: 12px 14px;
              background: #1e2228; border-radius: 8px; position: sticky; top: 0; z-index: 2; }}
  .filters label {{ font-size: 16px; }}
  .filters select {{ font-size: 16px; padding: 4px 8px; margin-left: 6px; background: #2a2f37;
                     color: #e9e9e9; border: 1px solid #4a515c; border-radius: 4px; }}
  #count {{ margin-left: auto; color: #b9c0c8; align-self: center; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 16px; margin-top: 16px; }}
  .card {{ background: #1e2228; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }}
  .card video {{ width: 100%; display: block; background: #000; }}
  .meta {{ padding: 10px 12px 12px; font-size: 15px; }}
  .head {{ font-weight: 600; }}
  .kind {{ color: #ffd27a; margin-top: 2px; }}
  .gains {{ color: #cfd6dd; margin-top: 2px; }}
  .result {{ margin-top: 4px; font-weight: 700; }}
  .result.good {{ color: #7ee787; }}
  .result.bad {{ color: #ff8a80; }}
  .note {{ margin-top: 4px; color: #b9c0c8; font-size: 14px; }}
  .links {{ margin-top: 8px; font-size: 14px; }}
  .links a {{ color: #8ab4f8; }}
</style>
</head>
<body>
<main>
  <h1>Night 3: the tilt check on new flights</h1>
  <p class="intro">Every video shows one generated flight. The solid orange line is the horizon the
  flight shows, measured by the check: camera motion plus slow drift from the photo reader. The
  dashed cyan line is the tilt the flight needs. The gauge and the strip at the bottom use the
  same colours. When an error is put in, two pictures are stacked: the flight as generated on top,
  and the same flight with the error put in below. The verdict comes from the frozen check: caught
  or missed for an error, accepted or wrongly rejected for a correct flight. Correct flights are
  called "wrongly rejected" when the check rejects them at size 0; the video itself may also tilt
  wrongly, and we cannot tell those apart.</p>
  <div class="legend">
    <span><i class="sw cyan"></i>cyan dashed: tilt the flight needs (required)</span>
    <span><i class="sw orange"></i>orange solid: tilt the video shows (measured)</span>
  </div>
  <div class="filters">
    <label>Required tilt
      <select id="tilt_filter">
{options(tilt_opts)}
      </select>
    </label>
    <label>Error size
      <select id="size_filter">
{options(SIZE_OPTIONS)}
      </select>
    </label>
    <label>Verdict
      <select id="verdict_filter">
{options(VERDICT_OPTIONS)}
      </select>
    </label>
    <span id="count"></span>
  </div>
  <div class="grid">
{chr(10).join(cards)}
  </div>
  <p class="links"><a href="../index.html">Back to the first night's page</a> &middot;
  <a href="{film_name}">The film (MP4)</a> &middot; <a href="{gif_name}">short GIF</a></p>
</main>
<script>
(function () {{
  var tf = document.getElementById('tilt_filter');
  var sf = document.getElementById('size_filter');
  var vf = document.getElementById('verdict_filter');
  var count = document.getElementById('count');
  function apply() {{
    var shown = 0;
    document.querySelectorAll('.card').forEach(function (c) {{
      var ok = (tf.value === 'all' || c.dataset.tilt === tf.value) &&
               (sf.value === 'all' || c.dataset.size === sf.value) &&
               (vf.value === 'all' || c.dataset.verdict === vf.value);
      c.style.display = ok ? '' : 'none';
      if (ok) shown++;
    }});
    count.textContent = shown + ' videos shown';
  }}
  tf.addEventListener('change', apply);
  sf.addEventListener('change', apply);
  vf.addEventListener('change', apply);
  apply();
}})();
</script>
</body>
</html>
'''
    return html_text


def build_index(yaml_path: Path = CLIPS_YAML, out_dir: Path = VISION,
                film_name: str = FINAL_FILM_NAME, gif_name: str = FINAL_GIF_NAME) -> Path:
    entries = clip_entries(yaml_path)
    out = Path(out_dir) / "index.html"
    out.write_text(_index_html(entries, film_name=film_name, gif_name=gif_name))
    return out


def link_from_main_index(index: Path = ROOT / "data/viz/index.html") -> None:
    """Add one link to the night 3 page at the top of the night 2 page; nothing is removed."""
    text = index.read_text()
    if 'href="night3/index.html"' in text:
        return
    anchor = "</h1>"
    if anchor not in text:
        raise SystemExit(f"cannot find </h1> in {index}")
    link = ('\n  <p class="links"><a href="night3/index.html">Night 3: the tilt check on new '
            'flights (videos of the test)</a></p>')
    index.write_text(text.replace(anchor, anchor + link, 1))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan", default="", help="JSON plan with the six chapters and credits")
    parser.add_argument("--out-dir", default=str(ROOT / "data/viz/night3"))
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("videos", help="render all overlay clips listed in configs/t13_film_clips.yaml")
    sub.add_parser("film", help="build data/viz/night3/film.mp4")
    sub.add_parser("gif", help="build data/viz/night3/film.gif from the film")
    sub.add_parser("index", help="write data/viz/night3/index.html and link it from data/viz/index.html")
    sub.add_parser("all", help="videos, film, gif and index in order")
    args = parser.parse_args(argv)
    if args.plan:
        result = build_film(Path(args.plan), Path(args.out_dir) / "film.mp4")
    elif args.cmd == "videos":
        written = render_videos()
        result = {"videos": [str(p) for p in written], "count": len(written)}
    elif args.cmd == "film":
        result = build_real_film()
    elif args.cmd == "gif":
        result = build_gif()
    elif args.cmd == "index":
        index = build_index()
        link_from_main_index()
        result = {"index": str(index)}
    elif args.cmd == "all":
        written = render_videos()
        film = build_real_film()
        gif = build_gif(start=_chapter3_start(film))
        index = build_index()
        link_from_main_index()
        result = {"videos": len(written), "film": film["out"], "duration_s": film["duration_s"],
                  "gif": gif, "index": str(index)}
    else:
        parser.error("give a command or --plan")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
