"""Choose the night 3 film clips by rule from the frozen test table.

Writes configs/t13_film_clips.yaml before any test video is rendered or watched.

    pixi run -e gpu python experiments/t13_film_clips.py --out configs/t13_film_clips.yaml
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = ROOT / "results/t13/test/versions.csv"
MODELS = ("solarwm", "sana")
MODEL_NAMES = {"solarwm": "SolarWM", "sana": "SANA-WM"}
FILM_SIZES = (0.0, 2.0, 5.0, 10.0)
EXTRA_MAX = 12
NO_CAUGHT = "over 10"

FILM_RULE = (
    "From results/t13/test/versions.csv, part A, correct flights only. For each model and each "
    "medium test path, skip the path if the frozen check wrongly rejects its size 0 clip; otherwise "
    "take the smallest error size the frozen check caught on that path, or 'over 10' if it caught "
    "none. The median of those sizes over the model's remaining medium paths is the middle. The "
    "chosen path is the one whose size is closest to the middle, ties by path name. Chapter 3 uses "
    "SolarWM's chosen path at 0, 2, 5 and 10 degrees; if the SANA-WM chosen path differs it is shown "
    "at 0 and 10 degrees too. Chapter 4 uses the same path when its testB none and mirrored clips "
    "exist, otherwise the first medium path by name of that model that has both. Chapter 6 takes "
    "one miss as the first 10 degree clip missed on a correct flight, and one false rejection as the "
    "first correct flight wrongly rejected at size 0, both ordered by model (SolarWM first) then path name."
)
EXTRA_RULE = (
    "For the video page, up to 12 more clips: medium and steep correct part A paths not already used "
    "in the film, round robin over four groups (SolarWM medium, SolarWM steep, SANA-WM medium, "
    "SANA-WM steep), each group in path name order. For each path take the clip at the smallest "
    "error size the frozen check caught, or the 10 degree clip if it caught none. The film and extra "
    "lists together stay within 24 videos."
)


def _rows() -> list[dict]:
    with open(VERSIONS, newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["_correct"] = row["correct"] == "True"
        row["_rejected"] = row["frozen_rejected"] == "True"
        row["_size"] = None if row["size"] == "" else float(row["size"])
    return rows


def _a_correct(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["part"] == "A" and r["_correct"]]


def _kind_of(rows: list[dict], model: str, path: str) -> str | None:
    kinds = {r["kind"] for r in rows if r["model"] == model and r["path"] == path
             and r["kind"] in ("little", "much")}
    if len(kinds) != 1:
        return None
    return kinds.pop()


def _level_for(rows: list[dict], model: str, path: str, tag: str, size: float) -> str | None:
    if size == 0.0:
        hit = [r for r in rows if r["model"] == model and r["path"] == path and r["tag"] == tag
               and r["level"] == "zero_0"]
        return hit[0]["level"] if hit else None
    hit = [r for r in rows if r["model"] == model and r["path"] == path and r["tag"] == tag
           and r["_size"] == size and r["kind"] in ("little", "much")]
    return hit[0]["level"] if hit else None


def _smallest_caught(rows: list[dict], model: str, path: str) -> float | str:
    caught = [r["_size"] for r in rows if r["part"] == "A" and r["_correct"]
              and r["model"] == model and r["path"] == path and r["_size"] not in (None, 0.0)
              and r["_rejected"]]
    return min(caught) if caught else NO_CAUGHT


def _sort_key(value: float | str) -> float:
    return float("inf") if value == NO_CAUGHT else float(value)


def choose(rows: list[dict]) -> dict:
    """Apply the written rules and return the yaml structure (without rule text)."""
    a_rows = _a_correct(rows)

    # one medium path per model: middle caught size, closest path, ties by name
    chosen: dict[str, dict] = {}
    for model in MODELS:
        paths = sorted({r["path"] for r in a_rows if r["model"] == model
                        and r["tilt_group"] == "medium"})
        kept, skipped = [], []
        for path in paths:
            zero = [r for r in a_rows if r["model"] == model and r["path"] == path
                    and r["level"] == "zero_0"]
            if zero and zero[0]["_rejected"]:
                skipped.append(path)
                continue
            kept.append((path, _smallest_caught(rows, model, path)))
        middle = statistics.median(_sort_key(value) for _, value in kept)
        path, value = min(kept, key=lambda item: (abs(_sort_key(item[1]) - middle), item[0]))
        clip = [r for r in a_rows if r["model"] == model and r["path"] == path][0]
        chosen[model] = {
            "path": path, "picture": clip["picture"], "clip_id": clip["clip_id"],
            "kind": _kind_of(rows, model, path),
            "smallest_caught_deg": value, "middle_deg": middle,
            "paths_used_for_median": {p: v for p, v in kept},
            "paths_skipped_wrongly_rejected_at_0": skipped,
        }

    # chapter 3: SolarWM chosen at 0, 2, 5, 10; SANA-WM at 0, 10 when its path differs
    chapter3 = {}
    for model in MODELS:
        info = chosen[model]
        if model == "solarwm":
            sizes = FILM_SIZES
        elif info["path"] != chosen["solarwm"]["path"]:
            sizes = (0.0, 10.0)
        else:
            sizes = ()
        levels = [_level_for(rows, model, info["path"], "testA", size) for size in sizes]
        if any(level is None for level in levels):
            missing = [size for size, level in zip(sizes, levels) if level is None]
            raise SystemExit(f"chapter 3: no clips for {model} {info['path']} at {missing}")
        if sizes:
            chapter3[model] = {"path": info["path"], "picture": info["picture"],
                               "clip_id": info["clip_id"], "sizes": list(sizes), "levels": levels}

    # chapter 4: testB none and mirrored on the chosen path, else first medium path with both
    chapter4 = {}
    for model in MODELS:
        candidate = chosen[model]["path"]
        search = [candidate] + sorted(
            {r["path"] for r in rows if r["part"] == "B" and r["model"] == model
             and r["tilt_group"] == "medium" and r["path"] != candidate})
        found = None
        for path in search:
            arms = {r["arm"]: r for r in rows if r["part"] == "B" and r["model"] == model
                    and r["path"] == path and r["arm"] in ("none", "mirrored")
                    and r["tag"] == "testB"}
            if {"none", "mirrored"} <= set(arms):
                found = path
                chapter4[model] = {
                    "path": path, "picture": arms["none"]["picture"],
                    "same_as_chosen_path": path == candidate,
                    "none": {"clip_id": arms["none"]["clip_id"], "level": "zero_0"},
                    "mirrored": {"clip_id": arms["mirrored"]["clip_id"], "level": "zero_0"},
                }
                break
        if found is None:
            raise SystemExit(f"chapter 4: no medium path with none and mirrored for {model}")

    # chapter 6: first miss at 10 degrees, first false rejection at size 0
    def _order(row: dict) -> tuple:
        return (MODELS.index(row["model"]), row["path"])

    misses = sorted((r for r in a_rows if r["_size"] == 10.0 and not r["_rejected"]),
                    key=_order)
    wrong = sorted((r for r in a_rows if r["level"] == "zero_0" and r["_rejected"]),
                   key=_order)
    if not misses or not wrong:
        raise SystemExit("chapter 6: need one miss at 10 degrees and one false rejection at size 0")
    chapter6 = {
        "miss": {"model": misses[0]["model"], "path": misses[0]["path"],
                 "picture": misses[0]["picture"], "clip_id": misses[0]["clip_id"],
                 "tilt_group": misses[0]["tilt_group"], "level": misses[0]["level"],
                 "size_deg": 10.0},
        "false_rejection": {"model": wrong[0]["model"], "path": wrong[0]["path"],
                            "picture": wrong[0]["picture"], "clip_id": wrong[0]["clip_id"],
                            "tilt_group": wrong[0]["tilt_group"], "level": "zero_0",
                            "size_deg": 0.0},
    }

    # extras: round robin over four medium/steep groups, skipping paths already in the film
    # a path already shown anywhere in the film is left out of the extra list
    used_paths = {("solarwm", chosen["solarwm"]["path"]), ("sana", chosen["sana"]["path"]),
                  ("solarwm", chapter4["solarwm"]["path"]), ("sana", chapter4["sana"]["path"]),
                  (chapter6["miss"]["model"], chapter6["miss"]["path"]),
                  (chapter6["false_rejection"]["model"], chapter6["false_rejection"]["path"])}
    groups = []
    for model in MODELS:
        for group in ("medium", "steep"):
            paths = sorted({r["path"] for r in a_rows if r["model"] == model
                            and r["tilt_group"] == group and (model, r["path"]) not in used_paths})
            groups.append([(model, path) for path in paths])
    extra = []
    cursor = 0
    while len(extra) < EXTRA_MAX and any(cursor < len(g) for g in groups):
        for g in groups:
            if len(extra) >= EXTRA_MAX:
                break
            if cursor >= len(g):
                continue
            model, path = g[cursor]
            value = _smallest_caught(rows, model, path)
            size = 10.0 if value == NO_CAUGHT else float(value)
            level = _level_for(rows, model, path, "testA", size)
            if level is None:
                raise SystemExit(f"extra: no {size} degree clip for {model} {path}")
            clip = [r for r in a_rows if r["model"] == model and r["path"] == path][0]
            extra.append({"model": model, "path": path, "picture": clip["picture"],
                          "clip_id": clip["clip_id"], "tilt_group": clip["tilt_group"],
                          "level": level, "size_deg": size,
                          "smallest_caught_deg": value})
        cursor += 1

    return {
        "chosen": chosen,
        "chapter3": chapter3,
        "chapter4": chapter4,
        "chapter6": chapter6,
        "extra": extra,
    }


def build_yaml() -> dict:
    rows = _rows()
    picked = choose(rows)
    return {
        "version": 1,
        "date": "2026-12-27",
        "source": "results/t13/test/versions.csv",
        "rule_film": FILM_RULE,
        "rule_extra": EXTRA_RULE,
        "tests": {
            "chapter3": picked["chapter3"],
            "chapter4": picked["chapter4"],
            "chapter6": picked["chapter6"],
            "extra": picked["extra"],
        },
        "chosen_by_model": picked["chosen"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(ROOT / "configs/t13_film_clips.yaml"))
    args = parser.parse_args(argv)
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    data = build_yaml()
    text = ("# T13 step 8: clips for the night 3 film and video page, chosen by rule from\n"
            "# results/t13/test/versions.csv before any test video was rendered or watched.\n"
            + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100))
    out.write_text(text)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
