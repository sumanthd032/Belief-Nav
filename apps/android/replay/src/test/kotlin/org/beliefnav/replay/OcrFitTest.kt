package org.beliefnav.replay

import org.beliefnav.contracts.api.OcrString
import org.beliefnav.contracts.eventlog.ArPose
import org.beliefnav.contracts.eventlog.GroundTruth
import org.beliefnav.contracts.eventlog.OcrResult
import org.beliefnav.contracts.eventlog.TrackingState
import org.beliefnav.contracts.eventlog.TruthSource
import org.beliefnav.map.BundleLoader
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File

class OcrFitTest {
    private val map = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))

    private fun transform(
        x: Double,
        y: Double,
        z: Double,
    ) = listOf(1.0, 0.0, 0.0, x, 0.0, 1.0, 0.0, y, 0.0, 0.0, 1.0, z, 0.0, 0.0, 0.0, 1.0)

    private val identity = transform(0.0, 0.0, 0.0)

    private fun read(vararg texts: String) = texts.map { OcrString(it, 0.9, listOf(0.0, 0.0, 1.0, 1.0)) }

    @Test
    fun `an attempt is seen from its truth pose and its reads are matched to the plates`() {
        // CR 401's plate (TA-4-000) faces +z; the camera stands 1.3 m in front, looking at it.
        val plate = map.anchors.anchors.first { it.id == "TA-4-000" }
        val camera = transform(plate.xyz[0], plate.xyz[1], plate.xyz[2] + 1.3)
        val events =
            listOf(
                ArPose(100, camera, TrackingState.TRACKING),
                GroundTruth(100, TruthSource.SURVEYED, plate.floor, mapFromAr = identity),
                OcrResult(110, 100, true, read("CR 401", "qqqq zzzz")),
                // Far from any truth: left out.
                ArPose(60_000_000_000, camera, TrackingState.TRACKING),
                OcrResult(60_000_000_010, 60_000_000_000, true, read("CR 401")),
            )
        val checks = ocrChecks(map, events)
        assertEquals(1, checks.size)
        val c = checks.single()
        assertEquals(plate.floor, c.floor)
        assertTrue("TA-4-000" in c.visible, "${c.visible}")
        assertTrue(c.reads[0].matchedVisible)
        assertTrue("TA-4-000" in c.reads[0].matches!!)
        assertTrue(c.reads[0].keys.single() in c.visibleKeys)
        assertEquals(map.anchorsByText.size, c.mapKeys)
        assertNull(c.reads[1].matches)
        assertFalse(c.reads[1].matchedVisible)
    }

    @Test
    fun `turned away, the plate is not in view and its read counts as not visible`() {
        val plate = map.anchors.anchors.first { it.id == "TA-4-000" }
        // Rotated 180 degrees about y: the camera looks away from the plate.
        val away =
            listOf(-1.0, 0.0, 0.0, plate.xyz[0], 0.0, 1.0, 0.0, plate.xyz[1], 0.0, 0.0, -1.0, plate.xyz[2] + 1.3, 0.0, 0.0, 0.0, 1.0)
        val events =
            listOf(
                ArPose(100, away, TrackingState.TRACKING),
                GroundTruth(100, TruthSource.SURVEYED, plate.floor, mapFromAr = identity),
                OcrResult(110, 100, true, read("CR 401")),
            )
        val c = ocrChecks(map, events).single()
        assertFalse("TA-4-000" in c.visible)
        assertFalse(c.reads.single().matchedVisible)
    }
}
