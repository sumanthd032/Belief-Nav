import math

import numpy as np
import pytest

from beliefnav_core import frames as fr
from beliefnav_eval import ground_truth, localize_eval

RNG = np.random.default_rng(1)


def test_umeyama_recovers_a_similarity_and_ignores_outliers():
    src = RNG.uniform(-20, 20, (200, 3))
    r = fr.rot_y(0.7)
    dst = (1.02 * (r @ src.T)).T + np.array([3.0, 0.2, -5.0])
    dst[:10] += 4.0  # ten bad cameras
    s, r_fit, t, res = ground_truth.robust_umeyama(src, dst)
    assert s == pytest.approx(1.02, abs=1e-6)
    assert np.allclose(r_fit, r, atol=1e-6)
    assert np.allclose(t, [3.0, 0.2, -5.0], atol=1e-5)
    assert np.all(res[:10] > 3.0) and np.all(res[10:] < 1e-6)


def row(session, x, floor=5):
    t = np.eye(4)
    t[0, 3] = x
    return {"session": session, "T_M_Ccv": t.reshape(16).tolist(), "floor": floor}


def test_queries_are_spaced_per_session():
    rows = [row("a", x) for x in np.arange(0, 5, 0.5)] + [row("b", 0.0)]
    got = localize_eval.spaced(rows, 2.0)
    assert [(r["session"], r["T_M_Ccv"][3]) for r in got] == [
        ("a", 0.0),
        ("a", 2.0),
        ("a", 4.0),
        ("b", 0.0),
    ]


def test_pose_error():
    a = np.eye(4)
    b = np.eye(4)
    b[:3, :3] = fr.rot_y(math.radians(5))
    b[:3, 3] = [0.3, 0.0, 0.4]
    d, deg = localize_eval.pose_error(a, b)
    assert d == pytest.approx(0.5) and deg == pytest.approx(5.0)


def judged(err_m, err_deg, right=True, p=0.9, nees=3.0):
    return {
        "right_floor": right,
        "err_m": err_m,
        "err_deg": err_deg,
        "p_correct": p,
        "nees_pos": nees,
        "floor": 5 if right else 6,
    }


def test_evaluate_counts_recall_floors_and_places():
    lat = {"retrieval": 10, "matching": 50, "pnp": 5, "total": 70}
    results = [
        {"top": judged(0.1, 1.0), "returned": [judged(0.1, 1.0)], "latency": lat},
        {"top": judged(0.8, 4.0), "returned": [judged(0.8, 4.0)], "latency": lat},
        {
            "top": judged(0.3, 1.0, right=False, p=0.4),
            "returned": [judged(0.3, 1.0, right=False), judged(0.2, 2.0)],
            "latency": lat,
        },
        {
            "top": judged(5.0, 3.0, p=0.2),
            "returned": [judged(5.0, 3.0)],
            "latency": lat,
        },
        {"top": None, "returned": [], "latency": lat},
    ]
    m = localize_eval.evaluate(results)
    assert m["recall_0.25m_2deg"] == pytest.approx(0.2)
    assert m["recall_1.0m_10deg"] == pytest.approx(0.4)
    assert m["oracle_recall_1m"] == pytest.approx(0.6)
    assert m["answered"] == pytest.approx(0.8)
    assert m["wrong_floor_rate"] == pytest.approx(0.25)
    assert m["wrong_place_rate"] == pytest.approx(0.25)
    assert m["latency_ms"]["p50"] == 70
    assert m["nees_pos"]["n"] == 2


def cam(x, yaw_deg=0.0):
    t = np.eye(4)
    t[:3, :3] = fr.rot_y(math.radians(yaw_deg))
    t[0, 3] = x
    return t


def test_retrieval_recall_needs_a_near_camera_looking_the_same_way():
    from beliefnav_eval import model_bench

    db_pose = np.array([cam(0.0), cam(10.0), cam(0.5, 90.0)])
    q_pose = np.array([cam(1.0), cam(9.0)])
    db_desc = np.eye(3)
    # Query 0 ranks the turned camera first, then the right one; query 1
    # ranks a far camera first and the right one second.
    q_desc = np.array([[0.5, 0.0, 0.9], [0.9, 0.5, 0.0]])
    r = model_bench.retrieval_recall(
        q_desc, db_desc, q_pose, db_pose, np.array([5, 5]), np.array([5, 5, 6])
    )
    assert r["recall@1"] == 0.0
    assert r["recall@5"] == 1.0
    assert r["rank1_wrong_floor"] == 0.5
    assert model_bench.view_angle_deg(
        cam(0)[:3, :3], cam(0, 30.0)[:3, :3]
    ) == pytest.approx(30.0)


def test_inflation_finds_the_factor_of_too_tight_covariances():
    from beliefnav_eval import localize_calib

    p = np.diag([0.01, 0.01, 0.01, 1e-4])
    rows = []
    for _ in range(4000):
        e = RNG.multivariate_normal(np.zeros(4), 4.0 * p)
        rows.append({"e4": e.tolist(), "cov4": p.tolist(), "gt4": [0.0, 0.0, 0.0, 0.0]})
    k = localize_calib.inflation(rows)
    assert k == pytest.approx(4.0, rel=0.05)
    assert np.mean(localize_calib.nees_with(rows, k)) == pytest.approx(4.0, rel=1e-3)


def test_tracks_are_triangulated_at_fixed_poses():
    from beliefnav_eval import model_bench

    pts = np.array([[0.0, 1.5, 6.0], [1.0, 1.0, 7.0], [-1.0, 2.0, 5.5]])
    poses = []
    for x in (-1.0, 0.0, 1.0):
        t = np.eye(4)
        t[:3, :3] = np.diag([1.0, -1.0, 1.0]) @ np.diag([1.0, 1.0, 1.0])
        t[:3, :3] = np.array([[1.0, 0, 0], [0, -1.0, 0], [0, 0, -1.0]]) @ np.diag(
            [1, 1, -1]
        )
        t[:3, 3] = [x, 1.4, 0.0]
        poses.append(t)
    k = (500.0, 500.0, 320.0, 180.0)
    kps = []
    for t in poses:
        xc = (pts - t[:3, 3]) @ t[:3, :3]
        kps.append(xc[:, :2] / xc[:, 2:3] * 500.0 + [320.0, 180.0])
    m = np.array([[0, 0], [1, 1], [2, 2]])
    ids, xyz = model_bench.triangulate_tracks(
        poses, [k] * 3, kps, [(0, 1, m), (1, 2, m)]
    )
    assert len(xyz) == 3
    for i in range(3):
        assert np.allclose(xyz[ids[0][i]], pts[i], atol=1e-6)
