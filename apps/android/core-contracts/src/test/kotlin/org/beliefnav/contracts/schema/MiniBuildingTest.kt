package org.beliefnav.contracts.schema

import kotlinx.serialization.KSerializer
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.map.BundleManifest
import org.beliefnav.contracts.map.ClientCalibration
import org.beliefnav.contracts.map.FloorRaster
import org.beliefnav.contracts.map.NavGraph
import org.beliefnav.contracts.map.PublicPlaceSet
import org.beliefnav.contracts.map.SceneGraph
import org.beliefnav.contracts.map.TextAnchorSet
import org.beliefnav.contracts.map.ViewSignatureSet
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File
import java.security.MessageDigest

/** The synthetic mini-building (written by beliefnav_sim) loads with the Kotlin models. */
class MiniBuildingTest {
    private val root = File(System.getProperty("beliefnav.fixtures"), "buildings/mini_v0")

    private fun <T> load(
        name: String,
        serializer: KSerializer<T>,
    ): T = ContractJson.decodeFromString(serializer, File(root, name).readText())

    private fun sha256(file: File): String =
        MessageDigest.getInstance("SHA-256").digest(file.readBytes()).joinToString("") {
            "%02x".format(it)
        }

    @Test
    fun `every file loads and matches the manifest hash`() {
        val manifest = load("manifest.json", BundleManifest.serializer())
        manifest.files.forEach { (name, hash) -> assertEquals(hash, sha256(File(root, name)), name) }
        val nav = load("nav_graph.json", NavGraph.serializer())
        val scene = load("scene_graph.json", SceneGraph.serializer())
        val anchors = load("text_anchors.json", TextAnchorSet.serializer())
        val signatures = load("view_signatures.json", ViewSignatureSet.serializer())
        val places = load("poi_public.json", PublicPlaceSet.serializer())
        val calibration = load("calibration_client.json", ClientCalibration.serializer())
        val versions =
            setOf(
                nav.mapVersion,
                scene.mapVersion,
                anchors.mapVersion,
                signatures.mapVersion,
                places.mapVersion,
                calibration.mapVersion,
            )
        assertEquals(setOf(manifest.mapVersion), versions)
        manifest.floors.forEach { f -> assertEquals(f, load("floors/$f.json", FloorRaster.serializer()).floor) }
    }

    @Test
    fun `the building has two look-alike floors`() {
        val nav = load("nav_graph.json", NavGraph.serializer())
        assertEquals(listOf(2, 3), nav.floors)
        val plates =
            load("text_anchors.json", TextAnchorSet.serializer())
                .anchors
                .filter { it.textNorm.startsWith("ISE") }
                .groupBy({ it.floor }, { it.textNorm })
        assertEquals(plates.getValue(2).map { it.replaceFirst("ISE2", "ISE3") }.toSet(), plates.getValue(3).toSet())
        assertTrue(nav.edges.any { it.floorChange != 0 && !it.accessible })
        assertTrue(nav.edges.any { it.floorChange != 0 && it.accessible })
    }
}
