package org.beliefnav.frames

import kotlin.math.abs

/**
 * A rigid transform T_{X<-Y}: it maps points in Y into X as
 * `p_X = rotation * p_Y + translation`.
 *
 * Name values after what they map, for example `mapFromAr` for T_{M<-A}.
 */
data class Se3(
    val rotation: Mat3,
    val translation: Vec3,
) {
    /** Composition: `(xFromY * yFromZ)` is T_{X<-Z}. */
    operator fun times(o: Se3): Se3 = Se3(rotation * o.rotation, rotation * o.translation + translation)

    fun inverse(): Se3 {
        val rt = rotation.transpose()
        return Se3(rt, -(rt * translation))
    }

    fun transformPoint(p: Vec3): Vec3 = rotation * p + translation

    // Matrix literals keep one matrix row per line.

    /** The 4x4 matrix row by row (the API's `f64[16]` layout). */
    @Suppress("ktlint:standard:argument-list-wrapping")
    fun toRowMajor(): DoubleArray {
        val r = rotation
        val t = translation
        return doubleArrayOf(
            r[0, 0], r[0, 1], r[0, 2], t.x,
            r[1, 0], r[1, 1], r[1, 2], t.y,
            r[2, 0], r[2, 1], r[2, 2], t.z,
            0.0, 0.0, 0.0, 1.0,
        )
    }

    companion object {
        private const val SIZE = 16

        // Largest accepted deviation of the bottom row from (0, 0, 0, 1).
        private const val BOTTOM_ROW_TOLERANCE = 1e-9

        val IDENTITY = Se3(Mat3.IDENTITY, Vec3.ZERO)

        // Matrix literals keep one matrix row per line.
        @Suppress("ktlint:standard:argument-list-wrapping")
        fun fromRowMajor(values: DoubleArray): Se3 {
            require(values.size == SIZE) { "a 4x4 transform needs $SIZE values, got ${values.size}" }
            val bottom = doubleArrayOf(0.0, 0.0, 0.0, 1.0)
            for (i in 0..3) {
                require(abs(values[12 + i] - bottom[i]) <= BOTTOM_ROW_TOLERANCE) {
                    "the bottom row of a rigid transform must be 0 0 0 1"
                }
            }
            val r =
                Mat3.fromRowMajor(
                    doubleArrayOf(
                        values[0], values[1], values[2],
                        values[4], values[5], values[6],
                        values[8], values[9], values[10],
                    ),
                )
            return Se3(r, Vec3(values[3], values[7], values[11]))
        }

        fun fromRows(rows: List<List<Double>>): Se3 {
            require(rows.size == 4 && rows.all { it.size == 4 }) { "a 4x4 transform needs 4 rows of 4" }
            return fromRowMajor(rows.flatten().toDoubleArray())
        }
    }
}

/** Product of transforms, left to right: `compose(aFromB, bFromC)` is T_{A<-C}. */
fun compose(vararg transforms: Se3): Se3 = transforms.fold(Se3.IDENTITY) { acc, t -> acc * t }
