"""Cut level 90 degree pinhole views from equirectangular panoramas and UZH frames.

    pixi run -e gpu python scripts/t13_pictures.py pano --out-dir data/t13/pictures/candidates
    pixi run -e gpu python scripts/t13_pictures.py uzh --id uzh01 --frame 0
    pixi run -e gpu python scripts/t13_pictures.py uzh-level --seq outdoor_forward_3 --frame 34 --id uzh02
    pixi run -e gpu python scripts/t13_pictures.py sheets --out-dir data/t13/pictures/sheets
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

HEADINGS = (0, 90, 180, 270)
SIZES = {"solarwm": (864, 480), "sana": (1280, 704)}
MIN_PANO_WIDTH = 2 * np.pi * 640  # f=640 at 1280 px, 90 degree horizontal field of view


def cut_equirect(img: np.ndarray, heading_deg: float, size: tuple[int, int]) -> np.ndarray:
    """Level pinhole view with 90 degree horizontal field of view."""
    h, w = img.shape[:2]
    if w < MIN_PANO_WIDTH or abs(w / h - 2.0) > 0.02:
        raise ValueError(f"not a full 2:1 panorama wide enough: {w}x{h}")
    w_out, h_out = size
    f = w_out / 2.0 / np.tan(np.radians(45.0))
    # Gaussian pre-blur with the source footprint of an output pixel; no upsampling.
    scale = w / (2 * np.pi * f)
    if scale > 1.05:
        img = cv2.GaussianBlur(img, (0, 0), 0.5 * np.sqrt(scale * scale - 1.0))
    # Four pixel horizontal padding keeps bilinear interpolation continuous at the seam.
    pad = 4
    padded = np.concatenate([img[:, -pad:], img, img[:, :pad]], axis=1)
    cx, cy = (w_out - 1) / 2.0, (h_out - 1) / 2.0
    dx = (np.arange(w_out, dtype=np.float64) - cx)[None, :] / f
    dy = (np.arange(h_out, dtype=np.float64) - cy)[:, None] / f
    az = np.radians(heading_deg)
    vx = np.sin(az) + dx * np.cos(az)
    vz = np.cos(az) - dx * np.sin(az)
    vy = -dy
    lon = np.arctan2(vx, vz)
    lat = np.arctan2(vy, np.hypot(vx, vz))
    mx = np.broadcast_to(np.mod((lon / (2 * np.pi) + 0.5) * w - 0.5, w) + pad, (h_out, w_out))
    my = np.broadcast_to((0.5 - lat / np.pi) * h - 0.5, (h_out, w_out))
    return cv2.remap(padded, mx.astype(np.float32), np.clip(my, 0, h - 1).astype(np.float32),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def cut_uzh(img: np.ndarray, K: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """90 degree pinhole view of an already undistorted UZH frame (upsampled)."""
    w_out, h_out = size
    f = w_out / 2.0
    x = (np.arange(w_out, dtype=np.float64) - (w_out - 1) / 2.0) / f
    y = (np.arange(h_out, dtype=np.float64) - (h_out - 1) / 2.0) / f
    mx = np.broadcast_to(K[0, 0] * x[None, :] + K[0, 2], (h_out, w_out)).astype(np.float32)
    my = np.broadcast_to(K[1, 1] * y[:, None] + K[1, 2], (h_out, w_out)).astype(np.float32)
    return cv2.remap(img, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def load_uzh_truth(meta_path: Path, truth_path: Path):
    """Meta, camera->world rotations, true roll/pitch and height above start for all frames."""
    from scipy.spatial.transform import Rotation

    from src.depicted.uzh import published_mount
    from src.perception.frames import camera_to_body_pitched
    from src.verdict.lean import depicted_lean_from_gravity, lean_to_roll_pitch

    meta = json.loads(meta_path.read_text())
    truth = np.load(truth_path)
    R_cb, _ = published_mount(meta)
    R_bw = Rotation.from_quat(truth["quat"]).as_matrix()
    up_body = np.einsum("nji,j->ni", R_bw, np.array([0.0, 0.0, 1.0]))
    up_cam = np.einsum("ji,nj->ni", R_cb, up_body)
    lean = depicted_lean_from_gravity(up_cam, camera_to_body_pitched(0.0))
    roll, pitch = lean_to_roll_pitch(lean)
    return meta, R_bw @ R_cb, np.degrees(roll), np.degrees(pitch), truth["pos"][:, 2] - truth["pos"][0, 2]


def cut_uzh_level(img: np.ndarray, K: np.ndarray, R_cw: np.ndarray,
                  size: tuple[int, int]) -> np.ndarray:
    """90 degree view re-aimed so world up is level (pitch and roll zero)."""
    z = R_cw[:, 2]
    forward = np.array([z[0], z[1], 0.0])
    forward /= np.linalg.norm(forward)
    down = np.array([0.0, 0.0, -1.0])
    right = np.cross(down, forward)
    R_lw = np.column_stack([right, down, forward])
    R_ls = R_cw.T @ R_lw
    w_out, h_out = size
    f = w_out / 2.0
    xx, yy = np.meshgrid(np.arange(w_out, dtype=np.float64) - (w_out - 1) / 2.0,
                         np.arange(h_out, dtype=np.float64) - (h_out - 1) / 2.0)
    v = np.stack([xx / f, yy / f, np.ones_like(xx)], axis=-1) @ R_ls.T
    mx = K[0, 0] * v[..., 0] / v[..., 2] + K[0, 2]
    my = K[1, 1] * v[..., 1] / v[..., 2] + K[1, 2]
    h_src, w_src = img.shape[:2]
    if v[..., 2].min() <= 0 or mx.min() < 0 or my.min() < 0 or mx.max() > w_src - 1 or my.max() > h_src - 1:
        raise ValueError("level 90 degree view does not fit in source frame")
    return cv2.remap(img, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_CUBIC)


def _read_for_cut(path: Path) -> tuple[np.ndarray, bool]:
    # Very large originals are decoded at half linear scale; still far above output size.
    import cv2 as _cv2

    probe = _cv2.imread(str(path), _cv2.IMREAD_REDUCED_COLOR_8)
    if probe is None:
        raise FileNotFoundError(path)
    big = probe.shape[1] * 8 > 20000
    img = _cv2.imread(str(path), _cv2.IMREAD_REDUCED_COLOR_2 if big else _cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(path)
    return img, big


def cut_pano(original_dir: Path, out_dir: Path, ids: list[str] | None = None) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = sorted(original_dir.glob("*.jpg")) + sorted(original_dir.glob("*.jpeg"))
    if ids:
        paths = [p for p in paths if p.stem in ids]
    for path in paths:
        img, reduced = _read_for_cut(path)
        for heading in HEADINGS:
            for key, size in SIZES.items():
                out = out_dir / f"{path.stem}_h{heading}_{key}.png"
                view = cut_equirect(img, heading, size)
                cv2.imwrite(str(out), view)
                print(out.name, f"{img.shape[1]}x{img.shape[0]}", "reduced2" if reduced else "",
                      view.shape[1], view.shape[0], flush=True)


def cut_uzh_frame(meta_path: Path, frame_path: Path, pid: str, out_dir: Path) -> None:
    meta = json.loads(meta_path.read_text())
    Kp = meta["intrinsics_pinhole"]
    K = np.array([[Kp["fx"], 0, Kp["cx"]], [0, Kp["fy"], Kp["cy"]], [0, 0, 1.0]])
    img = cv2.imread(str(frame_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise FileNotFoundError(frame_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    for key, size in SIZES.items():
        out = out_dir / f"{pid}_h0_{key}.png"
        cv2.imwrite(str(out), cut_uzh(img, K, size))
        print(out.name, img.shape[1], img.shape[0], size[0], size[1], flush=True)


def cut_uzh_frame_leveled(meta_path: Path, truth_path: Path, frames_dir: Path,
                          frame: int, pid: str, out_dir: Path) -> None:
    meta, R_cw, _, _, _ = load_uzh_truth(meta_path, truth_path)
    Kp = meta["intrinsics_pinhole"]
    K = np.array([[Kp["fx"], 0, Kp["cx"]], [0, Kp["fy"], Kp["cy"]], [0, 0, 1.0]])
    img = cv2.imread(str(frames_dir / f"{frame:05d}.png"), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise FileNotFoundError(frames_dir / f"{frame:05d}.png")
    out_dir.mkdir(parents=True, exist_ok=True)
    for key, size in SIZES.items():
        out = out_dir / f"{pid}_h0_{key}.png"
        cv2.imwrite(str(out), cut_uzh_level(img, K, R_cw[frame], size))
        print(out.name, img.shape[1], img.shape[0], size[0], size[1], flush=True)


def make_uzh_sheet(seq: str, frames: list[int], out_path: Path, chosen: int) -> None:
    meta_dir = Path("data/uzh") / seq
    meta, R_cw, roll, pitch, height = load_uzh_truth(meta_dir / "meta.json", meta_dir / "truth.npz")
    Kp = meta["intrinsics_pinhole"]
    K = np.array([[Kp["fx"], 0, Kp["cx"]], [0, Kp["fy"], Kp["cy"]], [0, 0, 1.0]])
    frames_dir = Path("data/n01/uzh_frames") / seq
    cols, cell_w, pad = 3, 480, 8
    cell_h = round(cell_w * 480 / 864)
    rows = (len(frames) + cols - 1) // cols
    sheet = np.full((rows * (cell_h + pad) + pad, cols * (cell_w + pad) + pad, 3), 24,
                    dtype=np.uint8)
    for j, frame in enumerate(frames):
        src = cv2.imread(str(frames_dir / f"{frame:05d}.png"), cv2.IMREAD_GRAYSCALE)
        view = cut_uzh_level(src, K, R_cw[frame], (864, 480))
        cell = cv2.cvtColor(cv2.resize(view, (cell_w, cell_h), interpolation=cv2.INTER_AREA),
                            cv2.COLOR_GRAY2BGR)
        mark = " CHOSEN" if frame == chosen else ""
        lines = [f"{seq} f{frame} h {height[frame]:.2f} m{mark}",
                 f"true roll {roll[frame]:+.2f}  pitch {pitch[frame]:+.2f}"]
        for k, text in enumerate(lines):
            y = 20 + 20 * k
            for colour, thick in (((0, 0, 0), 3), ((255, 255, 255), 1)):
                cv2.putText(cell, text, (8, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, colour, thick,
                            cv2.LINE_AA)
        r, c = divmod(j, cols)
        y0 = pad + r * (cell_h + pad)
        x0 = pad + c * (cell_w + pad)
        sheet[y0:y0 + cell_h, x0:x0 + cell_w] = cell
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(out_path, flush=True)


def make_sheets(candidate_dir: Path, out_dir: Path, level_csv: Path | None = None,
                cols: int = 3, rows: int = 4, cell_w: int = 480) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    levels = {}
    if level_csv and level_csv.exists():
        for row in csv.DictReader(level_csv.open()):
            levels[row["id"] + "_h" + row["heading"]] = row
    files = list(candidate_dir.glob("*_solarwm.png"))
    def _key(fp: Path):
        pid, hpart = fp.stem.rsplit("_solarwm", 1)[0].rsplit("_h", 1)
        return (pid, int(hpart))
    files.sort(key=_key)
    cell_h = round(cell_w * 480 / 864)
    pad = 8
    per_sheet = cols * rows
    for sheet_i in range(0, len(files), per_sheet):
        sheet = np.full((rows * (cell_h + pad) + pad, cols * (cell_w + pad) + pad, 3), 24,
                        dtype=np.uint8)
        for j, fp in enumerate(files[sheet_i:sheet_i + per_sheet]):
            stem = fp.stem.rsplit("_solarwm", 1)[0]
            pid, hpart = stem.rsplit("_h", 1)
            img = cv2.imread(str(fp), cv2.IMREAD_COLOR)
            img = cv2.resize(img, (cell_w, cell_h), interpolation=cv2.INTER_AREA)
            label = f"{pid} h{hpart}"
            row = levels.get(f"{pid}_h{hpart}")
            if row:
                label += f"  roll {float(row['roll_deg']):+.1f}  pitch {float(row['pitch_deg']):+.1f}"
            for colour, thick in (((0, 0, 0), 4), ((255, 255, 255), 2)):
                cv2.putText(img, label, (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.7, colour,
                            thick, cv2.LINE_AA)
            r, c = divmod(j, cols)
            y0 = pad + r * (cell_h + pad)
            x0 = pad + c * (cell_w + pad)
            sheet[y0:y0 + cell_h, x0:x0 + cell_w] = img
        out = out_dir / f"sheet_{sheet_i // per_sheet + 1:02d}.jpg"
        cv2.imwrite(str(out), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
        print(out, flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("pano")
    p1.add_argument("--original-dir", default="data/t13/pictures/original")
    p1.add_argument("--out-dir", default="data/t13/pictures/candidates")
    p1.add_argument("--ids", default="")
    p2 = sub.add_parser("uzh")
    p2.add_argument("--meta", default="data/uzh/outdoor_45_1/meta.json")
    p2.add_argument("--frame", type=int, required=True)
    p2.add_argument("--id", required=True)
    p2.add_argument("--frames-dir", default="data/uzh/outdoor_45_1/frames_pinhole")
    p2.add_argument("--out-dir", default="data/t13/pictures/candidates")
    p3 = sub.add_parser("sheets")
    p3.add_argument("--candidates", default="data/t13/pictures/candidates")
    p3.add_argument("--out-dir", default="data/t13/pictures/sheets")
    p3.add_argument("--level-csv", default="data/t13/pictures/level.csv")
    p4 = sub.add_parser("uzh-level")
    p4.add_argument("--seq", default="outdoor_forward_3")
    p4.add_argument("--frame", type=int, required=True)
    p4.add_argument("--id", required=True)
    p4.add_argument("--frames-dir", default="data/n01/uzh_frames")
    p4.add_argument("--out-dir", default="data/t13/pictures/candidates")
    p5 = sub.add_parser("uzh-sheet")
    p5.add_argument("--seq", default="outdoor_forward_3")
    p5.add_argument("--frames", default="26-34")
    p5.add_argument("--chosen", type=int, default=34)
    p5.add_argument("--out", default="data/t13/pictures/sheets/sheet_uzh.jpg")
    args = ap.parse_args()
    if args.cmd == "pano":
        ids = [s for s in args.ids.split(",") if s]
        cut_pano(Path(args.original_dir), Path(args.out_dir), ids or None)
    elif args.cmd == "uzh":
        cut_uzh_frame(Path(args.meta), Path(args.frames_dir) / f"{args.frame:05d}.png",
                      args.id, Path(args.out_dir))
    elif args.cmd == "uzh-level":
        meta_dir = Path("data/uzh") / args.seq
        cut_uzh_frame_leveled(meta_dir / "meta.json", meta_dir / "truth.npz",
                              Path(args.frames_dir) / args.seq, args.frame, args.id,
                              Path(args.out_dir))
    elif args.cmd == "uzh-sheet":
        frames = []
        for part in args.frames.split(","):
            if "-" in part:
                a, b = part.split("-")
                frames += list(range(int(a), int(b) + 1))
            else:
                frames.append(int(part))
        make_uzh_sheet(args.seq, frames, Path(args.out), args.chosen)
    else:
        make_sheets(Path(args.candidates), Path(args.out_dir), Path(args.level_csv))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
