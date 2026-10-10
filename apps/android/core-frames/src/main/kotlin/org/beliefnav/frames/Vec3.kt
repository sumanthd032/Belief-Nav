package org.beliefnav.frames

import kotlin.math.sqrt

/** A point in metres or a direction. */
data class Vec3(
    val x: Double,
    val y: Double,
    val z: Double,
) {
    operator fun plus(o: Vec3) = Vec3(x + o.x, y + o.y, z + o.z)

    operator fun minus(o: Vec3) = Vec3(x - o.x, y - o.y, z - o.z)

    operator fun unaryMinus() = Vec3(-x, -y, -z)

    operator fun times(s: Double) = Vec3(x * s, y * s, z * s)

    infix fun dot(o: Vec3): Double = x * o.x + y * o.y + z * o.z

    fun norm(): Double = sqrt(this dot this)

    operator fun get(i: Int): Double =
        when (i) {
            0 -> x
            1 -> y
            2 -> z
            else -> throw IndexOutOfBoundsException("Vec3 index $i")
        }

    fun toList(): List<Double> = listOf(x, y, z)

    companion object {
        val ZERO = Vec3(0.0, 0.0, 0.0)
        val UNIT_Y = Vec3(0.0, 1.0, 0.0)

        fun of(values: List<Double>): Vec3 {
            require(values.size == 3) { "Vec3 needs 3 values, got ${values.size}" }
            return Vec3(values[0], values[1], values[2])
        }
    }
}
