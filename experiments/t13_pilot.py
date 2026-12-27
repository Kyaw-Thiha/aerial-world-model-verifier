"""T13 picture pilot numbers (Step 3): still, heading error, MUSIQ ratio and verdicts.

    pixi run -e gpu python experiments/t13_pilot.py
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import experiments.t10_own_mistakes as t10  # noqa: E402
import experiments.t12_score as t12_score  # noqa: E402
from experiments.t3_second_method import load_pose  # noqa: E402

RULE = ROOT / "configs/t13_pilot.yaml"
PICTURES = ROOT / "configs/t13_pictures.yaml"
T12_PATHS = ROOT / "results/t12/paths.npz"
CLIPS = ROOT / "data/t13/clips"
MOTION = ROOT / "data/t13/motion/pilot"
QUALITY = ROOT / "results/t13/quality"
OUT = ROOT / "results/t13"
HEADING_MAX_DEG = 15.0
MUSIQ_MIN_RATIO = 0.70
MUSIQ_STEP_RISE = 5.0
MODELS = ("solarwm", "sana")
DEFAULT_STEPS = {"solarwm": 4, "sana": 20}
STEP_TAGS = {"solarwm": ("pilot_steps8", 8), "sana": ("pilot_steps40", 40)}
# SolarWM's release only supports 4 steps (self_forcing NFE4 only), so pilot_steps8 was not run.
MORE_STEPS_SUPPORTED = {"solarwm": False, "sana": True}
CSV_FIELDS = ["model", "tag", "clip_id", "path", "picture", "split", "greyscale",
              "steps", "still", "heading_err_deg", "musiq_last_s", "musiq_start",
              "musiq_ratio", "pass_not_still", "pass_heading", "pass_quality",
              "pass_all", "missing"]


def load_pictures(path: Path = PICTURES) -> dict[str, dict]:
    return {p["id"]: p for p in yaml.safe_load(Path(path).read_text())["pictures"]}


def _picture_ids(text: str, pictures: dict[str, dict]) -> list[str]:
    dev = sorted(k for k, p in pictures.items() if p.get("split") == "dev")
    uzh = sorted(k for k, p in pictures.items() if p.get("split") == "uzh")
    if text == "dev":
        return dev
    if text == "uzh":
        return uzh
    if text == "first 2 dev by id":
        return dev[:2]
    if text == "first dev by id":
        return dev[:1]
    raise ValueError(f"unknown picture group {text!r}")


def expected_clips(rule: dict, pictures: dict[str, dict]) -> list[dict]:
    path = re.search(r"\bpath\s+([A-Za-z0-9_]+)", rule["flight"]).group(1)
    out = []
    for entry in rule["clips"]:
        model = entry["model"]
        if entry["tag"] == "pilot_steps8" and not MORE_STEPS_SUPPORTED.get(model, True):
            continue
        for pid in _picture_ids(entry["pictures"], pictures):
            out.append({"model": model, "tag": entry["tag"], "steps": int(entry["steps"]),
                        "clip_id": f"{path}__{pid}__correct", "path": path,
                        "picture": pid})
    return out


def _steps_for(model: str, tag: str):
    if tag == "pilot":
        return DEFAULT_STEPS.get(model)
    for m, (step_tag, steps) in STEP_TAGS.items():
        if m == model and tag == step_tag:
            return steps
    return None


def discover_local(pictures: dict[str, dict], clips_root: Path = CLIPS) -> list[dict]:
    out = []
    for mp4 in sorted(Path(clips_root).glob("*/*/*/clip.mp4")):
        model, tag, clip_id = mp4.parts[-4], mp4.parts[-3], mp4.parts[-2]
        parts = clip_id.split("__")
        path = parts[0]
        picture = parts[1] if len(parts) > 1 else ""
        out.append({"model": model, "tag": tag, "steps": _steps_for(model, tag),
                    "clip_id": clip_id, "path": path, "picture": picture})
    return out


def load_quality(root: Path = QUALITY) -> dict[tuple[str, str, str], dict]:
    out = {}
    for f in sorted(Path(root).glob("*.json")):
        try:
            d = json.loads(f.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        model, tag = d.get("model"), d.get("tag")
        for cid, rec in (d.get("clips") or {}).items():
            out[(model, tag, cid)] = {
                "last_s_med": rec.get("last_s_med"), "start_med": rec.get("start_med"),
                "file": f.name}
    return out


def heading_error(paths_npz, path: str, motion_path: Path) -> float:
    pose = load_pose(Path(motion_path))
    if pose is None:
        return float("nan")
    geom = t12_score._geometry(paths_npz, path)
    hf = t10.heading_follow(pose["R"], geom["R_cmd"], geom["speed"])
    return float(hf["heading_err_deg"])


def _finite(x) -> bool:
    try:
        return bool(np.isfinite(float(x)))
    except (TypeError, ValueError):
        return False


def build_rows(expected: list[dict], pictures: dict[str, dict], still_map: dict,
               quality: dict, paths_npz, clips_root: Path = CLIPS,
               motion_root: Path = MOTION) -> list[dict]:
    seen = set()
    specs = []
    for c in expected:
        key = (c["model"], c["tag"], c["clip_id"])
        if key not in seen:
            seen.add(key)
            specs.append(c)
    for c in discover_local(pictures, clips_root):
        key = (c["model"], c["tag"], c["clip_id"])
        if key not in seen:
            seen.add(key)
            specs.append(c)
    rows = []
    for spec in specs:
        model, tag, clip_id = spec["model"], spec["tag"], spec["clip_id"]
        path, picture = spec["path"], spec["picture"]
        pic = pictures.get(picture, {})
        mp4 = Path(clips_root) / model / tag / clip_id / "clip.mp4"
        motion_path = Path(motion_root) / f"{model}__{tag}__{clip_id}__orig.npz"
        missing = []
        if not mp4.exists():
            missing.append("clip")
        if not motion_path.exists():
            missing.append("motion")
        q = quality.get((model, tag, clip_id))
        if q is None or not _finite(q.get("last_s_med")) or not _finite(q.get("start_med")) \
                or float(q["start_med"]) <= 0:
            missing.append("quality")
            musiq_last = musiq_start = ratio = float("nan")
        else:
            musiq_last = float(q["last_s_med"])
            musiq_start = float(q["start_med"])
            ratio = musiq_last / musiq_start
        still_info = still_map.get(str(mp4)) if mp4.exists() else None
        still = None if still_info is None else bool(still_info.get("still"))
        heading = heading_error(paths_npz, path, motion_path) if motion_path.exists() else float("nan")
        row = {
            "model": model, "tag": tag, "clip_id": clip_id, "path": path,
            "picture": picture, "split": pic.get("split"),
            "greyscale": bool(pic.get("greyscale", False)),
            "steps": spec.get("steps"),
            "still": still, "heading_err_deg": heading,
            "musiq_last_s": musiq_last, "musiq_start": musiq_start,
            "musiq_ratio": ratio,
            "pass_not_still": bool(still is not None and not still),
            "pass_heading": bool(_finite(heading) and heading <= HEADING_MAX_DEG),
            "pass_quality": bool(_finite(ratio) and ratio >= MUSIQ_MIN_RATIO),
            "missing": missing,
        }
        row["pass_all"] = bool(row["pass_not_still"] and row["pass_heading"]
                               and row["pass_quality"])
        rows.append(row)
    return rows


def model_verdict(rows: list[dict], pictures: dict[str, dict]) -> dict:
    dev = sorted(k for k, p in pictures.items() if p.get("split") == "dev")
    out = {}
    for model in MODELS:
        by_pic = {r["picture"]: r for r in rows
                  if r["model"] == model and r["tag"] == "pilot"
                  and r["path"] == "s_8" and r["picture"] in dev}
        passed = [pid for pid in dev if by_pic.get(pid, {}).get("pass_all")]
        out[model] = {"dev_pictures": dev, "n_dev": len(dev),
                      "passed_pictures": passed, "n_passed": len(passed),
                      "model_passes": len(passed) >= 2,
                      "picture_pass": {pid: bool(by_pic.get(pid, {}).get("pass_all"))
                                       for pid in dev},
                      "missing": {pid: by_pic[pid]["missing"] for pid in dev
                                  if pid in by_pic and by_pic[pid]["missing"]}}
    return out


def _available(row: dict, criterion: str) -> bool:
    if criterion == "not_still":
        return "clip" not in row["missing"]
    if criterion == "heading":
        return "motion" not in row["missing"]
    return "quality" not in row["missing"]


def step_comparison(rows: list[dict]) -> dict:
    pairs = []
    for model in MODELS:
        if not MORE_STEPS_SUPPORTED.get(model, True):
            continue
        tag, steps = STEP_TAGS[model]
        defaults = {r["picture"]: r for r in rows
                    if r["model"] == model and r["tag"] == "pilot"
                    and r["path"] == "s_8"}
        mores = [r for r in rows if r["model"] == model and r["tag"] == tag
                 and r["path"] == "s_8"]
        for more in sorted(mores, key=lambda r: r["picture"]):
            default = defaults.get(more["picture"])
            diff = float("nan")
            if default is not None and _finite(more["musiq_last_s"]) \
                    and _finite(default["musiq_last_s"]):
                diff = float(more["musiq_last_s"] - default["musiq_last_s"])
            heading = float(more["heading_err_deg"])
            pairs.append({
                "model": model, "picture": more["picture"],
                "default_tag": "pilot", "default_steps": DEFAULT_STEPS[model],
                "more_tag": tag, "more_steps": steps,
                "default_musiq_last_s": default["musiq_last_s"] if default else float("nan"),
                "more_musiq_last_s": more["musiq_last_s"],
                "diff_musiq_last_s": diff,
                "more_heading_err_deg": heading,
                "heading_within_15": bool(_finite(heading) and heading <= HEADING_MAX_DEG),
                "complete": bool(_finite(diff) and _finite(heading)),
                "missing": more["missing"],
            })
    per_model = {}
    for model in MODELS:
        sub = [p for p in pairs if p["model"] == model]
        if not MORE_STEPS_SUPPORTED.get(model, True):
            per_model[model] = {"supported": False, "n_pairs": 0,
                                "note": "SolarWM release supports 4 steps only (no pilot_steps8)"}
            continue
        d = [p["diff_musiq_last_s"] for p in sub if _finite(p["diff_musiq_last_s"])]
        h = [p["more_heading_err_deg"] for p in sub if _finite(p["more_heading_err_deg"])]
        per_model[model] = {
            "supported": True,
            "n_pairs": len(sub),
            "n_complete": sum(bool(p["complete"]) for p in sub),
            "median_diff_musiq_last_s": float(np.median(d)) if d else float("nan"),
            "max_heading_err_deg": float(np.max(h)) if h else float("nan"),
            "heading_within_15": bool(h and all(p["heading_within_15"] for p in sub)),
        }
    diffs = [p["diff_musiq_last_s"] for p in pairs if _finite(p["diff_musiq_last_s"])]
    headings = [p["more_heading_err_deg"] for p in pairs if _finite(p["more_heading_err_deg"])]
    complete = bool(pairs and all(p["complete"] for p in pairs))
    median_diff = float(np.median(diffs)) if diffs else float("nan")
    heading_ok = bool(len(headings) == len(pairs) and headings
                      and all(p["heading_within_15"] for p in pairs))
    return {
        "pairs": pairs,
        "per_model": per_model,
        "unsupported_models": {m: "no pilot_steps8: SolarWM release supports 4 steps only"
                               for m in MODELS if not MORE_STEPS_SUPPORTED.get(m, True)},
        "n_pairs": len(pairs),
        "n_complete": sum(bool(p["complete"]) for p in pairs),
        "complete": complete,
        "median_diff_musiq_last_s": median_diff,
        "musiq_rise_at_least_5": bool(_finite(median_diff) and median_diff >= MUSIQ_STEP_RISE),
        "heading_within_15": heading_ok,
        "rule_pass_excluding_money": bool(complete and _finite(median_diff)
                                          and median_diff >= MUSIQ_STEP_RISE and heading_ok),
        "money_condition": "step 6 must fit the money; not evaluated here",
    }


def greyscale_comparison(rows: list[dict], pictures: dict[str, dict]) -> dict:
    grey_ids = sorted(k for k, p in pictures.items() if p.get("greyscale"))
    criteria = ("not_still", "heading", "quality")
    out = {}
    for model in MODELS:
        grey = [r for r in rows if r["model"] == model and r["tag"] == "pilot"
                and r["path"] == "s_8" and r["picture"] in grey_ids]
        colour = [r for r in rows if r["model"] == model and r["tag"] == "pilot"
                  and r["path"] == "s_8" and r["picture"] not in grey_ids]
        detail = {}
        any_worse = False
        any_grey_available = False
        for c in criteria:
            g_rows = [r for r in grey if _available(r, c)]
            c_rows = [r for r in colour if _available(r, c)]
            grey_pass = None if not g_rows else all(r[f"pass_{c}"] for r in g_rows)
            c_flags = [r[f"pass_{c}"] for r in c_rows]
            if g_rows:
                any_grey_available = True
            worse = None
            if g_rows:
                worse = bool(not grey_pass and any(c_flags))
                any_worse = any_worse or worse
            detail[c] = {
                "greyscale_pass": grey_pass,
                "colour_pass_count": sum(bool(x) for x in c_flags),
                "colour_total": len(c_flags),
                "colour_any_pass": bool(any(c_flags)) if c_flags else None,
                "colour_all_pass": bool(all(c_flags)) if c_flags else None,
                "clearly_worse": worse,
            }
        out[model] = {
            "greyscale_pictures": grey_ids,
            "criteria": detail,
            "greyscale_available": any_grey_available,
            "clearly_worse": bool(any_worse) if any_grey_available else None,
            "uzh_can_join_test": (not any_worse) if any_grey_available else None,
        }
    return out


def _csv_row(row: dict) -> dict:
    out = dict(row)
    out["missing"] = ";".join(row["missing"])
    return out


def write_outputs(out_dir: Path, result: dict, rows: list[dict]) -> None:
    json_path = out_dir / "pilot.json"
    csv_path = out_dir / "pilot.csv"
    if json_path.exists() or csv_path.exists():
        raise SystemExit(f"refusing to overwrite {json_path} or {csv_path}")
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(result, indent=1))
    with csv_path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow(_csv_row(r))


def run(out_dir: Path, clips_root: Path = CLIPS, motion_root: Path = MOTION,
        quality_root: Path = QUALITY, rule_path: Path = RULE,
        pictures_path: Path = PICTURES, paths_npz_path: Path = T12_PATHS) -> dict:
    for name in ("pilot.json", "pilot.csv"):
        if (out_dir / name).exists():
            raise SystemExit(f"refusing to overwrite {out_dir / name}")
    rule = yaml.safe_load(Path(rule_path).read_text())
    pictures = load_pictures(pictures_path)
    expected = expected_clips(rule, pictures)
    # expected clips missing on disk are kept as rows so the missing files show up
    expected_missing = [c for c in expected
                        if not (Path(clips_root) / c["model"] / c["tag"]
                                / c["clip_id"] / "clip.mp4").exists()]
    mp4s = [str(Path(clips_root) / c["model"] / c["tag"] / c["clip_id"] / "clip.mp4")
            for c in expected if c not in expected_missing]
    for c in discover_local(pictures, clips_root):
        p = Path(clips_root) / c["model"] / c["tag"] / c["clip_id"] / "clip.mp4"
        if str(p) not in mp4s:
            mp4s.append(str(p))
    still_map = t10.motion_for_paths(mp4s) if mp4s else {}
    quality = load_quality(quality_root)
    paths_npz = np.load(paths_npz_path)
    rows = build_rows(expected, pictures, still_map, quality, paths_npz,
                      clips_root, motion_root)
    verdict = model_verdict(rows, pictures)
    steps = step_comparison(rows)
    greyscale = greyscale_comparison(rows, pictures)
    missing = {
        "expected_clips": [f"{c['model']}/{c['tag']}/{c['clip_id']}" for c in expected_missing],
        "motion": [f"{r['model']}/{r['tag']}/{r['clip_id']}" for r in rows
                   if "motion" in r["missing"]],
        "quality": [f"{r['model']}/{r['tag']}/{r['clip_id']}" for r in rows
                    if "quality" in r["missing"]],
    }
    result = {
        "rule": str(Path(rule_path).relative_to(ROOT) if Path(rule_path).is_relative_to(ROOT)
                    else str(rule_path)),
        "thresholds": {"heading_max_deg": HEADING_MAX_DEG,
                       "musiq_ratio_min": MUSIQ_MIN_RATIO,
                       "musiq_step_rise": MUSIQ_STEP_RISE,
                       "model_pass_dev_pictures": 2},
        "clips": rows,
        "verdict": verdict,
        "step_comparison": steps,
        "greyscale_comparison": greyscale,
        "missing": missing,
    }
    write_outputs(out_dir, result, rows)
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    result = run(Path(args.out))
    rows = result["clips"]
    print(f"{'model':8s} {'tag':14s} {'picture':7s} {'still':>5s} {'heading':>8s} "
          f"{'musiq_r':>8s} {'pass':>5s} missing")
    for r in rows:
        print(f"{r['model']:8s} {r['tag']:14s} {r['picture']:7s} "
              f"{str(r['still']):>5s} {r['heading_err_deg']:8.2f} {r['musiq_ratio']:8.3f} "
              f"{str(r['pass_all']):>5s} {','.join(r['missing'])}")
    for model, v in result["verdict"].items():
        print(f"verdict {model}: {v['n_passed']}/{v['n_dev']} dev pictures pass all "
              f"three numbers -> {'PASS' if v['model_passes'] else 'FAIL'}")
    s = result["step_comparison"]
    print(f"steps: median diff MUSIQ last second {s['median_diff_musiq_last_s']:.2f} "
          f"(>=5: {s['musiq_rise_at_least_5']}), heading within 15: "
          f"{s['heading_within_15']}, complete: {s['complete']}")
    for model, g in result["greyscale_comparison"].items():
        print(f"greyscale {model}: clearly worse {g['clearly_worse']}, "
              f"uzh can join test {g['uzh_can_join_test']}")
    print(f"missing clips: {result['missing']['expected_clips']}")
    print(f"missing motion: {len(result['missing']['motion'])}; "
          f"missing quality: {len(result['missing']['quality'])}")
    print(f"wrote {args.out}/pilot.json and {args.out}/pilot.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
