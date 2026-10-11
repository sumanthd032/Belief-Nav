package org.beliefnav.belief

import org.beliefnav.contracts.config.RenderConfig
import org.beliefnav.frames.Pose4
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.rotY
import org.beliefnav.frames.wrapAngle
import kotlin.math.abs

/**
 * The rate-limited alignment used for drawing (docs/07 §2.5). Content near the
 * camera moves at most `max_speed_m_s` and turns at most `max_yaw_rate_deg_s`
 * toward the filter estimate; a correction larger than the re-align limits is
 * applied at once and reported, so the UI can show "re-aligning" instead of a
 * silent jump.
 */
class RenderSmoother(
    private val cfg: RenderConfig = RenderConfig(),
) {
    data class Output(
        /** The T_{M<-A} to draw with. */
        val mapFromAr: Pose4,
        val realigning: Boolean,
    )

    var current: Pose4? = null
        private set

    fun update(
        target: Pose4,
        cameraA: Vec3,
        dtS: Double,
    ): Output {
        val cur = current ?: return Output(target, false).also { current = target }
        val pTarget = rotY(target.yaw) * cameraA + target.translation
        val pCur = rotY(cur.yaw) * cameraA + cur.translation
        val gap = (pTarget - pCur).norm()
        val dYaw = wrapAngle(target.yaw - cur.yaw)
        if (gap > cfg.realignJumpM || abs(dYaw) > Math.toRadians(cfg.realignJumpDeg)) {
            current = target
            return Output(target, true)
        }
        val maxYaw = Math.toRadians(cfg.maxYawRateDegS) * dtS
        val yaw = wrapAngle(cur.yaw + dYaw.coerceIn(-maxYaw, maxYaw))
        val maxMove = cfg.maxSpeedMS * dtS
        val step = if (gap <= maxMove) pTarget - pCur else (pTarget - pCur) * (maxMove / gap)
        val pNew = pCur + step
        val t = pNew - rotY(yaw) * cameraA
        val next = Pose4(t.x, t.y, t.z, yaw)
        current = next
        return Output(next, false)
    }
}
