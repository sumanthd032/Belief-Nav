package org.beliefnav.capture

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class SummaryBuilderTest {
    private val frameNs = 33_333_333L

    @Test
    fun dropsLossesAndRates() {
        val s = SummaryBuilder(CaptureSettings(), startFloor = 5)
        var t = 0L
        for (i in 0 until 100) {
            // Frame 50 comes two frames late; frames 10 to 14 are not tracked, as are 0 to 2 (start-up).
            t += if (i == 50) 3 * frameNs else frameNs
            s.frame(t, tracking = i > 2 && i !in 10..14)
        }
        for (k in 0 until 201) s.imu('G', k * 5_000_000L)
        s.annotation(6)
        s.annotation(null)
        val out = s.build("x", bytes = 1234)
        assertEquals(100, out.frames)
        assertEquals(1, out.droppedFrames)
        assertEquals(100.0, out.maxGapMs, 1e-6)
        assertTrue(out.monotonic)
        // Start-up does not count as a loss; frames 10 to 14 do.
        assertEquals(1, out.trackingLosses)
        assertEquals(5 * frameNs / 1e9, out.longestLossS, 1e-9)
        assertEquals(0.92, out.trackingShare, 1e-12)
        assertEquals(200.0, out.imuRates.gyroHz, 1e-9)
        assertEquals(0.0, out.imuRates.magHz)
        assertEquals(listOf(5, 6), out.floors)
        assertEquals(2, out.annotations)
    }

    @Test
    fun aRepeatedOrBackwardTimestampBreaksMonotonicity() {
        val s = SummaryBuilder(CaptureSettings(), startFloor = 0)
        s.frame(100, true)
        s.frame(100, true)
        assertFalse(s.build("x", 0).monotonic)
    }
}
