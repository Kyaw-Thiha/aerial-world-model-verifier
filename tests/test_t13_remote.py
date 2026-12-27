import importlib.util
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    path = ROOT / "remote" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_job_splitting_covers_each_job_once():
    read_mod = _load("t13_read")
    motion_mod = _load("t13_motion")
    jobs = [{"clip_id": f"c{i}"} for i in range(7)]
    for mod in (read_mod, motion_mod):
        parts = mod._split(jobs, 3)
        assert [len(p) for p in parts] == [3, 2, 2]
        seen = [j["clip_id"] for p in parts for j in p]
        assert sorted(seen) == [f"c{i}" for i in range(7)]
        assert len(seen) == len(set(seen))
        assert mod._split([], 4) == []
        assert mod._split(jobs[:2], 4) == [[jobs[0]], [jobs[1]]]


def test_clip_id_matching_keeps_double_underscore_ids():
    solar = _load("t13_solarwm")
    sana = _load("t13_sana")
    for mod in (solar, sana):
        assert mod._match("s1__p03__correct", ["s1"]) is True
        assert mod._match("s1__p03__correct", ["s1__p03__correct"]) is True
        assert mod._match("s1__p03__correct", ["s1__p03"]) is False
        assert mod._match("s1__p03__correct", ["p03"]) is False
        assert mod._match("s10__p03__correct", ["s1"]) is False


def test_source_path_resolution_by_volume():
    read_mod = _load("t13_read")
    motion_mod = _load("t13_motion")
    for mod in (read_mod, motion_mod):
        folder = {"src": "t12/solarwm/t12f_own_s42/s_20__S1", "src_volume": "r"}
        assert str(mod._mp4_path(folder)).endswith(
            "/r/t12/solarwm/t12f_own_s42/s_20__S1/clip.mp4")
        single = {"src": "gen/videos/h04_clip.mp4", "src_volume": "n"}
        assert str(mod._mp4_path(single)).endswith("/n-data/gen/videos/h04_clip.mp4")


def test_seed_list_and_output_names():
    motion_mod = _load("t13_motion")
    assert motion_mod._parse_seeds(None) == [0]
    assert motion_mod._parse_seeds("0") == [0]
    assert motion_mod._parse_seeds("1,2") == [1, 2]
    assert motion_mod._parse_seeds("2, 1,2") == [2, 1]
    assert motion_mod._parse_seeds([2, 2, 3]) == [2, 3]
    try:
        motion_mod._parse_seeds("-1")
    except ValueError:
        pass
    else:
        raise AssertionError("negative seed must raise")
    base = motion_mod._npz_name("solarwm", "t12f_own_s42", "s_16__S1", "zero_0", 0)
    assert base == "solarwm__t12f_own_s42__s_16__S1__zero_0.npz"
    r2 = motion_mod._npz_name("solarwm", "t12f_own_s42", "s_16__S1", "zero_0", 2)
    assert r2 == "solarwm__t12f_own_s42__s_16__S1__zero_0__r2.npz"


def test_mirror_gravity_negates_second_x_and_normalises():
    read_mod = _load("t13_read")
    g = np.array([0.2, -0.9, 0.3])
    g = g / np.linalg.norm(g)
    g_mirrored = np.array([-g[0], g[1], g[2]])
    got = read_mod._mirror_gravity(g[None], g_mirrored[None])[0]
    assert np.allclose(got, g, atol=1e-12)

    # two different estimates: the mirrored one is un-mirrored before averaging
    g1 = np.array([0.1, -0.8, 0.2])
    g1 = g1 / np.linalg.norm(g1)
    g2 = np.array([-0.2, -0.7, 0.4])
    g2 = g2 / np.linalg.norm(g2)
    g_m = np.array([-g2[0], g2[1], g2[2]])
    want = g1 + g2
    want = want / np.linalg.norm(want)
    got = read_mod._mirror_gravity(g1[None], g_m[None])[0]
    assert np.allclose(got, want, atol=1e-12)
    wrong = g1 + g_m
    wrong = wrong / np.linalg.norm(wrong)
    assert not np.allclose(got, wrong, atol=1e-3)
