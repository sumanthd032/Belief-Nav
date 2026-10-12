
import numpy as np
import pytest
from PIL import Image

from beliefnav_core import frames as fr
from beliefnav_map import lamar, session, validate


def write_lamar(root, n=5):
    d = root / "ios_2022-01-01_00.00.00"
    (d / "raw_data/images").mkdir(parents=True)
    # Camera (OpenCV axes) looking along world +x, standing upright: its z axis
    # is +x, its y axis is world -y (down), its x axis is world +z.
    r_wc = np.column_stack([[0, 0, 1], [0, -1, 0], [1, 0, 0]]).astype(float)
    qx, qy, qz, qw = fr.quaternion_from_rotation(r_wc)
    img, traj, sens = ["# h"], ["# h"], ["# h"]
    for k in range(n):
        t = 1_000_000 + 100_000 * k
        Image.new("RGB", (48, 64), (k * 40, 0, 0)).save(d / f"raw_data/images/{t}.jpg")
        img.append(f"{t}, cam_{t}, images/{t}.jpg")
        traj.append(f"{t}, cam_{t}, {qw}, {qx}, {qy}, {qz}, {0.1 * k}, 1.5, 0.0")
        sens.append(f"cam_{t}, cam, camera, PINHOLE, 48, 64, 50.0, 50.0, 24.0, 32.0")
    (d / "images.txt").write_text("\n".join(img) + "\n")
    (d / "trajectories.txt").write_text("\n".join(traj) + "\n")
    (d / "sensors.txt").write_text("\n".join(sens) + "\n")
    (d / "gyroscope.txt").write_text(
        "# h\n1000000, 0.0, 0.0, 0.0\n1010000, 0.0, 0.0, 0.0\n"
    )
    return d


def test_converted_pose_looks_where_the_camera_looked(tmp_path):
    out = lamar.convert(write_lamar(tmp_path), tmp_path / "out", start_floor=3)
    s = session.load(out)
    assert len(s.t_ns) == 5 and s.t_ns[1] - s.t_ns[0] == 100_000_000
    t_a_cgl = s.poses[2]
    view = -t_a_cgl[:3, 2]  # C_gl looks down its -z axis
    assert view == pytest.approx([1.0, 0.0, 0.0], abs=1e-9)
    assert t_a_cgl[:3, 1] == pytest.approx([0.0, 1.0, 0.0], abs=1e-9)  # up is up
    assert t_a_cgl[:3, 3] == pytest.approx([0.2, 1.5, 0.0])
    assert s.meta.start_floor == 3 and s.meta.camera.fps_max == 10


def test_converted_session_validates(tmp_path):
    out = lamar.convert(write_lamar(tmp_path, n=30), tmp_path / "out")
    r = validate.validate(session.load(out))
    by = {c.name: c.status for c in r.checks}
    assert by["timestamps"] == by["frame drops"] == by["tracking"] == validate.PASS
