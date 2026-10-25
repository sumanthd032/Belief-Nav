package org.beliefnav.decision

import org.beliefnav.contracts.api.BeliefPlace
import org.beliefnav.contracts.belief.BeliefSummary
import org.beliefnav.contracts.belief.Gaussian4
import org.beliefnav.contracts.belief.Hypothesis
import org.beliefnav.contracts.belief.HypothesisSource
import org.beliefnav.contracts.belief.IntegrityFlag
import org.beliefnav.contracts.belief.Pose4Msg
import org.beliefnav.contracts.config.NeedFlowConfig
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

/** The belief sent with a need (S12.6, D-0204). */
class NeedBeliefTest {
    private fun hyp(
        id: Int,
        place: String,
        floor: Int,
        weight: Double,
    ) = Hypothesis(
        id,
        Gaussian4(Pose4Msg(0.0, 0.0, 0.0, 0.0), List(16) { 0.0 }),
        weight,
        floor,
        place,
        0L,
        0L,
        HypothesisSource.SERVER,
    )

    private fun summary(
        vararg hs: Hypothesis,
        flag: IntegrityFlag = IntegrityFlag.AMBIGUOUS,
    ) = BeliefSummary(hs.toList(), 1.0, committed = false, integrityFlag = flag)

    @Test
    fun `weights are summed per place, the lightest dropped and the rest renormalised`() {
        val s =
            summary(
                hyp(1, "n5_10", 5, 0.5),
                hyp(2, "n5_10", 5, 0.2),
                hyp(3, "n6_10", 6, 0.28),
                hyp(4, "n6_40", 6, 0.02),
            )
        val out = needBelief(s)
        assertEquals(listOf("n5_10", "n6_10"), out.map { it.placeNode })
        assertEquals(listOf(5, 6), out.map { it.floor })
        assertEquals(0.7 / 0.98, out[0].weight, 1e-12)
        assertEquals(1.0, out.sumOf { it.weight }, 1e-12)
    }

    @Test
    fun `at most the configured number of places is sent`() {
        val hs = (0 until 5).map { hyp(it, "n5_$it", 5, 0.2) }.toTypedArray()
        assertEquals(3, needBelief(summary(*hs), NeedFlowConfig(beliefMaxPlaces = 3)).size)
    }

    @Test
    fun `a lost belief or one without places means the position is not known`() {
        assertTrue(needBelief(summary(hyp(1, "n5_10", 5, 1.0), flag = IntegrityFlag.LOST)).isEmpty())
        assertTrue(needBelief(summary(hyp(1, "", 5, 1.0))).isEmpty())
        assertEquals(listOf(BeliefPlace("n5_10", 5, 1.0)), needBelief(summary(hyp(1, "n5_10", 5, 1.0), flag = IntegrityFlag.OK)))
    }
}
