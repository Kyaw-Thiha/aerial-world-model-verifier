"""T01: the clip manifest and the cost table.

Joins the volume-side manifest (``results/t01/manifest/clips.json``, written by
``remote/t01_collect.py``) to the path table (``results/t01/paths_summary.json``) and writes

    results/t/manifest.csv      one row per delivered clip
    results/t/cost_table.md     delivered counts, cluster counts and USD per clip per generator

Per-clip cost is the clip's own wall seconds x the GPU list price (A100-80GB 2.50, A10G 1.10
USD/h).  Model-load and image-build time is not inside a clip's seconds, so the wall-time sum is
a *lower* bound; the authoritative spend is `modal billing report`, recorded in
``docs/COST_LEDGER.md``, and the ratio between the two is reported.

    pixi run python experiments/t01_manifest.py
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PRICE = {"solarwm": 2.50, "sana": 2.50, "anwm": 1.10}
DECLARED_FRAMES = {"solarwm": 81, "sana": 81, "anwm": 16}
SEED = {"s42": 42, "s43": 43, "s0": 0, "s1": 1}
MODELS = ("solarwm", "sana", "anwm")


def parse_clip(model: str, clip_dir: str) -> tuple[str | None, str | None]:
    """(path, scene) from the clip directory name.

    Camera models write ``<path>__<scene>``; ANWM writes ``C/t01_<path>_<scene>``.
    """
    name = clip_dir.split("/")[-1]
    if model == "anwm":
        # the scene-swap ids carry the swap suffix twice: t01_<path>__S2_S2
        if name.startswith("t01_") and "__S2" in name:
            body = name[4:]
            path = re.sub(r"__S2$", "", body.rsplit("_", 1)[0])
            return path, "S2"
        m = re.match(r"t01_(.+)_(S[12])$", name)
        if m:
            return m.group(1), m.group(2)
        return None, None
    if "__" in name:
        path, scene = name.rsplit("__", 1)
        return path, scene
    return None, None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(ROOT / "results/t01/manifest/clips.json"))
    ap.add_argument("--paths", default=str(ROOT / "results/t01/paths_summary.json"))
    ap.add_argument("--out", default=str(ROOT / "results/t"))
    ap.add_argument("--billing", default=str(ROOT / "results/t/billing.json"))
    args = ap.parse_args()
    clips = json.loads(Path(args.manifest).read_text())
    paths = json.loads(Path(args.paths).read_text())
    by_key = {(r["model"], r["path"], r.get("scene")): r for r in paths}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    KEEP_TAGS = {"s42", "s43", "s0", "s1"}
    rows = []
    for c in clips:
        if c["tag"] not in KEEP_TAGS:
            continue        # the one-clip probes are not part of the campaign
        path, scene = parse_clip(c["model"], c["clip_dir"])
        key = by_key.get((c["model"], path, scene))
        seed = SEED.get(c["tag"])
        secs = c.get("seconds")
        rows.append({
            "model": c["model"], "tag": c["tag"], "seed": seed,
            "path": path, "scene": scene, "clip_dir": c["clip_dir"],
            "frames_decoded": c.get("frames_decoded"), "size": "x".join(
                str(v) for v in (c.get("size") or [])),
            "fps": c.get("fps"), "mp4_sha256": c.get("mp4_sha256"),
            "first_frame_sha256": c.get("first_frame_sha256"),
            "mp4_bytes": c.get("mp4_bytes"), "seconds": secs,
            "usd_est": round(secs * PRICE[c["model"]] / 3600.0, 5) if secs else None,
            "testable": (key or {}).get("testable"),
            "in_envelope": (key or {}).get("in_envelope"),
            "peak_tilt_deg": (key or {}).get("peak_tilt_deg"),
            "requested_peak_deg": (key or {}).get("requested_peak_deg"),
            "family": (key or {}).get("family"),
            "start_rule": (key or {}).get("start_rule"),
            "decode_error": c.get("decode_error"),
        })
    rows.sort(key=lambda r: (r["model"], r["tag"], str(r["path"])))
    cols = list(rows[0]) if rows else []
    with (out / "manifest.csv").open("w") as fh:
        fh.write(",".join(cols) + "\n")
        for r in rows:
            fh.write(",".join("" if r[k] is None else str(r[k]).replace(",", ";")
                              for k in cols) + "\n")

    # ---- summary
    lines = ["# T01 delivered clips, clusters and cost", "",
             "Per-clip USD is the clip's own wall seconds x the list price (A100-80GB 2.50, "
             "A10G 1.10 USD/h); model load and image build sit outside a clip's seconds, so the "
             "sum is a lower bound and `modal billing report` is the authoritative number.",
             ""]
    lines.append("| generator | requested | delivered | decodable | correct length | clips "
                 "with seconds | total wall h | USD est (lower bound) | USD/clip |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    requested = {"solarwm": 110, "sana": 55, "anwm": 110}
    summary = {}
    for model in MODELS:
        rr = [r for r in rows if r["model"] == model]
        ok = [r for r in rr if not r.get("decode_error")]
        good = [r for r in ok if r["frames_decoded"] == DECLARED_FRAMES[model]]
        withsec = [r for r in rr if r.get("seconds")]
        hours = sum(r["seconds"] for r in withsec) / 3600.0
        usd = sum(r["usd_est"] or 0 for r in withsec)
        lines.append(f"| {model} | {requested[model]} | {len(rr)} | {len(ok)} | {len(good)} | "
                     f"{len(withsec)} | {hours:.2f} | {usd:.2f} | "
                     f"{usd / max(len(withsec), 1):.4f} |")
        summary[model] = {"requested": requested[model], "delivered": len(rr),
                          "decodable": len(ok), "correct_length": len(good),
                          "wall_h": round(hours, 3), "usd_est": round(usd, 3)}
    lines += ["", "## Independent path clusters per generator", "",
              "A cluster is a path. `testable` paths are in X01's design envelope with a peak "
              "required lean >= 3 deg; the interval needs >= 10 clusters, and the point of this "
              "set is to reach >= 40.", "",
              "| generator | testable paths with a clip | of testable paths in the set | with two "
              "seeds | requested peak >= 15 deg | achieved peak >= 15 deg | families covered |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for model in MODELS:
        test_clips = [r for r in rows if r["model"] == model and r["testable"]]
        clusters = {r["path"] for r in test_clips}
        two = {r["path"] for r in test_clips} & {
            r["path"] for r in test_clips if sum(1 for q in test_clips
                                                 if q["path"] == r["path"]) >= 2}
        deep = {r["path"] for r in test_clips if (r["peak_tilt_deg"] or 0) >= 15.0}
        req15 = {r["path"] for r in test_clips if (r["requested_peak_deg"] or 0) >= 15.0}
        fams = {r["family"] for r in test_clips}
        n_testable_set = sum(1 for r in paths
                             if r["model"] == model and r.get("scene") == "S1" and r["testable"])
        lines.append(f"| {model} | {len(clusters)} | {n_testable_set} | {len(two)} | {len(req15)} "
                     f"| {len(deep)} | {len(fams)} |")
        summary[model].update({"clusters": len(clusters), "testable_in_set": n_testable_set,
                               "two_seed_clusters": len(two), "deep_clusters": len(deep)})
    # ---- authoritative spend from modal billing report per app
    bpath = Path(args.billing)
    if bpath.exists():
        by = json.loads(bpath.read_text())
        lines += ["", "## Billing (authoritative), `modal billing report --start 2026-11-29 "
                      "--end 2026-11-30`", "",
                  "| app | USD | note |", "| --- | --- | --- |"]
        notes = {"awmv-t-solarwm": "105 campaign clips (the probe clip is in this app too)",
                 "awmv-t-sana": "55 clips", "awmv-t-anwm": "110 clips",
                 "awmv-t-readers": "GeoCalib on every delivered clip",
                 "awmv-t-rotations": "DPVO on every delivered clip",
                 "awmv-t-voyager": "Part-2 attempt: weights download, image builds, containers "
                                   "stopped at the flash-attn ABI and package-mirror failures; "
                                   "no clip produced",
                 "awmv-t-collect": "manifest reader"}
        total = 0.0
        for app, usd in sorted(((k, v) for k, v in by.items() if k.startswith("awmv-t-")),
                               key=lambda kv: -kv[1]):
            total += usd
            lines.append(f"| {app} | {usd:.2f} | {notes.get(app, '')} |")
        lines.append(f"| **Track T total** | **{total:.2f}** | ceiling 35 |")
        summary["billing_usd"] = {k: round(v, 3) for k, v in by.items()
                                  if k.startswith("awmv-t-")}
        summary["total_usd"] = round(total, 3)
    (out / "cost_table.md").write_text("\n".join(lines) + "\n")
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
