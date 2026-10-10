package org.beliefnav.frames

/** An immutable 3x3 matrix stored row by row. */
class Mat3 private constructor(
    private val a: DoubleArray,
) {
    operator fun get(
        row: Int,
        col: Int,
    ): Double = a[3 * row + col]

    operator fun times(o: Mat3): Mat3 {
        val out = DoubleArray(SIZE)
        for (r in 0..2) {
            for (c in 0..2) {
                out[3 * r + c] = this[r, 0] * o[0, c] + this[r, 1] * o[1, c] + this[r, 2] * o[2, c]
            }
        }
        return Mat3(out)
    }

    operator fun times(v: Vec3): Vec3 =
        Vec3(
            a[0] * v.x + a[1] * v.y + a[2] * v.z,
            a[3] * v.x + a[4] * v.y + a[5] * v.z,
            a[6] * v.x + a[7] * v.y + a[8] * v.z,
        )

    fun transpose(): Mat3 = Mat3(doubleArrayOf(a[0], a[3], a[6], a[1], a[4], a[7], a[2], a[5], a[8]))

    fun column(c: Int): Vec3 = Vec3(this[0, c], this[1, c], this[2, c])

    fun toRowMajor(): DoubleArray = a.copyOf()

    override fun equals(other: Any?): Boolean = other is Mat3 && a.contentEquals(other.a)

    override fun hashCode(): Int = a.contentHashCode()

    override fun toString(): String = "Mat3(${a.joinToString()})"

    companion object {
        private const val SIZE = 9

        val IDENTITY = diagonal(1.0, 1.0, 1.0)

        fun diagonal(
            d0: Double,
            d1: Double,
            d2: Double,
        ): Mat3 = Mat3(doubleArrayOf(d0, 0.0, 0.0, 0.0, d1, 0.0, 0.0, 0.0, d2))

        fun fromRowMajor(values: DoubleArray): Mat3 {
            require(values.size == SIZE) { "Mat3 needs $SIZE values, got ${values.size}" }
            return Mat3(values.copyOf())
        }

        fun fromRows(rows: List<List<Double>>): Mat3 {
            require(rows.size == 3 && rows.all { it.size == 3 }) { "Mat3 needs 3 rows of 3" }
            return Mat3(rows.flatten().toDoubleArray())
        }
    }
}
