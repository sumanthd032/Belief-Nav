import json
import math

import numpy as np
import pytest

from beliefnav_core import frames as fr
from beliefnav_core.config import FrameConfig, KeyframeConfig
from beliefnav_map import frame, keyframes, session, synthetic


def walk(tmp_path):
    """A 16 m walk along ARCore +x; a POI tap at frame 10, lift doors at
    frames 20 (origin lobby) and 590 (the other lobby)."""
    d = synthetic.write(tmp_path, synthetic.Spec(frames=600))
    s = session.load(d)
    rows = [
        {"t_ns": int(s.t_ns[10]), "kind": "POI", "note": "Ganesh idol"},
        {"t_ns": int(s.t_ns[20]), "kind": "LIFT_DOOR"},
        {"t_ns": int(s.t_ns[590]), "kind": "LIFT_DOOR"},
    ]
    (d / "annotations.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    s = session.load(d)
    kfs, _ = keyframes.select(s, KeyframeConfig())
    return s, kfs


def alignment_for(kfs, a_from_m):
    return {"sessions": {k.frame: {"A_from_M": a_from_m.tolist()} for k in kfs}}


@pytest.mark.parametrize("yaw", [0.0, 1.1])
def test_origin_at_the_lobby_and_x_along_the_corridor(tmp_path, yaw):
    s, kfs = walk(tmp_path)
    # The model frame differs from ARCore by a turn and a shift.
    a_from_m = fr.se3(fr.rot_y(yaw), [3.0, 0.2, -1.0])
    cfg = FrameConfig(origin_poi_note="ganesh", origin_window_s=5.0)
    out = frame.define([s], kfs, alignment_for(kfs, a_from_m), {5: 1.5}, cfg)
    t = np.asarray(out["T_M_from_model"]) @ np.linalg.inv(a_from_m)  # M <- ARCore
    p20, p590 = s.poses[20][:3, 3], s.poses[590][:3, 3]
    m20, m590 = frame.apply(t, p20), frame.apply(t, p590)
    assert m20 == pytest.approx([0.0, cfg.camera_height_m, 0.0], abs=1e-6)
    assert m590[0] == pytest.approx(np.linalg.norm(p590 - p20), abs=1e-6)
    assert m590[2] == pytest.approx(0.0, abs=1e-6)
    assert out["anchor"]["origin_taps"] == 1
    # The rotation is about +y only: gravity stays -y.
    assert np.asarray(out["T_M_from_model"])[1, :3] == pytest.approx([0, 1, 0])
    assert math.isfinite(out["floor_y_m"]["5"])


def test_no_origin_note_keeps_the_model_frame(tmp_path):
    s, kfs = walk(tmp_path)
    out = frame.define([s], kfs, alignment_for(kfs, np.eye(4)), {}, FrameConfig())
    assert np.asarray(out["T_M_from_model"]) == pytest.approx(np.eye(4))


def test_a_missing_poi_is_an_error(tmp_path):
    s, kfs = walk(tmp_path)
    with pytest.raises(ValueError, match="no session"):
        frame.define(
            [s], kfs, alignment_for(kfs, np.eye(4)), {},
            FrameConfig(origin_poi_note="canteen"),
        )  # fmt: skip


def test_tap_target_lands_on_the_wall_the_camera_faces():
    from beliefnav_core.config import NavGraphConfig

    cfg = NavGraphConfig()
    # A wall at z = 2 (points 0.5 to 2 m high); a camera at the origin, 1.4 m
    # up, looking along +z (OpenGL: minus z of the camera is +z of the world).
    xs, ys = np.meshgrid(np.linspace(-1, 1, 21), np.linspace(0.5, 2.0, 7))
    wall = np.stack([xs.ravel(), ys.ravel(), np.full(xs.size, 2.0)], axis=1)
    cam = np.eye(4)
    cam[:3, :3] = np.diag([-1.0, 1.0, -1.0])
    cam[:3, 3] = [0.0, 1.4, 0.0]
    p = frame.tap_target(cam, wall, 0.0, cfg)
    assert p == pytest.approx([0.0, 0.0, 2.0], abs=0.05)
    # Looking the other way there is nothing to hit.
    cam[:3, :3] = np.eye(3)
    assert frame.tap_target(cam, wall, 0.0, cfg) is None
    # A portrait phone turned to +z and pitched down still faces the wall.
    cam[:3, :3] = fr.rot_y(math.pi) @ fr.rot_x(-0.5) @ fr.rot_z(math.pi / 2)
    p = frame.tap_target(cam, wall, 0.0, cfg)
    assert p == pytest.approx([0.0, 0.0, 2.0], abs=0.05)
    # Looking straight down has no heading.
    cam[:3, :3] = fr.rot_x(-math.pi / 2)
    assert frame.tap_target(cam, wall, 0.0, cfg) is None
