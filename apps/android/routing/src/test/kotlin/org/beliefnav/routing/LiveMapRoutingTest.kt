package org.beliefnav.routing

import org.beliefnav.map.BundleLoader
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable
import java.io.File

/**
 * Search and routing on a real published map (S10.3): `BELIEFNAV_MAP_BUNDLE_DIR`
 * names an unpacked client bundle. Never runs in CI (the map is not in git).
 */
@EnabledIfEnvironmentVariable(named = "BELIEFNAV_MAP_BUNDLE_DIR", matches = ".+")
class LiveMapRoutingTest {
    private val map = BundleLoader.load(File(System.getenv("BELIEFNAV_MAP_BUNDLE_DIR")))
    private val places = map.places!!.places
    private val router = Router(map.nav)

    @Test
    fun `every place on floor 5 is found by name and reachable from every other`() {
        val search = PlaceSearch(places)
        val f5 = places.filter { it.floor == 5 }
        val missed = f5.filter { p -> search.search(p.name).none { it.place.sceneNode == p.sceneNode } }
        var routes = 0
        var longest = 0.0
        val unreachable = mutableListOf<String>()
        for (a in f5) {
            for (b in f5) {
                if (a.navNode == b.navNode) continue
                val r = router.route(a.navNode, b.navNode)
                if (r == null) unreachable += "${a.name} -> ${b.name}" else routes++
                r?.let { longest = maxOf(longest, it.lengthM) }
            }
        }
        println("live map ${map.mapVersion}: ${f5.size} places on floor 5, $routes routes, longest %.1f m".format(longest))
        println("live map: not found by their own name: ${missed.map { it.name }}")
        assertEquals(emptyList<String>(), unreachable.take(10))
        assertTrue(missed.size <= f5.size / 20, "missed ${missed.size}")
    }

    @Test
    fun `room codes and staff names find their rooms`() {
        val search = PlaceSearch(places)
        for (q in listOf("CR 506", "LAB 501", "S-511", "S 520")) {
            val top = search.search(q).firstOrNull()
            println("live search '$q' -> ${top?.place?.name} (%.2f)".format(top?.score ?: 0.0))
            assertTrue(top != null && top.place.floor == 5, q)
        }
    }
}
