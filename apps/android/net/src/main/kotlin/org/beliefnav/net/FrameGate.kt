package org.beliefnav.net

import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.viewHeading
import org.beliefnav.frames.viewPitch
import org.beliefnav.frames.wrapAngle
import kotlin.math.cos
import kotlin.math.hypot

/**
 * The scheduler's frame check (docs/06 §6.2) and the distance walked, from
 * the ARCore camera poses of consecutive frames. The angular speed is how
 * fast the viewing direction turns (heading and pitch); a roll about the
 * viewing axis does not blur a query and is left out. Call it from one thread.
 */
class FrameGate {
    private var lastNs: Long? = null
    private var lastHeading = 0.0
    private var lastPitch = 0.0
    private var lastPos: Vec3? = null

    /** Horizontal distance walked while tracking, in metres. */
    var walkedM = 0.0
        private set

    fun update(
        tNs: Long,
        arFromCamGl: Se3,
        tracking: Boolean,
    ): FrameCheck {
        val r = arFromCamGl.rotation
        val heading = viewHeading(r)
        val pitch = viewPitch(r)
        var speedDegS = 0.0
        val prev = lastNs
        if (prev != null && tNs > prev) {
            val dt = (tNs - prev) / NS_PER_S
            val across = wrapAngle(heading - lastHeading) * cos(pitch)
            speedDegS = Math.toDegrees(hypot(across, pitch - lastPitch)) / dt
        }
        val p = arFromCamGl.translation
        if (tracking) {
            lastPos?.let { q -> walkedM += hypot(p.x - q.x, p.z - q.z) }
            lastPos = p
        } else {
            lastPos = null
        }
        lastNs = tNs
        lastHeading = heading
        lastPitch = pitch
        return FrameCheck(tracking, speedDegS, Math.toDegrees(pitch))
    }

    private companion object {
        const val NS_PER_S = 1e9
    }
}
