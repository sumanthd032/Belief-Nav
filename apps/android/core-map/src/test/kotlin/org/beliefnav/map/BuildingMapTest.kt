package org.beliefnav.map

import org.beliefnav.contracts.config.TextEvidenceConfig
import org.beliefnav.frames.TWO_PI
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.wrapAngle
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import java.io.File
import kotlin.io.path.createTempDirectory

class BuildingMapTest {
    private val root = File(System.getProperty("beliefnav.fixtures"), "buildings")
    private val map = BundleLoader.load(File(root, "pj_sim_worst"))

    @Test
    fun `floors and heights`() {
        assertEquals(listOf(4, 5, 6), map.floors)
        assertEquals(18.0, map.floorY.getValue(5), 1e-9)
        assertEquals(3.6, map.floorHeight, 1e-9)
        assertEquals(5, map.floorOfHeight(18.0 + 1.2))
        assertEquals(6, map.floorOfHeight(18.0 + 2.0))
    }

    @Test
    fun `nearest place and walkable space`() {
        val p = Vec3(10.2, 18.0, 0.3)
        assertEquals("F5-C-03", map.nearestPlace(p, 5)!!.id)
        assertEquals(0.0, map.outsideDistance(p, 5), 1e-9)
        // Deep inside a room, 6 m from the corridor centre line.
        assertTrue(map.outsideDistance(Vec3(10.0, 18.0, 6.0), 5) > 3.0)
    }

    @Test
    fun `visible anchors agree with the view signatures written by Python`() {
        val text = TextEvidenceConfig()
        val halfFov = Math.toRadians(text.cameraHalfFovDeg)
        val facing = Math.toRadians(text.maxFacingDeg)
        val eyeHeight = 1.4
        var checked = 0
        for (s in map.signatures!!.signatures) {
            val node = map.nodes.getValue(s.node)
            val eye = Vec3(node.xyz[0], node.xyz[1] + eyeHeight, node.xyz[2])
            val heading = wrapAngle(TWO_PI * s.bin / map.headingBins)
            val ids = map.visibleAnchors(eye, heading, node.floor, 1.0, halfFov, facing).map { it.id }
            assertEquals(s.textIds.toSet(), ids.toSet(), "${s.node} bin ${s.bin}")
            checked++
        }
        assertEquals(552, checked)
    }

    @Test
    fun `text matching collapses OCR confusions`() {
        assertEquals("CR501", TextMatch.canonical("cr 5O1"))
        assertEquals("LAB1", TextMatch.canonical("LAB I"))
        assertEquals(0.8, TextMatch.similarity("CR501", "CR601"), 1e-12)
        assertEquals(3, map.anchorsByText.getValue("LAB1").size, "LAB 1 exists on all three floors in the worst case")
        assertEquals(1, map.anchorsByText.getValue("CR501").size)
    }

    @Test
    fun `lift, stairs and wifi lookups`() {
        assertEquals(setOf(4, 5, 6), map.liftNodes.keys)
        assertEquals(2, map.stairsNodes.getValue(5).size)
        assertTrue(map.fingerprint("F5-C-03")!!.aps.isNotEmpty())
        assertTrue(map.volume > 1000.0)
    }

    @Test
    fun `a tampered bundle is refused`() {
        val dir = createTempDirectory("bundle").toFile()
        File(root, "pj_sim_worst").copyRecursively(dir)
        File(dir, "nav_graph.json").appendText(" ")
        assertThrows<BundleException> { BundleLoader.load(dir) }
        dir.deleteRecursively()
    }
}
