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
