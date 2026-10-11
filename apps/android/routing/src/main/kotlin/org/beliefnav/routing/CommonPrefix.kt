package org.beliefnav.routing

import org.beliefnav.contracts.config.RoutingConfig
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.wrapAngle
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max

/** One egocentric instruction: turn by [turnRad] (positive is left), then walk [distanceM]. */
data class Step(
    val turnRad: Double,
    val distanceM: Double,
)

/**
 * Common-prefix guidance under an ambiguous belief (docs/07 §7.1). Each
 * hypothesis' route is expressed egocentrically from that hypothesis' view of
 * the camera; the longest prefix all hypotheses agree on (within tolerances)
 * is correct whichever hypothesis is true.
 */
class CommonPrefix(
    private val cfg: RoutingConfig = RoutingConfig(),
) {
    /**
     * Polyline of a route for a camera at [camera]: from the camera's projection
     * on the first route edge, then through the remaining route nodes.
     */
    fun polyline(
        camera: Vec3,
        routeNodes: List<Vec3>,
    ): List<Vec3> {
        if (routeNodes.size < 2) return listOf(camera) + routeNodes
        val a = routeNodes[0]
        val b = routeNodes[1]
        val ab = Vec3(b.x - a.x, 0.0, b.z - a.z)
        val len2 = ab dot ab
        val t = if (len2 == 0.0) 0.0 else ((Vec3(camera.x - a.x, 0.0, camera.z - a.z) dot ab) / len2).coerceIn(0.0, 1.0)
        val start = a + (b - a) * t
        return listOf(start) + routeNodes.drop(1)
    }

    /**
     * Egocentric steps along [polyline] for a camera facing [heading]. Bends
     * below the merge angle join one straight step; the steps stop at the first
     * vertical segment (stairs or lift), where floors and hypotheses part.
     */
    fun steps(
        polyline: List<Vec3>,
        heading: Double,
    ): List<Step> {
        val merge = Math.toRadians(cfg.prefixMergeTurnDeg)
        val out = ArrayList<Step>()
        var facing = heading
        for (i in 0 until polyline.size - 1) {
            val a = polyline[i]
            val b = polyline[i + 1]
            val d = hypot(b.x - a.x, b.z - a.z)
            if (d < VERTICAL_M) {
                if (abs(b.y - a.y) > VERTICAL_M) break
                continue
            }
            val h = Router.heading(a, b) ?: continue
            val turn = wrapAngle(h - facing)
            if (out.isNotEmpty() && abs(turn) < merge) {
                val last = out.removeAt(out.size - 1)
                out += Step(last.turnRad, last.distanceM + d)
            } else {
                out += Step(turn, d)
            }
            facing = h
        }
        return out
    }

    /**
     * Longest common prefix of [routes] (each a list of steps; the first is
     * the reference, normally the heaviest hypothesis). A step matches when
     * turns agree within the turn tolerance and distances within the relative
     * or absolute tolerance; if only the turn matches, the prefix ends with
     * the shortest of the distances.
     */
    fun longest(routes: List<List<Step>>): List<Step> {
        if (routes.isEmpty()) return emptyList()
        val turnTol = Math.toRadians(cfg.prefixTurnToleranceDeg)
        val out = ArrayList<Step>()
        var k = 0
        while (routes.all { it.size > k }) {
            val ref = routes[0][k]
            if (routes.any { abs(wrapAngle(it[k].turnRad - ref.turnRad)) > turnTol }) break
            val dMin = routes.minOf { it[k].distanceM }
            val tol = max(cfg.prefixDistanceToleranceFrac * ref.distanceM, cfg.prefixDistanceToleranceM)
            out += Step(ref.turnRad, dMin)
            if (routes.any { abs(it[k].distanceM - ref.distanceM) > tol }) break
            k++
        }
        return out
    }

    fun length(steps: List<Step>): Double = steps.sumOf { it.distanceM }

    /** Whether a prefix is long enough to be issued as guidance. */
    fun usable(steps: List<Step>): Boolean = length(steps) >= cfg.prefixMinLengthM

    /** The prefix and its truncations at step boundaries that are still usable. */
    fun candidates(steps: List<Step>): List<List<Step>> = (1..steps.size).map { steps.take(it) }.filter { usable(it) }

    private companion object {
        const val VERTICAL_M = 1e-6
    }
}
