"""Generate the golden frame fixtures shared by Python and Kotlin.

Each operation gets one file ``fixtures/frames/<op>.json`` holding:
- ``known`` cases whose expected values are written down analytically here,
  so they check correctness and not only agreement between the languages;
- ``random`` cases from a fixed seed, computed by ``beliefnav_core.frames``,
  so Kotlin must agree with Python on generic inputs.

Run from ``server/``:  uv run python -m beliefnav_core.frames.golden
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.paths import fixtures_dir

FORMAT = "beliefnav-golden-frames"
FORMAT_VERSION = 1
SEED = 20261011
N_RANDOM = 12
# Absolute tolerance for comparisons. Angles are compared after wrapping their
# difference, so pi and -pi count as equal.
TOLERANCE = 1e-9

PI = math.pi
H = math.sqrt(0.5)  # cos(pi/4) = sin(pi/4)
S3 = math.sqrt(3.0) / 2.0  # cos(pi/6)

Case = dict[str, Any]


def _m(a: Any) -> list[Any]:
    return np.asarray(a, dtype=np.float64).tolist()


def _case(name: str, inp: dict[str, Any], exp: dict[str, Any]) -> Case:
    return {"name": name, "input": inp, "expected": exp}


def _t(r: Any, t: Any) -> list[Any]:
    return _m(fr.se3(r, t))


ROT_Y_90 = [[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]]
ROT_Y_M90 = [[0.0, 0.0, -1.0], [0.0, 1.0, 0.0], [1.0, 0.0, 0.0]]
ROT_Y_180 = [[-1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]]
ROT_Y_30 = [[S3, 0.0, 0.5], [0.0, 1.0, 0.0], [-0.5, 0.0, S3]]
I3 = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
I4 = _m(np.eye(4))


class _Random:
    """Seeded generators of rotations, transforms and camera poses."""

    def __init__(self, seed: int) -> None:
        self.rng = np.random.default_rng(seed)

    def angle(self) -> float:
        return float(self.rng.uniform(-PI, PI))

    def rotation(self) -> np.ndarray:
        q = self.rng.normal(size=4)
        return fr.rotation_from_quaternion(q)

    def translation(self, scale: float = 50.0) -> np.ndarray:
        return self.rng.uniform(-scale, scale, size=3)

    def transform(self) -> np.ndarray:
        return fr.se3(self.rotation(), self.translation())

    def pose4(self) -> np.ndarray:
        return np.array([*self.translation(), self.angle()])

    def phone_pose(self) -> np.ndarray:
        """A plausible ``T_{A<-C_gl}``: upright or portrait, pitched, rolled."""
        roll = float(self.rng.choice([0.0, PI / 2, -PI / 2]))
        roll += float(self.rng.uniform(-0.3, 0.3))
        pitch = float(self.rng.uniform(-1.0, 0.5))
        r = fr.rot_y(self.angle()) @ fr.rot_x(pitch) @ fr.rot_z(roll)
        return fr.se3(r, self.translation(30.0))


def wrap_angle_cases(rnd: _Random) -> list[Case]:
    known = [
        ("zero", 0.0, 0.0),
        ("pi maps to minus pi", PI, -PI),
        ("minus pi stays", -PI, -PI),
        ("three half pi", 1.5 * PI, -0.5 * PI),
        ("minus three half pi", -1.5 * PI, 0.5 * PI),
        ("two pi", 2.0 * PI, 0.0),
        ("minus two pi", -2.0 * PI, 0.0),
        ("seven", 7.0, 7.0 - 2.0 * PI),
        ("minus ten", -10.0, -10.0 + 4.0 * PI),
    ]
    cases = [_case(n, {"a": a}, {"a": e}) for n, a, e in known]
    for i in range(N_RANDOM):
        a = float(rnd.rng.uniform(-20.0, 20.0))
        cases.append(_case(f"random {i}", {"a": a}, {"a": fr.wrap_angle(a)}))
    return cases


def rot_y_cases(rnd: _Random) -> list[Case]:
    known = [
        ("zero", 0.0, I3),
        ("quarter turn", PI / 2, ROT_Y_90),
        ("minus quarter turn", -PI / 2, ROT_Y_M90),
        ("half turn", PI, ROT_Y_180),
        ("thirty degrees", PI / 6, ROT_Y_30),
    ]
    cases = [_case(n, {"angle": a}, {"r": r}) for n, a, r in known]
    for i in range(N_RANDOM):
        a = rnd.angle()
        cases.append(_case(f"random {i}", {"angle": a}, {"r": _m(fr.rot_y(a))}))
    return cases


def quat_to_rot_cases(rnd: _Random) -> list[Case]:
    known = [
        ("identity", [0.0, 0.0, 0.0, 1.0], I3),
        ("quarter turn about y", [0.0, H, 0.0, H], ROT_Y_90),
        ("half turn about x is the flip F", [1.0, 0.0, 0.0, 0.0], _m(fr.F3)),
        ("half turn about z", [0.0, 0.0, 1.0, 0.0], _m(np.diag([-1.0, -1.0, 1.0]))),
        ("not normalised", [0.0, 0.0, 0.0, 2.0], I3),
    ]
    cases = [_case(n, {"q": q}, {"r": r}) for n, q, r in known]
    for i in range(N_RANDOM):
        q = rnd.rng.normal(size=4)
        cases.append(
            _case(
                f"random {i}", {"q": _m(q)}, {"r": _m(fr.rotation_from_quaternion(q))}
            )
        )
    return cases


def rot_to_quat_cases(rnd: _Random) -> list[Case]:
    known = [
        ("identity", I3, [0.0, 0.0, 0.0, 1.0]),
        ("quarter turn about y", ROT_Y_90, [0.0, H, 0.0, H]),
        ("half turn about y", ROT_Y_180, [0.0, 1.0, 0.0, 0.0]),
        ("flip F", _m(fr.F3), [1.0, 0.0, 0.0, 0.0]),
    ]
    cases = [_case(n, {"r": r}, {"q": q}) for n, r, q in known]
    for i in range(N_RANDOM):
        r = rnd.rotation()
        cases.append(
            _case(
                f"random {i}", {"r": _m(r)}, {"q": _m(fr.quaternion_from_rotation(r))}
            )
        )
    return cases


def se3_inverse_cases(rnd: _Random) -> list[Case]:
    known = [
        ("identity", I4, I4),
        ("translation", _t(I3, [1.0, 2.0, 3.0]), _t(I3, [-1.0, -2.0, -3.0])),
        (
            "yaw and translation",
            _t(ROT_Y_90, [1.0, 0.0, 0.0]),
            _t(ROT_Y_M90, [0, 0, -1]),
        ),
    ]
    cases = [_case(n, {"t": t}, {"t": e}) for n, t, e in known]
    for i in range(N_RANDOM):
        t = rnd.transform()
        cases.append(_case(f"random {i}", {"t": _m(t)}, {"t": _m(fr.se3_inverse(t))}))
    return cases


def compose_cases(rnd: _Random) -> list[Case]:
    shift = _t(I3, [1.0, 0.0, 0.0])
    turn = _t(ROT_Y_90, [0.0, 0.0, 0.0])
    known = [
        ("translate after turning", shift, turn, _t(ROT_Y_90, [1.0, 0.0, 0.0])),
        ("turn after translating", turn, shift, _t(ROT_Y_90, [0.0, 0.0, -1.0])),
        ("identity on the left", I4, shift, shift),
    ]
    cases = [_case(n, {"a": a, "b": b}, {"t": e}) for n, a, b, e in known]
    for i in range(N_RANDOM):
        a, b = rnd.transform(), rnd.transform()
        cases.append(
            _case(f"random {i}", {"a": _m(a), "b": _m(b)}, {"t": _m(fr.compose(a, b))})
        )
    return cases


def transform_point_cases(rnd: _Random) -> list[Case]:
    known = [
        ("identity", I4, [1.0, 2.0, 3.0], [1.0, 2.0, 3.0]),
        ("yaw then shift", _t(ROT_Y_90, [1.0, 2.0, 3.0]), [1.0, 0.0, 0.0], [1, 2, 2]),
    ]
    cases = [
        _case(n, {"t": t, "p": p}, {"p": [float(v) for v in e]}) for n, t, p, e in known
    ]
    for i in range(N_RANDOM):
        t, p = rnd.transform(), rnd.translation()
        cases.append(
            _case(
                f"random {i}",
                {"t": _m(t), "p": _m(p)},
                {"p": _m(fr.transform_point(t, p))},
            )
        )
    return cases


def gl_from_cv_cases(rnd: _Random) -> list[Case]:
    known = [
        ("identity becomes F", I4, _m(fr.F4)),
        (
            "translation is kept, y and z axes flip",
            _t(ROT_Y_90, [1.0, 2.0, 3.0]),
            _t([[0.0, 0.0, -1.0], [0.0, -1.0, 0.0], [-1.0, 0.0, 0.0]], [1, 2, 3]),
        ),
    ]
    cases = [_case(n, {"t": t}, {"t": e}) for n, t, e in known]
    for i in range(N_RANDOM):
        t = rnd.transform()
        cases.append(_case(f"random {i}", {"t": _m(t)}, {"t": _m(fr.gl_from_cv(t))}))
    return cases


def alignment_cases(rnd: _Random) -> list[Case]:
    """Fixes built from a chosen ``T_{M<-A}``; the expected answer is that choice."""
    cases = []
    chosen = [
        ("aligned frames, camera at origin", [0.0, 0.0, 0.0, 0.0], np.eye(4)),
        (
            "thirty degrees and a shift, upright camera",
            [1.0, 2.0, 3.0, PI / 6],
            fr.se3(fr.rot_y(0.4), [2.0, 1.4, -5.0]),
        ),
        (
            "half turn, portrait camera looking down",
            [-12.0, 0.5, 40.0, PI],
            fr.se3(fr.rot_y(-2.0) @ fr.rot_x(-0.6) @ fr.rot_z(PI / 2), [30, 1.2, 8]),
        ),
    ]
    for name, x, t_a_cgl in chosen:
        t_m_a = fr.pose4_to_matrix(x)
        t_m_ccv = fr.compose(t_m_a, t_a_cgl, fr.F4)
        t_ccv_m = fr.se3_inverse(t_m_ccv)
        cases.append(
            _case(
                name,
                {"t_ccv_m": _m(t_ccv_m), "t_a_cgl": _m(t_a_cgl)},
                {"t_m_a": _m(t_m_a)},
            )
        )
    for i in range(N_RANDOM):
        t_ccv_m, t_a_cgl = rnd.transform(), rnd.phone_pose()
        cases.append(
            _case(
                f"random {i}",
                {"t_ccv_m": _m(t_ccv_m), "t_a_cgl": _m(t_a_cgl)},
                {"t_m_a": _m(fr.alignment_from_fix(t_ccv_m, t_a_cgl))},
            )
        )
    return cases


def yaw_cases(rnd: _Random) -> list[Case]:
    c015 = math.cos(0.15) ** 2
    known = [
        ("identity", I3, 0.0, 1.0),
        ("quarter turn", ROT_Y_90, PI / 2, 1.0),
        ("half turn", ROT_Y_180, -PI, 1.0),
        ("yaw after pitch", _m(fr.rot_y(0.5) @ fr.rot_x(0.3)), 0.5, c015),
        ("yaw after roll", _m(fr.rot_y(-2.5) @ fr.rot_z(0.3)), -2.5, c015),
        ("half turn about x has no yaw", _m(fr.F3), 0.0, 0.0),
    ]
    cases = [_case(n, {"r": r}, {"yaw": y, "conditioning": c}) for n, r, y, c in known]
    for i in range(N_RANDOM):
        r = rnd.phone_pose()[:3, :3] if i % 2 else rnd.rotation()
        cases.append(
            _case(
                f"random {i}",
                {"r": _m(r)},
                {"yaw": fr.yaw_of(r), "conditioning": fr.yaw_conditioning(r)},
            )
        )
    return cases


def view_heading_cases(rnd: _Random) -> list[Case]:
    portrait_pitched = fr.rot_y(0.7) @ fr.rot_x(-0.3) @ fr.rot_z(PI / 2)
    known = [
        ("looking down -z", I3, 0.0),
        ("quarter turn", ROT_Y_90, PI / 2),
        ("portrait and pitched keeps the heading", _m(portrait_pitched), 0.7),
        ("half turn", ROT_Y_180, -PI),
    ]
    cases = [_case(n, {"r": r}, {"heading": h}) for n, r, h in known]
    for i in range(N_RANDOM):
        r = rnd.phone_pose()[:3, :3]
        cases.append(
            _case(f"random {i}", {"r": _m(r)}, {"heading": fr.view_heading(r)})
        )
    return cases


def view_pitch_cases(rnd: _Random) -> list[Case]:
    portrait_pitched = fr.rot_y(0.7) @ fr.rot_x(-0.3) @ fr.rot_z(PI / 2)
    known = [
        ("level", I3, 0.0),
        ("looking up", _m(fr.rot_x(0.4)), 0.4),
        ("portrait, turned and pitched down", _m(portrait_pitched), -0.3),
        ("straight down", _m(fr.rot_x(-PI / 2)), -PI / 2),
    ]
    cases = [_case(n, {"r": r}, {"pitch": p}) for n, r, p in known]
    for i in range(N_RANDOM):
        r = rnd.phone_pose()[:3, :3]
        cases.append(_case(f"random {i}", {"r": _m(r)}, {"pitch": fr.view_pitch(r)}))
    return cases


def heading_bin_cases(rnd: _Random) -> list[Case]:
    known = [
        ("zero", 0.0, 8, 0),
        ("just under half a bin", math.radians(22.4), 8, 0),
        ("past half a bin rounds up", math.radians(22.6), 8, 1),
        ("negative heading", -PI / 2, 8, 6),
        ("almost a full turn", math.radians(350.0), 8, 0),
        ("twelve bins", PI, 12, 6),
    ]
    cases = [_case(n, {"heading": h, "bins": b}, {"bin": k}) for n, h, b, k in known]
    for i in range(N_RANDOM):
        h = float(rnd.rng.uniform(-10.0, 10.0))
        cases.append(
            _case(
                f"random {i}", {"heading": h, "bins": 8}, {"bin": fr.heading_bin(h, 8)}
            )
        )
    return cases


def tilt_cases(rnd: _Random) -> list[Case]:
    known = [
        ("pure yaw", ROT_Y_90, 0.0),
        ("pitch", _m(fr.rot_x(0.1)), 0.1),
        ("roll", _m(fr.rot_z(-0.2)), 0.2),
        ("yaw and small pitch", _m(fr.rot_y(1.0) @ fr.rot_x(0.05)), 0.05),
        ("upside down", _m(fr.F3), PI),
    ]
    cases = [_case(n, {"r": r}, {"tilt": e}) for n, r, e in known]
    for i in range(N_RANDOM):
        r = rnd.rotation()
        cases.append(_case(f"random {i}", {"r": _m(r)}, {"tilt": fr.tilt(r)}))
    return cases


def pose4_from_matrix_cases(rnd: _Random) -> list[Case]:
    known = [
        ("identity", I4, [0.0, 0.0, 0.0, 0.0]),
        ("yaw and shift", _t(ROT_Y_30, [4.0, -1.0, 2.5]), [4.0, -1.0, 2.5, PI / 6]),
        (
            "tilt is dropped",
            _m(fr.se3(fr.rot_y(-1.0) @ fr.rot_x(0.02), [1.0, 2.0, 3.0])),
            [1.0, 2.0, 3.0, -1.0],
        ),
    ]
    cases = [_case(n, {"t": t}, {"x": e}) for n, t, e in known]
    for i in range(N_RANDOM):
        t = fr.compose(
            fr.pose4_to_matrix(rnd.pose4()), fr.se3(fr.rot_x(0.01), [0, 0, 0])
        )
        cases.append(
            _case(f"random {i}", {"t": _m(t)}, {"x": _m(fr.pose4_from_matrix(t))})
        )
    return cases


def pose4_to_matrix_cases(rnd: _Random) -> list[Case]:
    known = [
        ("zero", [0.0, 0.0, 0.0, 0.0], I4),
        ("quarter turn and shift", [1.0, 2.0, 3.0, PI / 2], _t(ROT_Y_90, [1, 2, 3])),
    ]
    cases = [_case(n, {"x": x}, {"t": e}) for n, x, e in known]
    for i in range(N_RANDOM):
        x = rnd.pose4()
        cases.append(
            _case(f"random {i}", {"x": _m(x)}, {"t": _m(fr.pose4_to_matrix(x))})
        )
    return cases


def camera_position_yaw_cases(rnd: _Random) -> list[Case]:
    known = [
        ("upright", _t(fr.rot_y(0.7), [1.0, 1.5, 2.0]), [1.0, 1.5, 2.0], 0.7),
        (
            "portrait roll keeps the yaw",
            _t(fr.rot_y(0.7) @ fr.rot_z(PI / 2), [1.0, 1.5, 2.0]),
            [1.0, 1.5, 2.0],
            0.7,
        ),
    ]
    cases = [_case(n, {"t": t}, {"p": p, "yaw": y}) for n, t, p, y in known]
    for i in range(N_RANDOM):
        t = rnd.phone_pose()
        p, y = fr.camera_position_yaw(t)
        cases.append(_case(f"random {i}", {"t": _m(t)}, {"p": _m(p), "yaw": y}))
    return cases


def gravity_in_camera_cases(rnd: _Random) -> list[Case]:
    known = [
        ("level camera", I4, [0.0, -1.0, 0.0]),
        ("camera looking straight up", _t(fr.rot_x(PI / 2), [0, 0, 0]), [0, 0, 1.0]),
        ("yaw does not matter", _t(ROT_Y_90, [5.0, 1.0, 2.0]), [0.0, -1.0, 0.0]),
    ]
    cases = [_case(n, {"t": t}, {"g": [float(v) for v in g]}) for n, t, g in known]
    for i in range(N_RANDOM):
        t = rnd.phone_pose()
        cases.append(
            _case(f"random {i}", {"t": _m(t)}, {"g": _m(fr.gravity_in_camera(t))})
        )
    return cases


OPERATIONS: dict[str, tuple[str, Callable[[_Random], list[Case]]]] = {
    "wrap_angle": ("Wrap an angle to [-pi, pi)", wrap_angle_cases),
    "rot_y": ("Rotation about +y", rot_y_cases),
    "quat_to_rot": ("Rotation from a quaternion (x, y, z, w)", quat_to_rot_cases),
    "rot_to_quat": (
        "Quaternion (x, y, z, w) of a rotation; equal up to sign",
        rot_to_quat_cases,
    ),
    "se3_inverse": ("Inverse of a rigid transform", se3_inverse_cases),
    "compose": ("Product a * b of two transforms", compose_cases),
    "transform_point": ("Map point p by transform t", transform_point_cases),
    "gl_from_cv": ("T_{X<-C_gl} from T_{X<-C_cv}", gl_from_cv_cases),
    "alignment_from_fix": (
        "Single-fix alignment T_{M<-A} from T_{C_cv<-M} and T_{A<-C_gl}",
        alignment_cases,
    ),
    "yaw_of": ("Yaw (twist about +y) and its conditioning", yaw_cases),
    "tilt": ("Angle between R e_y and e_y", tilt_cases),
    "view_heading": ("Heading of the C_gl viewing direction", view_heading_cases),
    "heading_bin": (
        "Heading bin, centred on multiples of 2 pi / bins",
        heading_bin_cases,
    ),
    "pose4_from_matrix": (
        "4-DoF pose (tx, ty, tz, yaw) of a transform",
        pose4_from_matrix_cases,
    ),
    "pose4_to_matrix": ("Transform of a 4-DoF pose", pose4_to_matrix_cases),
    "camera_position_yaw": (
        "Camera position and yaw from T_{X<-C_gl}",
        camera_position_yaw_cases,
    ),
    "gravity_in_camera": (
        "Unit gravity in C_gl from T_{A<-C_gl}",
        gravity_in_camera_cases,
    ),
    # Appended last: each operation's random seed follows its position.
    "view_pitch": ("Elevation of the C_gl viewing direction", view_pitch_cases),
}


def build() -> dict[str, dict[str, Any]]:
    """All fixture documents, keyed by operation name."""
    docs = {}
    for i, (op, (description, make)) in enumerate(OPERATIONS.items()):
        docs[op] = {
            "format": FORMAT,
            "version": FORMAT_VERSION,
            "op": op,
            "description": description,
            "tolerance": TOLERANCE,
            "cases": make(_Random(SEED + i)),
        }
    return docs


def write(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for op, doc in build().items():
        path = out_dir / f"{op}.json"
        path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        written.append(path)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=fixtures_dir() / "frames")
    args = parser.parse_args()
    for path in write(args.out):
        print(path)


if __name__ == "__main__":
    main()
