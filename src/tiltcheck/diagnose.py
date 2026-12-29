"""Where, which way and by how much the shown tilt departs from the required tilt.

Inputs to ``assess`` are unitless lean vectors as the reader and path return them;
the comparison runs on their degree values (``np.degrees``), matching the saved
diagnosis table. Limits are 6 degrees forward and 5 sideways, chosen on 13 indoor
UZH windows; the diagnosis is experimental.
"""
from __future__ import annotations

import numpy as np

LIM = (6.0, 5.0)  # degrees: forward, sideways
FPS = 16.0
AXES = ("forward", "sideways")

# Window lengths are kept in seconds so other frame rates behave the same way.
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


def _odd(n: int) -> int:
    return n if n % 2 == 1 else n + 1


def _smooth_k(n: int, fps: float) -> int:
    k = _odd(_frames(SMOOTH_S, fps))
    return max(1, min(k, n if n % 2 == 1 else n - 1))


def smooth(x, k=9):
    """Moving average over k frames."""
    p = k // 2
    return np.convolve(np.pad(x, p, "edge"), np.ones(k) / k, "valid")


def spans(error, limit, fps=FPS):
    """Stretches (start, end) where the smoothed error stays past the limit with one sign."""
    e = smooth(np.nan_to_num(error), _smooth_k(len(error), fps))
    f, s, out, i, n = np.abs(e) >= limit, np.sign(e), [], 0, len(e)
    minlen, gap = _frames(MINLEN_S, fps), _frames(GAP_S, fps)
    while i < n:
        if not f[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and (f[j + 1 : j + 1 + gap] & (s[j + 1 : j + 1 + gap] == s[i])).any():
            j += 1
        while not f[j]:
            j -= 1
        if j - i + 1 >= minlen:
            out.append((i, j + 1))
        i = j + 1
    return out


def error_type(shown, required, a, b, fps=FPS):
    """The simplest story that fits the stretch: missing, reversed, late or too much."""
    l, r = np.nan_to_num(shown), np.nan_to_num(required)
    n = len(l)
    edge = _frames(EDGE_S, fps)
    last = n - 1
    i = np.arange(max(edge, a), min(last, b))
    lm, rm = l[i].mean(), r[i].mean()
    mse = lambda v: np.mean((l[i] - v) ** 2)
    d_lo, d_hi = _frames(DELAY_S[0], fps), _frames(DELAY_S[1], fps)
    if abs(rm) < 3 or (lm * rm > 0 and abs(lm) > abs(rm)):
        fits = [mse(r[i - d]) for d in range(d_lo, d_hi + 1)] if a >= _frames(LATE_MIN_A_S, fps) \
            else [np.inf]
        return "too much" if min(fits) > 0.25 * mse(r[i]) else "late"
    cost = {"missing": mse(0 * i), "reversed": mse(-r[i])}
    lw = _frames(LATE_EDGE_S, fps)
    w = np.arange(max(edge, a - lw), min(last, b + lw))
    cost["late"] = min(1.5 * np.mean((l[w] - r[np.clip(w - d, edge, last)]) ** 2)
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
                            shown_deg=float(shown[a:b, k].mean()),
                            error_deg=float(np.nanmean((shown - required)[a:b, k]))))
    return out


def _side(value: float) -> str:
    """Sideways lean sign: reader lean y = -sin(roll), so positive is left bank."""
    return "left" if value >= 0 else "right"


def _nose(value: float) -> str:
    """Forward lean sign: reader lean x = cos(roll) sin(pitch), positive is nose down."""
    return "nose down" if value >= 0 else "nose up"


def _line(stretch: dict) -> str:
    phrase = "too large" if stretch["type"] == "too much" else stretch["type"]
    req, shown = stretch["required_deg"], stretch["shown_deg"]
    if stretch["axis"] == "sideways":
        return (f"{stretch['from_s']:.1f} to {stretch['to_s']:.1f} s: sideways tilt {phrase}, "
                f"needs {abs(req):.1f} degrees {_side(req)}, "
                f"shows {abs(shown):.1f} {_side(shown)}")
    return (f"{stretch['from_s']:.1f} to {stretch['to_s']:.1f} s: forward tilt {phrase}, "
            f"needs {abs(req):.1f} degrees {_nose(req)}, "
            f"shows {abs(shown):.1f} {_nose(shown)}")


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
    # whole and center are compared after the same smoothing as the stretch finder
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
        n_ok = int((np.isfinite(whole[:n_cmp]).all(axis=1)
                    & np.isfinite(required[:n_cmp]).all(axis=1)).sum())
        sparse = n_ok < MIN_COMPARE_FRAMES
        clip = "can't tell" if (undecided or sparse) else "approve"
        extra = [f"only {n_ok} frames could be compared"] if sparse else []

    lines = [s["line"] for s in stretches] + extra
    if clip == "approve":
        lines.append("clip: approve (experimental): no error of about 10 degrees or more seen")
    else:
        lines.append(f"clip: {clip} (experimental)")
    return {"experimental": True, "clip": clip,
            "limits_deg": {"forward": LIM[0], "sideways": LIM[1]},
            "stretches": stretches, "lines": lines}
