package org.beliefnav.active

import org.beliefnav.belief.CameraView
import org.beliefnav.frames.Vec3
import org.beliefnav.map.BundleLoader
import org.beliefnav.routing.Step
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File
import kotlin.math.PI

/** Information-gain prompts on toy situations with a known best action (docs/06 §10). */
class ActiveSelectorTest {
    private val worst = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))
    private val selector = ActiveSelector(worst)
    private val defaultLoc = 0.5

    /** The same corridor spot on floors 5 and 6, facing [heading]. */
    private fun twoFloors(
        x: Double,
        heading: Double,
        w5: Double = 0.5,
        z: Double = 0.0,
    ) = listOf(5 to w5, 6 to 1.0 - w5).map { (f, w) ->
        val eye = Vec3(x, worst.floorY.getValue(f) + 1.4, z)
        WeightedView(w, CameraView(eye, heading, f, worst.nearestPlace(eye, f)!!.id))
    }

    @Test
    fun `the prompt points at the room plate`() {
        // Facing east (+x) on the top corridor at x = 33: the plate of CR 504 / CR 604 is on
        // the north wall, to the left. Turning 45 or 90 degrees left both bring it into view;
        // 45 degrees costs less.
        val hyps = twoFloors(33.0, -PI / 2)
        val p = selector.best(hyps, defaultLoc = defaultLoc)!!
        assertEquals(PI / 4, p.yawOffsetRad, 1e-9)
        assertTrue(p.igBits >= selector.infoGain(hyps, -PI / 2, defaultLoc))
        assertEquals("the room number", p.label)
        assertTrue(p.igBits > 0.3, "IG ${p.igBits}")
    }

    @Test
    fun `no prompt where every floor looks and reads the same`() {
        // At the west end facing west: only the EXIT sign, the same on every floor.
        val hyps = twoFloors(0.0, PI / 2)
        val ig = selector.infoGain(hyps, 0.0, defaultLoc)
        assertTrue(ig < 0.1, "IG $ig")
    }

    @Test
    fun `information gain is bounded by the entropy`() {
        for (w in listOf(0.5, 0.7, 0.9, 0.99)) {
            val hyps = twoFloors(12.0, -PI / 2, w)
            val h = ActiveSelector.entropy(doubleArrayOf(w, 1 - w))
            for (a in listOf(0.0, PI / 2, -PI / 2, PI)) {
                val ig = selector.infoGain(hyps, a, defaultLoc)
                assertTrue(ig in 0.0..(h + 1e-12), "IG $ig, entropy $h")
            }
        }
        // A single hypothesis has nothing to learn.
        assertNull(selector.best(twoFloors(12.0, -PI / 2).take(1), defaultLoc = defaultLoc))
    }

    @Test
    fun `wheelchair users pay more for large turns`() {
        assertTrue(selector.cost(PI, Effort.WHEELCHAIR) > selector.cost(PI, Effort.WALKING))
        assertEquals(3.0, selector.cost(PI, Effort.WALKING), 1e-9)
    }

    @Test
    fun `the information-seeking prefix walks toward the deciding sign`() {
        // On the middle corridor at x = 18 facing east, floors 5 and 6 differ 12 m ahead:
        // ISE DEPARTMENT OFFICE against DEPARTMENT OFFICE.
        val hyps = twoFloors(18.0, -PI / 2, z = 18.0)
        val long = listOf(Step(0.0, 16.0))
        val short = listOf(Step(0.0, 6.0))
        val longBits = selector.prefixInformation(hyps, long, defaultLoc)
        assertTrue(longBits > 0.3, "bits along the long prefix $longBits")
        val (chosen, _) = selector.choosePrefix(hyps, listOf(short, long), defaultLoc)!!
        assertEquals(long, chosen)
    }
}
