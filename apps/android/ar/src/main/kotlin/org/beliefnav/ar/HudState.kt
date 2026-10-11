package org.beliefnav.ar

import org.beliefnav.frames.Vec3

/** What the pose display shows, refreshed a few times a second from the GL thread. */
data class HudState(
    /** ARCore TrackingState name: TRACKING, PAUSED or STOPPED. */
    val tracking: String,
    /** TrackingFailureReason name while not tracking, else null. */
    val failure: String?,
    /** Camera position in the ARCore world A, metres. */
    val position: Vec3?,
    val yawDeg: Double?,
    /** Elevation of the viewing direction; positive looks up. */
    val pitchDeg: Double?,
    val fps: Double,
    val frames: Int,
    /** Phase and progress of a running capture test. */
    val test: String? = null,
    /** Set when the camera or the session failed. */
    val error: String? = null,
) {
    companion object {
        val START = HudState("STOPPED", null, null, null, null, 0.0, 0)
    }
}
