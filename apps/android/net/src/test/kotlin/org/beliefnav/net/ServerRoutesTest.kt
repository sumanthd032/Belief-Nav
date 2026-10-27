package org.beliefnav.net

import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.SocketEffect
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.beliefnav.contracts.api.HealthResponse
import org.beliefnav.contracts.api.HealthStatus
import org.beliefnav.contracts.config.QueryConfig
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertInstanceOf
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import java.io.IOException
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.concurrent.Executor
import javax.net.SocketFactory

/** The campus route, the quick tunnel behind it, and the checks that move calls between them (D-0227). */
class ServerRoutesTest {
    private val cfg = QueryConfig(timeoutS = 1.0)
    private val campusCert = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
    private val tunnelCert =
        HeldCertificate
            .Builder()
            .addSubjectAlternativeName("old-route.trycloudflare.com")
            .addSubjectAlternativeName("test-route.trycloudflare.com")
            .build()
    private val campus = MockWebServer()
    private val tunnel = MockWebServer()
    private val code = """{"code":"PJBMSC","building_id":"bmsce_pj","name":"PJ block, BMSCE"}"""

    /** The tunnel's names resolve to this machine and its certificate is trusted, as Cloudflare's would be. */
    private val tunnelHttp =
        OkHttpClient
            .Builder()
            .dns { listOf(InetAddress.getLoopbackAddress()) }
            .apply {
                val trust = HandshakeCertificates.Builder().addTrustedCertificate(tunnelCert.certificate).build()
                sslSocketFactory(trust.sslSocketFactory(), trust.trustManager)
            }.build()

    private class FakeWifi(
        var sockets: SocketFactory?,
    ) : WifiRoute {
        override fun sockets(): SocketFactory? = sockets

        override fun await(timeoutMs: Long): Boolean = sockets != null
    }

    /** A network's socket factory; each instance stands for another Wi-Fi network. */
    private class Network : SocketFactory() {
        private val system = getDefault()

        override fun createSocket(): Socket = system.createSocket()

        override fun createSocket(
            host: String,
            port: Int,
        ): Socket = system.createSocket(host, port)

        override fun createSocket(
            host: String,
            port: Int,
            localHost: InetAddress,
            localPort: Int,
        ): Socket = system.createSocket(host, port, localHost, localPort)

        override fun createSocket(
            host: InetAddress,
            port: Int,
        ): Socket = system.createSocket(host, port)

        override fun createSocket(
            address: InetAddress,
            port: Int,
            localAddress: InetAddress,
            localPort: Int,
        ): Socket = system.createSocket(address, port, localAddress, localPort)
    }

    private val wifi = FakeWifi(Network())
    private var nowNs = 0L
    private var checks = 0
    private var campusHealth: HealthResponse? = null
    private val learned = mutableListOf<String>()

    @BeforeEach
    fun start() {
        campus.useHttps(
            HandshakeCertificates
                .Builder()
                .heldCertificate(campusCert)
                .build()
                .sslSocketFactory(),
        )
        tunnel.useHttps(
            HandshakeCertificates
                .Builder()
                .heldCertificate(tunnelCert)
                .build()
                .sslSocketFactory(),
        )
        campus.start()
        tunnel.start()
    }

    @AfterEach
    fun stop() {
        campus.close()
        tunnel.close()
    }

    private fun tunnelUrl(name: String = "test-route") = "https://$name.trycloudflare.com:${tunnel.port}/"

    private fun health(tunnelUrl: String? = null) =
        HealthResponse(HealthStatus.OK, "0.1.0", mapOf("bmsce_pj" to "bmsce_pj_v8-131ef013"), tunnelUrl = tunnelUrl)

    private fun campusEndpoint(reachable: Boolean = true): ServerEndpoint {
        val pin = setOf(PinnedTrustManager.spkiPin(campusCert.certificate))
        if (reachable) return ServerEndpoint(campus.url("/"), pin)
        // A port nobody listens on: the connection is refused before it opens.
        val closed = ServerSocket(0).use { it.localPort }
        return ServerEndpoint("https://localhost:$closed/".toHttpUrl(), pin)
    }

    private fun routes(e: ServerEndpoint = campusEndpoint()) =
        ServerRoutes(
            e,
            wifi,
            cfg,
            onLearned = { learned += it },
            tunnelHttp = tunnelHttp,
            background = Executor { it.run() },
            clockNs = { nowNs },
            health = {
                checks += 1
                campusHealth ?: throw IOException("campus path out of reach")
            },
        )

    private fun client(r: ServerRoutes) = LocalizeClient(r.endpoint.baseUrl, "key-1", pinnedClient(r.endpoint, cfg.timeoutS), cfg)

    private fun MockWebServer.answer(body: String = code) =
        enqueue(
            MockResponse
                .Builder()
                .code(200)
                .body(body)
                .build(),
        )

    @Test
    fun `only quick tunnel addresses are accepted`() {
        val ok = ServerRoutes.tunnelUrlOrNull("https://jamie-tremendous-having-tract.trycloudflare.com")
        assertEquals("https://jamie-tremendous-having-tract.trycloudflare.com/", ok.toString())
        assertEquals(
            "https://a-b.trycloudflare.com/",
            ServerRoutes.tunnelUrlOrNull("  https://a-b.trycloudflare.com/healthz?x=1 ").toString(),
        )
        for (bad in listOf(
            "http://a-b.trycloudflare.com",
            "https://example.com",
            "https://trycloudflare.com",
            "https://a.b.trycloudflare.com",
            "https://-a.trycloudflare.com",
            "https://me@a-b.trycloudflare.com",
            "https://a-b.trycloudflare.com.example.com",
            "not an address",
        )) {
            assertNull(ServerRoutes.tunnelUrlOrNull(bad), bad)
        }
        val r = routes()
        assertFalse(r.setTunnel("https://example.com"))
        assertNull(r.tunnelUrl)
    }

