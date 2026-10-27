package org.beliefnav.app

import kotlinx.coroutines.test.runTest
import org.beliefnav.app.need.NeedQuery
import org.beliefnav.app.need.NeedState
import org.beliefnav.app.need.inPlanOrder
import org.beliefnav.app.need.needRequest
import org.beliefnav.app.need.needServiceUp
import org.beliefnav.app.need.needState
import org.beliefnav.app.need.remainingOrder
import org.beliefnav.app.need.waitForNeedService
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.BeliefPlace
import org.beliefnav.contracts.api.HealthResponse
import org.beliefnav.contracts.api.NeedRequest
import org.beliefnav.contracts.api.NeedResponse
import org.beliefnav.contracts.config.NeedFlowConfig
import org.beliefnav.net.ServiceOutcome
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File
import java.time.ZoneId
import java.time.ZonedDateTime

/** The phone's side of a need search (S12.6, D-0204). */
class NeedFlowTest {
    private val fixtures = File(System.getProperty("beliefnav.fixtures"), "payloads/api")
    private val ok = ContractJson.decodeFromString(NeedResponse.serializer(), File(fixtures, "NeedResponse.ok.json").readText())
    private val ist = ZonedDateTime.of(2026, 10, 12, 10, 15, 0, 123_000_000, ZoneId.of("Asia/Kolkata"))

    @Test
    fun `the request carries the need, the belief and local time with its offset`() {
        val q = NeedQuery("I need to print my assignment", "black and white", stepFree = true)
        val belief = listOf(BeliefPlace("F3-C-07", 3, 0.66), BeliefPlace("F2-C-07", 2, 0.34))
        val r =
            needRequest(q, belief, "bmsce_ise-v0.1-0f3a9c21", "s-20261011-01", ist, requestId = "6f1c2d3e-4a5b-4c6d-8e7f-001122334457")
        val fixture = ContractJson.decodeFromString(NeedRequest.serializer(), File(fixtures, "NeedRequest.printing.json").readText())
        assertEquals(fixture, r)
        assertEquals("2026-10-12T10:15:00+05:30", r.timeLocal)
    }

    @Test
    fun `an unknown position is an empty belief and a first question has no answer`() {
        val r = needRequest(NeedQuery("water", null, stepFree = false), emptyList(), "v", "s", ist)
        assertEquals(emptyList<BeliefPlace>(), r.belief)
        assertNull(r.clarificationAnswer)
    }

    @Test
    fun `outcomes become screen states`() {
        assertEquals(NeedState.Answered(ok, false), needState(ServiceOutcome.Answer(ok, 12.0), positionKnown = false))
        assertEquals(NeedState.MapChanged, needState(ServiceOutcome.MapChanged("v2"), true))
        assertEquals(NeedState.Offline, needState(ServiceOutcome.Unavailable(null, "timeout"), true))
        assertEquals(NeedState.Offline, needState(ServiceOutcome.Rejected(422, "bad"), true))
    }

    @Test
    fun `the list follows the plan and a re-plan skips places already tried`() {
        // The fixture's set lists the xerox first; its plan visits the library first.
        assertEquals(listOf("F2-R-LIB", "F1-R-XEROX"), inPlanOrder(ok).map { it.sceneNode })
        assertEquals(listOf("F1-R-XEROX"), remainingOrder(ok, setOf("F2-R-LIB")))
    }

    @Test
    fun `need search counts as back once the server names its need model`() {
        val h = ContractJson.decodeFromString(HealthResponse.serializer(), File(fixtures, "HealthResponse.ok.json").readText())
        assertFalse(needServiceUp(h))
        assertTrue(needServiceUp(h.copy(modelHashes = h.modelHashes + ("need_model" to "vllm:Qwen/Qwen3-VL-8B-Instruct-FP8"))))
    }

    @Test
    fun `the offline check stops at the first yes, or after its count`() =
        runTest {
            val cfg = NeedFlowConfig()
            var asked = 0
            assertTrue(waitForNeedService(cfg) { ++asked == 3 })
            assertEquals(3, asked)
            asked = 0
            assertFalse(
                waitForNeedService(cfg) {
                    asked += 1
                    false
                },
            )
            assertEquals(cfg.offlineProbeCount, asked)
        }
}
