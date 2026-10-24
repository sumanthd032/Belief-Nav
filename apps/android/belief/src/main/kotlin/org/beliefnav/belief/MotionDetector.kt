package org.beliefnav.belief

import org.beliefnav.contracts.config.MotionConfig
import org.beliefnav.contracts.eventlog.MotionEvent
import org.beliefnav.contracts.eventlog.MotionKind
import org.beliefnav.frames.Vec3
import kotlin.math.abs
import kotlin.math.max

/**
 * Floor changes from the tracked ARCore height (S11.3, docs/07 §3.4c): an
 * episode starts when the height changes faster than
 * `episode_start_rate_m_s` over one second and ends after `level_hold_s`
 * below `episode_end_rate_m_s`. While it is still short of
 * `stairs_min_dy_m` it stays open across a level pause of up to
 * `landing_max_s`, the landing between two flights. An episode that climbed
 * or descended at least `stairs_min_dy_m` within `stairs_window_s` becomes a
 * motion event: a lift ride when its peak vertical speed reached
 * `lift_min_rate_m_s`, stairs otherwise. A tracking break shorter than
 * `short_loss_s` (a stairwell landing) is skipped over; a longer one abandons
 * the episode: without a barometer a tracking loss alone cannot tell a lift
 * from a pocket, so those rides are left to the server's answers and the
 * floor question. Not thread-safe.
 */
class MotionDetector(
    private val cfg: MotionConfig = MotionConfig(),
) {
    private class Sample(
        val tNs: Long,
        val y: Double,
    )

    private val recent = ArrayDeque<Sample>()
    private var start: Sample? = null
    private var peakRate = 0.0
    private var levelSinceNs: Long? = null
    private var lostSinceNs: Long? = null

    /** One camera pose; returns the motion event of an episode that ended at this pose, if any. */
    fun onPose(
        tNs: Long,
        position: Vec3,
        tracking: Boolean,
    ): MotionEvent? {
        if (!tracking) {
            val lost = lostSinceNs ?: tNs.also { lostSinceNs = it }
            if ((tNs - lost) / NS_PER_S >= cfg.shortLossS) reset()
            return null
        }
        lostSinceNs?.let {
            lostSinceNs = null
            // The rate window must not span the gap.
            recent.clear()
        }
        recent.addLast(Sample(tNs, position.y))
        while (recent.size > 1 && tNs - recent.first().tNs > NS_PER_S) recent.removeFirst()
        val first = recent.first()
        val spanS = (tNs - first.tNs) / NS_PER_S
        if (spanS < MIN_SPAN_S) return null
        val rate = abs(position.y - first.y) / spanS
        val began = start
        if (began == null) {
            if (rate > cfg.episodeStartRateMS) {
                start = first
                peakRate = rate
                levelSinceNs = null
            }
            return null
        }
        peakRate = max(peakRate, rate)
        if ((tNs - began.tNs) / NS_PER_S > cfg.stairsWindowS) {
            // Too long for one staircase or ride: start over.
            reset()
            return null
        }
        if (rate >= cfg.episodeEndRateMS) {
            levelSinceNs = null
            return null
        }
        val level = levelSinceNs ?: tNs.also { levelSinceNs = it }
        val levelS = (tNs - level) / NS_PER_S
        val dy = position.y - began.y
        if (abs(dy) < cfg.stairsMinDyM) {
            // A landing, or a bump that never became a storey.
            if (levelS >= cfg.landingMaxS) reset()
            return null
        }
        if (levelS < cfg.levelHoldS) return null
        val kind = if (peakRate >= cfg.liftMinRateMS) MotionKind.LIFT else MotionKind.STAIRS
        reset()
        return MotionEvent(tNs, kind, began.tNs, level, dy)
    }

    private fun reset() {
        start = null
        peakRate = 0.0
        levelSinceNs = null
        lostSinceNs = null
        recent.clear()
    }

    private companion object {
        const val NS_PER_S = 1e9

        // The rate needs most of its one-second window to be meaningful.
        const val MIN_SPAN_S = 0.8
    }
}