    @Test
    fun `without a tunnel address every call stays on the campus address`() {
        val r = routes(campusEndpoint(reachable = false))
        assertThrows<IOException> { client(r).code("PJBMSC") }
        assertEquals(0, tunnel.requestCount)
        assertEquals(Route.CAMPUS, r.route())
    }

    @Test
    fun `a call whose campus connection never opens goes to the tunnel, and later calls stay there`() {
        val r = routes(campusEndpoint(reachable = false))
        assertTrue(r.setTunnel(tunnelUrl()))
        tunnel.answer()
        tunnel.answer()
        val c = client(r)
        assertEquals("bmsce_pj", c.code("PJBMSC")!!.buildingId)
        assertEquals(Route.TUNNEL, r.route())
        assertEquals("bmsce_pj", c.code("PJBMSC")!!.buildingId)
        val first = tunnel.takeRequest()
        assertEquals("/v1/codes/PJBMSC", first.url.encodedPath)
        assertEquals("key-1", first.headers["X-API-Key"])
        assertEquals(2, tunnel.requestCount)
    }

    @Test
    fun `without a Wi-Fi calls go straight to the tunnel`() {
        val r = routes()
        r.setTunnel(tunnelUrl())
        wifi.sockets = null
        tunnel.answer()
        assertEquals("bmsce_pj", client(r).code("PJBMSC")!!.buildingId)
        assertEquals(0, campus.requestCount)
        assertEquals(0, checks)
    }

    @Test
    fun `a call whose campus connection opened is never sent again`() {
        val r = routes()
        r.setTunnel(tunnelUrl())
        campusHealth = health()
        repeat(2) { campus.enqueue(MockResponse.Builder().onResponseStart(SocketEffect.ShutdownConnection).build()) }
        assertThrows<IOException> { client(r).code("PJBMSC") }
        assertEquals(0, tunnel.requestCount)
        assertEquals(Route.CAMPUS, r.route())
    }

    @Test
    fun `a check on the campus path moves the calls back and learns the new address`() {
        val r = routes()
        r.setTunnel(tunnelUrl("old-route"))
        r.start()
        assertEquals(1, checks)
        assertEquals(Route.TUNNEL, r.route())
        val c = client(r)

        campusHealth = health(tunnelUrl())
        nowNs = 14_000_000_000L
        tunnel.answer()
        c.code("PJBMSC")
        assertEquals(1, checks)

        // Due after 15 s: this call has already taken the tunnel, the next one the campus path.
        nowNs = 15_000_000_000L
        tunnel.answer()
        c.code("PJBMSC")
        assertEquals(2, checks)
        assertEquals(listOf(tunnelUrl()), learned)
        assertEquals(Route.CAMPUS, r.route())
        campus.answer()
        c.code("PJBMSC")
        assertEquals(1, campus.requestCount)
        assertEquals(2, tunnel.requestCount)
    }

    @Test
    fun `losing the Wi-Fi moves to the tunnel until a check finds the campus path on the next Wi-Fi`() {
        val r = routes()
        r.setTunnel(tunnelUrl())
        val c = client(r)
        campusHealth = health()
        campus.answer()
        c.code("PJBMSC")
        assertEquals(Route.CAMPUS, r.route())

        wifi.sockets = null
        assertEquals(Route.TUNNEL, r.route())
        tunnel.answer()
        c.code("PJBMSC")

        // A home Wi-Fi: the check fails, so the calls stay on the tunnel.
        campusHealth = null
        wifi.sockets = Network()
        tunnel.answer()
        c.code("PJBMSC")
        assertEquals(Route.TUNNEL, r.route())

        // The campus Wi-Fi again.
        campusHealth = health()
        wifi.sockets = Network()
        tunnel.answer()
        c.code("PJBMSC")
        assertEquals(Route.CAMPUS, r.route())
        assertEquals(3, tunnel.requestCount)
        assertEquals(1, campus.requestCount)
    }

    @Test
    fun `with a tunnel the retry after a Wi-Fi loss does not wait for the Wi-Fi`() {
        val gone = FakeWifi(Network())
        val outcomes = ArrayDeque(listOf(ServiceOutcome.Unavailable(null, "SocketException"), ServiceOutcome.Answer("ok", 5.0)))
        val out = retryOnWifiLoss(gone, QueryConfig(), canFallBack = { true }, sleep = { }, clockNs = { 0L }) { outcomes.removeFirst() }
        assertInstanceOf(ServiceOutcome.Answer::class.java, out)
        gone.sockets = null
        val none = ArrayDeque(listOf(ServiceOutcome.Unavailable(null, "SocketException"), ServiceOutcome.Answer("ok", 5.0)))
        // Without a Wi-Fi at the start the outcome is final, as in D-0225.
        assertInstanceOf(ServiceOutcome.Unavailable::class.java, retryOnWifiLoss(gone, QueryConfig(), { true }) { none.removeFirst() })
    }
}
