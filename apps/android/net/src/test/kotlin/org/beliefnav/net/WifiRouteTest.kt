package org.beliefnav.net

import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.Request
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.beliefnav.contracts.config.QueryConfig
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertSame
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.net.InetAddress
import java.net.Socket
import javax.net.SocketFactory

/** Server calls over the phone's Wi-Fi and the one retry after a Wi-Fi loss (D-0225). */
class WifiRouteTest {
    private val cfg = QueryConfig()

    /** A Wi-Fi that is there or not; [await] says whether it is back after the wait. */
    private class FakeWifi(
        var sockets: SocketFactory?,
        val backAfterWait: Boolean = true,
    ) : WifiRoute {
        val waits = mutableListOf<Long>()

        override fun sockets(): SocketFactory? = sockets

        override fun await(timeoutMs: Long): Boolean {
            waits += timeoutMs
            return backAfterWait
        }
    }

    /** Counts the sockets it opens, as a stand-in for a network's own factory. */
    private class CountingFactory : SocketFactory() {
        var opened = 0
        private val system = getDefault()

        override fun createSocket(): Socket {
            opened += 1
            return system.createSocket()
        }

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

    private val server = MockWebServer()

    @AfterEach
    fun stop() = server.close()

    @Test
    fun `the client opens its sockets on the Wi-Fi network, and as the system would without one`() {
        val cert = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
        server.useHttps(
            HandshakeCertificates
                .Builder()
                .heldCertificate(cert)
                .build()
                .sslSocketFactory(),
        )
        server.start()
        val onWifi = CountingFactory()
        val wifi = FakeWifi(onWifi)
        val e = ServerEndpoint(server.url("/"), setOf(PinnedTrustManager.spkiPin(cert.certificate)), WifiSocketFactory(wifi))
        repeat(2) {
            server.enqueue(
                MockResponse
                    .Builder()
                    .code(200)
                    .body("{}")
                    .build(),
            )
        }

        val http = pinnedClient(e, 1.0)
        http.newCall(Request.Builder().url(e.baseUrl.resolve("healthz")!!).build()).execute().use { assertEquals(200, it.code) }
        // localhost has an IPv6 and an IPv4 address, and OkHttp may race both.
        val onWifiFirst = onWifi.opened
        assertTrue(onWifiFirst >= 1)

        wifi.sockets = null
        http.connectionPool.evictAll()
        http.newCall(Request.Builder().url(e.baseUrl.resolve("healthz")!!).build()).execute().use { assertEquals(200, it.code) }
        assertEquals(onWifiFirst, onWifi.opened)
    }

    private val unavailable = ServiceOutcome.Unavailable(null, "SocketException: Software caused connection abort")
    private val answer = ServiceOutcome.Answer("places", 120.0)

    /** Runs [retryOnWifiLoss] over [outcomes], each attempt taking [tookS]; returns the outcome and the attempt count. */
    private fun run(
        wifi: FakeWifi,
        vararg outcomes: ServiceOutcome<String>,
        tookS: Double = 0.5,
    ): Pair<ServiceOutcome<String>, Int> {
        var now = 0L
        var n = 0
        val sleeps = mutableListOf<Long>()
        val out =
            retryOnWifiLoss(wifi, cfg, sleep = { sleeps += it }, clockNs = { now }) {
                now += (tookS * 1e9).toLong()
                outcomes[n++]
            }
        if (n > 1) assertEquals(listOf((cfg.wifiRetrySettleS * 1000).toLong()), sleeps)
        return out to n
    }

    @Test
    fun `a quick network failure on Wi-Fi is tried once more after the Wi-Fi is back`() {
        val wifi = FakeWifi(CountingFactory())
        val (out, n) = run(wifi, unavailable, answer)
        assertSame(answer, out)
        assertEquals(2, n)
        assertEquals(listOf((cfg.wifiReturnWaitS * 1000).toLong()), wifi.waits)
    }

    @Test
    fun `only one retry, and none when the Wi-Fi does not come back`() {
        assertEquals(unavailable to 2, run(FakeWifi(CountingFactory()), unavailable, unavailable))
        assertEquals(unavailable to 1, run(FakeWifi(CountingFactory(), backAfterWait = false), unavailable))
    }

    @Test
    fun `off Wi-Fi, after the model's long wait and for HTTP answers the outcome is final`() {
        assertEquals(unavailable to 1, run(FakeWifi(null), unavailable))
        assertEquals(unavailable to 1, run(FakeWifi(CountingFactory()), unavailable, tookS = cfg.wifiRetryMaxElapsedS + 1.0))
        val busy = ServiceOutcome.Unavailable(503, "loading")
        assertEquals(busy to 1, run(FakeWifi(CountingFactory()), busy))
        val refused = ServiceOutcome.Rejected(401, "no key")
        assertEquals(refused to 1, run(FakeWifi(CountingFactory()), refused))
        assertEquals(answer to 1, run(FakeWifi(CountingFactory()), answer))
    }
}
