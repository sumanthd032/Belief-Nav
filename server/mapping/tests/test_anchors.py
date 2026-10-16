import math

import numpy as np
import pytest

from beliefnav_core import frames as fr
from beliefnav_core.config import TextAnchorConfig
from beliefnav_core.schemas.maps import TextKind
from beliefnav_map import anchors

CFG = TextAnchorConfig()


@pytest.mark.parametrize(
    ("raw", "kind"),
    [
        ("ISE - UG - CR 504", TextKind.ROOM_CODE),
        ("LAB 501", TextKind.ROOM_CODE),
        ("HOD", TextKind.NAME),
        ("Seminar Hall", TextKind.NAME),
        ("EXIT", TextKind.GENERIC),
        ("No Smoking", TextKind.GENERIC),
    ],
)
def test_classify(raw, kind):
    assert anchors.classify(anchors.normalise_text(raw), CFG) == kind


def test_keep_needs_confidence_size_and_length():
    assert anchors.keep(anchors.Line("CR 504", 0.9, [0, 0, 80, 20]), CFG)
    assert not anchors.keep(anchors.Line("CR 504", 0.8, [0, 0, 80, 20]), CFG)
    assert not anchors.keep(anchors.Line("CR 504", 0.9, [0, 0, 80, 10]), CFG)
    assert not anchors.keep(anchors.Line("-", 0.99, [0, 0, 80, 20]), CFG)


def test_nearest_point_of_crossing_rays():
    target = np.array([2.0, 1.8, 5.0])
    cams = np.array([[0.0, 1.4, 0.0], [3.0, 1.4, 0.5], [-1.0, 1.5, 1.0]])
    rays = target - cams
    rays /= np.linalg.norm(rays, axis=1)[:, None]
    x, res = anchors.nearest_point(cams, rays)
    assert x == pytest.approx(target, abs=1e-9)
    assert res == pytest.approx(0.0, abs=1e-9)


def test_components_link_chains_within_eps():
    pts = np.array([[0, 0, 0], [0.8, 0, 0], [1.6, 0, 0], [10, 0, 0]], float)
    groups = sorted(sorted(g) for g in anchors.components(pts, 1.0))
    assert groups == [[0, 1, 2], [3]]


def obs(cam, xyz, text="ISE - UG - CR 504", floor=5, conf=0.95, ray=None):
    cam = np.asarray(cam, float)
    d = np.asarray(xyz, float) - cam if ray is None else np.asarray(ray, float)
    return anchors.Obs(
        keyframe=f"k{cam.tolist()}",
        text_raw=text,
        text_norm=anchors.normalise_text(text),
        conf=conf,
        box_h_px=30.0,
        fy=1500.0,
        floor=floor,
        camera=cam.tolist(),
        ray=(d / np.linalg.norm(d)).tolist(),
        xyz=None if ray is not None else list(xyz),
    )


def test_two_plates_with_one_text_on_two_floors_stay_apart():
    plate5 = [2.0, 1.8, 0.0]
    plate6 = [2.0, 5.4, 0.0]
    views = [obs([2, 1.4, d], plate5) for d in (2.0, 4.0, 6.0)]
    views += [obs([2, 5.0, 3.0], plate6, floor=6)]
    out = anchors.build(views, CFG)
    assert [a.floor for a in out] == [5, 6]
    a5 = out[0]
    assert a5.n_obs == 3
    assert a5.xyz == pytest.approx(plate5)
    # The normal points back to where the plate was read from (+z here).
    assert a5.normal == pytest.approx([0.0, 0.0, 1.0])
    expect = np.percentile([math.hypot(0.4, d) for d in (2, 4, 6)], 90)
    assert a5.legibility_m == pytest.approx(expect)
    assert a5.char_height_m == pytest.approx(30 * math.hypot(0.4, 4.0) / 1500)
    assert a5.kind == TextKind.ROOM_CODE


def test_views_without_points_are_triangulated():
    plate = np.array([5.0, 1.9, 0.0])
    views = []
    for cam in ([5.0, 1.4, 3.0], [6.0, 1.4, 2.5], [4.2, 1.4, 2.0]):
        c = np.array(cam)
        views.append(obs(c, None, text="HOD", ray=plate - c))
    (a,) = anchors.build(views, CFG)
    assert a.xyz == pytest.approx(plate.tolist(), abs=1e-6)
    assert a.n_obs == 3


def test_a_single_unlifted_view_makes_no_anchor():
    v = obs([0, 1.4, 3], None, text="HOD", ray=[0, 0, -1])
    assert anchors.build([v], CFG) == []


def test_to_map_turns_positions_and_normals():
    v = [obs([2, 1.4, 2.0], [2.0, 1.8, 0.0])]
    (a,) = anchors.build(v, CFG)
    t = fr.se3(fr.rot_y(math.pi / 2), [1.0, -1.0, 0.0])
    (b,) = anchors.to_map([a], t)
    assert b.xyz == pytest.approx((t[:3, :3] @ np.array(a.xyz) + t[:3, 3]).tolist())
    assert b.normal == pytest.approx((t[:3, :3] @ np.array(a.normal)).tolist())


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_upright_box_maps_back_to_the_stored_image(k):
    w, h = 40, 30
    img = np.zeros((h, w), dtype=np.uint8)
    img[5:9, 10:20] = 1  # a "plate" at x 10..20, y 5..9
    turned = np.rot90(img, k)
    ys, xs = np.nonzero(turned)
    box = [xs.min(), ys.min(), xs.max() + 1, ys.max() + 1]
    assert anchors.upright_box(box, k, w, h) == pytest.approx([10, 5, 20, 9])


def test_anchors_read_from_far_away_or_with_giant_letters_are_dropped():
    near = [obs([0, 1.4, d], [0, 1.8, 0]) for d in (2.0, 3.0)]
    # A lifting failure: one view puts the text 116 m away and 35 m up.
    far = [obs([0, 1.4, 2.0], [32, 35, -116], text="ISE-UG-CR 502")]
    out = anchors.build(near + far, CFG)
    assert [a.text_norm for a in out] == ["ISEUGCR504"]
    tall = TextAnchorConfig(max_char_height_m=0.05)
    assert anchors.build(near, tall) == []
