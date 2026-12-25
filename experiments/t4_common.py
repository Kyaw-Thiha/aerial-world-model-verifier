"""Clip selection, 81-frame window and T01 eligibility for Task 4 (tilt reader after VAE).

Every rule here is fixed in ``configs/t4_reader_compression_prereg.yaml`` before any reader row
is seen; the window is chosen from the commanded (ground-truth) lean only.  Development split
only: any clip whose frozen split is not ``dev`` raises, and no held-out artefact is read.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/t4"
SRC_FPS = 30.0
OUT_FPS = 16.0
WIN = 81
SIGNAL_DEG = 10.0

# Generator input frames (W, H).  Scale by height, keep the 224 px centre-crop focal prior exact:
# source 640x360 has f = 320 px (90 deg horizontal), so f_224 = 320 * 224 / 360 = 199.111 px.
SIZES = {"solarwm": (864, 480), "sana": (1280, 704)}
FOCAL_224 = 320.0 * 224.0 / 360.0


def frozen() -> dict[str, dict]:
    """Frozen split record per clip id."""
    doc = json.loads((ROOT / "configs/sim_splits_frozen.json").read_text())
    return {c["clip_id"]: c for c in doc["clips"]}


def dev_clips() -> dict[str, dict]:
    """The 200 development clips (condition, scene, family, maneuver, n_frames), checked against the split."""
    fr = frozen()
    rows = {r["clip_id"]: r for r in csv.DictReader(open(ROOT / "results/n05/clips.csv"))}
    man = {r["clip_id"]: r for r in csv.DictReader(open(ROOT / "results/i02/manifest.csv"))
           if r["split"] == "dev"}
    out = {}
    for cid, r in rows.items():
        if fr[cid]["split"] != "dev":
            raise AssertionError(f"non-dev clip in results/n05/clips.csv: {cid}")
        m = man[cid]
        assert m["scene_seed"] == r["scene_seed"] and m["family"] == r["family"]
        out[cid] = {"clip_id": cid, "condition": r["condition"], "family": r["family"],
                    "scene_seed": int(r["scene_seed"]), "maneuver": m["maneuver"],
                    "n_frames": int(r["n_frames"]),
                    "sha256_video": r["sha256_video"]}
    assert len(out) == 200 and all(v["scene_seed"] in {101, 102, 103, 104, 105, 106}
                                   for v in out.values())
    return out


def _required(cid: str, t: np.ndarray) -> np.ndarray:
    """Commanded lean (n, 2) on ground-truth frames at times t (s)."""
    gt = np.load(ROOT / f"data/n05/gt/{cid}.npz")
    return np.column_stack([np.interp(t, gt["t"], gt["lean_req"][:, k]) for k in range(2)])


def eligible(x: np.ndarray) -> tuple[bool, float, int]:
    """T01 eligibility on required lean (n, 2): returns ok, principal spread deg, signal frames."""
    if len(x) < 3:
        return False, 0.0, 0
    tilt = np.degrees(np.arcsin(np.clip(np.linalg.norm(x, axis=1), 0.0, 1.0)))
    spread = float(np.degrees(np.sqrt(max(np.linalg.eigvalsh(np.cov(x.T))[-1], 0.0))))
    nsig = int((tilt >= SIGNAL_DEG).sum())
    ok = bool(len(x) >= 24 and spread >= 2.0 and nsig >= 12 and nsig / len(x) >= 0.2)
    return ok, spread, nsig


def frame_indices(t0: float) -> np.ndarray:
    """Nearest 30 fps source frame (half up) for each of the 81 output frames at 16 fps."""
    t = t0 + np.arange(WIN) / OUT_FPS
    return np.floor(SRC_FPS * t + 0.5).astype(int)


def window(cid: str, n_frames: int) -> tuple[float, np.ndarray]:
    """Window start t0 (s) maximising required-lean principal spread; lowest t0 on ties."""
    max_j = n_frames - 1 - int(round(SRC_FPS * (WIN - 1) / OUT_FPS))
    j = np.arange(max(max_j, 0) + 1)
    t = j[:, None] / SRC_FPS + np.arange(WIN)[None, :] / OUT_FPS
    x = _required(cid, t.ravel()).reshape(len(j), WIN, 2)
    xc = x - x.mean(axis=1, keepdims=True)
    cov = np.einsum("nki,nkj->nij", xc, xc) / (WIN - 1)
    spread = np.linalg.eigvalsh(cov)[:, -1]
    ib = int(np.argmax(spread))
    return ib / SRC_FPS, x[ib]


def full_eligible(cid: str, n_frames: int) -> bool:
    """T01 eligibility on the whole clip sampled at 16 fps (used only to rank defect clips)."""
    t = np.arange(0.0, (n_frames - 1) / SRC_FPS + 1e-9, 1.0 / OUT_FPS)
    return eligible(_required(cid, t))[0]


def select() -> list[dict]:
    """The 24 Q3-eligible correct clips plus 24 defect clips (2 per scene and defect type)."""
    clips = dev_clips()
    q3 = json.loads((ROOT / "results/q/q3/budget.json").read_text())["sim"]["per_clip"]
    correct = sorted(c["clip"] for c in q3)
    assert len(correct) == 24 and len(set(correct)) == 24
    for cid in correct:
        assert clips[cid]["condition"] == "feasible", cid
    chosen = [(cid, "correct") for cid in correct]
    for scene in sorted({c["scene_seed"] for c in clips.values()}):
        for cond in ("tilt_removed", "mirrored_roll"):
            pool = [c for c in clips.values() if c["scene_seed"] == scene and c["condition"] == cond]
            pool.sort(key=lambda c: (not full_eligible(c["clip_id"], c["n_frames"]), c["clip_id"]))
            chosen += [(c["clip_id"], cond) for c in pool[:2]]
    rows = []
    for cid, arm in chosen:
        c = clips[cid]
        t0, x = window(cid, c["n_frames"])
        ok, spread, nsig = eligible(x)
        idx = frame_indices(t0)
        assert idx[0] >= 0 and idx[-1] < c["n_frames"]
        rows.append({"clip_id": cid, "arm": arm, "condition": c["condition"],
                     "scene_seed": c["scene_seed"], "family": c["family"],
                     "maneuver": c["maneuver"], "t0_s": round(t0, 6),
                     "n_frames": c["n_frames"], "frame_first": int(idx[0]),
                     "frame_last": int(idx[-1]), "eligible": ok,
                     "spread_deg": round(spread, 3), "n_signal": nsig})
    return rows


def verify(rows: list[dict]) -> None:
    """Assert the selection is dev-only and its local videos match results/n05/clips.csv sha256."""
    import hashlib

    fr = frozen()
    clips = dev_clips()
    for r in rows:
        cid = r["clip_id"]
        assert fr[cid]["split"] == "dev", f"held-out id selected: {cid}"
        p = ROOT / f"data/n05/videos/{cid}.mp4"
        assert p.exists(), p
        assert hashlib.sha256(p.read_bytes()).hexdigest() == clips[cid]["sha256_video"], cid


def main() -> int:
    sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]
    rows = select()
    verify(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "clips.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for arm in ("correct", "tilt_removed", "mirrored_roll"):
        sub = [r for r in rows if r["arm"] == arm]
        print(arm, len(sub), "eligible", sum(r["eligible"] for r in sub),
              "scenes", sorted({r["scene_seed"] for r in sub}))
    print("total", len(rows), "eligible", sum(r["eligible"] for r in rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
