package org.beliefnav.decision

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class PromptTrackerTest {
    private val t0 = 5_000_000_000L
    private val ms = 1_000_000L

    private fun rad(deg: Double) = Math.toRadians(deg)

    @Test
    fun `turning to the target ticks once, holds, captures and ends`() {
        // Target 90 degrees to the left of a camera looking along heading 0.
        val p = PromptTracker(rad(90.0), t0)
        assertNull(p.update(t0, 0.0, true))
        assertEquals(90.0, Math.toDegrees(p.residual), 1e-9)
        assertEquals(0.0, p.progress, 1e-9)
        assertNull(p.update(t0 + 100 * ms, rad(50.0), true))
        // 50 of the 75 degrees to the edge of the tolerance.
        assertEquals(50.0 / 75.0, p.progress, 1e-9)
        assertEquals(PromptPhase.HOLD, p.update(t0 + 200 * ms, rad(80.0), true))
        assertEquals(1.0, p.progress, 1e-9)
        // Jitter between the tolerance (15) and the release (20) neither leaves nor ticks again.
        assertNull(p.update(t0 + 300 * ms, rad(72.0), true))
        assertNull(p.update(t0 + 400 * ms, rad(85.0), true))
        assertEquals(PromptPhase.CAPTURE, p.update(t0 + 500 * ms, rad(88.0), true))
        assertNull(p.update(t0 + 600 * ms, rad(88.0), true))
        assertEquals(PromptPhase.DONE, p.captured(t0 + 700 * ms))
        assertEquals(t0 + 700 * ms, p.endNs)
        assertFalse(p.active)
        assertNull(p.update(t0 + 800 * ms, rad(0.0), true))
    }

    @Test
    fun `turning away past the release starts over, and lost tracking never aligns`() {
        val p = PromptTracker(rad(-45.0), t0)
        assertNull(p.update(t0, rad(-40.0), false))
        assertEquals(PromptPhase.HOLD, p.update(t0 + 100 * ms, rad(-40.0), true))
        assertEquals(PromptPhase.TURN, p.update(t0 + 200 * ms, rad(-10.0), true))
        assertEquals(PromptPhase.HOLD, p.update(t0 + 300 * ms, rad(-50.0), true))
        assertEquals(PromptPhase.TURN, p.update(t0 + 400 * ms, rad(-50.0), false))
        assertEquals(PromptPhase.HOLD, p.update(t0 + 500 * ms, rad(-50.0), true))
        assertEquals(PromptPhase.CAPTURE, p.update(t0 + 800 * ms, rad(-50.0), true))
    }

    @Test
    fun `a prompt nobody follows times out, and a capture that never completes ends`() {
        val p = PromptTracker(rad(180.0), t0)
        assertNull(p.update(t0, 0.0, true))
        assertNull(p.update(t0 + 9_900 * ms, 0.0, true))
        assertEquals(PromptPhase.TIMED_OUT, p.update(t0 + 10_000 * ms, 0.0, true))
        assertEquals(t0 + 10_000 * ms, p.endNs)

        val q = PromptTracker(0.0, t0)
        assertEquals(PromptPhase.HOLD, q.update(t0, 0.0, true))
        assertEquals(PromptPhase.CAPTURE, q.update(t0 + 300 * ms, 0.0, true))
        assertNull(q.update(t0 + 2_200 * ms, 0.0, true))
        assertEquals(PromptPhase.DONE, q.update(t0 + 2_300 * ms, 0.0, true))
    }
}
