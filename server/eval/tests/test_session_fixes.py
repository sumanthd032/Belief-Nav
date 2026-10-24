import math

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_eval.session_fixes import (
    SessionFixesConfig,
    height_floors,
    label,
    pick_queries,
    pitch_deg,
    reference_poses,
    stair_spans,
    summarize,
)


def cam_a(x, y=1.4, yaw_deg=0.0, pitch=0.0):
    """T_A_Ccv of a camera at (x, y, 0) looking along yaw (0 = +z), raised
    by pitch degrees."""
    a, b = math.radians(yaw_deg), math.radians(pitch)
    fwd = np.array([math.sin(a) * math.cos(b), math.sin(b), math.cos(a) * math.cos(b)])
    right = np.cross(np.array([0.0, -1.0, 0.0]), fwd)
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    return fr.se3(np.stack([right, down, fwd], axis=1), [x, y, 0.0])


def frame(t_s, t_a_ccv, image="a.jpg", tracking="TRACKING"):
    return {
        "t_ns": int(t_s * 1e9),
        "T_A_Cgl": fr.gl_from_cv(t_a_ccv).reshape(-1).tolist(),
        "tracking": tracking,
        "image": image,
    }


def test_pitch_of_a_level_and_a_tilted_camera():
    assert abs(pitch_deg(fr.gl_from_cv(cam_a(0.0)))) < 1e-6
    assert pitch_deg(fr.gl_from_cv(cam_a(0.0, pitch=-50.0))) < -45.0


def test_queries_follow_the_period_and_the_frame_gate():
    cfg = SessionFixesConfig()
    rows = [frame(0.2 * k, cam_a(0.2 * k)) for k in range(20)]  # 4 s
    rows[8]["tracking"] = "PAUSED"
    rows[16] = frame(3.2, cam_a(3.2, pitch=-50.0))
    got = [round(r["t_ns"] * 1e-9, 1) for r in pick_queries(rows, cfg)]
    # 0.0; 1.6 is paused, so 1.8; 3.2 is tilted down and 3.4 turns back up
    # from it too fast, so 3.6.
    assert got == [0.0, 1.8, 3.6]


def test_a_fast_turn_is_not_sent():
    cfg = SessionFixesConfig()
    rows = [frame(0.0, cam_a(0.0)), frame(0.1, cam_a(0.0, yaw_deg=20.0))]
    rows[0]["image"] = None
    assert pick_queries(rows, cfg) == []


def test_floor_from_height_counts_whole_storeys():
    ys = np.array([1.4, 2.9, 4.0, 5.1, 1.2])
    assert height_floors(ys, 1.4, 5, 3.7).tolist() == [5, 5, 6, 6, 5]


def _walk(theta=0.4, off=(2.0, 0.3, -1.0), n=30):
    t_ma = fr.se3(fr.rot_y(theta), off)
    t_a = [cam_a(1.0 * k, yaw_deg=3.0 * k) for k in range(n)]
    return t_ma, t_a


def test_reference_recovers_the_heading_and_leaves_the_query_out():
    cfg = SessionFixesConfig()
    t_ma, t_a = _walk()
    fix_m = [(t_ma @ t)[:3, 3] for t in t_a]
    fix_m[10] = fix_m[10] + [5.0, 0.0, 0.0]  # one wrong fix
    refs = reference_poses(t_a, fix_m, cfg)
    assert all(r is not None for r in refs)
    assert np.allclose(refs[10], t_ma @ t_a[10], atol=1e-6)


