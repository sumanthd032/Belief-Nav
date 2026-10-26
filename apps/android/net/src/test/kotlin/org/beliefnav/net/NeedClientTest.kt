package org.beliefnav.net

import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.FeedbackRequest
import org.beliefnav.contracts.api.NeedRequest
import org.beliefnav.contracts.api.NeedStatus
import org.beliefnav.contracts.api.VerifyAnswer
import org.beliefnav.contracts.api.VerifyMeta
import org.beliefnav.contracts.config.QueryConfig
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertInstanceOf
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test
import java.io.File

/** The need and arrival-check client against a fake HTTPS server (S12.6, S12.5). */
class NeedClientTest {
    private val fixtures = File(System.getProperty("beliefnav.fixtures"), "payloads/api")
    private val cert = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
    private val server = MockWebServer()
    private val sleeps = mutableListOf<Long>()
    private val need = ContractJson.decodeFromString(NeedRequest.serializer(), File(fixtures, "NeedRequest.printing.json").readText())
    private val meta = ContractJson.decodeFromString(VerifyMeta.serializer(), File(fixtures, "VerifyMeta.open.json").readText())

    @BeforeEach
    fun start() {
        server.useHttps(
            HandshakeCertificates
                .Builder()
                .heldCertificate(cert)
                .build()
                .sslSocketFactory(),
        )
        server.start()
    }

    @AfterEach
    fun stop() = server.close()

    private fun client(): NeedClient {
        val e = ServerEndpoint(server.url("/"), setOf(PinnedTrustManager.spkiPin(cert.certificate)))
        val cfg = QueryConfig(needTimeoutS = 1.0)
        return NeedClient(e.baseUrl, "key-1", pinnedClient(e, cfg.needTimeoutS), cfg, sleep = { sleeps += it })
    }

    private fun reply(
        code: Int,
        body: String = "",
    ) = server.enqueue(
        MockResponse
            .Builder()
            .code(code)
            .body(body)
            .build(),
    )

    @Test
    fun `a need is sent as JSON with the key and its answer decoded`() {
        reply(200, File(fixtures, "NeedResponse.ok.json").readText())
        val out = client().need(need)
        val answer = (out as ServiceOutcome.Answer).response
        assertEquals(NeedStatus.OK, answer.status)
        assertTrue(answer.candidates.isNotEmpty())
        val req = server.takeRequest()
        assertEquals("/v1/need", req.url.encodedPath)
        assertEquals("key-1", req.headers["X-API-Key"])
        assertEquals(need, ContractJson.decodeFromString(NeedRequest.serializer(), req.body!!.utf8()))
    }

    @Test
    fun `a clarifying question comes back as such`() {
        reply(200, File(fixtures, "NeedResponse.clarify.json").readText())
        val answer = (client().need(need) as ServiceOutcome.Answer).response
        assertEquals(NeedStatus.CLARIFY, answer.status)
        assertTrue(answer.options.orEmpty().isNotEmpty())
    }

    @Test
    fun `an arrival check sends the meta and the frame`() {
        reply(200, File(fixtures, "VerifyResponse.yes.json").readText())
        val out = client().verify(meta, byteArrayOf(0xFF.toByte(), 0xD8.toByte(), 1))
        assertEquals(VerifyAnswer.YES, (out as ServiceOutcome.Answer).response.answer)
        val req = server.takeRequest()
        assertEquals("/v1/verify", req.url.encodedPath)
        val body = req.body!!.utf8()
        assertTrue("name=\"meta\"" in body && meta.sceneNode in body && "name=\"image\"" in body)
    }

    @Test
    fun `feedback is sent as JSON and a 204 is an answer`() {
        val survey = ContractJson.decodeFromString(FeedbackRequest.serializer(), File(fixtures, "FeedbackRequest.survey.json").readText())
        reply(204)
        assertInstanceOf(ServiceOutcome.Answer::class.java, client().feedback(survey))
        val req = server.takeRequest()
        assertEquals("/v1/feedback", req.url.encodedPath)
        assertEquals(survey, ContractJson.decodeFromString(FeedbackRequest.serializer(), req.body!!.utf8()))
        reply(409, "{\"error\":\"map_version_mismatch\",\"current_map_version\":\"v2\"}")
        assertEquals(ServiceOutcome.MapChanged("v2"), client().feedback(survey))
    }

    @Test
    fun `a server out of reach is final at once`() {
        val c = client()
        server.close()
        val out = c.need(need)
        assertInstanceOf(ServiceOutcome.Unavailable::class.java, out)
        assertTrue(sleeps.isEmpty())
    }

    @Test
    fun `a map change and refusals are final, 503 is retried`() {
        reply(409, File(fixtures, "MapVersionConflict.default.json").readText())
        reply(401, "{\"detail\": \"no key\"}")
        val c = client()
        assertInstanceOf(ServiceOutcome.MapChanged::class.java, c.need(need))
        assertEquals(401, (c.need(need) as ServiceOutcome.Rejected).status)
        assertTrue(sleeps.isEmpty())
        repeat(4) { reply(503, "{\"detail\": \"loading\"}") }
        assertEquals(503, (c.need(need) as ServiceOutcome.Unavailable).status)
        assertEquals(listOf(500L, 1000L, 2000L), sleeps)
    }
}
