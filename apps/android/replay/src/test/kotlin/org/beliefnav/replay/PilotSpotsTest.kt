package org.beliefnav.replay

import org.beliefnav.contracts.config.TextEvidenceConfig
import org.beliefnav.frames.Vec3
import org.beliefnav.map.BundleLoader
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File

class PilotSpotsTest {
    private val map = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))

    @Test
    fun `candidates are stacked, show plates in few directions and start facing none`() {
        val cfg = PilotSpotConfig()
        val spots = pilotSpots(map, cfg)
        assertTrue(spots.isNotEmpty())
        val text = TextEvidenceConfig()
        for (s in spots) {
            assertTrue(s.stackedFloors.isNotEmpty() && s.floor !in s.stackedFloors)
            assertTrue(s.textHeadingsDeg.size in 1..cfg.maxTextBins, "$s")
            assertTrue(s.startHeadingDeg !in s.textHeadingsDeg)
            val eye = Vec3(s.x, map.floorY.getValue(s.floor) + cfg.eyeHeightM, s.z)
            val ahead =
                map.visibleAnchors(
                    eye,
                    Math.toRadians(s.startHeadingDeg),
                    s.floor,
                    1.0,
                    Math.toRadians(text.cameraHalfFovDeg),
                    Math.toRadians(text.maxFacingDeg),
                )
            // Facing the start heading, any plate in view says nothing about the floor.
            assertTrue(
                ahead.all { a ->
                    map.anchorsByText.values
                        .first { a in it }
                        .map { it.floor }
                        .toSet()
                        .containsAll(map.floors)
                },
                "$s",
            )
        }
        // Fewest plate directions first.
        assertTrue(spots.zipWithNext().all { (a, b) -> a.textHeadingsDeg.size <= b.textHeadingsDeg.size })
    }
}
