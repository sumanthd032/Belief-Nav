package org.beliefnav.app

import org.beliefnav.app.need.ArrivalCheck
import org.beliefnav.app.need.checkOutcome
import org.beliefnav.app.need.questionFor
import org.beliefnav.app.need.verifyMeta
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.QuestionTemplate
import org.beliefnav.contracts.api.VerifyMeta
import org.beliefnav.contracts.api.VerifyNext
import org.beliefnav.contracts.api.VerifyResponse
import org.beliefnav.contracts.map.SceneKind
import org.beliefnav.net.ServiceOutcome
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test
import java.io.File

/** The phone's side of the arrival check (S12.5, D-0205). */
class ArrivalCheckTest {
    private val fixtures = File(System.getProperty("beliefnav.fixtures"), "payloads/api")
    private val yes = ContractJson.decodeFromString(VerifyResponse.serializer(), File(fixtures, "VerifyResponse.yes.json").readText())

    @Test
    fun `the request carries the place, its question and its prior`() {
        val fixture = ContractJson.decodeFromString(VerifyMeta.serializer(), File(fixtures, "VerifyMeta.open.json").readText())
        val m =
            verifyMeta(
                fixture.sceneNode,
                QuestionTemplate.OPEN,
                0.846,
                fixture.ocr,
                fixture.mapVersion,
                fixture.requestId,
            )
        assertEquals(fixture, m)
    }

    @Test
    fun `rooms are asked whether they are open, other places whether they are there`() {
        assertEquals(QuestionTemplate.OPEN, questionFor(SceneKind.ROOM))
        assertEquals(QuestionTemplate.PRESENT, questionFor(SceneKind.POI))
        assertEquals(QuestionTemplate.PRESENT, questionFor(null))
    }

    @Test
    fun `the server's step decides, and without an answer the person does`() {
        val t = QuestionTemplate.OPEN
        assertEquals(ArrivalCheck.Confirmed(t), checkOutcome(ServiceOutcome.Answer(yes, 30.0), "Copy counter", t))
        val no = yes.copy(next = VerifyNext.NEXT)
        assertEquals(ArrivalCheck.Failed("Copy counter", t), checkOutcome(ServiceOutcome.Answer(no, 30.0), "Copy counter", t))
        val ask = yes.copy(next = VerifyNext.ASK)
        assertEquals(ArrivalCheck.Ask(t), checkOutcome(ServiceOutcome.Answer(ask, 30.0), "Copy counter", t))
        assertEquals(ArrivalCheck.Ask(t), checkOutcome(ServiceOutcome.Unavailable(null, "timeout"), "Copy counter", t))
        assertEquals(ArrivalCheck.Ask(t), checkOutcome(ServiceOutcome.MapChanged("v2"), "Copy counter", t))
    }

    @Test
    fun `an older server's answer without a step leaves the decision to the person`() {
        val old = """{"request_id": "r1", "p_yes": 0.9, "answer": "YES", "evidence": "open"}"""
        assertEquals(VerifyNext.ASK, ContractJson.decodeFromString(VerifyResponse.serializer(), old).next)
    }
}
