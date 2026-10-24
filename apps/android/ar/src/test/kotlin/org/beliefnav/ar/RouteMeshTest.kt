package org.beliefnav.ar

import org.beliefnav.frames.Vec3
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import kotlin.math.hypot
import kotlin.math.sqrt

class RouteMeshTest {
    private val n = RouteMesh.FLOATS_PER_VERTEX

    private fun vertex(
        m: FloatArray,
        i: Int,
    ) = Vec3(m[i * n].toDouble(), m[i * n + 1].toDouble(), m[i * n + 2].toDouble())

    @Test
    fun `a straight ribbon is the path widened on both sides, with the distance along it`() {
        val m = RouteMesh.ribbon(listOf(Vec3(0.0, 0.05, 0.0), Vec3(0.0, 0.05, -4.0)), 0.4)
        assertEquals(4 * n, m.size)
        // Walking along -z, the two sides sit 0.2 m to either side, on the path's height.
        assertEquals(0.4, hypot(vertex(m, 0).x - vertex(m, 1).x, vertex(m, 0).z - vertex(m, 1).z), 1e-6)
        assertEquals(0.05, vertex(m, 2).y, 1e-6)
        assertEquals(0f, m[3])
        assertEquals(4f, m[2 * n + 3])
        assertEquals(1f, m[4])
        assertEquals(-1f, m[n + 4])
    }

    @Test
    fun `a right-angle join is mitred so the ribbon keeps its width`() {
        val m = RouteMesh.ribbon(listOf(Vec3(0.0, 0.0, 0.0), Vec3(0.0, 0.0, -3.0), Vec3(2.0, 0.0, -3.0)), 0.4)
        assertEquals(6 * n, m.size)
        val a = vertex(m, 2)
        val b = vertex(m, 3)
        // At 90 degrees the mitre is the half width times sqrt(2) on each side.
        assertEquals(0.4 * sqrt(2.0), hypot(a.x - b.x, a.z - b.z), 1e-6)
        assertEquals(5f, m[5 * n + 3])
    }

    @Test
    fun `repeated points are skipped and a single point gives no mesh`() {
        assertEquals(0, RouteMesh.ribbon(listOf(Vec3.ZERO, Vec3.ZERO), 0.35).size)
        assertEquals(4 * n, RouteMesh.ribbon(listOf(Vec3.ZERO, Vec3.ZERO, Vec3(1.0, 0.0, 0.0)), 0.35).size)
    }

    @Test
    fun `the turn arrow stands upright facing the walker and points to the turn`() {
        // Walking along -z: the walker's right is +x.
        val mark = TurnMark(Vec3(0.0, 1.0, -5.0), Vec3(0.0, 0.0, -1.0), left = false, heightM = 0.6, distanceM = 5, labelAt = Vec3.ZERO)
        val right = RouteMesh.arrow(mark)
        val left = RouteMesh.arrow(mark.copy(left = true))
        val count = right.size / n
        val xs = (0 until count).map { vertex(right, it).x }
        val ys = (0 until count).map { vertex(right, it).y }
        // Every vertex lies in the plane z = -5, the arrow is 0.6 m tall and its tip is on the right.
        assertTrue((0 until count).all { vertex(right, it).z == -5.0 })
        assertEquals(0.6, ys.max() - ys.min(), 1e-6)
        assertEquals(0.3, xs.max(), 1e-6)
        assertEquals(-0.3, (0 until count).minOf { vertex(left, it).x }, 1e-6)
    }
}
