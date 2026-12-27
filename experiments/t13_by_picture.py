"""T13 picture breakdown: descriptive only, no change to the frozen check.

    pixi run python experiments/t13_by_picture.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.t13_score import smallest_error  # noqa: E402

TEST = ROOT / "results/t13/test/versions.csv"
DEV = ROOT / "results/t13/dev/versions.csv"
READ = ROOT / "results/t13/read/testA"
PICTURES = ROOT / "configs/t13_pictures.yaml"
OUT = ROOT / "results/t13/by_picture"
REPORT = ROOT / "reports/T13_by_picture.md"
MODELS = ("solarwm", "sana")


def _frac(pair) -> str:
    return f"{pair[0]}/{pair[1]}"


def _spearman(a, b) -> float:
    return float(np.corrcoef(rankdata(a), rankdata(b))[0, 1])


def _counts(rows: list[dict]) -> dict:
    zero = [r for r in rows if r["level"] == "zero_0"]
    out = {"correct": len({(r["model"], r["clip"]) for r in rows}),
           "wrong": sum(r["rejected"] for r in zero)}
    for size in (5.0, 10.0):
        cells = [r for r in rows if np.isfinite(r["size_value"])
                 and abs(r["size_value"] - size) < 1e-9]
        out[f"caught_{size:g}"] = [sum(r["rejected"] for r in cells), len(cells)]
    return out


def _load(path: Path) -> list[dict]:
    rows = []
    for raw in csv.DictReader(path.open()):
        if raw.get("part") not in (None, "", "A"):
            continue
        row = dict(raw)
        size = raw.get("size")
        row["size_value"] = (float(size) if size not in ("", None, "nan")
                             else float("nan"))
        row["correct"] = str(raw.get("correct")).strip().lower() == "true"
        row["rejected"] = str(raw.get("frozen_rejected")).strip().lower() == "true"
        rows.append(row)
    return rows


def main() -> int:
    test_rows, dev_rows = _load(TEST), _load(DEV)
    pictures = {p["id"]: p for p in yaml.safe_load(PICTURES.read_text())["pictures"]
                if p.get("split") == "test"}
    correct = [r for r in test_rows if r["correct"]]
    zero_rows = [r for r in test_rows if r["level"] == "zero_0"]

    # Clip-level GeoCalib uncertainty from the size-0 reading, whole picture input.
    unc = {}
    for r in zero_rows:
        reading = READ / f"{r['model']}__{r['tag']}__{r['clip']}__zero_0.json"
        try:
            data = json.loads(reading.read_text())
            unc[(r["model"], r["clip"])] = float(
                np.nanmedian(np.asarray(data["unc"]["whole"], float)))
        except (OSError, ValueError, KeyError):
            unc[(r["model"], r["clip"])] = float("nan")
    picture_table = []
    for pid in sorted(pictures):
        sub = [r for r in correct if r["picture"] == pid]
        zero = [r for r in sub if r["level"] == "zero_0"]
        sizes = sorted({r["size_value"] for r in sub if np.isfinite(r["size_value"])})
        rates = {}
        for size in sizes:
            cells = [r for r in sub if abs(r["size_value"] - size) < 1e-9]
            rates[size] = sum(r["rejected"] for r in cells) / len(cells)
        gains = [float(r["s3_gain_whole"]) for r in zero
                 if np.isfinite(float(r["s3_gain_whole"]))]
        uncertainties = [unc[(r["model"], r["clip"])] for r in zero]
        picture_table.append({
            "picture": pid, "place": pictures[pid]["place"], **_counts(sub),
            "smallest_error_deg": smallest_error(rates),
            "median_s3_gain_zero": float(np.median(gains)),
            "median_uncertainty": float(np.median(
                [x for x in uncertainties if np.isfinite(x)])),
        })
    model_table = [{"picture": pid, "model": model, **_counts(
        [r for r in correct if r["picture"] == pid and r["model"] == model])}
        for pid in sorted(pictures) for model in MODELS]
    # Rank correlations over the 48 test clips; resample the 24 paths.
    xs = np.array([unc[(r["model"], r["clip"])] for r in zero_rows], float)
    gains = np.array([float(r["s3_gain_whole"]) for r in zero_rows], float)
    path_names = sorted({r["path"] for r in zero_rows})
    path_id = {p: i for i, p in enumerate(path_names)}
    clip_paths = np.array([path_id[r["path"]] for r in zero_rows])
    groups = [np.flatnonzero(clip_paths == i) for i in range(len(path_names))]
    targets = [("|S3 gain - 0.81|", np.abs(gains - 0.81)),
               ("|S3 gain - 1|", np.abs(gains - 1.0))]
    rng = np.random.default_rng(1)
    boot = np.empty((5000, 2))
    for draw_i in range(5000):
        draw = rng.integers(0, len(path_names), len(path_names))
        idx = np.concatenate([groups[i] for i in draw])
        for j, (_, y) in enumerate(targets):
            boot[draw_i, j] = _spearman(xs[idx], y[idx])
    correlations = {"n_clips": len(zero_rows), "n_paths": len(path_names),
                    "resamples": 5000, "seed": 1,
                    "targets": [{"target": label, "rho": _spearman(xs, y),
                                 "lo": float(np.percentile(boot[:, j], 2.5)),
                                 "hi": float(np.percentile(boot[:, j], 97.5))}
                                for j, (label, y) in enumerate(targets)]}
    # Post hoc shift on size-0 correct flights: development against test.
    shift = {}
    for split, source in (("development", dev_rows), ("test", test_rows)):
        sub = [r for r in source if r["level"] == "zero_0" and r["correct"]]
        shift[split] = {}
        for model in MODELS:
            mm = [r for r in sub if r["model"] == model]
            shift[split][model] = {
                "n": len(mm),
                "reader_gain_whole": float(np.median([float(r["reader_gain_whole"]) for r in mm])),
                "s3_gain_whole": float(np.median([float(r["s3_gain_whole"]) for r in mm]))}
    # Post hoc variant only: middle at 1.0, same width 0.26 (0.74 to 1.26).
    def post_hoc_rejected(row: dict) -> bool:
        gain = float(row["s3_gain_whole"])
        return gain < 0.74 or gain > 1.26
    zero_correct = [r for r in correct if r["level"] == "zero_0"]
    post_hoc = {"middle": 1.0, "width": 0.26, "lo": 0.74, "hi": 1.26,
                "false_rejections": [sum(post_hoc_rejected(r) for r in zero_correct), len(zero_correct)],
                "caught": {}}
    for label, tilt in (("medium_steep", ("medium", "steep")), ("all", None)):
        post_hoc["caught"][label] = {}
        for size in (5.0, 7.5, 10.0):
            cells = [r for r in correct if abs(r["size_value"] - size) < 1e-9
                     and (tilt is None or r["tilt_group"] in tilt)]
            post_hoc["caught"][label][f"{size:g}"] = [
                sum(post_hoc_rejected(r) for r in cells), len(cells)]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "numbers.json").write_text(json.dumps({
        "pictures": picture_table, "models": model_table,
        "correlations": correlations, "shift": shift, "post_hoc": post_hoc,
    }, indent=2))
    picture_rows = "\n".join(
        f"| {row['picture']} | {row['place']} | {row['correct']} | {row['wrong']} | "
        f"{_frac(row['caught_5'])} | {_frac(row['caught_10'])} | "
        f"{'over 10' if row['smallest_error_deg'] is None else round(row['smallest_error_deg'], 1)} | "
        f"{row['median_s3_gain_zero']:.2f} | {row['median_uncertainty']:.3f} |"
        for row in picture_table)
    model_rows = "\n".join(
        f"| {row['picture']} | {row['model']} | {row['correct']} | {row['wrong']} | "
        f"{_frac(row['caught_5'])} | {_frac(row['caught_10'])} |" for row in model_table)
    correlation_rows = "\n".join(
        "| " + item["target"].replace("|", "\\|")
        + f" | {item['rho']:.2f} | [{item['lo']:.2f}, {item['hi']:.2f}] |"
        for item in correlations["targets"])
    dev, test, ph = shift["development"], shift["test"], post_hoc
    report = (
        "# Which test pictures are hard?\n\nDescriptive only. Nothing here changes the frozen check, "
        "and nothing here is a claim.\n\n## Per test picture\n\n"
        "| Picture | Place | Correct flights | Wrongly rejected | Caught at 5 deg | Caught at 10 deg | "
        "Smallest error in 80% (deg) | Median S3 gain at size 0 | Median reader uncertainty |\n"
        "|---|---|---|---|---|---|---|---|---|\n" + picture_rows + "\n\n"
        "Each picture has only 3 paths per model: single pictures are too few for conclusions.\n\n"
        "## Counts per picture and model\n\n"
        "| Picture | Model | Correct flights | Wrongly rejected | Caught at 5 deg | Caught at 10 deg |\n"
        "|---|---|---|---|---|---|\n" + model_rows + "\n\n## Rank correlation\n\n"
        f"Spearman rank correlation over the {correlations['n_clips']} test clips ({correlations['n_paths']} paths; "
        f"path bootstrap {correlations['resamples']} resamples, seed {correlations['seed']}): median reader uncertainty "
        "(unc.whole at size 0) against the size-0 deviation.\n\n"
        "| Target | Spearman rho | 95% path-bootstrap interval |\n|---|---|---|\n"
        + correlation_rows + "\n\n## Post hoc: shift from development to test\n\n"
        f"On the development pictures at size 0 (correct flights), median reader gain (whole picture) is "
        f"{dev['solarwm']['reader_gain_whole']:.2f} for SolarWM and {dev['sana']['reader_gain_whole']:.2f} for SANA-WM; "
        f"median S3 gain is {dev['solarwm']['s3_gain_whole']:.2f} and {dev['sana']['s3_gain_whole']:.2f}. "
        f"On the test pictures the same medians are {test['solarwm']['reader_gain_whole']:.2f} and "
        f"{test['sana']['reader_gain_whole']:.2f} for reader gain, and {test['solarwm']['s3_gain_whole']:.2f} and "
        f"{test['sana']['s3_gain_whole']:.2f} for S3 gain. This upward shift on the test pictures is the likely reason "
        "for the wrong rejections at size 0; this is post hoc and nothing was refitted.\n\n"
        "## Post hoc variant: middle 1.0, width 0.26\n\n"
        "**POST HOC: not a result of the frozen check.** S3 with middle 1.0 and the same width 0.26 "
        "(limits 0.74 to 1.26):\n\n"
        "| Variant | False rejections at 0 deg | Caught 5 deg (medium+steep) | Caught 7.5 deg (medium+steep) | "
        "Caught 10 deg (medium+steep) | Caught 5 deg (all) | Caught 7.5 deg (all) | Caught 10 deg (all) |\n"
        "|---|---|---|---|---|---|---|---|\n"
        f"| S3, middle 1.0, width 0.26 | {_frac(ph['false_rejections'])} | "
        f"{_frac(ph['caught']['medium_steep']['5'])} | {_frac(ph['caught']['medium_steep']['7.5'])} | "
        f"{_frac(ph['caught']['medium_steep']['10'])} | {_frac(ph['caught']['all']['5'])} | "
        f"{_frac(ph['caught']['all']['7.5'])} | {_frac(ph['caught']['all']['10'])} |\n")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(report)
    print(f"wrote {OUT} and {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
