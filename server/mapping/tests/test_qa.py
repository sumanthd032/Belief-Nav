import math

import numpy as np
import pytest

from beliefnav_core.config import QAConfig
from beliefnav_map import qa
from beliefnav_map.keyframes import Keyframe


def kf(i, session, floor, t=None):
    return Keyframe(
        id=f"{session}/{i}",
        session=session,
        t_ns=t if t is not None else i,
        image=f"/x/{session}/{i}.jpg",
        floor=floor,
        T_A_Cgl=None,
        fx=500,
        fy=500,
        cx=320,
        cy=240,
        w=640,
        h=480,
        sharpness=1.0,
    )


def loop(n=400, w=64.0, h=54.0):
    """A rectangular walk around a w by h floor, in walking order."""
    per = 2 * (w + h)
    s = np.linspace(0, per, n, endpoint=False)
    out = []
    for d in s:
        if d < w:
            out.append((d, 0.0))
        elif d < w + h:
            out.append((w, d - w))
        elif d < 2 * w + h:
            out.append((w - (d - w - h), h))
        else:
            out.append((0.0, h - (d - 2 * w - h)))
    return np.array(out)


def two_floors(scale6=1.0, dy=3.57):
    kfs, centres = [], {}
    for f, sess, y, sc in ((5, "F5", 1.4, 1.0), (6, "F6", 1.4 + dy, scale6)):
        for i, (x, z) in enumerate(loop()):
            k = kf(i, sess, f)
            kfs.append(k)
            centres[k.id] = np.array([x * sc, y, z * sc])
    b = kf(0, "BR", 5)
    kfs.append(b)
    centres[b.id] = np.array([0.0, 3.0, 0.0])
    return kfs, centres


RECON = {"reprojection_px_median": 1.3, "track_length_mean": 5.0,
         "gravity_err_deg_median": 0.4}  # fmt: skip


def run(kfs, centres, tracks=(), cfg=None, join=None):
    return qa.evaluate(
        centres, kfs, list(tracks), RECON, join, {"BR"}, cfg or QAConfig()
    )


def by_name(rep):
    return {c.name: c for c in rep.checks}


def test_a_clean_two_floor_map_passes():
    kfs, centres = two_floors()
    cfg = QAConfig(floor_height_m=3.57, floor_extent_m=[64.0, 54.0])
    tracks = [["F5/1", "F5/2"], ["F5/3", "BR/0"], ["BR/0", "F6/3"]]
    rep = run(kfs, centres, tracks, cfg)
    c = by_name(rep)
    assert rep.status == qa.PASS, [(x.name, x.status, x.summary) for x in rep.checks]
    assert c["cross-floor contamination"].value == 0
    assert c["scale between floors"].value[6]["scale"] == pytest.approx(1.0, abs=1e-6)
    assert c["floor-to-floor height"].value["5-6"] == pytest.approx(3.57)
    assert c["absolute scale (tape)"].status == qa.OPEN


def test_a_point_seen_from_two_floors_is_contamination():
    kfs, centres = two_floors()
    rep = run(kfs, centres, [["F5/1", "F6/1"]])
    assert by_name(rep)["cross-floor contamination"].status == qa.FAIL
    assert rep.status == qa.FAIL


def test_a_two_percent_scale_error_between_floors_fails():
    kfs, centres = two_floors(scale6=1.02)
    c = by_name(run(kfs, centres))["scale between floors"]
    assert c.status == qa.FAIL
    assert c.value[6]["scale"] == pytest.approx(1 / 1.02, abs=2e-3)


def test_floor_height_and_extent_against_building_facts():
    kfs, centres = two_floors(dy=3.0)
    cfg = QAConfig(floor_height_m=3.57, floor_extent_m=[70.0, 54.0])
    c = by_name(run(kfs, centres, cfg=cfg))
    assert c["floor-to-floor height"].status == qa.FAIL
    assert c["floor extent"].status == qa.FAIL


def test_height_drift_on_a_floor_fails_consistency():
    kfs, centres = two_floors()
    for k in kfs[:400:4]:
        centres[k.id] = centres[k.id] + [0, 0.8, 0]
    assert by_name(run(kfs, centres))["floor height consistency"].status == qa.FAIL


def test_unregistered_keyframes_lower_the_rate():
    kfs, centres = two_floors()
    for k in kfs[:40]:
        del centres[k.id]
    c = by_name(run(kfs, centres))["registration"]
    assert c.status == qa.FAIL
    assert c.value["F5"] == pytest.approx(0.9)


def test_corridor_axes_follow_a_turned_floor():
    p = loop()
    a = math.radians(30)
    r = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    theta, ext = qa.corridor_axes_extent(p @ r.T)
    assert theta % 90 == pytest.approx(30, abs=0.5)
    assert sorted(ext) == pytest.approx([54, 64], rel=0.02)


def test_bad_join_cycles_fail():
    kfs, centres = two_floors()
    join = {"links": [{}, {}], "cycles": [{"a": "x", "b": "y", "inliers": 40,
            "yaw_deg": 0.5, "shift_m": 3.6}], "left_out": []}  # fmt: skip
    assert by_name(run(kfs, centres, join=join))["joined frames"].status == qa.FAIL


def test_a_point_seen_by_both_floors_and_a_bridge_is_still_contamination():
    kfs, centres = two_floors()
    rep = run(kfs, centres, [["F5/3", "BR/0", "F6/3"]])
    assert by_name(rep)["cross-floor contamination"].value == 1


def test_an_unjoined_bridge_warns_but_does_not_fail_registration():
    kfs, centres = two_floors()
    del centres["BR/0"]
    c = by_name(run(kfs, centres))
    assert c["registration"].status == qa.PASS
    assert c["stair bridges joined"].status == qa.WARN
