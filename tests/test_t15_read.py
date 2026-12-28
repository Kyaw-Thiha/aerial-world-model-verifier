"""T15 reading every 3rd frame: which frames are picked and how the gaps are filled."""
import numpy as np

from remote.t15_read import fill_gaps, pick_frames


def test_picks_every_third_frame_and_the_last():
    assert pick_frames(81) == [*range(0, 81, 3), 80]
    assert pick_frames(7) == [0, 3, 6]


def test_fills_gaps_linearly_with_unit_length():
    ends = [[0.0, -1.0, 0.0], [1.0, 0.0, 0.0]]
    full = fill_gaps(ends, [0, 4], 5)
    assert full.shape == (5, 3)
    np.testing.assert_allclose(full[[0, 4]], ends)
    np.testing.assert_allclose(full[2], [2 ** -0.5, -(2 ** -0.5), 0.0])
    np.testing.assert_allclose(np.linalg.norm(full, axis=1), 1.0)
