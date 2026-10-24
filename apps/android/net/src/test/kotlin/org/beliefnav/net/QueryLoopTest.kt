package org.beliefnav.net

import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.Intrinsics
import org.beliefnav.contracts.api.LocalizeHypothesis
import org.beliefnav.contracts.api.LocalizeLatency
import org.beliefnav.contracts.api.LocalizeMeta
import org.beliefnav.contracts.api.LocalizeResponse
import org.beliefnav.contracts.api.Priority
import org.beliefnav.frames.Mat3
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNotNull
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.util.concurrent.Executor
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

class QueryLoopTest {
    private val s = 1_000_000_000L
    private val good = FrameCheck(tracking = true, angularSpeedDegS = 5.0, pitchDeg = 0.0)
    private val k = Intrinsics(500.0, 500.0, 320.0, 240.0, 640, 480)
    private val pose = Se3(Mat3.IDENTITY, Vec3(1.0, 1.4, -2.0))

    private class Queue : Executor {
        val jobs = ArrayDeque<Runnable>()

        override fun execute(command: Runnable) {
            jobs.add(command)
        }

        fun runAll() {
            while (jobs.isNotEmpty()) jobs.removeFirst().run()
        }
    }

    private fun answer(
        meta: LocalizeMeta,
        floors: List<Int>,
        totalMs: Double = 100.0,
    ) = LocalizeOutcome.Answer(
        LocalizeResponse(
            requestId = meta.requestId,
            mapVersion = meta.mapVersion,
            latencyMs = LocalizeLatency(10.0, 70.0, 10.0, totalMs),
            hypotheses =
                floors.map {
                    LocalizeHypothesis(List(16) { 0.0 }, List(36) { 0.0 }, it, "n1", 150, 0.8, 0.5, 0.1, 1.2, 0.9)
                },
        ),
        rttMs = totalMs + 20.0,
    )

    private fun frame(tNs: Long) = QueryFrame(tNs, pose, k, ByteArray(1000), 12.0)

    @Test
    fun `a ticket carries the frame's own pose to the server and frees its slot after the answer`() {
        val net = Queue()
        val sent = mutableListOf<LocalizeMeta>()
        val records = mutableListOf<QueryRecord>()
        var id = 0
        val loop =
            QueryLoop(
                QueryScheduler(),
                "dev1",
                "v3",
                { m, _ -> answer(m, listOf(5)).also { sent += m } },
                net,
                { null },
                { records += it },
                requestIds = { "r${id++}" },
            )
        val t = loop.take(0, good, 0.0)
        assertNotNull(t)
        assertEquals(Priority.COLD, t!!.priority)
        // One request in flight: nothing more until it is answered.
        assertNull(loop.take(2 * s, good, 0.0))
        loop.send(t, frame(0))
        net.runAll()
        val m = sent.single()
        assertEquals("v3", m.mapVersion)
        assertEquals(0L, m.tNs)
        assertEquals(pose.toRowMajor().toList(), m.arFromCamGl)
        // Identity camera: gravity points along the camera's minus y.
        assertEquals(listOf(0.0, -1.0, 0.0), m.gravityCamGl)
        assertEquals("answer", records.single().outcome)
        assertEquals(1000, records.single().jpegBytes)
        val next = loop.take(2 * s, good, 0.0)
        assertEquals(Priority.NORMAL, next!!.priority)
        loop.send(next, frame(2 * s))
        net.runAll()
        assertEquals("r0", sent[1].previousRequestId)
    }

    @Test
    fun `a 409 installs the current map and the next query is cold`() {
        val net = Queue()
        val installed = mutableListOf<String>()
        var conflict = true
        val loop =
            QueryLoop(
                QueryScheduler(),
                "dev1",
                "v2",
                { m, _ -> if (conflict) LocalizeOutcome.MapChanged("v3") else answer(m, listOf(5)) },
                net,
                { v -> v.also { installed += it } },
                {},
            )
        loop.send(loop.take(0, good, 0.0)!!, frame(0))
        net.runAll()
        assertEquals(listOf("v3"), installed)
        assertEquals("v3", loop.mapVersion)
        conflict = false
        val t = loop.take(2 * s, good, 0.0)
        assertEquals(Priority.COLD, t!!.priority)
    }

    @Test
    fun `a dropped ticket frees its slot and errors become unavailable records`() {
        val net = Queue()
        val records = mutableListOf<QueryRecord>()
        val loop =
            QueryLoop(QueryScheduler(), "dev1", "v3", { _, _ -> throw IllegalStateException("boom") }, net, { null }, { records += it })
        loop.drop(loop.take(0, good, 0.0)!!)
        val t = loop.take(2 * s, good, 0.0)
        assertNotNull(t)
        loop.send(t!!, frame(2 * s))
        net.runAll()
        assertEquals("unavailable", records.single().outcome)
        assertNotNull(loop.take(4 * s, good, 0.0))
    }

