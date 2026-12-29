"""Where, which way and by how much the shown tilt departs from the required tilt (experimental)."""
from __future__ import annotations

import numpy as np

LIM = (6.0, 5.0)  # degrees: forward, sideways
FPS = 16.0
AXES = ("forward", "sideways")

# Window lengths are in seconds, so other frame rates scale the same way.
SMOOTH_S = 9 / 16
MINLEN_S = 6 / 16
GAP_S = 4 / 16
EDGE_S = 3 / 16
DELAY_S = (4 / 16, 16 / 16)
LATE_EDGE_S = 8 / 16
LATE_MIN_A_S = 19 / 16
DISAGREE_DEG = 4.0
DISAGREE_S = 1.0
MIN_COMPARE_FRAMES = 24  # same floor as check.py MIN_FRAMES_HARD


def _frames(seconds: float, fps: float) -> int:
    return max(1, int(round(seconds * fps)))


def _smooth_k(n: int, fps: float) -> int:
    k = _frames(SMOOTH_S, fps)
    k = k if k % 2 else k + 1  # odd window, capped so it fits the clip
    return max(1, min(k, n if n % 2 else n - 1))


def smooth(x, k=9):
    """Moving average over k frames."""
    p = k // 2
    return np.convolve(np.pad(x, p, "edge"), np.ones(k) / k, "valid")


def spans(error, limit, fps=FPS):
    """Stretches (start, end) where the smoothed error stays past the limit with one sign."""
    e = smooth(np.nan_to_num(error), _smooth_k(len(error), fps))
    past, sign = np.abs(e) >= limit, np.sign(e)
    out, i, n = [], 0, len(e)
    minlen, gap = _frames(MINLEN_S, fps), _frames(GAP_S, fps)
    while i < n:
        if not past[i]:
            i += 1
            continue
        j = i
        # bridge short dips while the same sign stays past the limit
        while j + 1 < n and (past[j + 1 : j + 1 + gap] & (sign[j + 1 : j + 1 + gap] == sign[i])).any():
            j += 1
        while not past[j]:
            j -= 1
        if j - i + 1 >= minlen:
            out.append((i, j + 1))
        i = j + 1
    return out


def error_type(shown, required, a, b, fps=FPS):
    """The simplest story that fits the stretch: missing, reversed, late or too much."""
    sh, req = np.nan_to_num(shown), np.nan_to_num(required)
    n = len(sh)
    edge = _frames(EDGE_S, fps)
    last = n - 1
    i = np.arange(max(edge, a), min(last, b))
    sh_mean, req_mean = sh[i].mean(), req[i].mean()
    mse = lambda v: np.mean((sh[i] - v) ** 2)
    d_lo, d_hi = _frames(DELAY_S[0], fps), _frames(DELAY_S[1], fps)
    if abs(req_mean) < 3 or (sh_mean * req_mean > 0 and abs(sh_mean) > abs(req_mean)):
        # shown is at least as strong as required: a delay explains it if shifting fits
        fits = ([mse(req[i - d]) for d in range(d_lo, d_hi + 1)]
                if a >= _frames(LATE_MIN_A_S, fps) else [np.inf])
        return "too much" if min(fits) > 0.25 * mse(req[i]) else "late"
    cost = {"missing": mse(0 * i), "reversed": mse(-req[i])}
    lw = _frames(LATE_EDGE_S, fps)
    w = np.arange(max(edge, a - lw), min(last, b + lw))
    cost["late"] = min(1.5 * np.mean((sh[w] - req[np.clip(w - d, edge, last)]) ** 2)
                       for d in range(d_lo, d_hi + 1))
    return min(cost, key=cost.get)


def diagnose(shown, required, fps=FPS):
    """Wrong stretches of shown (N, 2) forward and sideways tilt in degrees."""
    out = []
    for k, axis in enumerate(AXES):
        for a, b in spans(shown[:, k] - required[:, k], LIM[k], fps):
            out.append(dict(axis=axis, from_s=a / fps, to_s=b / fps,
                            type=error_type(shown[:, k], required[:, k], a, b, fps),
                            required_deg=float(np.nanmean(required[a:b, k])),
                            shown_deg=float(np.nanmean(shown[a:b, k])),
                            error_deg=float(np.nanmean((shown - required)[a:b, k]))))
    return out


