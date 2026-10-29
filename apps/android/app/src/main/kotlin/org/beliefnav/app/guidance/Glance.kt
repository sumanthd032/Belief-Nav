package org.beliefnav.app.guidance

/** How the phone is held (glance mode, docs/06 §6.4, FR-AR-06). */
enum class Glance {
    /** Camera looking along the corridor: the AR route shows. */
    RAISED,

    /** Held low, camera on the floor: a large arrow and voice and haptic cues instead of AR. */
    LOWERED,

    /** Tracking lost for a while: pocketed or covered. */
    AWAY,
}

/** Thresholds of glance mode (CONTRIBUTING.md rule 3). */
data class GlanceConfig(
    /** Raised at or above this camera pitch: the query gate's limit (docs/06 §6.2). */
    val raisedMinPitchDeg: Double = -35.0,
    /** Lowered at or below this pitch; between the two the state holds. */
    val loweredMaxPitchDeg: Double = -45.0,
    /** A new state must hold this long before it shows, so a quick dip does not flicker. */
    val raiseHoldS: Double = 0.3,
    val lowerHoldS: Double = 1.0,
    /** Tracking lost this long reads as pocketed. */
    val awayAfterS: Double = 2.0,
)

/** Follows how the phone is held from camera frames: pitch and tracking. Not thread-safe. */
class GlanceTracker(
    private val cfg: GlanceConfig = GlanceConfig(),
) {
    var state = Glance.RAISED
        private set
    private var candidate = Glance.RAISED
    private var candidateSinceNs: Long? = null
    private var lostSinceNs: Long? = null

    /** One frame at [tNs]; [pitchDeg] is the camera's view pitch, positive up. Returns the state. */
    fun update(
        tNs: Long,
        tracking: Boolean,
        pitchDeg: Double,
    ): Glance {
        if (!tracking) {
            val lost = lostSinceNs ?: tNs.also { lostSinceNs = it }
            if ((tNs - lost) / NS_PER_S >= cfg.awayAfterS) {
                state = Glance.AWAY
                candidateSinceNs = null
            }
            return state
        }
        lostSinceNs = null
        val want =
            when {
                pitchDeg >= cfg.raisedMinPitchDeg -> Glance.RAISED

                pitchDeg <= cfg.loweredMaxPitchDeg -> Glance.LOWERED

                // Between the limits the state holds; back from away it starts low.
                state == Glance.AWAY -> Glance.LOWERED

                else -> state
            }
        if (want == state) {
            candidateSinceNs = null
            return state
        }
        if (want != candidate || candidateSinceNs == null) {
            candidate = want
            candidateSinceNs = tNs
        }
        val hold = if (want == Glance.RAISED) cfg.raiseHoldS else cfg.lowerHoldS
        if ((tNs - candidateSinceNs!!) / NS_PER_S >= hold) {
            state = want
            candidateSinceNs = null
        }
        return state
    }

    private companion object {
        const val NS_PER_S = 1e9
    }
}
