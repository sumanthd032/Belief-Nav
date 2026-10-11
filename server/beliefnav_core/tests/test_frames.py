import json
import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from beliefnav_core import frames as fr
from beliefnav_core.frames import golden
from beliefnav_core.paths import fixtures_dir

FIXTURES = fixtures_dir() / "frames"
TOL = golden.TOLERANCE


def _angle_close(a: float, b: float, tol: float) -> bool:
    return abs(fr.wrap_angle(a - b)) <= tol


def _quat_close(a, b, tol: float) -> bool:
    a, b = np.asarray(a), np.asarray(b)
    return bool(np.allclose(a, b, atol=tol) or np.allclose(a, -b, atol=tol))


def _check(op: str, inp: dict, exp: dict, tol: float) -> None:
    """Run one fixture case through the Python implementation."""
    close = lambda a, b: np.allclose(np.asarray(a), np.asarray(b), atol=tol)  # noqa: E731
    match op:
        case "wrap_angle":
            got = fr.wrap_angle(inp["a"])
            assert -math.pi <= got < math.pi
            assert _angle_close(got, exp["a"], tol)
        case "rot_y":
            assert close(fr.rot_y(inp["angle"]), exp["r"])
        case "quat_to_rot":
            assert close(fr.rotation_from_quaternion(inp["q"]), exp["r"])
        case "rot_to_quat":
            assert _quat_close(fr.quaternion_from_rotation(inp["r"]), exp["q"], tol)
        case "se3_inverse":
            assert close(fr.se3_inverse(inp["t"]), exp["t"])
        case "compose":
            assert close(fr.compose(inp["a"], inp["b"]), exp["t"])
        case "transform_point":
            assert close(fr.transform_point(inp["t"], inp["p"]), exp["p"])
        case "gl_from_cv":
            assert close(fr.gl_from_cv(inp["t"]), exp["t"])
            assert close(fr.cv_from_gl(exp["t"]), inp["t"])
        case "alignment_from_fix":
            got = fr.alignment_from_fix(inp["t_ccv_m"], inp["t_a_cgl"])
            assert close(got, exp["t_m_a"])
        case "yaw_of":
            assert _angle_close(fr.yaw_of(inp["r"]), exp["yaw"], tol)
            assert math.isclose(
                fr.yaw_conditioning(inp["r"]), exp["conditioning"], abs_tol=tol
            )
        case "view_heading":
            assert _angle_close(fr.view_heading(inp["r"]), exp["heading"], tol)
        case "view_pitch":
            assert math.isclose(fr.view_pitch(inp["r"]), exp["pitch"], abs_tol=tol)
        case "heading_bin":
            assert fr.heading_bin(inp["heading"], inp["bins"]) == exp["bin"]
        case "tilt":
            assert math.isclose(fr.tilt(inp["r"]), exp["tilt"], abs_tol=tol)
        case "pose4_from_matrix":
            got = fr.pose4_from_matrix(inp["t"])
            assert close(got[:3], exp["x"][:3])
            assert _angle_close(got[3], exp["x"][3], tol)
        case "pose4_to_matrix":
            assert close(fr.pose4_to_matrix(inp["x"]), exp["t"])
        case "camera_position_yaw":
            p, yaw = fr.camera_position_yaw(inp["t"])
            assert close(p, exp["p"])
            assert _angle_close(yaw, exp["yaw"], tol)
        case "gravity_in_camera":
            assert close(fr.gravity_in_camera(inp["t"]), exp["g"])
        case _:
            raise AssertionError(f"unknown op {op}")


