package org.beliefnav.routing

import org.beliefnav.contracts.config.RoutingConfig
import org.beliefnav.frames.Vec3

/**
 * The route being followed (docs/07 §7.3): planned once, then kept while the
 * person stays on it, so turning on the spot never swaps it for another way
 * round. [update] feeds the person's floor-level position to the off-route
 * detector; [ahead] is the rest of the route from their closest point.
 */
class ActiveRoute(
    val route: Route,
    val destination: String,
    /** Floor-level positions of the route's nodes. */
    val positions: List<Vec3>,
    cfg: RoutingConfig = RoutingConfig(),
) {
    init {
        require(route.nodes.size == positions.size) { "one position per route node" }
    }

    private val detector = OffRouteDetector(positions, cfg)

    /** The route from a point on it: the points ahead, the nodes they are, and the arcs still to walk. */
    data class Ahead(
        /** The closest point on the route, then the following nodes' positions. */
        val points: List<Vec3>,
        /** Node ids of points[1], points[2], and so on. */
        val nodes: List<String>,
        /** Arcs from the one the point lies on to the end. */
        val arcs: List<Arc>,
        /** Walking distance left by the graph's edge lengths (stairs and lifts are not straight lines). */
        val remainingM: Double,
    )

    val offRoute: Boolean get() = detector.offRoute

    /** Feeds the floor-level position at [tNs]; true when the person has left the route. */
    fun update(
        tNs: Long,
        p: Vec3,
    ): Boolean = detector.update(tNs, p)

    fun ahead(p: Vec3): Ahead {
        var best = Double.POSITIVE_INFINITY
        var seg = 0
        var along = 0.0
        var point = positions.first()
        for (i in 0 until positions.size - 1) {
            val a = positions[i]
            val ab = positions[i + 1] - a
            val len2 = ab dot ab
            val t = if (len2 == 0.0) 0.0 else (((p - a) dot ab) / len2).coerceIn(0.0, 1.0)
            val q = a + ab * t
            val d = (p - q).norm()
            if (d < best) {
                best = d
                seg = i
                along = t
                point = q
            }
        }
        val arcs = route.arcs.drop(seg)
        val remaining = (1.0 - along) * arcs.first().edge.lengthM + arcs.drop(1).sumOf { it.edge.lengthM }
        return Ahead(listOf(point) + positions.drop(seg + 1), route.nodes.drop(seg + 1), arcs, remaining)
    }

    companion object {
        /** An active route over [route], or null when it is a single node (already there). */
        fun of(
            route: Route,
            destination: String,
            position: (String) -> Vec3,
            cfg: RoutingConfig = RoutingConfig(),
        ): ActiveRoute? = if (route.nodes.size < 2) null else ActiveRoute(route, destination, route.nodes.map(position), cfg)
    }
}
