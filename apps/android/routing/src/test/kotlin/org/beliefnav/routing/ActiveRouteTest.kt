package org.beliefnav.routing

import org.beliefnav.frames.Vec3
import org.beliefnav.map.BundleLoader
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File

class ActiveRouteTest {
    private val pj = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))
    private val router = Router(pj.nav)
    private val route = router.route("F5-C-03", "F5-D-CR504")!!
    private val active = ActiveRoute.of(route, "F5-D-CR504", router::position)!!

    @Test
    fun `the rest of the route starts at the closest point and keeps its arcs`() {
        val a = active.positions[0]
        val b = active.positions[1]
        val mid = a + (b - a) * 0.5 + Vec3(0.0, 0.0, 0.4)
        val ahead = active.ahead(mid)
        assertEquals((a + (b - a) * 0.5).x, ahead.points[0].x, 1e-9)
        assertEquals(route.nodes.drop(1), ahead.nodes)
        assertEquals(route.arcs, ahead.arcs)
        // Halfway along the first edge, by the graph's edge lengths.
        val total = route.arcs.sumOf { it.edge.lengthM }
        assertEquals(total - route.arcs[0].edge.lengthM * 0.5, ahead.remainingM, 1e-9)
        // Past the second node, the first arc is behind.
        val later = active.ahead(b + (active.positions[2] - b) * 0.1)
        assertEquals(route.arcs.drop(1), later.arcs)
    }

    @Test
    fun `walking back along the route by the backtrack limit leaves it`() {
        val s = 1_000_000_000L
        val end = active.positions.last()
        val start = active.positions.first()
        assertFalse(active.update(0, end))
        // RoutingConfig.offrouteBacktrackM is 5 m: back at the start is far more.
        assertTrue(active.update(s, start))
        assertTrue(active.offRoute)
    }

    @Test
    fun `a route of one node needs no following`() {
        assertNull(ActiveRoute.of(Route(listOf("F5-C-03"), emptyList(), 0.0, 0.0), "F5-C-03", router::position))
    }
}
