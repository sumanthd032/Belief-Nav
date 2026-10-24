package org.beliefnav.net

import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.config.DecisionConfig
import org.beliefnav.contracts.config.QueryConfig
import kotlin.math.abs

/** Events that ask for a query sooner than the routine schedule (docs/06 §6.2). */
enum class QueryTrigger(
    val priority: Priority,
) {
    /** No belief yet, or ARCore tracking came back after a loss. */
    COLD_START(Priority.COLD),

    /** A ride or a climb ended: the floor may have changed. */
    FLOOR_CHANGE(Priority.COLD),

    /** The user turned to the prompted view. */
    PROMPT_ALIGNED(Priority.ACTIVE),

    /** The walk left the route. */
    OFF_ROUTE(Priority.NORMAL),
}

/** What the scheduler needs to know about the newest camera frame. */
data class FrameCheck(
    val tracking: Boolean,
    val angularSpeedDegS: Double,
    val pitchDeg: Double,
)

/**
 * When to send `/v1/localize` (docs/06 §6.2): at most [QueryConfig.maxInFlight]
 * requests and one per [QueryConfig.minGapS]; triggers first (COLD, then
 * ACTIVE, then off-route); otherwise every [DecisionConfig.routineQueryPeriodS]
 * while not committed, and after [QueryConfig.committedRefreshM] walked or
 * [QueryConfig.committedRefreshS] while committed. Frames that fail the
 * quality gate are skipped and the query waits for a better one. Tracking
 * that comes back after a loss (the phone raised from a pocket, docs/17 T7)
 * asks for a cold query, so the belief relocalizes at once. Times are in
 * nanoseconds on one clock; not thread-safe (call it from one thread).
 */
class QueryScheduler(
    private val cfg: QueryConfig = QueryConfig(),
    private val decision: DecisionConfig = DecisionConfig(),
) {
    private val pending = mutableSetOf(QueryTrigger.COLD_START)
    private var tracking = true
    private var lastSentNs: Long? = null
    private var walkedAtLastM = 0.0

    fun trigger(t: QueryTrigger) {
        pending += t
    }

    fun passes(frame: FrameCheck): Boolean =
        frame.tracking &&
            frame.angularSpeedDegS < cfg.maxAngularSpeedDegS &&
            abs(frame.pitchDeg) <= cfg.maxAbsPitchDeg

    /**
     * The priority to send now with, or null to wait. [walkedM] is the
     * distance walked since the session began; [inFlight] the requests
     * awaiting an answer. [periodScale] stretches the routine periods (the
     * thermal policy, docs/06 §6.4); triggers are never slowed.
     */
    fun due(
        nowNs: Long,
        committed: Boolean,
        walkedM: Double,
        inFlight: Int,
        frame: FrameCheck,
        periodScale: Double = 1.0,
    ): Priority? {
        if (frame.tracking && !tracking) pending += QueryTrigger.COLD_START
        tracking = frame.tracking
        if (inFlight >= cfg.maxInFlight) return null
        val since = lastSentNs?.let { (nowNs - it) / 1e9 }
        if (since != null && since < cfg.minGapS) return null
        if (!passes(frame)) return null
        pending.maxByOrNull { rank(it.priority) }?.let { return it.priority }
        if (since == null) return Priority.NORMAL
        val walkedEnough = walkedM - walkedAtLastM >= cfg.committedRefreshM * periodScale
        return when {
            !committed && since >= decision.routineQueryPeriodS * periodScale -> {
                Priority.NORMAL
            }

            committed && (walkedEnough || since >= cfg.committedRefreshS * periodScale) -> {
                Priority.NORMAL
            }

            else -> {
                null
            }
        }
    }

    /** Record a request sent at [nowNs]: the triggers it answers are cleared. */
    fun sent(
        nowNs: Long,
        walkedM: Double,
    ) {
        lastSentNs = nowNs
        walkedAtLastM = walkedM
        pending.clear()
    }

    private fun rank(p: Priority): Int =
        when (p) {
            Priority.COLD -> 2
            Priority.ACTIVE -> 1
            Priority.NORMAL -> 0
        }
}
