package org.beliefnav.frames

import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.sin
import kotlin.math.sqrt

const val TWO_PI: Double = 2.0 * PI

/** Wrap an angle (radians) to [-pi, pi). */
fun wrapAngle(a: Double): Double = a - TWO_PI * floor((a + PI) / TWO_PI)

fun rotX(a: Double): Mat3 {
    val c = cos(a)
    val s = sin(a)
    return Mat3.fromRowMajor(doubleArrayOf(1.0, 0.0, 0.0, 0.0, c, -s, 0.0, s, c))
}

/** Rotation by [a] about +y (counter-clockwise seen from above). */
fun rotY(a: Double): Mat3 {
    val c = cos(a)
    val s = sin(a)
    return Mat3.fromRowMajor(doubleArrayOf(c, 0.0, s, 0.0, 1.0, 0.0, -s, 0.0, c))
}

fun rotZ(a: Double): Mat3 {
    val c = cos(a)
    val s = sin(a)
    return Mat3.fromRowMajor(doubleArrayOf(c, -s, 0.0, s, c, 0.0, 0.0, 0.0, 1.0))
}

/** A rotation quaternion in ARCore order (x, y, z, w). */
data class Quaternion(
    val x: Double,
    val y: Double,
    val z: Double,
    val w: Double,
) {
    fun norm(): Double = sqrt(x * x + y * y + z * z + w * w)

    fun normalized(): Quaternion {
        val n = norm()
        return Quaternion(x / n, y / n, z / n, w / n)
    }

    operator fun unaryMinus() = Quaternion(-x, -y, -z, -w)
}

// Matrix literals keep one matrix row per line.

/** Rotation matrix of [q], normalised first. */
@Suppress("ktlint:standard:argument-list-wrapping")
fun rotationFromQuaternion(q: Quaternion): Mat3 {
    val (x, y, z, w) = q.normalized()
    return Mat3.fromRowMajor(
        doubleArrayOf(
            1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
            2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
            2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y),
        ),
    )
}

/** Quaternion of [m] with `w >= 0`, using the largest diagonal term as pivot. */
fun quaternionFromRotation(m: Mat3): Quaternion {
    val trace = m[0, 0] + m[1, 1] + m[2, 2]
    val raw =
        if (trace > 0.0) {
            val s = 2.0 * sqrt(1.0 + trace)
            Quaternion((m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, 0.25 * s)
        } else if (m[0, 0] > m[1, 1] && m[0, 0] > m[2, 2]) {
            val s = 2.0 * sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2])
            Quaternion(0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s)
        } else if (m[1, 1] > m[2, 2]) {
            val s = 2.0 * sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2])
            Quaternion((m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s)
        } else {
            val s = 2.0 * sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1])
            Quaternion((m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s, (m[1, 0] - m[0, 1]) / s)
        }
    val q = raw.normalized()
    return if (q.w < 0.0) -q else q
}
