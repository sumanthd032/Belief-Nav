"""Printable checkpoint tags (S10.7): each page holds the configured tag at
the configured size."""

import numpy as np
import pytest

from beliefnav_core.config import RegistrationConfig
from beliefnav_eval import apriltags

cv2 = pytest.importorskip("cv2")


def test_each_page_holds_its_tag_at_print_size():
    cfg = RegistrationConfig(print_dpi=150)
    det = cv2.aruco.ArucoDetector(
        cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    )
    for tag_id, plate in cfg.checkpoints:
        page = np.array(apriltags.tag_page(cfg, tag_id, plate))
        corners, ids, _ = det.detectMarkers(page)
        assert ids is not None and ids.ravel().tolist() == [tag_id]
        side_px = np.linalg.norm(corners[0][0][0] - corners[0][0][1])
        side_mm = side_px / cfg.print_dpi * 25.4
        assert side_mm == pytest.approx(cfg.tag_size_m * 1000.0, abs=0.5)


def test_checkpoints_are_distinct():
    cfg = RegistrationConfig()
    ids = [i for i, _ in cfg.checkpoints]
    plates = [p for _, p in cfg.checkpoints]
    assert len(set(ids)) == len(ids) == 5 and len(set(plates)) == 5


def test_a_tag_pose_comes_back_from_its_corners():
    from beliefnav_core import frames as fr

    cfg = RegistrationConfig()
    k = (1300.0, 1300.0, 960.0, 540.0)
    t_c_tag = fr.se3(fr.rot_y(0.3), [0.2, -0.1, 2.0])
    obj = apriltags.tag_object_points(cfg.tag_size_m)
    pc = obj @ t_c_tag[:3, :3].T + t_c_tag[:3, 3]
    uv = pc[:, :2] / pc[:, 2:3] * [k[0], k[1]] + [k[2], k[3]]
    t, err = apriltags.tag_in_camera(uv, k, cfg)
    assert err < 1e-6
    assert np.allclose(t, t_c_tag, atol=1e-6)


def test_session_alignment_uses_confident_right_floor_answers():
    from beliefnav_core import frames as fr

    cfg = RegistrationConfig()
    t_ma = fr.se3(fr.rot_y(0.7), [5.0, 0.3, -2.0])
    rows = []
    for k in range(8):
        t_a = fr.se3(np.eye(3), [0.5 * k, 1.4, 0.2 * k * k])
        h = {"floor": 5, "p_correct": 0.9, "T_M_Ccv": (t_ma @ t_a).tolist()}
        if k == 3:
            h = {**h, "floor": 6}
        if k == 5:
            h = {**h, "p_correct": 0.2}
        rows.append(
            {
                "T_A_Cgl": fr.gl_from_cv(t_a).reshape(-1).tolist(),
                "floor_from_height": 5,
                "hypotheses": [h],
            }
        )
    al = apriltags.session_alignment(rows, cfg)
    assert al["answers"] == 6 and al["support"] == 6
    assert np.allclose(al["T_M_A"], t_ma, atol=1e-6)
    assert apriltags.session_alignment(rows[:3], cfg) is None
