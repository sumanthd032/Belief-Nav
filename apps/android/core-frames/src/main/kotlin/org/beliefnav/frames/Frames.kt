package org.beliefnav.frames

import kotlin.math.asin
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.hypot
import kotlin.math.sin

// Frame conventions (docs/07 §1). This module and the Python package
// beliefnav_core.frames are the only places that implement frame math; both
// pass the golden fixtures in fixtures/frames.
//
// Map frame M and ARCore world A: metres, right-handed, +y up, gravity -y.
// ARCore camera C_gl (OpenGL): x right, y up, -z forward.
// OpenCV camera C_cv: x right, y down, +z forward. p_Cgl = F p_Ccv.
// Angles are radians; wrapped angles lie in [-pi, pi).
//
// Yaw is always read from a camera's C_gl orientation. A phone held upright
// has C_gl close to a pure yaw, where yaw is well defined; C_cv is a half turn
// away from that and its yaw is ill-conditioned.

/** Axis flip F = diag(1, -1, -1) between the OpenCV and OpenGL cameras. */
val F3: Mat3 = Mat3.diagonal(1.0, -1.0, -1.0)

/** F as a transform. It is its own inverse. */
val F4: Se3 = Se3(F3, Vec3.ZERO)

/** Gravity direction in M and A. */
val GRAVITY_DIR: Vec3 = Vec3(0.0, -1.0, 0.0)

/** T_{X<-C_gl} from T_{X<-C_cv}. */
fun glFromCv(xFromCamCv: Se3): Se3 = xFromCamCv * F4

/** T_{X<-C_cv} from T_{X<-C_gl}. */
fun cvFromGl(xFromCamGl: Se3): Se3 = xFromCamGl * F4

/**
 * Single-fix alignment T_{M<-A} (docs/07 §1).
 *
 * [camCvFromMap] is the PnP result T_{C_cv<-M}; [arFromCamGl] is the ARCore
 * camera pose T_{A<-C_gl} of the same frame timestamp, never the current pose.
 */
fun alignmentFromFix(
    camCvFromMap: Se3,
    arFromCamGl: Se3,
): Se3 = camCvFromMap.inverse() * F4 * arFromCamGl.inverse()

/**
 * Yaw of a rotation: the angle of its twist about +y.
 *
 * For any rotation R, `yawOf(rotY(a) * R) == wrapAngle(a + yawOf(R))`; this is
 * the property the 4-DoF filter relies on. For a pure yaw it returns the yaw.
 */
fun yawOf(r: Mat3): Double = atan2(r[0, 2] - r[2, 0], r[0, 0] + r[2, 2])

/** How well defined the yaw of [r] is: qw^2 + qy^2, from 0 (undefined) to 1. */
fun yawConditioning(r: Mat3): Double = 0.5 * hypot(r[0, 2] - r[2, 0], r[0, 0] + r[2, 2])

/**
 * Heading of a C_gl camera's viewing direction (its -z axis), in the yaw
 * convention: heading 0 looks down -z. Unlike [yawOf] it does not move when a
 * portrait phone pitches, so it is the angle for visibility and heading bins.
 */
fun viewHeading(r: Mat3): Double = atan2(r[0, 2], r[2, 2])

/**
 * Elevation of the C_gl viewing direction (its -z axis) above the horizontal,
 * radians: 0 is level, positive looks up (the quality gate of docs/06 6.2).
 */
fun viewPitch(r: Mat3): Double = asin((-r[1, 2]).coerceIn(-1.0, 1.0))

/** Unit horizontal viewing direction for a heading (C_gl looks down -z). */
fun viewDirection(heading: Double): Vec3 = Vec3(-sin(heading), 0.0, -cos(heading))

/** Bin b covers headings within half a bin of b * 2 pi / bins. */
fun headingBin(
    heading: Double,
    bins: Int,
): Int {
    val width = TWO_PI / bins
    return floor(heading.mod(TWO_PI) / width + 0.5).toInt() % bins
}

/** Angle between `R e_y` and `e_y`: the gravity-consistency measure (docs/07 §2.4). */
fun tilt(r: Mat3): Double = atan2(hypot(r[0, 1], r[2, 1]), r[1, 1])

data class PositionYaw(
    val position: Vec3,
    val yaw: Double,
)

/** Camera position and yaw in X from the camera pose T_{X<-C_gl}. */
fun cameraPositionYaw(xFromCamGl: Se3): PositionYaw = PositionYaw(xFromCamGl.translation, yawOf(xFromCamGl.rotation))

/** Unit gravity direction in the C_gl camera frame, from T_{A<-C_gl}. */
fun gravityInCamera(arFromCamGl: Se3): Vec3 = arFromCamGl.rotation.transpose() * GRAVITY_DIR
