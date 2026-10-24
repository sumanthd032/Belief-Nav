package org.beliefnav.app

import org.beliefnav.app.guidance.Chip
import org.beliefnav.app.guidance.Instruction
import org.beliefnav.app.guidance.PromptTarget
import org.beliefnav.app.guidance.RouteAhead
import org.beliefnav.app.guidance.Turn
import org.beliefnav.app.guidance.VerticalKind
import org.beliefnav.app.guidance.committedInstruction
import org.beliefnav.app.guidance.guidanceView
import org.beliefnav.app.guidance.roundDistance
import org.beliefnav.app.guidance.turnOf
import org.beliefnav.contracts.eventlog.DecisionAction
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.eventlog.PrefixInfo
import org.beliefnav.contracts.eventlog.PrefixStep
import org.beliefnav.contracts.eventlog.PromptInfo
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class GuidanceModelTest {
    private fun decision(
        state: GuidanceState,
        floor: Int? = null,
        prompt: PromptInfo? = null,
        prefix: PrefixInfo? = null,
    ) = DecisionEvent(0, DecisionAction.GUIDE, state, "F5-D-CR504", prompt, prefix, null, floor)

    @Test
    fun `distances round to the metre, then to 5 m`() {
        assertEquals(12, roundDistance(12.4))
        assertEquals(19, roundDistance(19.4))
        assertEquals(25, roundDistance(23.0))
        assertEquals(45, roundDistance(46.0))
    }

    @Test
    fun `turns read as straight, left, right or around`() {
        assertEquals(Turn.STRAIGHT, turnOf(10.0))
        assertEquals(Turn.LEFT, turnOf(90.0))
        assertEquals(Turn.RIGHT, turnOf(-90.0))
        assertEquals(Turn.AROUND, turnOf(170.0))
    }

    @Test
    fun `committed guidance names the next turn and its distance`() {
        val ahead = RouteAhead(listOf(0.0 to 12.3, -90.0 to 20.0), null, 32.0)
        assertEquals(Instruction.TurnIn(Turn.RIGHT, 12), committedInstruction(ahead))
        assertEquals(Instruction.TurnIn(Turn.LEFT, 0), committedInstruction(RouteAhead(listOf(80.0 to 5.0), null, 5.0)))
        val stairs = RouteAhead(listOf(0.0 to 8.0), VerticalKind.STAIRS to 4, 30.0)
        assertEquals(Instruction.Vertical(VerticalKind.STAIRS, 4, 8), committedInstruction(stairs))
        assertEquals(Instruction.ArriveIn(6), committedInstruction(RouteAhead(listOf(0.0 to 6.0), null, 6.0)))
    }

    @Test
    fun `the floor question rides on any state and goes when the decision drops it`() {
        val post = mapOf(5 to 0.4, 4 to 0.3, 6 to 0.3)
        val asked = guidanceView(decision(GuidanceState.AMBIGUOUS).copy(floorQuestion = listOf(4, 5, 6)), post, null, null)
        assertEquals(listOf(4, 5, 6), asked.floorQuestion)
        assertEquals(Instruction.LookAround, asked.instruction)
        assertEquals(null, guidanceView(decision(GuidanceState.AMBIGUOUS), post, null, asked).floorQuestion)
    }

    @Test
    fun `every state maps to its chip and instruction`() {
        val post = mapOf(5 to 0.6, 4 to 0.35, 6 to 0.05)
        val locating = guidanceView(decision(GuidanceState.LOCATING), post, null, null)
        assertEquals(Chip.Locating, locating.chip)
        assertEquals(Instruction.HoldUp, locating.instruction)

        val robust =
            guidanceView(
                decision(GuidanceState.ROBUST_GUIDE, prefix = PrefixInfo(listOf(PrefixStep(0.0, 14.6)), 14.6)),
                post,
                null,
                null,
            )
        assertEquals(Chip.Floors(listOf(5, 4)), robust.chip)
        assertEquals(Instruction.Walk(Turn.STRAIGHT, 15), robust.instruction)
        assertTrue(robust.robust)

        val prompt =
            guidanceView(decision(GuidanceState.PROMPTING, prompt = PromptInfo(45.0, 0.8, 1.2, "the room number")), post, null, null)
        assertEquals(Instruction.Point(Turn.LEFT, PromptTarget.ROOM_NUMBER), prompt.instruction)

        val committed = guidanceView(decision(GuidanceState.COMMITTED, floor = 5), post, RouteAhead(listOf(0.0 to 30.0), null, 30.0), null)
        assertEquals(Chip.Committed(5), committed.chip)
        assertEquals(30, committed.remainingM)

        val realign = guidanceView(decision(GuidanceState.REALIGNING), post, null, committed)
        assertEquals(Chip.Adjusting, realign.chip)
        assertEquals(committed.instruction, realign.instruction)

        val offline = guidanceView(decision(GuidanceState.DEGRADED), post, null, committed)
        assertEquals(Chip.Offline, offline.chip)
        assertTrue(offline.limited)

        assertEquals(Instruction.Checking, guidanceView(decision(GuidanceState.VERIFYING, floor = 5), post, null, null).instruction)
        assertEquals(Instruction.Arrived, guidanceView(decision(GuidanceState.ARRIVED, floor = 5), post, null, null).instruction)
    }
}
