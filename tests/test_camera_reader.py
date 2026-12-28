"""--reader camera: start-tilt conventions and polite refusals (no OpenCV needed)."""
import numpy as np
import pytest

from src.perception.frames import camera_to_body_pitched
from src.tiltcheck.__main__ import main
from src.tiltcheck.camera_reader import start_up
from src.verdict.lean import depicted_lean_from_gravity


@pytest.mark.parametrize("camera_pitch", [0.0, -45.0])
def test_start_up_round_trips_through_the_lean(camera_pitch):
    R_cb = camera_to_body_pitched(np.radians(camera_pitch))
    lean = depicted_lean_from_gravity(start_up(10.0, 5.0, R_cb)[None], R_cb)[0]
    roll, pitch = np.radians(10.0), np.radians(5.0)
    assert lean == pytest.approx([np.cos(roll) * np.sin(pitch), -np.sin(roll)])


@pytest.mark.parametrize("extra, message", [
    (["--camera-pitch", "0"], "--start-roll"),
    (["--start-level"], "--camera-pitch"),
    (["--start-level", "--start-roll", "1", "--camera-pitch", "0"], "not both"),
])
def test_camera_reader_refuses_politely(tmp_path, capsys, extra, message):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"")
    code = main([str(video), "--path", "p.csv", "--fov", "90", "--reader", "camera", *extra])
    assert code == 2
    assert message in capsys.readouterr().err
