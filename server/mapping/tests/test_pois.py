import math

import numpy as np
import pytest

from beliefnav_core import frames as fr
from beliefnav_core.config import PoiProposalConfig
from beliefnav_map import pois

CFG = PoiProposalConfig()


def det(kf, label, xyz, score=0.5, floor=5, cam=(0.0, 1.4, 0.0)):
    c = np.asarray(cam, float)
    d = np.asarray(xyz, float) - c
    return pois.Detection(
        keyframe=kf, image="", label=label, score=score, box=[0, 0, 50, 50],
        floor=floor, camera=c.tolist(), ray=(d / np.linalg.norm(d)).tolist(),
        xyz=list(xyz),
    )  # fmt: skip


def test_views_of_one_object_make_one_proposal_and_single_views_none():
    dets = [
        det("k1", "fire extinguisher", [3.0, 1.0, 5.0], 0.4),
        det("k2", "fire extinguisher", [3.1, 1.0, 5.2], 0.6),
        det("k3", "fire extinguisher", [20.0, 1.0, 5.0], 0.9),  # seen once
        det("k1", "notice board", [3.0, 1.6, 5.0], 0.3),
        det("k4", "notice board", [3.2, 1.6, 4.8], 0.3),
    ]
    out = pois.cluster(dets, CFG)
    assert [p["label"] for p in out] == ["fire extinguisher", "notice board"]
    fe = out[0]
    assert fe["n_views"] == 2
    assert fe["score_max"] == 0.6
    assert fe["best_view"]["keyframe"] == "k2"
    assert fe["status"] == pois.PROPOSED
    assert fe["xyz"] == pytest.approx([3.05, 1.0, 5.1])


def test_one_view_of_the_same_keyframe_twice_is_still_one_view():
    dets = [det("k1", "bench", [1, 0.5, 1]), det("k1", "bench", [1.1, 0.5, 1])]
    assert pois.cluster(dets, CFG) == []


def test_unlifted_views_are_triangulated():
    target = np.array([4.0, 1.2, 6.0])
    dets = []
    for k, cam in enumerate(([4.0, 1.4, 2.0], [5.0, 1.4, 2.5], [3.0, 1.4, 1.5])):
        d = det(f"k{k}", "dustbin", target, cam=cam)
        d.xyz = None
        dets.append(d)
    (p,) = pois.cluster(dets, CFG)
    assert p["xyz"] == pytest.approx(target.tolist(), abs=1e-6)


def test_recall_counts_taps_with_a_matching_class_nearby():
    props = [
        {"label": "notice board", "floor": 5, "xyz": [10.0, 1.5, 0.0]},
        {"label": "water cooler", "floor": 5, "xyz": [30.0, 1.0, 0.0]},
    ]
    taps = [
        {"note": "Notice board CSBS", "floor": 5, "xyz": [11.0, 1.4, 1.0]},
        {"note": "drinking water 507", "floor": 5, "xyz": [30.5, 1.4, 0.0]},
        {"note": "notice board", "floor": 6, "xyz": [10.0, 5.0, 0.0]},  # floor 6
        {"note": "fire extinguisher", "floor": 5, "xyz": [50.0, 1.4, 0.0]},
        {"note": "ganesh idol", "floor": 5, "xyz": [0.0, 1.4, 0.0]},  # no class
    ]
    r = pois.recall(props, taps, CFG)
    assert (r["taps"], r["found"]) == (4, 2)
    assert [x["found"] for x in r["rows"]] == [True, True, False, False]


def test_to_map_moves_positions():
    t = fr.se3(fr.rot_y(math.pi / 2), [1.0, 0.0, 0.0])
    (p,) = pois.to_map([{"xyz": [1.0, 2.0, 0.0]}], t)
    assert p["xyz"] == pytest.approx((t[:3, :3] @ [1.0, 2.0, 0.0] + t[:3, 3]).tolist())


def test_exit_sign_proposals_on_name_plates_are_dropped():
    cfg = PoiProposalConfig()
    props = [
        {"label": "exit sign", "floor": 5, "xyz": [5.5, 1.8, 22.9]},
        {"label": "exit sign", "floor": 5, "xyz": [10.0, 2.2, 0.0]},
        {"label": "exit sign", "floor": 5, "xyz": [20.0, 2.2, 0.0]},
        {"label": "notice board", "floor": 5, "xyz": [5.5, 1.5, 22.9]},
    ]
    rows = [
        {"floor": 5, "xyz": [5.5, 1.7, 22.8], "text_norm": "DRMAMATHAKR"},
        {"floor": 5, "xyz": [10.1, 2.2, 0.1], "text_norm": "EMERGENCYEXIT"},
    ]
    kept, dropped = pois.drop_plates(props, rows, cfg)
    assert dropped == 1
    assert [p["xyz"][0] for p in kept] == [10.0, 20.0, 5.5]
