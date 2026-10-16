import math

import numpy as np
import pytest

from beliefnav_core import frames as fr
from beliefnav_core.config import LocalizabilityConfig
from beliefnav_core.schemas import SCHEMA_VERSION
from beliefnav_core.schemas import maps as m
from beliefnav_map import localizability as lz

CFG = LocalizabilityConfig()


@pytest.mark.parametrize("h", [0.0, 0.7, -2.0, math.pi / 2])
def test_heading_of_matches_view_direction(h):
    # An OpenCV camera looking along view_direction(h), level.
    fwd = fr.view_direction(h)
    up = np.array([0.0, 1.0, 0.0])
    right = np.cross(fwd, up)
    r = np.c_[right, -up, fwd]  # columns: x right, y down, z forward
    assert lz.heading_of(r) == pytest.approx(fr.wrap_angle(h))


def anchor(xyz, normal, floor=5, legible=6.0):
    return m.TextAnchor(
        id=f"a{xyz}", text_raw="CR 504", text_norm="CR504", kind="ROOM_CODE",
        floor=floor, xyz=xyz, normal=normal, n_obs=3, legibility_m=legible,
        char_height_m=0.04, ocr_conf=0.95,
    )  # fmt: skip


def test_legible_needs_range_view_and_facing():
    eye = np.array([0.0, 1.5, 0.0])
    ahead = fr.view_direction(0.0) * 4 + [0, 1.6, 0]  # 4 m ahead, facing back
    a = anchor(ahead.tolist(), [0, 0, 1])
    assert lz.legible([a], 5, eye, 0.0, CFG) == [a.id]
    assert lz.legible([a], 5, eye, math.pi, CFG) == []  # behind
    assert lz.legible([anchor(ahead.tolist(), [0, 0, -1])], 5, eye, 0.0, CFG) == []
    assert (
        lz.legible([anchor(ahead.tolist(), [0, 0, 1], legible=3)], 5, eye, 0.0, CFG)
        == []
    )
    assert (
        lz.legible([anchor(ahead.tolist(), [0, 0, 1], floor=6)], 5, eye, 0.0, CFG) == []
    )


def corridor(floor=5, n=11):
    nodes = [m.NavNode(id=f"n{floor}_{i}", floor=floor, xyz=[2.0 * i, 0, 0],
                       kind="CORRIDOR") for i in range(n)]  # fmt: skip
    edges = [m.NavEdge(id=f"e{floor}_{i}", u=f"n{floor}_{i}", v=f"n{floor}_{i + 1}",
                       length_m=2, accessible=True, width_m=2, floor_change=0,
                       kind="WALK", L_mean=0.5) for i in range(n - 1)]  # fmt: skip
    return nodes, edges


def test_build_signatures_alias_and_localizability():
    n5, e5 = corridor(5)
    n6, e6 = corridor(6)
    nav = m.NavGraph(schema_version=SCHEMA_VERSION, building_id="b", map_version="v",
                     floors=[5, 6], nodes=n5 + n6, edges=e5 + e6)  # fmt: skip
    rng = np.random.default_rng(1)
    views, desc = [], {}
    # Keyframes walking +x (heading -pi/2) on both floors; floor 6 looks
    # exactly like floor 5, so its views are aliases.
    base = {i: rng.normal(size=64) for i in range(21)}
    for f in (5, 6):
        for i in range(21):
            kid = f"k{f}_{i}"
            views.append(lz.View(kid, f, np.array([1.0 * i, 0.0]), -math.pi / 2, 300))
            v = base[i] + (0.01 if f == 6 else 0.0) * rng.normal(size=64)
            desc[kid] = v / np.linalg.norm(v)
    trials = [
        lz.Trial("s1" if i % 2 else "s2", 5, np.array([2.0 * (i % 11), 0.1]),
                 -math.pi / 2, i % 3 != 0)
        for i in range(60)
    ]  # fmt: skip
    sset, rep = lz.build(nav, [], views, desc, trials, 1.4, 8, CFG)
    b = fr.heading_bin(-math.pi / 2, 8)
    assert {s.bin for s in sset.signatures} == {b}
    assert len(sset.signatures) == 22
    assert all(s.alias_score > 0.99 for s in sset.signatures)
    emp = [r for r in rep["rows"] if r["source"] == "empirical"]
    assert len(emp) == 11
    r = emp[0]
    rate, k = rep["success_rate"], CFG.prior_strength
    assert r["L"] == pytest.approx((r["successes"] + k * rate) / (r["trials"] + k))
    assert rate == pytest.approx(40 / 60)
    assert rep["held_out"]["trials"] == rep["trials"]
    assert all(len(s.descriptor) == 64 for s in sset.signatures)
