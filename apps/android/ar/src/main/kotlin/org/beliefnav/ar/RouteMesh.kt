package org.beliefnav.ar

import org.beliefnav.frames.Vec3
import kotlin.math.hypot

/**
 * Triangle meshes of the AR route, as interleaved floats per vertex:
 * x, y, z, then the distance along the path and the side across it (-1 to 1)
 * that the shader turns into the edge, the arrows and the fade. Pure geometry,
 * so it is tested on the JVM.
 */
object RouteMesh {
    const val FLOATS_PER_VERTEX = 5

    /**
     * A flat ribbon of [widthM] along [path] as a triangle strip: two vertices
     * per point, offset sideways at mitred joins. Points closer than a
     * millimetre to the previous one are skipped; fewer than two points give
     * no mesh.
     */
    fun ribbon(
        path: List<Vec3>,
        widthM: Double,
    ): FloatArray {
        val pts = ArrayList<Vec3>()
        for (p in path) if (pts.isEmpty() || hypot(p.x - pts.last().x, p.z - pts.last().z) > MIN_STEP_M) pts += p
        if (pts.size < 2) return FloatArray(0)
        val half = widthM / 2
        val out = FloatArray(pts.size * 2 * FLOATS_PER_VERTEX)
        var along = 0.0
        for (i in pts.indices) {
            if (i > 0) along += hypot(pts[i].x - pts[i - 1].x, pts[i].z - pts[i - 1].z)
            val nIn = if (i > 0) side(pts[i - 1], pts[i]) else null
            val nOut = if (i < pts.size - 1) side(pts[i], pts[i + 1]) else null
            val offset =
                when {
                    nIn == null -> {
                        nOut!! * half
                    }

                    nOut == null -> {
                        nIn * half
                    }

                    else -> {
                        val m = (nIn + nOut).let { if (it.norm() < MIN_STEP_M) nOut else it * (1.0 / it.norm()) }
                        // A mitre stretches by 1 / cos(half the bend), capped for hairpins.
                        val stretch = 1.0 / (m dot nOut).coerceAtLeast(1.0 / MAX_MITRE)
                        m * (half * stretch)
                    }
                }
            put(out, 2 * i, pts[i] + offset, along, 1.0)
            put(out, 2 * i + 1, pts[i] - offset, along, -1.0)
        }
        return out
    }

    /**
     * An upright arrow in the plane facing the person walking along
     * [TurnMark.incoming], pointing to the turn's side, as triangles. [scale]
     * above 1 makes the outline drawn behind it.
     */
    fun arrow(
        mark: TurnMark,
        scale: Double = 1.0,
    ): FloatArray {
        val f = Vec3(mark.incoming.x, 0.0, mark.incoming.z).let { it * (1.0 / it.norm().coerceAtLeast(MIN_STEP_M)) }
        // To the right of someone facing f, with +y up.
        val right = Vec3(-f.z, 0.0, f.x)
        val up = Vec3(0.0, 1.0, 0.0)
        val s = if (mark.left) -1.0 else 1.0
        val h = mark.heightM * scale
        val out = FloatArray(ARROW_SHAPE.size / 2 * FLOATS_PER_VERTEX)
        for (k in 0 until ARROW_SHAPE.size / 2) {
            val u = ARROW_SHAPE[2 * k] * s * h
            val v = ARROW_SHAPE[2 * k + 1] * h
            put(out, k, mark.at + right * u + up * v, 0.0, 0.0)
        }
        return out
    }

    /** Unit horizontal normal of the segment a to b. */
    private fun side(
        a: Vec3,
        b: Vec3,
    ): Vec3 {
        val dx = b.x - a.x
        val dz = b.z - a.z
        val n = hypot(dx, dz)
        return Vec3(-dz / n, 0.0, dx / n)
    }

    private fun put(
        out: FloatArray,
        vertex: Int,
        p: Vec3,
        along: Double,
        across: Double,
    ) {
        val o = vertex * FLOATS_PER_VERTEX
        out[o] = p.x.toFloat()
        out[o + 1] = p.y.toFloat()
        out[o + 2] = p.z.toFloat()
        out[o + 3] = along.toFloat()
        out[o + 4] = across.toFloat()
    }

    private const val MIN_STEP_M = 1e-3
    private const val MAX_MITRE = 2.0

    // A right-pointing arrow one unit tall around its centre (u to the right,
    // v up): a shaft of two triangles, then the head.
    private val ARROW_SHAPE =
        doubleArrayOf(
            -0.5,
            -0.14,
            0.05,
            -0.14,
            0.05,
            0.14,
            -0.5,
            -0.14,
            0.05,
            0.14,
            -0.5,
            0.14,
            0.05,
            0.5,
            0.05,
            -0.5,
            0.5,
            0.0,
        )
}
