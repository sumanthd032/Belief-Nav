package org.beliefnav.app

import org.beliefnav.app.guidance.MapPose
import org.beliefnav.app.guidance.nearbyPlace
import org.beliefnav.map.BundleLoader
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test
import java.io.File

/** "Where am I?" names the closest public place on the person's floor (UX.md 9.1). */
class NearbyPlaceTest {
    private val map = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))

    @Test
    fun `the closest place on the same floor within reach`() {
        val place = map.places!!.places.first { it.floor == 5 }
        val node = map.nodes.getValue(place.navNode)
        val here = MapPose(5, node.xyz[0] + 0.5, node.xyz[2], 0.0, emptyList())
        val found = nearbyPlace(map, here, 10.0)!!
        val foundNode =
            map.nodes.getValue(
                map.places!!
                    .places
                    .first { it.name == found }
                    .navNode,
            )
        // Whatever it names is no farther than the place we stood by.
        assertEquals(true, kotlin.math.hypot(foundNode.xyz[0] - here.x, foundNode.xyz[2] - here.z) <= 0.5 + 1e-9)
        assertNull(nearbyPlace(map, here.copy(x = here.x + 1000.0), 10.0))
        assertNull(nearbyPlace(map, here.copy(floor = 99), 10.0))
    }
}
