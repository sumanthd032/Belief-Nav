package org.beliefnav.frames

/**
 * A 4-DoF transform: rotation R_y([yaw]) and translation ([tx], [ty], [tz]).
 *
 * This is the state of the gravity-aware alignment filter, T_{M<-A}
 * (docs/07 §2). Yaw is in radians.
 */
data class Pose4(
    val tx: Double,
    val ty: Double,
    val tz: Double,
    val yaw: Double,
) {
    val translation: Vec3 get() = Vec3(tx, ty, tz)

    fun toSe3(): Se3 = Se3(rotY(yaw), translation)

    companion object {
        /** The 4-DoF part of [t]; any tilt is dropped. */
        fun fromSe3(t: Se3): Pose4 = Pose4(t.translation.x, t.translation.y, t.translation.z, yawOf(t.rotation))
    }
}
