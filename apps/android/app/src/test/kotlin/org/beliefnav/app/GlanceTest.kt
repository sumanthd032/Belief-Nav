package org.beliefnav.app

import org.beliefnav.app.feedback.shouldSpeak
import org.beliefnav.app.guidance.Chip
import org.beliefnav.app.guidance.Glance
import org.beliefnav.app.guidance.GlanceTracker
import org.beliefnav.app.guidance.GuidanceView
import org.beliefnav.app.guidance.Instruction
import org.beliefnav.app.guidance.Turn
import org.beliefnav.app.ui.screens.glanceOf
import org.beliefnav.app.ui.screens.glanceRotation
import org.beliefnav.contracts.eventlog.GuidanceState
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

/** Glance mode: how the phone is held, and when guidance speaks (docs/06 §6.4). */
class GlanceTest {
    private val frame = 33_333_333L

    private fun GlanceTracker.run(
        from: Long,
        seconds: Double,
        tracking: Boolean,
        pitch: Double,
    ): Long {
        var t = from
        val end = from + (seconds * 1e9).toLong()
        while (t < end) {
            update(t, tracking, pitch)
            t += frame
        }
        return t
    }

    @Test
    fun `lowering, a quick dip, pocketing and raising`() {
        val g = GlanceTracker()
        var t = g.run(0, 1.0, true, 0.0)
        assertEquals(Glance.RAISED, g.state)
        // A dip of half a second does not hide the AR.
        t = g.run(t, 0.5, true, -60.0)
        assertEquals(Glance.RAISED, g.state)
        t = g.run(t, 0.5, true, 0.0)
        // Held low for more than a second.
        t = g.run(t, 1.2, true, -60.0)
        assertEquals(Glance.LOWERED, g.state)
        // Between the limits the state holds.
        t = g.run(t, 2.0, true, -40.0)
        assertEquals(Glance.LOWERED, g.state)
        // Pocketed: tracking lost for more than 2 s.
        t = g.run(t, 1.0, false, 0.0)
        assertEquals(Glance.LOWERED, g.state)
        t = g.run(t, 1.5, false, 0.0)
        assertEquals(Glance.AWAY, g.state)
        // Raised again: shows after 0.3 s.
        t = g.run(t, 0.2, true, 0.0)
        assertEquals(Glance.AWAY, g.state)
        g.run(t, 0.2, true, 0.0)
        assertEquals(Glance.RAISED, g.state)
    }

    private fun turnIn(
        m: Int,
        turn: Turn = Turn.RIGHT,
    ) = GuidanceView(GuidanceState.COMMITTED, Chip.Committed(5), Instruction.TurnIn(turn, m))

    @Test
    fun `guidance speaks on news, near the turn and every 10 m, not every metre`() {
        assertTrue(shouldSpeak(null, turnIn(30)))
        assertFalse(shouldSpeak(turnIn(30), turnIn(29)))
        assertFalse(shouldSpeak(turnIn(30), turnIn(21)))
        assertTrue(shouldSpeak(turnIn(30), turnIn(20)))
        // The turn comes within 5 m, then the turn itself.
        assertTrue(shouldSpeak(turnIn(8), turnIn(5)))
        assertFalse(shouldSpeak(turnIn(5), turnIn(4)))
        assertTrue(shouldSpeak(turnIn(4), turnIn(0)))
        // A new direction or a new state is always said.
        assertTrue(shouldSpeak(turnIn(12), turnIn(12, Turn.LEFT)))
        assertTrue(shouldSpeak(turnIn(12), turnIn(12).copy(state = GuidanceState.REALIGNING)))
        assertTrue(shouldSpeak(turnIn(12), turnIn(12).copy(instruction = Instruction.ArriveIn(12))))
    }

    @Test
    fun `the glance card points the way of the instruction`() {
        assertEquals(Turn.LEFT to 12, glanceOf(Instruction.TurnIn(Turn.LEFT, 12)))
        assertEquals(Turn.STRAIGHT to 3, glanceOf(Instruction.ArriveIn(3)))
        assertEquals(null to null, glanceOf(Instruction.HoldUp))
        assertEquals(-90f, glanceRotation(Turn.LEFT))
        assertEquals(180f, glanceRotation(Turn.AROUND))
    }
}
