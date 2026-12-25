"""Shared gain scoring for the second-method tasks (T3 and later T4/T5).

The maths is identical to experiments/t01_score_tilt_gain.py, which runs at import; this
module lets later scripts reuse it without side effects. The equality is checked by
reproducing results/t01/tilt_gain.csv.
"""
from __future__ import annotations

import numpy as np

N_BOOT = 5000
SEED = 1


def score(x: np.ndarray, y: np.ndarray, tilt: np.ndarray) -> dict:
    """Signal-weighted tilt gain from required lean x, shown lean y (n, 2) and required tilt deg."""
    n = min(len(x), len(y))
    x, y, tilt = x[:n], y[:n], np.asarray(tilt)[:n]
    ok = np.isfinite(x).all(1) & np.isfinite(y).all(1)
    x, y, tilt = x[ok], y[ok], tilt[ok]
    a, b = x - x.mean(0), y - y.mean(0)
    xy, xx = (a * b).sum(0), (a * a).sum(0)
    axis = [xy[i] / xx[i] if np.degrees(a[:, i].std()) >= 2 else np.nan for i in (0, 1)]
    spread = np.degrees(np.sqrt(np.linalg.eigvalsh(np.cov(x.T))[-1]))
    return dict(gain=xy.sum() / xx.sum(), pitch_gain=axis[0], roll_gain=axis[1],
                frames=len(x),
                eligible=bool(len(x) >= 24 and spread >= 2 and (tilt >= 10).sum() >= 12
                              and (tilt >= 10).mean() >= .2))


def interval(v, c, n=N_BOOT, seed=SEED):
    """Median over values and 95% path-bootstrap interval; returns (median, lo, hi, n_paths)."""
    v, c = np.asarray(v), np.asarray(c)
    u = np.unique(c)
    rng = np.random.default_rng(seed)
    g = {k: v[c == k] for k in u}
    d = [np.median(np.concatenate([g[k] for k in rng.choice(u, len(u))])) for _ in range(n)]
    return np.median(v), *np.percentile(d, [2.5, 97.5]), len(u)