    @Test
    fun `the frame held through an outage is sent again after the first answer, while fresh`() {
        val net = Queue()
        val calls = mutableListOf<LocalizeMeta>()
        val sentIds = mutableListOf<String>()
        var reachable = false
        var id = 0
        val loop =
            QueryLoop(
                QueryScheduler(),
                "dev1",
                "v3",
                { m, _ ->
                    calls += m
                    if (reachable) answer(m, listOf(5)) else LocalizeOutcome.Unavailable(null, "SocketTimeoutException")
                },
                net,
                { null },
                {},
                requestIds = { "r${id++}" },
                onSent = { sentIds += it.requestId },
            )
        loop.send(loop.take(0, good, 0.0)!!, frame(0))
        net.runAll()
        loop.send(loop.take(2 * s, good, 0.0)!!, frame(2 * s))
        net.runAll()
        reachable = true
        loop.send(loop.take(4 * s, good, 0.0)!!, frame(4 * s))
        net.runAll()
        // Only the newest unanswered frame (2 s) is resent, under a new id, after the 4 s answer.
        assertEquals(listOf(0L, 2 * s, 4 * s, 2 * s), calls.map { it.tNs })
        assertEquals(listOf("r0", "r1", "r2", "r3"), calls.map { it.requestId })
        assertEquals(calls.map { it.requestId }, sentIds)
        // The slot is free again once the resent request is answered.
        assertNotNull(loop.take(6 * s, good, 0.0))
    }

    @Test
    fun `a held frame older than the queue limit is not sent again`() {
        val net = Queue()
        val calls = mutableListOf<Long>()
        var reachable = false
        val loop =
            QueryLoop(
                QueryScheduler(),
                "dev1",
                "v3",
                { m, _ ->
                    calls += m.tNs
                    if (reachable) answer(m, listOf(5)) else LocalizeOutcome.Unavailable(503, "no calibrators")
                },
                net,
                { null },
                {},
            )
        loop.send(loop.take(0, good, 0.0)!!, frame(0))
        net.runAll()
        reachable = true
        // QueryConfig.queuedMaxAgeS is 10 s.
        loop.send(loop.take(11 * s, good, 0.0)!!, frame(11 * s))
        net.runAll()
        assertEquals(listOf(0L, 11 * s), calls)
    }

    @Test
    fun `records serialise without the image and the summary counts them`() {
        val meta = LocalizeMeta("v3", "dev1", "r0", Priority.NORMAL, 0, k, List(16) { 0.0 }, listOf(0.0, -1.0, 0.0))
        val a = (answer(meta, listOf(5, 6), totalMs = 100.0))
        val records =
            listOf(
                QueryRecord(meta, 1000, 12.0, 0, "answer", 200, a.rttMs, response = a.response),
                QueryRecord(meta, 1000, 12.0, 0, "answer", 200, 140.0, response = answer(meta, emptyList(), 120.0).response),
                QueryRecord(meta, 1000, 12.0, 0, "unavailable", null, detail = "ConnectException"),
                QueryRecord(meta, 1000, 12.0, 0, "superseded", 410),
            )
        val json = ContractJson.encodeToString(QueryRecord.serializer(), records[0])
        assertTrue("\"jpeg_bytes\":1000" in json && "T_A_Cgl" in json)
        val sum = QuerySummary.of(records)
        assertEquals(4, sum.sent)
        assertEquals(2, sum.answered)
        assertEquals(1, sum.located)
        assertEquals(1, sum.unavailable)
        assertEquals(1, sum.superseded)
        assertEquals(120.0, sum.rttMsP50)
        assertEquals(140.0, sum.rttMsP95)
        assertEquals(mapOf(5 to 1), sum.bestFloors)
        assertNull(QuerySummary.percentile(emptyList(), 0.5))
    }

    @Test
    fun `the frame gate measures turning and walking from consecutive poses`() {
        val g = FrameGate()
        val dt = s / 30

        fun yaw(a: Double) = Mat3.fromRows(listOf(listOf(cos(a), 0.0, sin(a)), listOf(0.0, 1.0, 0.0), listOf(-sin(a), 0.0, cos(a))))
        assertEquals(0.0, g.update(0, Se3(yaw(0.0), Vec3.ZERO), true).angularSpeedDegS)
        // 3 degrees in one frame at 30 fps is 90 degrees per second.
        val turning = g.update(dt, Se3(yaw(3.0 * PI / 180), Vec3(0.3, 0.5, 0.4)), true)
        assertEquals(90.0, turning.angularSpeedDegS, 1e-5)
        assertEquals(0.0, turning.pitchDeg, 1e-9)
        // Height changes do not count as walking.
        assertEquals(0.5, g.walkedM, 1e-9)
        g.update(2 * dt, Se3(yaw(3.0 * PI / 180), Vec3(9.0, 0.0, 9.0)), false)
        g.update(3 * dt, Se3(yaw(3.0 * PI / 180), Vec3(9.0, 0.0, 10.0)), true)
        assertEquals(0.5, g.walkedM, 1e-9)
    }
}
