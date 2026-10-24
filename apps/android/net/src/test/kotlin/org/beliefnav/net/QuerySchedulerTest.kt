package org.beliefnav.net

import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.config.DecisionConfig
import org.beliefnav.contracts.config.QueryConfig
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test

/** docs/06 §6.2 on a fake clock (P4.1). */
class QuerySchedulerTest {
    private val good = FrameCheck(tracking = true, angularSpeedDegS = 10.0, pitchDeg = 0.0)
    private val s = 1_000_000_000L

    private fun sendAt(
        q: QueryScheduler,
        t: Long,
        walked: Double = 0.0,
    ) = q.sent(t, walked)

    @Test
    fun `the first query is cold, then every 1_5 s while not committed`() {
        val q = QueryScheduler()
        assertEquals(Priority.COLD, q.due(0, false, 0.0, 0, good))
        sendAt(q, 0)
        assertNull(q.due((1.4 * s).toLong(), false, 0.0, 0, good))
        assertEquals(Priority.NORMAL, q.due((1.5 * s).toLong(), false, 0.0, 0, good))
        assertEquals(DecisionConfig().routineQueryPeriodS, 1.5)
    }

    @Test
    fun `committed refreshes after 6 m or 8 s`() {
        val q = QueryScheduler()
        sendAt(q, 0)
        assertNull(q.due(3 * s, true, 5.9, 0, good))
        assertEquals(Priority.NORMAL, q.due(3 * s, true, 6.0, 0, good))
        assertEquals(Priority.NORMAL, q.due(8 * s, true, 1.0, 0, good))
    }

    @Test
    fun `triggers go first, by priority, but respect the gap and the in-flight limit`() {
        val q = QueryScheduler()
        sendAt(q, 0)
        q.trigger(QueryTrigger.OFF_ROUTE)
        q.trigger(QueryTrigger.PROMPT_ALIGNED)
        assertNull(q.due(s / 2, true, 0.0, 0, good)) // minimum gap of 1 s
        assertNull(q.due(2 * s, true, 0.0, 1, good)) // one request in flight
        assertEquals(Priority.ACTIVE, q.due(2 * s, true, 0.0, 0, good))
        q.trigger(QueryTrigger.FLOOR_CHANGE)
        assertEquals(Priority.COLD, q.due(2 * s, true, 0.0, 0, good))
        sendAt(q, 2 * s)
        assertNull(q.due(3 * s + s / 2, true, 0.0, 0, good)) // triggers were answered
    }

    @Test
    fun `a hot phone stretches the routine periods but not the triggers`() {
        val q = QueryScheduler()
        q.due(0, false, 0.0, 0, good)
        sendAt(q, 0)
        assertNull(q.due(2 * s, false, 0.0, 0, good, periodScale = 2.0))
        assertEquals(Priority.NORMAL, q.due(3 * s, false, 0.0, 0, good, periodScale = 2.0))
        sendAt(q, 3 * s)
        q.trigger(QueryTrigger.OFF_ROUTE)
        assertEquals(Priority.NORMAL, q.due(4 * s + 1, false, 0.0, 0, good, periodScale = 2.0))
    }

    @Test
    fun `tracking that comes back asks for a cold query`() {
        val q = QueryScheduler()
        q.due(0, true, 0.0, 0, good)
        sendAt(q, 0)
        // Committed and recently sent: nothing due.
        assertNull(q.due(2 * s, true, 0.0, 0, good))
        // Pocketed: tracking lost, then back.
        assertNull(q.due(3 * s, true, 0.0, 0, good.copy(tracking = false)))
        assertEquals(Priority.COLD, q.due(4 * s, true, 0.0, 0, good))
        sendAt(q, 4 * s)
        assertNull(q.due(5 * s, true, 0.0, 0, good))
    }

    @Test
    fun `bad frames are skipped and the query waits`() {
        val cfg = QueryConfig()
        val q = QueryScheduler(cfg)
        assertNull(q.due(0, false, 0.0, 0, good.copy(tracking = false)))
        assertNull(q.due(0, false, 0.0, 0, good.copy(angularSpeedDegS = cfg.maxAngularSpeedDegS)))
        assertNull(q.due(0, false, 0.0, 0, good.copy(pitchDeg = -40.0)))
        assertEquals(Priority.COLD, q.due(0, false, 0.0, 0, good.copy(pitchDeg = -35.0)))
    }
}
