package org.beliefnav.app

import org.beliefnav.app.feedback.Cue
import org.beliefnav.app.feedback.FeedbackConfig
import org.beliefnav.app.feedback.cuesFor
import org.beliefnav.app.feedback.earcon
import org.beliefnav.app.feedback.hapticPattern
import org.beliefnav.app.feedback.synthesize
import org.beliefnav.app.guidance.Chip
import org.beliefnav.app.guidance.GuidanceView
import org.beliefnav.app.guidance.Instruction
import org.beliefnav.app.guidance.Turn
import org.beliefnav.contracts.eventlog.GuidanceState
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class CuesTest {
    private val cfg = FeedbackConfig()

    private fun committed(i: Instruction) = GuidanceView(GuidanceState.COMMITTED, Chip.Committed(5), i)

    @Test
    fun `every sound is shorter than 400 ms and distinct`() {
        val sounds = Cue.entries.map { synthesize(earcon(it, cfg), cfg) }
        for (s in sounds) assertTrue(s.size * 1000 / cfg.sampleRate <= cfg.maxSoundMs, "${s.size} samples")
        assertEquals(
            Cue.entries.size,
            Cue.entries
                .map { earcon(it, cfg) }
                .toSet()
                .size,
        )
    }

    @Test
    fun `haptic patterns follow the vocabulary`() {
        assertEquals(4, hapticPattern(Cue.TURN_SOON, cfg)!!.size, "two short pulses")
        assertEquals(6, hapticPattern(Cue.OFF_ROUTE, cfg)!!.size, "three short pulses")
        assertEquals(cfg.longPulseMs, hapticPattern(Cue.ARRIVED, cfg)!![1])
        assertNull(hapticPattern(Cue.RESULT_READY, cfg))
    }

    @Test
    fun `turn cues fire once when their moment starts`() {
        val far = committed(Instruction.TurnIn(Turn.RIGHT, 12))
        val near = committed(Instruction.TurnIn(Turn.RIGHT, 4))
        val nearer = committed(Instruction.TurnIn(Turn.RIGHT, 2))
        val now = committed(Instruction.TurnIn(Turn.RIGHT, 0))
        assertEquals(emptyList<Cue>(), cuesFor(null, far, cfg))
        assertEquals(listOf(Cue.TURN_SOON), cuesFor(far, near, cfg))
        assertEquals(emptyList<Cue>(), cuesFor(near, nearer, cfg))
        assertEquals(listOf(Cue.TURN_NOW), cuesFor(nearer, now, cfg))
        assertEquals(emptyList<Cue>(), cuesFor(now, now, cfg))
        val arrived = GuidanceView(GuidanceState.ARRIVED, Chip.Committed(5), Instruction.Arrived)
        assertEquals(listOf(Cue.ARRIVED), cuesFor(now, arrived, cfg))
        assertEquals(emptyList<Cue>(), cuesFor(arrived, arrived, cfg))
    }
}