def test_labels_mark_wrong_place_and_wrong_floor():
    cfg = SessionFixesConfig()
    t_ma, t_a = _walk()
    rows = []
    for k, t in enumerate(t_a):
        pose = t_ma @ t
        if k == 7:
            pose = pose.copy()
            pose[0, 3] += 4.0
        floor = 6 if k == 12 else 5
        h = {"floor": floor, "T_M_Ccv": pose.tolist(), "p_correct": 0.9}
        rows.append(
            {
                "T_A_Cgl": fr.gl_from_cv(t).reshape(-1).tolist(),
                "floor_from_height": 5,
                "hypotheses": [h],
                "candidates": [dict(h)],
                "reason": None,
                "latency_ms": {"total": 100.0},
            }
        )
    label(rows, cfg)
    assert rows[7]["hypotheses"][0]["correct"] is False
    assert rows[12]["hypotheses"][0]["right_floor"] is False
    assert rows[3]["hypotheses"][0]["correct"] is True
    s = summarize(rows, 0.75, cfg)
    assert s["wrong_floor"] == 1 and s["wrong_floor_confident"] == 1
    assert s["top_correct"] == 28 and s["top_judged"] == 30


def test_stair_spans_pair_the_first_start_with_the_next_end():
    ann = [
        {"t_ns": 10, "kind": "STAIRS_START"},
        {"t_ns": 12, "kind": "STAIRS_START"},
        {"t_ns": 30, "kind": "STAIRS_END"},
        {"t_ns": 40, "kind": "POI"},
        {"t_ns": 50, "kind": "STAIRS_START"},
    ]
    assert stair_spans(ann) == [(10, 30)]


def test_truth_replaces_the_window_and_stairs_have_no_floor_verdict():
    cfg = SessionFixesConfig()
    t_ma, t_a = _walk(n=8)
    rows = []
    for k, t in enumerate(t_a):
        pose = t_ma @ t
        h = {"floor": 6 if k == 2 else 5, "T_M_Ccv": pose.tolist(), "p_correct": 0.9}
        rows.append(
            {
                "session": "s",
                "t_ns": k,
                "T_A_Cgl": fr.gl_from_cv(t).reshape(-1).tolist(),
                "floor_from_height": 5,
                "on_stairs": k == 2,
                "hypotheses": [h],
                "candidates": [],
            }
        )
    truth = {("s", 1): t_ma @ t_a[1], ("s", 2): t_ma @ t_a[2]}
    label(rows, cfg, truth)
    assert [r["has_reference"] for r in rows[:4]] == [False, True, True, False]
    assert rows[1]["hypotheses"][0]["correct"] is True
    assert rows[2]["hypotheses"][0]["right_floor"] is None
    assert rows[2]["hypotheses"][0]["correct"] is True
    assert rows[0]["hypotheses"][0]["correct"] is None


def test_set_floor_taps_win_over_the_height():
    from beliefnav_eval.session_fixes import tap_floors

    ann = [
        {"t_ns": 5, "kind": "FLOOR", "floor": 5},
        {"t_ns": 40, "kind": "FLOOR", "floor": 7},
        {"t_ns": 30, "kind": "POI"},
    ]
    assert tap_floors(ann, [1, 10, 39, 40, 90], 5).tolist() == [5, 5, 5, 7, 7]
    assert tap_floors([{"t_ns": 1, "kind": "POI"}], [1], 5) is None


def test_the_reference_does_not_span_a_tracking_loss():
    from beliefnav_eval.session_fixes import tracking_segments

    frames = [
        {"t_ns": t, "tracking": s}
        for t, s in enumerate(["TRACKING"] * 3 + ["PAUSED"] * 2 + ["TRACKING"] * 3)
    ]
    assert list(tracking_segments(frames).values()) == [0, 0, 0, 0, 0, 1, 1, 1]
    cfg = SessionFixesConfig()
    t_ma, t_a = _walk(n=20)
    jumped = fr.se3(fr.rot_y(0.5), [3.0, 0.0, 1.0]) @ t_ma
    fix_m = [((t_ma if k < 10 else jumped) @ t)[:3, 3] for k, t in enumerate(t_a)]
    segs = [0] * 10 + [1] * 10
    refs = reference_poses(t_a, fix_m, cfg, segs)
    assert np.allclose(refs[12], jumped @ t_a[12], atol=1e-6)
    assert np.allclose(refs[8], t_ma @ t_a[8], atol=1e-6)