def _line(stretch: dict) -> str:
    phrase = "too large" if stretch["type"] == "too much" else stretch["type"]
    req, shown = stretch["required_deg"], stretch["shown_deg"]
    if stretch["axis"] == "sideways":
        # reader lean y = -sin(roll), so positive sideways lean is a left bank
        need = "left" if req >= 0 else "right"
        got = "left" if shown >= 0 else "right"
        return (f"{stretch['from_s']:.1f} to {stretch['to_s']:.1f} s: sideways tilt {phrase}, "
                f"needs {abs(req):.1f} degrees {need}, "
                f"shows {abs(shown):.1f} {got}")
    # reader lean x = cos(roll) sin(pitch), so positive forward lean is nose down
    need = "nose down" if req >= 0 else "nose up"
    got = "nose down" if shown >= 0 else "nose up"
    return (f"{stretch['from_s']:.1f} to {stretch['to_s']:.1f} s: forward tilt {phrase}, "
            f"needs {abs(req):.1f} degrees {need}, "
            f"shows {abs(shown):.1f} {got}")


def _smoothed(x: np.ndarray, fps: float) -> np.ndarray:
    """Smooth each axis of a degree array over the same 9-frame window as the stretch finder."""
    k = _smooth_k(len(x), fps)
    return np.column_stack([smooth(x[:, 0], k), smooth(x[:, 1], k)])


def assess(lean_whole, lean_center, lean_required, fps) -> dict:
    """Diagnose one clip's tilt and give an experimental keep/reject verdict."""
    fps = float(fps)
    whole = np.degrees(np.asarray(lean_whole, dtype=float))
    required = np.degrees(np.asarray(lean_required, dtype=float))
    center = None if lean_center is None else np.degrees(np.asarray(lean_center, dtype=float))
    # compare the two readings under the same smoothing as the stretch finder
    whole_s = _smoothed(whole, fps)
    center_s = None if center is None else _smoothed(center, fps)
    stretches = []
    for s in diagnose(whole, required, fps):
        a, b = int(round(s["from_s"] * fps)), int(round(s["to_s"] * fps))
        k = AXES.index(s["axis"])
        disagree = False
        if center_s is not None and b > a:
            # doubtful when the two readings disagree for more than half the stretch
            disagree = int((np.abs(whole_s[a:b, k] - center_s[a:b, k]) > DISAGREE_DEG).sum()) > (b - a) / 2
        s["readings_disagree"] = bool(disagree)
        s["line"] = _line(s)
        stretches.append(s)

    if stretches:
        clip = "can't tell" if all(s["readings_disagree"] for s in stretches) else "reject"
        extra = []
    else:
        undecided = False
        if center_s is not None:
            n = min(len(whole_s), len(center_s))
            diff = (np.abs(whole_s[:n] - center_s[:n]) > DISAGREE_DEG).any(axis=1)
            undecided = int(diff.sum()) >= _frames(DISAGREE_S, fps)
        n_cmp = min(len(whole), len(required))
        comparable = int((np.isfinite(whole[:n_cmp]).all(axis=1)
                          & np.isfinite(required[:n_cmp]).all(axis=1)).sum())
        sparse = comparable < MIN_COMPARE_FRAMES
        clip = "can't tell" if (undecided or sparse) else "approve"
        extra = [f"only {comparable} frames could be compared"] if sparse else []

    lines = [s["line"] for s in stretches] + extra
    if clip == "approve":
        lines.append("clip: approve (experimental): no error of about 10 degrees or more seen")
    else:
        lines.append(f"clip: {clip} (experimental)")
    return {"experimental": True, "clip": clip,
            "limits_deg": {"forward": LIM[0], "sideways": LIM[1]},
            "stretches": stretches, "lines": lines}
