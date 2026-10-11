package org.beliefnav.routing

import org.beliefnav.contracts.config.RoutingConfig
import org.beliefnav.frames.Vec3
import kotlin.math.max

/**
 * Path-based off-route detection with hysteresis (docs/07 §7.3). Off route
 * when the cross-track distance stays above the limit for long enough, or when
 * progress along the route falls back by the backtrack limit; on route again
 * only after staying close for a while.
 */
class OffRouteDetector(
    private val polyline: List<Vec3>,
    private val cfg: RoutingConfig = RoutingConfig(),
) {
    init {
        require(polyline.size >= 2) { "a route needs at least two points" }
    }

    var offRoute = false
        private set
    private var maxProgress = 0.0
    private var farSinceNs: Long? = null
    private var nearSinceNs: Long? = null

    data class Projection(
        val crossTrackM: Double,
        val progressM: Double,
    )

    /** Distance to the route and progress along it at the closest point. */
    fun project(p: Vec3): Projection {
        var best = Double.POSITIVE_INFINITY
        var progress = 0.0
        var along = 0.0
        for (i in 0 until polyline.size - 1) {
            val a = polyline[i]
            val b = polyline[i + 1]
            val ab = b - a
            val len2 = ab dot ab
            val t = if (len2 == 0.0) 0.0 else (((p - a) dot ab) / len2).coerceIn(0.0, 1.0)
            val q = a + ab * t
            val d = (p - q).norm()
            if (d < best) {
                best = d
                progress = along + t * ab.norm()
            }
            along += ab.norm()
        }
        return Projection(best, progress)
    }

    /** Feeds the camera position at [tNs]; returns whether the user is off route. */
    fun update(
        tNs: Long,
        p: Vec3,
    ): Boolean {
        val pr = project(p)
        maxProgress = max(maxProgress, pr.progressM)
        if (!offRoute) {
            farSinceNs = if (pr.crossTrackM > cfg.offrouteCrossTrackM) farSinceNs ?: tNs else null
            val tooLong = farSinceNs?.let { (tNs - it) / NS_PER_S > cfg.offrouteDurationS } ?: false
            val backwards = maxProgress - pr.progressM > cfg.offrouteBacktrackM
            if (tooLong || backwards) {
                offRoute = true
                nearSinceNs = null
            }
        } else {
            nearSinceNs = if (pr.crossTrackM < cfg.onrouteCrossTrackM) nearSinceNs ?: tNs else null
            if (nearSinceNs?.let { (tNs - it) / NS_PER_S >= cfg.onrouteDurationS } == true) {
                offRoute = false
                farSinceNs = null
                maxProgress = pr.progressM
            }
        }
        return offRoute
    }

    private companion object {
        const val NS_PER_S = 1e9
    }
}
