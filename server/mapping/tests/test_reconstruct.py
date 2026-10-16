"""Geometry of S7.4: alignment to ARCore, the VIO gate, priors and the
pose-free video path. COLMAP and the GPU are not needed here."""

import math

import numpy as np
import pytest

from beliefnav_core import frames as fr
from beliefnav_core.config import (
    FeatureConfig,
    MatchConfig,
    PairConfig,
    ReconstructionConfig,
    VideoKeyframeConfig,
)
from beliefnav_map import features, matching, pairs, reconstruct
from beliefnav_map.keyframes import Keyframe
from beliefnav_map.pipeline import session_fingerprint


def random_rotation(rng):
    q = rng.normal(size=4)
    return fr.rotation_from_quaternion(q / np.linalg.norm(q))


def walk(n, rng, straight=False):
    """ARCore camera poses (world from camera, OpenCV) along a walk."""
    s = np.linspace(0, 20, n)
    if straight:
        c = np.c_[s, np.full(n, 1.5), np.zeros(n)]
    else:
        c = np.c_[s, np.full(n, 1.5), 3 * np.sin(s / 4)]
    r = np.array([fr.rot_y(0.1 * k) @ fr.rot_x(math.pi) for k in range(n)])
    return c, r


def to_model(c, r, m_from_a):
    _, ra, _ = reconstruct.sim3_parts(m_from_a)
    return reconstruct.apply(m_from_a, c), ra @ r


@pytest.mark.parametrize("straight", [False, True])
def test_align_recovers_a_known_similarity(straight):
    rng = np.random.default_rng(3)
    ac, ar = walk(60, rng, straight)
    m_from_a = reconstruct.sim3(0.37, random_rotation(rng), rng.normal(size=3))
    mc, mr = to_model(ac, ar, m_from_a)
    mc[::10] += 5.0  # outliers in the model
    cfg = ReconstructionConfig()
    al = reconstruct.align(mc, mr, ac, ar, cfg)
    assert al is not None
    assert al.from_orientations == straight
    good = np.ones(60, dtype=bool)
    good[::10] = False
    assert (al.inliers == good).all()
    assert np.allclose(al.T, np.linalg.inv(m_from_a), atol=1e-6)
    assert al.rmse_m < 1e-6


def test_align_refuses_too_few_images():
    rng = np.random.default_rng(0)
    ac, ar = walk(4, rng)
    assert reconstruct.align(ac, ar, ac, ar, ReconstructionConfig()) is None


def test_umeyama_and_mean_rotation():
    rng = np.random.default_rng(1)
    p = rng.normal(size=(20, 3))
    m = reconstruct.sim3(2.5, random_rotation(rng), [1, 2, 3])
    assert np.allclose(reconstruct.umeyama(p, reconstruct.apply(m, p)), m)
    r = random_rotation(rng)
    noisy = np.array([r @ fr.rot_z(e) for e in (-0.01, 0.0, 0.01)])
    assert np.allclose(reconstruct.mean_rotation(noisy), r, atol=1e-4)


def test_prior_sigma_grows_with_path():
    cfg = ReconstructionConfig()
    s = reconstruct.prior_sigma(np.array([0.0, 100.0]), cfg)
    assert s == pytest.approx([0.05, 1.55])


def test_gravity_error_sees_a_tilt():
    r = fr.rot_y(0.4) @ fr.rot_x(math.pi)  # camera from world
    assert reconstruct.gravity_err_deg(r, r) == pytest.approx(0.0, abs=1e-6)
    tilted = r @ fr.rot_z(math.radians(2.0))
    assert reconstruct.gravity_err_deg(tilted, r) == pytest.approx(2.0, abs=1e-6)


def kf(i, pose, session="S", t=None, floor=5):
    return Keyframe(
        id=f"{session}/{i}",
        session=session,
        t_ns=t if t is not None else i,
        image=f"/x/{session}/{i}.jpg",
        floor=floor,
        T_A_Cgl=None if pose is None else fr.to_row_major(pose),
        fx=500,
        fy=500,
        cx=320,
        cy=240,
        w=640,
        h=480,
        sharpness=1.0,
    )


def test_arcore_relative_pose_is_the_colmap_convention():
    a1 = fr.se3(fr.rot_y(0.3), [0, 1.5, 0])
    a2 = fr.se3(fr.rot_y(0.5), [1, 1.5, -2])
    rel = matching.arcore_cam2_from_cam1(fr.to_row_major(a1), fr.to_row_major(a2))
    p_world = np.array([0.4, 1.2, -5.0])
    c1 = fr.transform_point(fr.se3_inverse(fr.cv_from_gl(a1)), p_world)
    c2 = fr.transform_point(fr.se3_inverse(fr.cv_from_gl(a2)), p_world)
    assert fr.transform_point(rel, c1) == pytest.approx(c2)


