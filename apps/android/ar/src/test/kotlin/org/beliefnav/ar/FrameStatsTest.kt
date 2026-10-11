package org.beliefnav.ar

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test

class FrameStatsTest {
    private val frameNs = 33_333_333L

    @Test
    fun ratesTimesAndLagFromSteadyFrames() {
        val s = FrameStats(window = 100)
        for (i in 1..50) {
            val t = i * frameNs
            // update() takes 4 ms and ends 40 ms after the camera timestamp.
            s.add(t, updateNs = 4_000_000, nowNs = t + 40_000_000, bootNs = t + 45_000_000, tracking = i > 10)
        }
        val m = s.snapshot()
        assertEquals(50, m.frames)
        assertEquals(30.0, m.fpsMedian, 1e-6)
        assertEquals(30.0, s.fpsMedian(), 1e-6)
        assertEquals(4.0, m.updateMsP50, 1e-9)
        assertEquals(40.0, m.arcoreLagMsP95, 1e-9)
        assertEquals(45.0, m.bootLagMsP50, 1e-9)
        assertEquals(0.8, m.trackingShare, 1e-9)
    }

    @Test
    fun repeatedFramesAreIgnoredAndSlowFramesShowAtTheSlowEnd() {
        val s = FrameStats(window = 100)
        var t = 0L
        for (i in 1..40) {
            // Every tenth frame comes late, as after a dropped frame.
            t += if (i % 10 == 0) 2 * frameNs else frameNs
            s.add(t, 1, t, t, true)
            s.add(t, 1, t, t, true)
        }
        val m = s.snapshot()
        assertEquals(40, m.frames)
        assertEquals(30.0, m.fpsMedian, 1e-6)
        assertEquals(15.0, m.fpsP5, 1e-6)
    }

    @Test
    fun theWindowKeepsTheLatestFrames() {
        val s = FrameStats(window = 10)
        for (i in 1..30) s.add(i * frameNs, i.toLong() * 1_000_000, i * frameNs, i * frameNs, true)
        val m = s.snapshot()
        assertEquals(10, m.frames)
        // Updates 21 to 30 ms remain; the median by nearest rank is the 5th.
        assertEquals(25.0, m.updateMsP50, 1e-9)
    }

    @Test
    fun percentileByNearestRank() {
        assertNull(percentile(LongArray(0), 0.5))
        val v = longArrayOf(1, 2, 3, 4)
        assertEquals(2L, percentile(v, 0.5))
        assertEquals(4L, percentile(v, 0.95))
        assertEquals(1L, percentile(v, 0.0))
    }
}
