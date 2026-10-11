package org.beliefnav.routing

import org.beliefnav.contracts.config.RoutingConfig
import org.beliefnav.contracts.map.NavEdge
import org.beliefnav.contracts.map.NavGraph
import org.beliefnav.contracts.map.NavNode
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.wrapAngle
import java.util.PriorityQueue
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.hypot

/** A directed traversal of a navigation edge. */
data class Arc(
    val from: String,
    val to: String,
    val edge: NavEdge,
)

data class Route(
    val nodes: List<String>,
    val arcs: List<Arc>,
    val cost: Double,
    val lengthM: Double,
)

/** Routing constraints from the user (docs/06 §2.5). */
data class RouteConstraints(
    val stepFree: Boolean = false,
)

/**
 * Turn-aware, reliability-aware routing on the line graph (docs/07 §7.2).
 * Search states are directed edges, so a transition can charge for the turn
 * between two consecutive edges, which plain node Dijkstra cannot.
 */
class Router(
    val nav: NavGraph,
    private val cfg: RoutingConfig = RoutingConfig(),
) {
    val nodes: Map<String, NavNode> = nav.nodes.associateBy { it.id }
    private val out: Map<String, List<Arc>> =
        nav.edges
            .flatMap { e -> listOfNotNull(Arc(e.u, e.v, e), if (e.bidirectional) Arc(e.v, e.u, e) else null) }
            .groupBy { it.from }

    fun position(id: String): Vec3 = nodes.getValue(id).let { Vec3(it.xyz[0], it.xyz[1], it.xyz[2]) }

    fun arcs(from: String): List<Arc> = out[from].orEmpty()

    /** Horizontal heading of an arc in the yaw convention (0 looks down -z), or null if vertical. */
    fun heading(arc: Arc): Double? = heading(position(arc.from), position(arc.to))

    /** Turn cost tau(angle): 0 straight, 1 at 90 degrees, 1.5 for a U-turn, linear between. */
    fun turnCost(angleRad: Double): Double {
        val a = Math.toDegrees(abs(wrapAngle(angleRad)))
        return if (a <= QUARTER_DEG) {
            cfg.turnCostStraight + (cfg.turnCostQuarter - cfg.turnCostStraight) * a / QUARTER_DEG
        } else {
            cfg.turnCostQuarter + (cfg.turnCostUturn - cfg.turnCostQuarter) * (a - QUARTER_DEG) / QUARTER_DEG
        }
    }

    /** Cost of entering [next] after [prev] (null at the start, with optional initial heading). */
    fun transitionCost(
        prev: Arc?,
        next: Arc,
        startHeading: Double? = null,
    ): Double {
        val e = next.edge
        var c = e.lengthM
        val hNext = heading(next)
        val hPrev = if (prev != null) heading(prev) else startHeading
        if (hNext != null && hPrev != null) c += cfg.turnWeightM * turnCost(hNext - hPrev)
        if (e.floorChange != 0) c += cfg.floorChangeWeightM
        c += cfg.reliabilityWeightM * (1.0 - e.localizabilityMean)
        return c
    }

    private fun allowed(
        arc: Arc,
        k: RouteConstraints,
    ): Boolean = !(k.stepFree && !arc.edge.accessible)

    private fun heuristic(
        node: String,
        goal: String,
    ): Double {
        val d = (position(node) - position(goal)).norm()
        val floorBound = if (nodes.getValue(node).floor != nodes.getValue(goal).floor) cfg.floorChangeWeightM else 0.0
        return d + floorBound
    }

    /** Cheapest route from [start] to [goal], or null if none is allowed. */
    fun route(
        start: String,
        goal: String,
        constraints: RouteConstraints = RouteConstraints(),
        startHeading: Double? = null,
    ): Route? {
        if (start == goal) return Route(listOf(start), emptyList(), 0.0, 0.0)

        data class State(
            val arc: Arc,
            val g: Double,
            val f: Double,
            val parent: State?,
        )
        val best = HashMap<Arc, Double>()
        val open = PriorityQueue<State>(compareBy { it.f })
        for (a in arcs(start)) {
            if (!allowed(a, constraints)) continue
            val g = transitionCost(null, a, startHeading)
            best[a] = g
            open += State(a, g, g + heuristic(a.to, goal), null)
        }
        while (open.isNotEmpty()) {
            val s = open.poll()
            if (s.g > (best[s.arc] ?: Double.POSITIVE_INFINITY)) continue
            if (s.arc.to == goal) {
                val arcs = generateSequence(s) { it.parent }.map { it.arc }.toList().reversed()
                val nodes = listOf(start) + arcs.map { it.to }
                return Route(nodes, arcs, s.g, arcs.sumOf { it.edge.lengthM })
            }
            for (a in arcs(s.arc.to)) {
                if (!allowed(a, constraints)) continue
                val g = s.g + transitionCost(s.arc, a)
                if (g < (best[a] ?: Double.POSITIVE_INFINITY)) {
                    best[a] = g
                    open += State(a, g, g + heuristic(a.to, goal), s)
                }
            }
        }
        return null
    }

    /** The cost [route] would have under this router's weights (for checks). */
    fun cost(
        arcs: List<Arc>,
        startHeading: Double? = null,
    ): Double = arcs.indices.sumOf { i -> transitionCost(arcs.getOrNull(i - 1), arcs[i], if (i == 0) startHeading else null) }

    companion object {
        private const val QUARTER_DEG = 90.0

        // Below this horizontal length an arc counts as vertical (stairs or lift shaft).
        private const val VERTICAL_ARC_M = 1e-6

        fun heading(
            a: Vec3,
            b: Vec3,
        ): Double? {
            val dx = b.x - a.x
            val dz = b.z - a.z
            return if (hypot(dx, dz) < VERTICAL_ARC_M) null else atan2(-dx, -dz)
        }
    }
}
