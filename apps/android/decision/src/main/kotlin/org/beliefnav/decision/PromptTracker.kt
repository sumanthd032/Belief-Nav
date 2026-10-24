package org.beliefnav.decision

import org.beliefnav.contracts.config.ActiveConfig
import org.beliefnav.frames.wrapAngle
import kotlin.math.abs

/** Where a camera prompt on screen stands (docs/07 §4.5, UX.md 5.5). */
enum class PromptPhase {
    /** Turning toward the target. */
    TURN,

    /** Within `align_tolerance_deg`, held for `align_hold_ms` before the capture. */
    HOLD,

    /** Held long enough: the query and text frames are being taken ("Hold still"). */
    CAPTURE,

    /** Captured ("Thanks"). */
    DONE,

    /** Not lined up within `prompt_timeout_s`. */
    TIMED_OUT,
}

/**
 * One camera prompt as the person carries it out (docs/07 §4.5). The target
 * heading is fixed in ARCore's world when the prompt is issued, and every
 * camera frame compares the camera's heading with it. Within
 * `align_tolerance_deg` on a tracked frame the prompt is aligned (the tick);
 * it leaves alignment only past `align_release_deg`. Held aligned for
 * `align_hold_ms`, the capture starts, and [captured] or `capture_max_s` ends
 * it. Each call returns the phase it moved to, or null. Not thread-safe.
 */
class PromptTracker(
    /** Target camera heading in ARCore's world, radians. */
    val targetHeading: Double,
    private val startNs: Long,
    private val cfg: ActiveConfig = ActiveConfig(),
) {
    var phase = PromptPhase.TURN
        private set

    /** Turn still needed in radians, positive left; NaN before the first frame. */
    var residual = Double.NaN
        private set
    private var initial = Double.NaN
    private var alignedSinceNs = 0L
    private var captureNs = 0L

    /** When the prompt was captured or timed out, null before. */
    var endNs: Long? = null
        private set

    private val tolerance = Math.toRadians(cfg.alignToleranceDeg)
    private val release = Math.toRadians(cfg.alignReleaseDeg)

    /** Share of the turn made, 0 to 1, for the alignment ring; 1 once aligned. */
    val progress: Double
        get() =
            when {
                phase != PromptPhase.TURN -> 1.0
                residual.isNaN() -> 0.0
                initial <= tolerance -> 1.0
                else -> ((initial - abs(residual)) / (initial - tolerance)).coerceIn(0.0, 1.0)
            }

    val active: Boolean get() = phase == PromptPhase.TURN || phase == PromptPhase.HOLD || phase == PromptPhase.CAPTURE

    /** A camera frame at [tNs] looking along [heading] (radians, ARCore's world). */
    fun update(
        tNs: Long,
        heading: Double,
        tracking: Boolean,
    ): PromptPhase? {
        if (!active) return null
        residual = wrapAngle(targetHeading - heading)
        if (initial.isNaN()) initial = abs(residual)
        val err = abs(residual)
        return when (phase) {
            PromptPhase.TURN -> {
                when {
                    tNs - startNs >= secondsToNs(cfg.promptTimeoutS) -> {
                        end(tNs, PromptPhase.TIMED_OUT)
                    }

                    tracking && err <= tolerance -> {
                        alignedSinceNs = tNs
                        move(PromptPhase.HOLD)
                    }

                    else -> {
                        null
                    }
                }
            }

            PromptPhase.HOLD -> {
                when {
                    tNs - startNs >= secondsToNs(cfg.promptTimeoutS) -> {
                        end(tNs, PromptPhase.TIMED_OUT)
                    }

                    !tracking || err > release -> {
                        move(PromptPhase.TURN)
                    }

                    tNs - alignedSinceNs >= secondsToNs(cfg.alignHoldMs / MS_PER_S) -> {
                        captureNs = tNs
                        move(PromptPhase.CAPTURE)
                    }

                    else -> {
                        null
                    }
                }
            }

            PromptPhase.CAPTURE -> {
                if (tNs - captureNs >= secondsToNs(cfg.captureMaxS)) end(tNs, PromptPhase.DONE) else null
            }

            else -> {
                null
            }
        }
    }

    /** The prompt's frames were taken at [tNs]. */
    fun captured(tNs: Long): PromptPhase? = if (phase == PromptPhase.CAPTURE) end(tNs, PromptPhase.DONE) else null

    private fun move(p: PromptPhase): PromptPhase {
        phase = p
        return p
    }

    private fun end(
        tNs: Long,
        p: PromptPhase,
    ): PromptPhase {
        endNs = tNs
        return move(p)
    }

    private companion object {
        const val MS_PER_S = 1000.0

        fun secondsToNs(s: Double): Long = (s * 1e9).toLong()
    }
}
