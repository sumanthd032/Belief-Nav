package org.beliefnav.belief

import org.beliefnav.contracts.eventlog.MotionEvent
import org.beliefnav.contracts.eventlog.MotionKind
import org.beliefnav.frames.Vec3
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class MotionDetectorTest {
    private val dt = 33_333_333L

    /** Feeds a path sampled at 30 Hz: (seconds, position) segments joined linearly. */
    private fun run(
        vararg legs: Pair<Double, Vec3>,
        trackingLost: ClosedFloatingPointRange<Double>? = null,
    ): List<MotionEvent> {
        val d = MotionDetector()
        val out = ArrayList<MotionEvent>()
        var t = 0L
        var p = Vec3.ZERO
        for ((seconds, to) in legs) {
            val n = (seconds * 30).toInt()
            val from = p
            for (i in 1..n) {
                p = from + (to - from) * (i.toDouble() / n)
                t += dt
                val lost = trackingLost?.contains(t / 1e9) ?: false
                d.onPose(t, p, !lost)?.let { out += it }
            }
        }
        return out
    }

    @Test
    fun `a climb with walking is stairs, with its height`() {
        val events = run(5.0 to Vec3(3.0, 0.0, 0.0), 15.0 to Vec3(9.0, 3.5, 0.0), 5.0 to Vec3(12.0, 3.5, 0.0))
        val e = events.single()
        assertEquals(MotionKind.STAIRS, e.kind)
        assertEquals(3.5, e.dyM, 0.2)
        assertTrue(e.startTNs / 1e9 in 4.0..6.0 && e.endTNs / 1e9 in 19.0..21.5, "episode ${e.startTNs / 1e9} to ${e.endTNs / 1e9} s")
    }

    @Test
    fun `two flights with a landing are one storey of stairs`() {
        // PJ stairs (E-11-01): two flights of 1.8 m at about 0.3 m/s with a 6 s landing.
        val e =
            run(
                5.0 to Vec3(2.0, 0.0, 0.0),
                7.0 to Vec3(4.0, 1.8, 0.0),
                6.0 to Vec3(4.5, 1.8, 1.0),
                7.0 to Vec3(2.5, 3.6, 1.0),
                5.0 to Vec3(0.0, 3.6, 1.0),
            ).single()
        assertEquals(MotionKind.STAIRS, e.kind)
        assertEquals(3.6, e.dyM, 0.2)
    }

    @Test
    fun `going down is negative and a ride standing still is a lift`() {
        assertEquals(-3.5, run(3.0 to Vec3.ZERO, 15.0 to Vec3(6.0, -3.5, 0.0), 4.0 to Vec3(6.0, -3.5, 0.0)).single().dyM, 0.2)
        // A lift at about 1 m/s, with ARCore drifting sideways in the car.
        val ride = run(3.0 to Vec3.ZERO, 4.0 to Vec3(2.0, 3.6, 0.0), 5.0 to Vec3(2.0, 3.6, 0.0)).single()
        assertEquals(MotionKind.LIFT, ride.kind)
        assertEquals(3.6, ride.dyM, 0.2)
    }

    @Test
    fun `bumps give nothing, a long tracking loss abandons the climb, a short one does not`() {
        assertTrue(run(3.0 to Vec3.ZERO, 2.0 to Vec3(1.0, 0.6, 0.0), 2.0 to Vec3(2.0, 0.0, 0.0), 4.0 to Vec3(4.0, 0.0, 0.0)).isEmpty())
        assertTrue(run(3.0 to Vec3.ZERO, 15.0 to Vec3(6.0, 3.5, 0.0), 4.0 to Vec3(8.0, 3.5, 0.0), trackingLost = 8.0..12.0).isEmpty())
        val landing = run(3.0 to Vec3.ZERO, 15.0 to Vec3(6.0, 3.5, 0.0), 4.0 to Vec3(8.0, 3.5, 0.0), trackingLost = 10.0..11.5)
        assertEquals(3.5, landing.single().dyM, 0.2)
    }
}
