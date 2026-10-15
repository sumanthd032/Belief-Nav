"""The 7-Scenes error computation against a known pose (needs pycolmap)."""

import numpy as np
import pytest

from beliefnav_eval import sevenscenes


def test_errors_follow_hloc_conventions(tmp_path):
    pycolmap = pytest.importorskip("pycolmap")
    rec = pycolmap.Reconstruction()
    cam = pycolmap.Camera(
        model="PINHOLE", width=640, height=480, params=[500, 500, 320, 240]
    )
    cam.camera_id = 1
    rec.add_camera(cam)
    rot = pycolmap.Rotation3d(
        np.array([0.1, -0.2, 0.3, 0.9]) / np.linalg.norm([0.1, -0.2, 0.3, 0.9])
    )
    pose = pycolmap.Rigid3d(rot, np.array([0.5, -1.0, 2.0]))
    rig = pycolmap.Rig()
    rig.rig_id = 1
    rig.add_ref_sensor(cam.sensor_id)
    rec.add_rig(rig)
    frame = pycolmap.Frame()
    frame.frame_id = 1
    frame.rig_id = 1
    frame.add_data_id(pycolmap.data_t(cam.sensor_id, 1))
    frame.rig_from_world = pose
    rec.add_frame(frame)
    img = pycolmap.Image(
        name="seq-01/frame-000000.color.png", camera_id=1, image_id=1, frame_id=1
    )
    rec.add_image(img)
    rec.write(str(tmp_path))
    x, y, z, w = rot.quat
    t = pose.translation
    line = f"seq-01/frame-000000.color.png {w} {x} {y} {z} {t[0]} {t[1]} {t[2]}\n"
    (tmp_path / "results.txt").write_text(line)
    (tmp_path / "list.txt").write_text("seq-01/frame-000000.color.png\n")
    et, er = sevenscenes.errors(
        tmp_path, tmp_path / "results.txt", tmp_path / "list.txt"
    )
    assert et[0] == pytest.approx(0.0, abs=1e-9)
    assert er[0] == pytest.approx(0.0, abs=1e-5)
    # A missing pose is a failure, as in hloc.
    (tmp_path / "list.txt").write_text("seq-01/frame-000000.color.png\nmissing.png\n")
    et, er = sevenscenes.errors(
        tmp_path, tmp_path / "results.txt", tmp_path / "list.txt"
    )
    assert np.isinf(et[1]) and er[1] == 180.0
