"""Frame math for BeliefNav (docs/07 §1). The only Python implementation.

Conventions:
- Map frame M and ARCore world frame A: metres, right-handed, +y up, gravity
  along minus y.
- ARCore camera C_gl (OpenGL): x right, y up, minus z forward.
- OpenCV camera C_cv: x right, y down, +z forward. ``p_Cgl = F p_Ccv`` with
  ``F = diag(1, -1, -1)``.
- ``T_X_Y`` is the 4x4 matrix of ``T_{X<-Y}``: it maps points in Y into X.
- A 4-DoF pose ``x = (tx, ty, tz, yaw)`` is the transform with rotation
  ``R_y(yaw)`` and translation ``t``.
- Angles are radians. Wrapped angles lie in [-pi, pi).

Yaw is always read from a camera's C_gl orientation. A phone held upright has
C_gl close to a pure yaw, where yaw is well defined; C_cv is a half turn away
from that and its yaw is ill-conditioned.

The Kotlin module ``core-frames`` implements the same functions and passes the
same golden fixtures (``fixtures/frames``).
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import ArrayLike, NDArray

Mat = NDArray[np.float64]

TWO_PI = 2.0 * math.pi

# Axis flip between the OpenCV and OpenGL camera conventions. F is its own
# inverse, so it converts in both directions.
F3: Mat = np.diag([1.0, -1.0, -1.0])
F4: Mat = np.diag([1.0, -1.0, -1.0, 1.0])

E_Y: Mat = np.array([0.0, 1.0, 0.0])
GRAVITY_DIR: Mat = -E_Y


def wrap_angle(a: float) -> float:
    """Wrap an angle to [-pi, pi)."""
    return a - TWO_PI * math.floor((a + math.pi) / TWO_PI)


def rot_x(a: float) -> Mat:
    c, s = math.cos(a), math.sin(a)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])


def rot_y(a: float) -> Mat:
    """Rotation by ``a`` about +y (counter-clockwise seen from above)."""
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])


def rot_z(a: float) -> Mat:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def rotation_from_quaternion(q: ArrayLike) -> Mat:
    """Rotation matrix of a quaternion ``(x, y, z, w)`` (ARCore order).

    The quaternion is normalised first.
    """
    x, y, z, w = np.asarray(q, dtype=np.float64) / np.linalg.norm(q)
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


def quaternion_from_rotation(r: ArrayLike) -> Mat:
    """Quaternion ``(x, y, z, w)`` of a rotation matrix, with ``w >= 0``.

    Uses the largest diagonal term as pivot (Shepperd's method) for stability.
    """
    m = np.asarray(r, dtype=np.float64)
    trace = m[0, 0] + m[1, 1] + m[2, 2]
    if trace > 0.0:
        s = 2.0 * math.sqrt(1.0 + trace)
        w = 0.25 * s
        x = (m[2, 1] - m[1, 2]) / s
        y = (m[0, 2] - m[2, 0]) / s
        z = (m[1, 0] - m[0, 1]) / s
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = 2.0 * math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2])
        w = (m[2, 1] - m[1, 2]) / s
        x = 0.25 * s
        y = (m[0, 1] + m[1, 0]) / s
        z = (m[0, 2] + m[2, 0]) / s
    elif m[1, 1] > m[2, 2]:
        s = 2.0 * math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2])
        w = (m[0, 2] - m[2, 0]) / s
        x = (m[0, 1] + m[1, 0]) / s
        y = 0.25 * s
        z = (m[1, 2] + m[2, 1]) / s
    else:
        s = 2.0 * math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1])
        w = (m[1, 0] - m[0, 1]) / s
        x = (m[0, 2] + m[2, 0]) / s
        y = (m[1, 2] + m[2, 1]) / s
        z = 0.25 * s
    q = np.array([x, y, z, w])
    q /= np.linalg.norm(q)
    return -q if q[3] < 0.0 else q


def se3(r: ArrayLike, t: ArrayLike) -> Mat:
    """Build a 4x4 rigid transform from a rotation and a translation."""
    out = np.eye(4)
    out[:3, :3] = np.asarray(r, dtype=np.float64)
    out[:3, 3] = np.asarray(t, dtype=np.float64)
    return out


def se3_inverse(t_xy: ArrayLike) -> Mat:
    """Inverse of a rigid transform: ``T_{Y<-X}`` from ``T_{X<-Y}``."""
    m = np.asarray(t_xy, dtype=np.float64)
    r_t = m[:3, :3].T
    return se3(r_t, -r_t @ m[:3, 3])


def compose(*transforms: ArrayLike) -> Mat:
    """Product of transforms, left to right: ``compose(T_A_B, T_B_C) = T_A_C``."""
    out = np.eye(4)
    for t in transforms:
        out = out @ np.asarray(t, dtype=np.float64)
    return out


def transform_point(t_xy: ArrayLike, p_y: ArrayLike) -> Mat:
    """Map a point from Y into X."""
    m = np.asarray(t_xy, dtype=np.float64)
    return m[:3, :3] @ np.asarray(p_y, dtype=np.float64) + m[:3, 3]


def gl_from_cv(t_x_ccv: ArrayLike) -> Mat:
    """``T_{X<-C_gl}`` from ``T_{X<-C_cv}`` (and back: F is its own inverse)."""
    return np.asarray(t_x_ccv, dtype=np.float64) @ F4


def cv_from_gl(t_x_cgl: ArrayLike) -> Mat:
    """``T_{X<-C_cv}`` from ``T_{X<-C_gl}``."""
    return np.asarray(t_x_cgl, dtype=np.float64) @ F4


def alignment_from_fix(t_ccv_m: ArrayLike, t_a_cgl: ArrayLike) -> Mat:
    """Single-fix alignment ``T_{M<-A}`` (docs/07 §1).

    ``t_ccv_m`` is the PnP result ``T_{C_cv<-M}``; ``t_a_cgl`` is the ARCore
    camera pose ``T_{A<-C_gl}`` of the same frame timestamp.
    """
    return compose(se3_inverse(t_ccv_m), F4, se3_inverse(t_a_cgl))


def yaw_of(r: ArrayLike) -> float:
    """Yaw of a rotation: the angle of its twist about +y.

    For any rotation R, ``yaw_of(rot_y(a) @ R) == wrap_angle(a + yaw_of(R))``.
    For a pure yaw it returns the yaw itself.
    """
    m = np.asarray(r, dtype=np.float64)
    return math.atan2(m[0, 2] - m[2, 0], m[0, 0] + m[2, 2])


def yaw_conditioning(r: ArrayLike) -> float:
    """How well defined the yaw of R is, from 0 (undefined) to 1 (pure yaw).

    Equals ``qw**2 + qy**2`` of R's unit quaternion. It is zero for a half turn
    about a horizontal axis.
    """
    m = np.asarray(r, dtype=np.float64)
    return 0.5 * math.hypot(m[0, 2] - m[2, 0], m[0, 0] + m[2, 2])


def view_heading(r: ArrayLike) -> float:
    """Heading of a C_gl camera's viewing direction (its -z axis) in X.

    Uses the same angle convention as yaw: heading 0 looks down -z, and
    ``view_direction(view_heading(R))`` is the horizontal part of the view.
    Unlike ``yaw_of``, this does not move when a portrait phone pitches, so it
    is the angle for visibility and heading bins.
    """
    m = np.asarray(r, dtype=np.float64)
    return math.atan2(m[0, 2], m[2, 2])


def view_pitch(r: ArrayLike) -> float:
    """Elevation of a C_gl camera's viewing direction (its -z axis) above the
    horizontal, in radians: 0 is level and positive looks up.

    The frame quality gate keeps query images within 35 degrees of level
    (docs/06 6.2).
    """
    m = np.asarray(r, dtype=np.float64)
    return math.asin(max(-1.0, min(1.0, -m[1, 2])))


def view_direction(heading: float) -> Mat:
    """Unit horizontal viewing direction for a heading (C_gl looks down -z)."""
    return np.array([-math.sin(heading), 0.0, -math.cos(heading)])


def heading_bin(heading: float, bins: int) -> int:
    """Bin b covers headings within half a bin of b * 2 pi / bins."""
    width = TWO_PI / bins
    return math.floor((heading % TWO_PI) / width + 0.5) % bins


def tilt(r: ArrayLike) -> float:
    """Angle between ``R e_y`` and ``e_y``: zero for a gravity-preserving R.

    This is the gravity-consistency measure of docs/07 §2.4.
    """
    m = np.asarray(r, dtype=np.float64)
    return math.atan2(math.hypot(m[0, 1], m[2, 1]), m[1, 1])


def pose4_from_matrix(t_xy: ArrayLike) -> Mat:
    """4-DoF part ``(tx, ty, tz, yaw)`` of a transform; any tilt is dropped."""
    m = np.asarray(t_xy, dtype=np.float64)
    return np.array([m[0, 3], m[1, 3], m[2, 3], yaw_of(m[:3, :3])])


def pose4_to_matrix(x: ArrayLike) -> Mat:
    """Transform of a 4-DoF pose ``(tx, ty, tz, yaw)``."""
    tx, ty, tz, yaw = np.asarray(x, dtype=np.float64)
    return se3(rot_y(yaw), [tx, ty, tz])


def camera_position_yaw(t_x_cgl: ArrayLike) -> tuple[Mat, float]:
    """Camera position and yaw in X from the camera pose ``T_{X<-C_gl}``."""
    m = np.asarray(t_x_cgl, dtype=np.float64)
    return m[:3, 3].copy(), yaw_of(m[:3, :3])


def gravity_in_camera(t_a_cgl: ArrayLike) -> Mat:
    """Unit gravity direction expressed in the C_gl camera frame."""
    m = np.asarray(t_a_cgl, dtype=np.float64)
    return m[:3, :3].T @ GRAVITY_DIR


def to_row_major(t: ArrayLike) -> list[float]:
    """Flatten a 4x4 matrix row by row (the API's ``f64[16]`` layout)."""
    return [float(v) for v in np.asarray(t, dtype=np.float64).reshape(16)]


def from_row_major(values: ArrayLike) -> Mat:
    return np.asarray(values, dtype=np.float64).reshape(4, 4)
