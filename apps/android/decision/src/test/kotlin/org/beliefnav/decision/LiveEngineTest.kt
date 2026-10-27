package org.beliefnav.decision

import org.beliefnav.contracts.api.LocalizeHypothesis
import org.beliefnav.contracts.api.LocalizeLatency
import org.beliefnav.contracts.api.LocalizeResponse
import org.beliefnav.contracts.api.OcrString
import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.eventlog.ArPose
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.eventlog.LocalizeResult
import org.beliefnav.contracts.eventlog.LocalizeSent
import org.beliefnav.contracts.eventlog.OcrResult
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.contracts.eventlog.TrackingChange
import org.beliefnav.contracts.eventlog.TrackingState
import org.beliefnav.contracts.eventlog.UserAction
import org.beliefnav.contracts.eventlog.UserActionKind
import org.beliefnav.frames.Pose4
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.cvFromGl
import org.beliefnav.frames.rotX
import org.beliefnav.frames.rotY
import org.beliefnav.frames.rotZ
import org.beliefnav.map.BundleLoader
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File
import kotlin.math.PI

class LiveEngineTest {
    private val map = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))
    private val t0 = 1_000_000_000_000L
    private val frameNs = 33_333_333L

    // LAB 5 on floor 4: far enough that the walk never arrives.
    private fun engine(inputs: MutableList<Event> = mutableListOf()) =
        LiveEngine(
            EngineSession(map, destination = "F4-D-LAB5", device = "SM-A566E", appVersion = "0.1.0"),
            "live-test",
            onInput = { inputs += it },
        )

    @Test
    fun `frames start the session and reach the engine at the pose period`() {
        val inputs = mutableListOf<Event>()
        val live = engine(inputs)
        live.user(UserActionKind.DESTINATION_SELECTED, "F5-D-CR508")
        assertTrue(inputs.isEmpty())
        val pose = Se3.IDENTITY
        // One second at 30 fps.
        for (i in 0 until 30) live.frame(t0 + i * frameNs, pose, tracking = true)
        // The log's first line names the phone, the app and the map (D-0229).
        val start = inputs[0] as SessionStart
        assertEquals(listOf("SM-A566E", "0.1.0", map.mapVersion), listOf(start.device, start.appVersion, start.mapVersion))
        assertEquals(UserAction(t0, UserActionKind.DESTINATION_SELECTED, "F5-D-CR508"), inputs[1])
        assertEquals(TrackingChange(t0, TrackingState.TRACKING), inputs[2])
        // Poses at least 0.1 s apart, as session_replay picks them: every 4th frame at 30 fps.
        val poses = inputs.filterIsInstance<ArPose>()
        assertEquals(8, poses.size)
        // A query frame and a tracking change always give a pose.
        live.frame(t0 + 30 * frameNs, pose, tracking = true, queryFrame = true)
        live.frame(t0 + 31 * frameNs, pose, tracking = false, failureReason = "EXCESSIVE_MOTION")
        val tail = inputs.takeLast(3)
        assertEquals(ArPose::class, tail[0]::class)
        assertEquals(TrackingChange(t0 + 31 * frameNs, TrackingState.PAUSED, "EXCESSIVE_MOTION"), tail[1])
        assertEquals(TrackingState.PAUSED, (tail[2] as ArPose).tracking)
    }

    @Test
    fun `requests and answers take the newest frame time, so times never decrease`() {
        val inputs = mutableListOf<Event>()
        val live = engine(inputs)
        assertTrue(live.sent("r0", Priority.COLD, t0, Se3.IDENTITY.toRowMajor().toList()).isEmpty())
        assertTrue(inputs.isEmpty())
        live.frame(t0, Se3.IDENTITY, tracking = true, queryFrame = true)
        live.frame(t0 + 5 * frameNs, Se3.IDENTITY, tracking = true)
        live.sent("r0", Priority.COLD, t0, Se3.IDENTITY.toRowMajor().toList())
        // A frame older than the newest is ignored.
        live.frame(t0 + 2 * frameNs, Se3.IDENTITY, tracking = true)
        live.result("r0", 0, -1.0, error = "SocketTimeoutException")
        val sent = inputs.filterIsInstance<LocalizeSent>().single()
        val result = inputs.filterIsInstance<LocalizeResult>().single()
        assertEquals(t0 + 5 * frameNs, sent.tNs)
        assertEquals(t0, sent.frameTNs)
        assertEquals(t0 + 5 * frameNs, result.tNs)
        assertEquals(0.0, result.rttMs)
        assertEquals(inputs.map { it.tNs }.sorted(), inputs.map { it.tNs })
    }

    @Test
    fun `text reads go in at the newest frame time with their own frame`() {
        val inputs = mutableListOf<Event>()
        val live = engine(inputs)
        assertTrue(live.ocr(t0, emptyList(), highRes = true).isEmpty())
        live.frame(t0, Se3.IDENTITY, tracking = true, queryFrame = true)
        live.frame(t0 + 3 * frameNs, Se3.IDENTITY, tracking = true)
        live.ocr(t0, listOf(OcrString("CR 504", 0.9, listOf(1.0, 2.0, 3.0, 4.0))), highRes = true)
        val read = inputs.filterIsInstance<OcrResult>().single()
        assertEquals(t0 + 3 * frameNs, read.tNs)
        assertEquals(t0, read.frameTNs)
        assertTrue(read.highRes)
        assertEquals("CR 504", read.strings.single().text)
    }

    @Test
    fun `live answers commit the belief on floor 5 and the guidance follows`() {
        val live = engine()
        // The camera walks east on floor 5 of the simulated PJ block; ARCore's world is offset from M.
        val mapFromAr = Pose4(3.0, 18.0, 0.0, PI / 2)
        var t = t0
        var x = 12.0
        var req = 0

        fun camMap() = Se3(rotY(-PI / 2) * rotX(-0.17) * rotZ(PI / 2), Vec3(x, 19.4, 0.0))

        fun camAr() = mapFromAr.toSe3().inverse() * camMap()
        repeat(15) {
            // A query every 1.5 s, answered 300 ms later, while walking at 1 m/s.
            val frameT = t
            val pose = camAr()
            live.frame(frameT, pose, tracking = true, queryFrame = true)
            val id = "r${req++}"
            live.sent(id, Priority.NORMAL, frameT, pose.toRowMajor().toList())
            repeat(45) { i ->
                t += frameNs
                x += 1.0 / 30
                live.frame(t, camAr(), tracking = true)
                if (i == 9) {
                    val cov = DoubleArray(36).also { c -> for (k in 0..2) c[k * 7] = 0.01 }.also { c -> for (k in 3..5) c[k * 7] = 4e-4 }
                    val cam = mapFromAr.toSe3() * pose
                    val h =
                        LocalizeHypothesis(
                            cvFromGl(cam).toRowMajor().toList(),
                            cov.toList(),
                            5,
                            map.nearestPlace(cam.translation, 5)!!.id,
                            150,
                            0.5,
                            0.8,
                            0.0,
                            1.5,
                            0.75,
                        )
                    live.result(id, 200, 300.0, LocalizeResponse(id, map.mapVersion, LocalizeLatency(1.0, 1.0, 1.0, 3.0), listOf(h)))
                }
            }
        }
        val d = live.lastDecision!!
        assertTrue(d.state in setOf(GuidanceState.COMMITTED, GuidanceState.VERIFYING, GuidanceState.REALIGNING), "state ${d.state}")
        assertEquals(5, d.committedFloor)
    }
}
