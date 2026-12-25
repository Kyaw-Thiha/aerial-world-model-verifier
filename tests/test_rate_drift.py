"""Unit tests for the drift-robust rate-gauge machinery (Track S)."""
from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation

from src.verdict.rate import E3, rotation_rates
from src.verdict.rate_drift import (axis_in_video, axis_rate_in_video, increment_jit,
                                    kabsch_vectors, rate_gauge_fit, segments,
                                    window_rows_with_gauge)


def _arc(omega_deg_s: float, tilt_deg: float, n: int, fps: float):
    t = np.arange(n) / fps
    out = []
    for tk in t:
        yaw = np.deg2rad(omega_deg_s) * tk
        out.append(Rotation.from_rotvec([0, 0, yaw]).as_matrix()
                   @ Rotation.from_rotvec([0, np.deg2rad(tilt_deg), 0]).as_matrix())
    return np.asarray(out), t


def test_kabsch_vectors_recovers_a_rotation():
    rng = np.random.default_rng(3)
    a = rng.normal(size=(50, 3))
    G = Rotation.from_rotvec([0.3, -0.4, 0.2]).as_matrix()
    b = a @ G.T
    fit = kabsch_vectors(a, b)
    assert np.abs(fit - G).max() < 1e-9


def test_axis_rate_in_video_matches_the_rigid_body_formula():
    R, t = _arc(20.0, 30.0, 200, 100.0)
    R_cb = Rotation.from_rotvec([0.1, -0.2, 0.3]).as_matrix()
    c = axis_in_video(R, R_cb)
    u = axis_rate_in_video(c, t)
    w = rotation_rates(R, t)
    ref = np.einsum("nij,nj->ni", R, np.cross(w, np.asarray(R_cb).T @ E3))
    ok = np.isfinite(u).all(1) & np.isfinite(ref).all(1)
    ok[:2] = False
    ok[-2:] = False
    assert np.max(np.abs(u[ok] - ref[ok])) < 1e-6


def test_rate_gauge_fit_recovers_a_known_gauge():
    rng = np.random.default_rng(4)
    u = rng.normal(size=(100, 3))
    G = Rotation.from_rotvec([-0.2, 0.5, 0.1]).as_matrix()
    rb = u @ G.T
    fit = rate_gauge_fit(u, rb)
    assert np.abs(fit["G"] - G).max() < 1e-9
    assert fit["fit_deg"] < 1e-6


def test_segments_cover_the_clip_and_keep_a_usable_tail():
    t = np.arange(0.0, 11.1, 1 / 30.0)
    segs = segments(t, 2.0)
    assert segs[0][0] == 0
    assert abs(t[segs[-1][1] - 1] - t[-1]) < 1 / 30.0 + 1e-9
    # a short tail under 0.5 s is dropped
    t2 = np.arange(0.0, 10.2, 1 / 30.0)
    segs2 = segments(t2, 2.0)
    assert segs2[-1][1] < len(t2)


def test_window_rows_with_identity_gauge_match_the_plain_windows():
    t = np.arange(0.0, 5.0, 1 / 30.0)
    rng = np.random.default_rng(5)
    rb = rng.normal(scale=0.3, size=(len(t), 3))
    u = rb + rng.normal(scale=0.01, size=(len(t), 3))
    gauges = [{"G": np.eye(3), "t0": t[0], "t1": t[-1], "fit_deg": 0.0}]
    rows = window_rows_with_gauge(u, rb, t, gauges, 0.5, min_req_deg_s=0.0)
    # every window is finite and testable; the residual is the injected difference
    assert all(r["testable"] for r in rows)
    assert max(r["abs_deg_s"] for r in rows) < 2.0


def test_increment_jit_is_near_zero_for_uniform_rotation_and_large_for_a_spike():
    R, _ = _arc(10.0, 20.0, 120, 30.0)
    assert increment_jit(R) < 0.1
    rng = np.random.default_rng(11)
    R2 = np.einsum("nij,njk->nik",
                   Rotation.from_rotvec(rng.normal(scale=0.02, size=(len(R), 3))).as_matrix(), R)
    assert increment_jit(R2) > 0.5
