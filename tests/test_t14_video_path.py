"""Synthetic tests for T14 video-only required tilt."""
from __future__ import annotations

import numpy as np

from experiments.q_common import ang_lean
from experiments.t14_video_path import G, K_D, nose_from_poses, path_from_poses
from src.verdict.lean import world_to_yaw_frame

FPS = 15.072
N = 81
V = 8.0


def _banked_turn(omega: float = 0.25, V: float = V, n: int = N, fps: float = FPS,
                 R_cb: np.ndarray | None = None, t: np.ndarray | None = None):
    """Circular horizontal turn with exact poses (body x follows the travel heading)."""
    R_cb = np.eye(3) if R_cb is None else np.asarray(R_cb, dtype=np.float64)
    t = np.arange(n, dtype=np.float64) / fps if t is None else np.asarray(t, dtype=np.float64)
    n = len(t)
    psi = omega * t
    radius = V / omega
    pos = np.column_stack([radius * np.sin(psi), -radius * np.cos(psi),
                           np.zeros(n)])
    c, s = np.cos(psi), np.sin(psi)
    R = np.zeros((n, 3, 3))
    R[:, 0, 0], R[:, 0, 1] = c, -s
    R[:, 1, 0], R[:, 1, 1] = s, c
    R[:, 2, 2] = 1.0
    c2w = np.tile(np.eye(4), (n, 1, 1))
    c2w[:, :3, :3] = R @ R_cb.T
    c2w[:, :3, 3] = pos
    fwd = np.column_stack([c, s, np.zeros(n)])
    left = np.column_stack([-s, c, np.zeros(n)])
    vel = V * fwd
    acc = V * omega * left
    q = acc + G * np.array([0.0, 0.0, 1.0]) + K_D * vel
    qu = q / np.linalg.norm(q, axis=1, keepdims=True)
    truth = world_to_yaw_frame(qu[:, :2], psi)
    return c2w, truth, omega


def _up_cam_start() -> np.ndarray:
    # body frame is level at frame 0 when R_cb = I; world up in camera is e3
    return np.array([0.0, 0.0, 1.0])


def test_banked_turn_required_lean_within_one_degree():
    for omega in (0.2, -0.25):
        c2w, truth, _ = _banked_turn(omega=omega)
        out = path_from_poses(c2w, _up_cam_start(), np.eye(3), FPS, 0.5, V)
        err = ang_lean(out["lean"], truth)
        assert np.nanmax(err) < 1.0


def test_constant_position_scale_changes_nothing():
    c2w, truth, omega = _banked_turn(omega=0.25)
    out1 = path_from_poses(c2w, _up_cam_start(), np.eye(3), FPS, 0.5, V)
    scaled = c2w.copy()
    scaled[:, :3, 3] *= 3.7
    out2 = path_from_poses(scaled, _up_cam_start(), np.eye(3), FPS, 0.5, V)
    assert np.allclose(out1["lean"], out2["lean"], atol=1e-9, equal_nan=True)
    assert np.allclose(out1["forcing"], out2["forcing"], atol=1e-9, equal_nan=True)
    assert np.nanmax(ang_lean(out2["lean"], truth)) < 1.0


def test_sign_right_for_left_and_right_turns():
    left_c2w, left_truth, _ = _banked_turn(omega=0.25)
    right_c2w, right_truth, _ = _banked_turn(omega=-0.25)
    left = path_from_poses(left_c2w, _up_cam_start(), np.eye(3), FPS, 0.5, V)
    right = path_from_poses(right_c2w, _up_cam_start(), np.eye(3), FPS, 0.5, V)
    # left turn: sideways acceleration toward body left (positive lean y)
    assert np.nanmedian(left["lean"][:, 1]) > 0.0
    assert np.nanmedian(right["lean"][:, 1]) < 0.0
    assert np.nanmedian(left["forcing"][:, 1]) > 0.0
    assert np.nanmedian(right["forcing"][:, 1]) < 0.0
    # and the sign agrees with the analytic truth
    assert np.allclose(np.sign(left["lean"][:, 1]), np.sign(left_truth[:, 1]))
    assert np.allclose(np.sign(right["lean"][:, 1]), np.sign(right_truth[:, 1]))


def test_nose_turning_rate_sign_for_left_and_right_turns():
    left_c2w, _, _ = _banked_turn(omega=0.25)
    right_c2w, _, _ = _banked_turn(omega=-0.25)
    left = nose_from_poses(left_c2w, _up_cam_start(), np.eye(3), FPS, 0.5, V)
    right = nose_from_poses(right_c2w, _up_cam_start(), np.eye(3), FPS, 0.5, V)
    assert np.nanmedian(left["yaw_rate"]) > 0.0
    assert np.nanmedian(right["yaw_rate"]) < 0.0
    assert np.nanmedian(left["lean"][:, 1]) > 0.0
    assert np.nanmedian(right["lean"][:, 1]) < 0.0


def test_dropped_frames_use_real_time():
    dense_t = np.arange(120, dtype=np.float64) / FPS
    keep = np.ones(len(dense_t), dtype=bool)
    keep[[7, 13, 20, 26, 34, 41, 48, 55, 62, 69, 76, 83, 91, 99, 107]] = False
    t = dense_t[keep]
    vx, amp, rate = 5.0, 5.0, 0.8
    pos = np.column_stack([vx * t, amp * np.sin(rate * t), np.zeros(len(t))])
    vel = np.column_stack([np.full(len(t), vx), amp * rate * np.cos(rate * t),
                           np.zeros(len(t))])
    acc = np.column_stack([np.zeros(len(t)), -amp * rate ** 2 * np.sin(rate * t),
                           np.zeros(len(t))])
    yaw = np.unwrap(np.arctan2(vel[:, 1], vel[:, 0]))
    c, s = np.cos(yaw), np.sin(yaw)
    R = np.zeros((len(t), 3, 3))
    R[:, 0, 0], R[:, 0, 1] = c, -s
    R[:, 1, 0], R[:, 1, 1] = s, c
    R[:, 2, 2] = 1.0
    c2w = np.tile(np.eye(4), (len(t), 1, 1))
    c2w[:, :3, :3] = R
    c2w[:, :3, 3] = pos
    Vtrue = float(np.mean(np.linalg.norm(vel[:, :2], axis=1)))
    q = acc + G * np.array([0.0, 0.0, 1.0]) + K_D * vel
    qu = q / np.linalg.norm(q, axis=1, keepdims=True)
    truth = world_to_yaw_frame(qu[:, :2], yaw)
    out = path_from_poses(c2w, _up_cam_start(), np.eye(3), FPS, 0.5, Vtrue, t=t)
    a = out["lean"] - out["lean"].mean(0)
    b = truth - truth.mean(0)
    ca = a[:, 0] + 1j * a[:, 1]
    cb = b[:, 0] + 1j * b[:, 1]
    corr = abs(np.sum(np.conj(ca) * cb)) / np.sqrt(np.sum(abs(ca) ** 2) * np.sum(abs(cb) ** 2))
    assert corr > 0.95