def test_vio_gate_accepts_agreement_and_rejects_a_wrong_loop():
    cfg = MatchConfig()
    arcore = fr.se3(fr.rot_y(0.2), [1.0, 0.0, 0.2])
    t = arcore[:3, 3] / np.linalg.norm(arcore[:3, 3])
    small = fr.rot_y(math.radians(1.0)) @ arcore[:3, :3]
    assert matching.vio_check(arcore, small, t, 5.0, cfg).ok
    # A look-alike place: the matches say a 20 degree turn ARCore never made.
    wrong = fr.rot_y(math.radians(20.0)) @ arcore[:3, :3]
    r = matching.vio_check(arcore, wrong, t, 5.0, cfg)
    assert not r.ok
    assert r.rotation_err_deg == pytest.approx(20.0)
    # Or the right turn but travel in the opposite direction.
    assert not matching.vio_check(arcore, arcore[:3, :3], -t, 5.0, cfg).ok
    # Sigma grows with the path, so a long loop tolerates more rotation.
    assert matching.vio_check(arcore, wrong, t, 60.0, cfg).ok


def test_gate_only_same_session_loop_closures():
    p = fr.se3(np.eye(3), [0, 0, 0])
    a, b, c = kf(0, p), kf(1, p), kf(2, p, session="T")
    assert matching.needs_gate(a, b, pairs.RETRIEVAL)
    assert matching.needs_gate(a, b, pairs.PRIOR)
    assert not matching.needs_gate(a, b, pairs.SEQUENTIAL)
    assert not matching.needs_gate(a, c, pairs.RETRIEVAL)
    assert not matching.needs_gate(kf(3, None), kf(4, None), pairs.RETRIEVAL)


def test_path_positions_follow_time_order():
    kfs = [
        kf(0, fr.se3(np.eye(3), [0, 0, 0]), t=0),
        kf(1, fr.se3(np.eye(3), [3, 0, 4]), t=2),
        kf(2, fr.se3(np.eye(3), [3, 0, 0]), t=1),
        kf(3, None, t=3),
    ]
    p = matching.path_positions(kfs)
    assert p[:3] == pytest.approx([0.0, 7.0, 3.0])
    assert math.isnan(p[3])


def test_video_keyframes_get_sequential_and_retrieval_pairs_only():
    kfs = [kf(i, None) for i in range(30)]
    desc = np.eye(30, dtype=np.float16)
    desc[20] = desc[2]  # a revisit
    found, stats = pairs.select(kfs, desc, set(), PairConfig())
    assert stats["by_rule"]["prior"] == 0
    assert stats["by_rule"]["retrieval"] > 0
    assert (2, 20) in found
    assert stats["floor_rule_violations"] == 0


def test_no_upright_turn_without_a_pose():
    rolled = fr.se3(fr.rot_z(math.pi / 2), [0, 0, 0])
    cfg = FeatureConfig()
    assert features.turns_for(kf(0, rolled), cfg) in (1, 3)
    assert features.turns_for(kf(0, None), cfg) == 0
    assert (
        features.turns_for(kf(0, rolled), cfg.model_copy(update={"upright": False}))
        == 0
    )


def test_video_keyframes_pick_the_sharpest_frame_per_window(tmp_path):
    cv2 = pytest.importorskip("cv2")
    from beliefnav_map import video

    path = tmp_path / "walk.avi"
    w, h, fps = 160, 120, 30.0
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (w, h))
    rng = np.random.default_rng(0)
    sharp = rng.integers(0, 255, (h, w, 3), dtype=np.uint8)
    for i in range(25):
        frame = sharp if i in (3, 17) else cv2.GaussianBlur(sharp, (15, 15), 5)
        writer.write(frame)
    writer.release()
    cfg = VideoKeyframeConfig(floor=5)
    kfs, stats = video.select(path, cfg, tmp_path / "out")
    assert stats["window_frames"] == 10
    assert [k.t_ns for k in kfs] == [round(i * 1e9 / fps) for i in (3, 17, 20)]
    assert all(k.T_A_Cgl is None and not k.intrinsics_known for k in kfs)
    assert kfs[0].floor == 5
    assert kfs[0].fx == pytest.approx(0.8 * w)
    assert all(tmp_path.joinpath(k.image).exists() for k in kfs)


def test_a_video_file_is_fingerprinted_by_content(tmp_path):
    a = tmp_path / "a.mp4"
    a.write_bytes(b"one")
    first = session_fingerprint(a)
    a.write_bytes(b"two")
    assert session_fingerprint(a) != first


def test_the_arcore_mapper_needs_one_posed_session(tmp_path):
    pytest.importorskip("pycolmap")
    p = fr.se3(np.eye(3), [0, 0, 0])
    with pytest.raises(ValueError, match="one posed session"):
        reconstruct.arcore_reference(
            tmp_path / "db", [kf(0, p, session="S"), kf(1, p, session="T")], ["a", "b"]
        )
    with pytest.raises(ValueError, match="one posed session"):
        reconstruct.arcore_reference(tmp_path / "db", [kf(0, None)], ["a"])
