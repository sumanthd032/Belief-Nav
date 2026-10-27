package org.beliefnav.net

import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.BuildingInfo
import org.beliefnav.contracts.api.HealthStatus
import org.beliefnav.contracts.api.LocalizeMeta
import org.beliefnav.contracts.config.QueryConfig
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertInstanceOf
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import java.io.File
import java.io.IOException
import java.security.MessageDigest

/** The client against a fake HTTPS server with its own key (P4.1). */
class LocalizeClientTest {
    private val fixtures = File(System.getProperty("beliefnav.fixtures"), "payloads/api")
    private val cert = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
    private val server = MockWebServer()
    private val sleeps = mutableListOf<Long>()
    private val meta = ContractJson.decodeFromString(LocalizeMeta.serializer(), File(fixtures, "LocalizeMeta.full.json").readText())
    private val answer = File(fixtures, "LocalizeResponse.two_floors.json").readText()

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

    private fun endpoint(pin: String = PinnedTrustManager.spkiPin(cert.certificate)) = ServerEndpoint(server.url("/"), setOf(pin))

    private fun client(
        e: ServerEndpoint = endpoint(),
        cfg: QueryConfig = QueryConfig(timeoutS = 1.0),
    ) = LocalizeClient(e.baseUrl, "key-1", pinnedClient(e, cfg.timeoutS), cfg, sleep = { sleeps += it })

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
    fun `an answer is decoded and the request carries the key, meta and image`() {
        reply(200, answer)
        val out = client().localize(meta, byteArrayOf(0xFF.toByte(), 0xD8.toByte(), 1, 2))
        assertInstanceOf(LocalizeOutcome.Answer::class.java, out)
        assertEquals(0.746, (out as LocalizeOutcome.Answer).response.calibrator!!.priorCorrect)
        val req = server.takeRequest()
        assertEquals("/v1/localize", req.url.encodedPath)
        assertEquals("key-1", req.headers["X-API-Key"])
        val body = req.body!!.utf8()
        assertTrue("name=\"meta\"" in body && meta.requestId in body && "name=\"image\"" in body)
    }

    @Test
    fun `fields a newer server adds do not break the app`() {
        reply(200, answer.trimEnd().removeSuffix("}") + ", \"added_later\": 1}")
        assertInstanceOf(LocalizeOutcome.Answer::class.java, client().localize(meta, ByteArray(4)))
    }

    @Test
    fun `409, 410 and other refusals are final`() {
        reply(409, File(fixtures, "MapVersionConflict.default.json").readText())
        reply(410, "{\"detail\": \"replaced\"}")
        reply(401, "{\"detail\": \"no key\"}")
        val c = client()
        assertInstanceOf(LocalizeOutcome.MapChanged::class.java, c.localize(meta, ByteArray(4)))
        assertEquals(LocalizeOutcome.Superseded, c.localize(meta, ByteArray(4)))
        assertEquals(401, (c.localize(meta, ByteArray(4)) as LocalizeOutcome.Rejected).status)
        assertEquals(3, server.requestCount)
        assertTrue(sleeps.isEmpty())
    }

    @Test
    fun `503 is retried with backoff, then reported unavailable`() {
        repeat(4) { reply(503, "{\"detail\": \"no calibrators\"}") }
        val out = client().localize(meta, ByteArray(4))
        assertEquals(503, (out as LocalizeOutcome.Unavailable).status)
        assertEquals(4, server.requestCount)
        assertEquals(listOf(500L, 1000L, 2000L), sleeps)
        reply(503)
        reply(200, answer)
        assertInstanceOf(LocalizeOutcome.Answer::class.java, client().localize(meta, ByteArray(4)))
    }

    @Test
    fun `a server with another key is refused`() {
        reply(200, answer)
        val out = client(endpoint(pin = "sha256/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")).localize(meta, ByteArray(4))
        assertEquals(null, (out as LocalizeOutcome.Unavailable).status)
        assertEquals(0, server.requestCount)
    }

    @Test
    fun `the bundle is checked against its size and hash`() {
        val bytes = "a bundle".toByteArray()
        val sha = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        val info = BuildingInfo("bmsce_pj", "bmsce_pj_v3-ccfe7001", listOf(5, 6), bytes.size.toLong(), sha)
        server.enqueue(
            MockResponse
                .Builder()
                .code(200)
                .body(okio.Buffer().write(bytes))
                .build(),
        )
        assertEquals("a bundle", String(client().bundle(info)))
        server.enqueue(
            MockResponse
                .Builder()
                .code(200)
                .body("tampered")
                .build(),
        )
        assertThrows<IOException> { client().bundle(info) }
    }

    @Test
    fun `a location code resolves, an unknown one is null, other errors throw`() {
        reply(200, File(fixtures, "LocationCode.pj.json").readText())
        val found = client().code("PJBMSC")!!
        assertEquals("PJBMSC", found.code)
        assertEquals("/v1/codes/PJBMSC", server.takeRequest().target)
        reply(404, "{}")
        assertNull(client().code("NOPE99"))
        reply(500, "{}")
        assertThrows<IOException> { client().code("PJBMSC") }
    }

    @Test
    fun `the server's health is decoded, an error status throws`() {
        reply(200, File(fixtures, "HealthResponse.ok.json").readText())
        val h = client().health()
        assertEquals(HealthStatus.OK, h.status)
        assertEquals("bmsce_ise-v0.1-0f3a9c21", h.mapVersions["bmsce_ise"])
        assertEquals("/healthz", server.takeRequest().target)
        reply(503, "{}")
        assertThrows<IOException> { client().health() }
    }

    @Test
    fun `the offline queue keeps only the newest fresh query`() {
        val q = OfflineQueue<String>(QueryConfig(queuedMaxAgeS = 10.0))
        q.offer(5_000_000_000L, "new")
        q.offer(1_000_000_000L, "old")
        assertEquals("new", q.take(14_000_000_000L))
        assertTrue(q.isEmpty())
        q.offer(1_000_000_000L, "stale")
        assertEquals(null, q.take(12_000_000_000L))
    }
}
