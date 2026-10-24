package org.beliefnav.map

import org.beliefnav.contracts.config.TextEvidenceConfig
import org.beliefnav.contracts.map.EdgeKind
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
        // 83 corridor places per floor, 3 floors, 8 heading bins.
        assertEquals(3 * 83 * 8, checked)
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
        assertEquals(setOf(4, 5, 6), map.liftDoors.keys)
        // The simulated block has one shaft: its doors on all three floors.
        val door = map.liftDoors.getValue(5).single()
        assertEquals(
            map.liftDoors.values
                .flatten()
                .map { it.id }
                .toSet(),
            map.liftShaft(door.id),
        )
        assertEquals(3, map.stairsNodes.getValue(5).size)
        assertTrue(map.fingerprint("F5-C-03")!!.aps.isNotEmpty())
    }

    @Test
    fun `only lift edges join floors, so a door without them lands on its own floor`() {
        val landings = map.liftLandings("F5-LIFT")
        assertEquals(listOf(4, 5, 6), landings.map { it.floor })
        assertEquals(listOf("F4-LIFT", "F5-LIFT", "F6-LIFT"), landings.map { it.door })
        assertEquals(map.position("F6-LIFT"), landings.last().position)
        // A lobby whose doors are stacked but not linked, as in the PJ block's odd and even lifts (D-0101).
        val stairsOnly =
            BuildingMap(
                map.nav.copy(edges = map.nav.edges.filter { it.kind != EdgeKind.LIFT }),
                map.anchors,
                map.signatures,
                map.wifi,
                map.calibration,
                map.places,
            )
        assertEquals(setOf("F5-LIFT"), stairsOnly.liftShaft("F5-LIFT"))
        assertEquals(listOf(5), stairsOnly.liftLandings("F5-LIFT").map { it.floor })
    }

    @Test
    fun `heights read as floors within one storey, never outside the mapped floors`() {
        val storey = map.storeyHeightM!!
        val y5 = map.floorY.getValue(5)
        assertEquals(5, map.floorAtHeight(y5 + 1.4))
        assertEquals(6, map.floorAtHeight(y5 + storey + 1.4))
        assertEquals(null, map.floorAtHeight(map.floorY.getValue(4) - 1.0))
        assertEquals(null, map.floorAtHeight(map.floorY.getValue(6) + storey + 0.5))
    }

    @Test
    fun `look-alike views are the other floors and the half-turn twin`() {
        // On the top corridor at x = 9 looking east: the same view on floors 4 and 6, and the
        // view half a turn about the floor centre (x = 51 on the bottom corridor, looking west).
        val twins = map.lookAlikes("F5-C-03", 6, 0.85, 5, 10.0)
        val floors = twins.map { map.nodes.getValue(it.node).floor }.toSet()
        assertTrue(setOf(4, 6).all { it in floors }, "twins $twins")
        val half = twins.map { map.nodes.getValue(it.node) }.filter { it.floor == 5 }
        assertEquals(listOf(51.0 to 36.0), half.map { it.xyz[0] to it.xyz[2] })
        assertTrue(twins.zipWithNext().all { (a, b) -> a.similarity >= b.similarity })
        // Looking north at x = 15, z = 9 faces floor 5's first mural: no look-alike survives.
        assertTrue(map.lookAlikes("F5-C-65", 0, 0.85, 5, 10.0).isEmpty())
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