def _fixture_cases():
    for path in sorted(FIXTURES.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        for case in doc["cases"]:
            yield pytest.param(doc, case, id=f"{doc['op']}: {case['name']}")


def test_every_operation_has_a_fixture_file():
    assert sorted(p.stem for p in FIXTURES.glob("*.json")) == sorted(golden.OPERATIONS)


@pytest.mark.parametrize(("doc", "case"), list(_fixture_cases()))
def test_golden_case(doc, case):
    assert doc["format"] == golden.FORMAT
    assert doc["version"] == golden.FORMAT_VERSION
    _check(doc["op"], case["input"], case["expected"], doc["tolerance"])


def test_generator_matches_committed_fixtures():
    """The committed files are what the generator writes (no hand edits)."""
    for op, doc in golden.build().items():
        committed = json.loads((FIXTURES / f"{op}.json").read_text(encoding="utf-8"))
        assert committed["description"] == doc["description"]
        assert len(committed["cases"]) == len(doc["cases"])
        for got, want in zip(committed["cases"], doc["cases"], strict=True):
            assert got["name"] == want["name"]
            _check(op, got["input"], want["expected"], TOL)


# Property tests on generic inputs.

angles = st.floats(min_value=-10.0, max_value=10.0, allow_nan=False)
coords = st.floats(min_value=-100.0, max_value=100.0, allow_nan=False)
unit = st.floats(min_value=-1.0, max_value=1.0, allow_nan=False)


@st.composite
def rotations(draw):
    q = np.array([draw(unit) for _ in range(4)])
    if np.linalg.norm(q) < 1e-3:
        q = np.array([0.0, 0.0, 0.0, 1.0])
    return fr.rotation_from_quaternion(q)


@st.composite
def transforms(draw):
    return fr.se3(draw(rotations()), [draw(coords) for _ in range(3)])


@given(transforms())
def test_inverse_round_trip(t):
    assert np.allclose(fr.compose(t, fr.se3_inverse(t)), np.eye(4), atol=1e-9)
    assert np.allclose(fr.se3_inverse(fr.se3_inverse(t)), t, atol=1e-9)


@given(rotations())
def test_quaternion_round_trip(r):
    q = fr.quaternion_from_rotation(r)
    assert q[3] >= 0.0
    assert np.allclose(fr.rotation_from_quaternion(q), r, atol=1e-9)


@given(transforms())
def test_flip_is_its_own_inverse(t):
    assert np.allclose(fr.F4 @ fr.F4, np.eye(4))
    assert np.allclose(fr.cv_from_gl(fr.gl_from_cv(t)), t, atol=1e-12)


@given(angles, coords, coords, coords)
def test_four_dof_transforms_preserve_gravity(yaw, x, y, z):
    t = fr.pose4_to_matrix([x, y, z, yaw])
    r = t[:3, :3]
    assert np.allclose(r @ fr.GRAVITY_DIR, fr.GRAVITY_DIR, atol=1e-12)
    assert fr.tilt(r) < 1e-12
    back = fr.pose4_from_matrix(t)
    assert np.allclose(back[:3], [x, y, z])
    assert _angle_close(back[3], yaw, 1e-9)


@given(angles, rotations())
def test_yaw_adds_under_left_yaw(a, r):
    """yaw_of(R_y(a) R) = a + yaw_of(R), the property the 4-DoF filter relies on."""
    if fr.yaw_conditioning(r) < 1e-3:
        return
    assert _angle_close(fr.yaw_of(fr.rot_y(a) @ r), a + fr.yaw_of(r), 1e-9)


@settings(max_examples=200)
@given(angles, coords, coords, coords, transforms())
def test_alignment_recovers_a_four_dof_truth(yaw, x, y, z, t_a_cgl):
    t_m_a = fr.pose4_to_matrix([x, y, z, yaw])
    t_ccv_m = fr.se3_inverse(fr.compose(t_m_a, t_a_cgl, fr.F4))
    got = fr.alignment_from_fix(t_ccv_m, t_a_cgl)
    assert np.allclose(got, t_m_a, atol=1e-8)
    assert fr.tilt(got[:3, :3]) < 1e-7


@given(st.floats(min_value=-1e6, max_value=1e6, allow_nan=False))
def test_wrap_angle_range(a):
    w = fr.wrap_angle(a)
    assert -math.pi <= w < math.pi
    assert math.isclose(math.cos(w), math.cos(a), abs_tol=1e-6)


def test_tilt_detects_a_wrong_fix():
    """A measured alignment with a 5 degree pitch error has 5 degrees of tilt."""
    bad = fr.compose(
        fr.pose4_to_matrix([1, 2, 3, 0.4]), fr.se3(fr.rot_x(0.0873), [0, 0, 0])
    )
    assert math.isclose(fr.tilt(bad[:3, :3]), 0.0873, abs_tol=1e-12)


def test_row_major_round_trip():
    t = fr.pose4_to_matrix([1.0, 2.0, 3.0, 0.5])
    flat = fr.to_row_major(t)
    assert flat[3] == 1.0 and flat[7] == 2.0 and flat[11] == 3.0
    assert np.array_equal(fr.from_row_major(flat), t)
