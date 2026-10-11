package org.beliefnav.routing

import org.beliefnav.contracts.config.RoutingConfig
import org.beliefnav.contracts.map.EdgeKind
import org.beliefnav.contracts.map.NavEdge
import org.beliefnav.contracts.map.NavGraph
import org.beliefnav.contracts.map.NavNode
import org.beliefnav.contracts.map.NavNodeKind
import org.beliefnav.frames.Vec3
import org.beliefnav.map.BundleLoader
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File
import kotlin.math.PI
import kotlin.random.Random

class RoutingTest {
    private val pj = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))

    private fun graph(
        nodes: List<Pair<String, Vec3>>,
        edges: List<Pair<String, String>>,
    ): NavGraph {
        val pos = nodes.toMap()
        return NavGraph(
            "1.1.0",
            "t",
            "t",
            listOf(0),
            nodes.map { (id, p) -> NavNode(id, 0, listOf(p.x, p.y, p.z), NavNodeKind.CORRIDOR) },
            edges.mapIndexed { i, (u, v) ->
                NavEdge("e$i", u, v, (pos.getValue(u) - pos.getValue(v)).norm(), true, true, 2.0, 0, EdgeKind.WALK, 0.7)
            },
        )
    }

    /** Every simple path from [s] to [t], by depth-first search. */
    private fun bruteForce(
        r: Router,
        s: String,
        t: String,
    ): Double {
        var best = Double.POSITIVE_INFINITY

        fun dfs(
            at: String,
            arcs: List<Arc>,
            seen: Set<String>,
        ) {
            if (at == t) {
                best = minOf(best, r.cost(arcs))
                return
            }
            for (a in r.arcs(at)) if (a.to !in seen) dfs(a.to, arcs + a, seen + a.to)
        }
        dfs(s, emptyList(), setOf(s))
        return best
    }

    @Test
    fun `line-graph A star matches brute force on random small graphs`() {
        val rnd = Random(7)
        repeat(60) {
            val n = 6 + rnd.nextInt(3)
            val nodes = (0 until n).map { "n$it" to Vec3(rnd.nextDouble(0.0, 20.0), 0.0, rnd.nextDouble(0.0, 20.0)) }
            val edges = HashSet<Pair<String, String>>()
            for (i in 1 until n) edges += "n${rnd.nextInt(i)}" to "n$i"
            repeat(n) {
                val a = rnd.nextInt(n)
                val b = rnd.nextInt(n)
                if (a < b) edges += "n$a" to "n$b"
            }
            val r = Router(graph(nodes, edges.toList()), RoutingConfig(turnWeightM = rnd.nextDouble(0.0, 10.0)))
            val route = r.route("n0", "n${n - 1}")!!
            assertEquals(bruteForce(r, "n0", "n${n - 1}"), route.cost, 1e-9)
        }
    }

    @Test
    fun `turn costs can make a slightly longer straighter route win`() {
        // Zig-zag (4 turns, 20.4 m) against an L (1 turn, 24 m).
        val nodes =
            listOf(
                "s" to Vec3(0.0, 0.0, 0.0),
                "a" to Vec3(5.0, 0.0, -0.2),
                "b" to Vec3(5.0, 0.0, -5.0),
                "c" to Vec3(10.0, 0.0, -5.0),
                "d" to Vec3(10.0, 0.0, -10.0),
                "l" to Vec3(0.0, 0.0, -12.0),
                "t" to Vec3(12.0, 0.0, -12.0),
            )
        val edges = listOf("s" to "a", "a" to "b", "b" to "c", "c" to "d", "d" to "t", "s" to "l", "l" to "t")
        val noTurns = Router(graph(nodes, edges), RoutingConfig(turnWeightM = 0.0)).route("s", "t")!!
        val turns = Router(graph(nodes, edges), RoutingConfig(turnWeightM = 6.0)).route("s", "t")!!
        assertTrue("a" in noTurns.nodes)
        assertEquals(listOf("s", "l", "t"), turns.nodes)
    }

    @Test
    fun `step-free routes take the lift`() {
        val r = Router(pj.nav)
        // From the west end of the middle corridor the west stairs beat the lift at the north entry.
        val stairs = r.route("F5-C-21", "F4-D-LAB3")!!
        val stepFree = r.route("F5-C-21", "F4-D-LAB3", RouteConstraints(stepFree = true))!!
        assertTrue(stairs.arcs.any { it.edge.kind == EdgeKind.STAIRS })
        assertTrue(stepFree.arcs.none { it.edge.kind == EdgeKind.STAIRS })
        assertTrue(stepFree.arcs.any { it.edge.kind == EdgeKind.LIFT })
    }

    @Test
    fun `off-route detection with hysteresis`() {
        val line = listOf(Vec3(0.0, 0.0, 0.0), Vec3(30.0, 0.0, 0.0))
        val d = OffRouteDetector(line)
        var t = 0L
        val s = 1_000_000_000L
        for (x in 0..10) assertFalse(d.update(t + x * s, Vec3(x.toDouble(), 0.0, 0.5)))
        t = 11 * s
        // 4 m to the side for more than 3 s.
        for (k in 0..4) d.update(t + k * s, Vec3(11.0, 0.0, 4.0))
        assertTrue(d.offRoute)
        // Back near the route: on route only after 2 s.
        t += 5 * s
        assertTrue(d.update(t, Vec3(12.0, 0.0, 0.5)))
        assertFalse(d.update(t + 2 * s, Vec3(13.0, 0.0, 0.5)))
        // Walking 6 m backwards is off route too.
        for (x in 13 downTo 6) d.update(t + (30 - x) * s, Vec3(x.toDouble(), 0.0, 0.2))
        assertTrue(d.offRoute)
    }

    @Test
    fun `place search finds names and aliases`() {
        val search = PlaceSearch(pj.places!!.places)
        assertEquals(
            "F5-R-CR504",
            search
                .search("CR 504")
                .first()
                .place.sceneNode,
        )
        assertEquals(
            "F5-R-OFFICE",
            search
                .search("HOD office")
                .first()
                .place.sceneNode,
        )
        val labs = search.search("lab 2")
        assertEquals(setOf(4, 5, 6), labs.filter { it.score == 1.0 }.map { it.place.floor }.toSet())
    }

    @Test
    fun `common prefix of identical, diverging and opposite routes`() {
        val cp = CommonPrefix()
        val a = listOf(Step(0.0, 15.0), Step(PI / 2, 6.0))
        assertEquals(a, cp.longest(listOf(a, a)))
        val b = listOf(Step(0.0, 15.5), Step(-PI / 2, 6.0))
        assertEquals(listOf(Step(0.0, 15.0)), cp.longest(listOf(a, b)))
        val c = listOf(Step(0.0, 30.0), Step(PI / 2, 2.0))
        assertEquals(listOf(Step(0.0, 15.0)), cp.longest(listOf(a, c)))
        val opposite = listOf(Step(PI, 15.0))
        assertTrue(cp.longest(listOf(a, opposite)).isEmpty())
    }

    @Test
    fun `look-alike floors share the walk to the same staircase`() {
        // Hypotheses on floors 5 and 6 on the top corridor at x = 6 facing west; the target,
        // LAB 1 on floor 4, is reached by the west stairs from either floor.
        val r = Router(pj.nav)
        val cp = CommonPrefix()
        val routes =
            listOf(5, 6).map { f ->
                val route = r.route("F$f-C-02", "F4-D-LAB1")!!
                val camera = Vec3(6.2, pj.floorY.getValue(f) + 1.4, 0.1)
                cp.steps(cp.polyline(camera, route.nodes.map { r.position(it) }), PI / 2)
            }
        val prefix = cp.longest(routes)
        assertTrue(cp.usable(prefix), "prefix $prefix")
        assertEquals(PI, kotlin.math.abs(prefix.first().turnRad), 1e-6)
        assertTrue(cp.length(prefix) > 12.0)
    }
}
