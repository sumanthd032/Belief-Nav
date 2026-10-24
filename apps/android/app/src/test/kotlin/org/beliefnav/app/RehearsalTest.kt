package org.beliefnav.app

import org.beliefnav.app.live.RehearsalConfig
import org.beliefnav.app.live.RehearsalServer
import org.beliefnav.contracts.api.Intrinsics
import org.beliefnav.contracts.api.LocalizeMeta
import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.decision.EngineSession
import org.beliefnav.decision.LiveEngine
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.cvFromGl
import org.beliefnav.frames.rotX
import org.beliefnav.frames.rotY
import org.beliefnav.frames.rotZ
import org.beliefnav.frames.viewDirection
import org.beliefnav.frames.viewHeading
import org.beliefnav.map.BundleLoader
import org.beliefnav.net.LocalizeOutcome
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File
import kotlin.math.PI

/** The home rehearsal stand-in server and the live engine it drives. */
class RehearsalTest {
    private val map = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))
    private val start = "F5-C-03"

    // Looking east, along +x: heading h looks along (-sin h, 0, -cos h).
    private val east = -PI / 2
    private val k = Intrinsics(500.0, 500.0, 320.0, 240.0, 640, 480)

    // A portrait phone in some ARCore world, tilted down a little.
    private val camA0 = Se3(rotY(0.7) * rotX(-0.1) * rotZ(PI / 2), Vec3(0.5, 1.2, -0.3))

    private fun meta(
        id: String,
        cam: Se3,
    ) = LocalizeMeta(map.mapVersion, "test", id, Priority.NORMAL, 0, k, cam.toRowMajor().toList(), listOf(0.0, -1.0, 0.0))

    private fun answerPose(o: LocalizeOutcome): Se3 {
        val h = (o as LocalizeOutcome.Answer).response.hypotheses.single()
        // F = diag(1, -1, -1) is its own inverse, so the same product turns C_cv back into C_gl.
        return cvFromGl(Se3.fromRowMajor(h.mapFromCamCv.toDoubleArray()))
    }

    @Test
    fun `the first query sits at the start, later ones follow the ARCore track`() {
        val server = RehearsalServer(map, start, east, sleep = {})
        val node = map.nodes.getValue(start)
        val first = answerPose(server.localize(meta("r0", camA0), ByteArray(0)))
        assertEquals(node.xyz[0], first.translation.x, 1e-9)
        assertEquals(map.floorY.getValue(node.floor) + RehearsalConfig().eyeHeightM, first.translation.y, 1e-9)
        assertEquals(node.xyz[2], first.translation.z, 1e-9)
        assertEquals(east, viewHeading(first.rotation), 1e-9)
        // Two metres forward in ARCore's world is two metres east in the map.
        val ahead = Se3(camA0.rotation, camA0.translation + viewDirection(viewHeading(camA0.rotation)) * 2.0)
        val o = server.localize(meta("r1", ahead), ByteArray(0))
        val second = answerPose(o)
        assertEquals(node.xyz[0] + 2.0, second.translation.x, 1e-9)
        assertEquals(node.xyz[2], second.translation.z, 1e-9)
        val h = (o as LocalizeOutcome.Answer).response.hypotheses.single()
        assertEquals(node.floor, h.floor)
        assertEquals("r1", o.response.requestId)
    }

    @Test
    fun `rehearsal answers commit the live belief on the start floor`() {
        val server = RehearsalServer(map, start, east, sleep = {})
        val live = LiveEngine(EngineSession(map, destination = "F4-D-LAB5"), "rehearsal-test")
        val frameNs = 33_333_333L
        var t = 1_000_000_000_000L
        var cam = camA0
        val forward = viewDirection(viewHeading(camA0.rotation))
        repeat(12) { q ->
            val id = "r$q"
            live.frame(t, cam, tracking = true, queryFrame = true)
            live.sent(id, Priority.NORMAL, t, cam.toRowMajor().toList())
            val answer = server.localize(meta(id, cam), ByteArray(0)) as LocalizeOutcome.Answer
            repeat(45) { i ->
                t += frameNs
                cam = Se3(cam.rotation, cam.translation + forward * (1.0 / 30))
                live.frame(t, cam, tracking = true)
                if (i == 5) live.result(id, 200, answer.rttMs, answer.response)
            }
        }
        val d = live.lastDecision!!
        assertTrue(d.state == GuidanceState.COMMITTED || d.state == GuidanceState.REALIGNING, "state ${d.state}")
        assertEquals(map.nodes.getValue(start).floor, d.committedFloor)
    }

    @Test
    fun `a look-alike rehearsal names two floors until a prompt's query, then commits`() {
        val server = RehearsalServer(map, start, east, lookAlike = true, sleep = {})
        val live = LiveEngine(EngineSession(map, destination = "F4-D-LAB5"), "look-alike-test")
        val floor = map.nodes.getValue(start).floor
        val frameNs = 33_333_333L
        var t = 1_000_000_000_000L
        var q = 0

        fun query(priority: Priority): List<Int> {
            val id = "r${q++}"
            live.frame(t, camA0, tracking = true, queryFrame = true)
            live.sent(id, priority, t, camA0.toRowMajor().toList())
            val m = meta(id, camA0).copy(priority = priority)
            val answer = server.localize(m, ByteArray(0)) as LocalizeOutcome.Answer
            repeat(45) { i ->
                t += frameNs
                live.frame(t, camA0, tracking = true)
                if (i == 5) live.result(id, 200, answer.rttMs, answer.response)
            }
            return answer.response.hypotheses.map { it.floor }
        }
        repeat(8) { assertEquals(listOf(floor, floor + 1), query(Priority.NORMAL)) }
        assertEquals(null, live.lastDecision!!.committedFloor)
        assertEquals(listOf(floor), query(Priority.ACTIVE))
        repeat(8) { assertEquals(listOf(floor), query(Priority.NORMAL)) }
        assertEquals(floor, live.lastDecision!!.committedFloor)
    }
}
