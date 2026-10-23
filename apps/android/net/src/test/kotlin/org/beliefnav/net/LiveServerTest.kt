package org.beliefnav.net

import okhttp3.HttpUrl.Companion.toHttpUrl
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.LocalizeMeta
import org.beliefnav.contracts.config.QueryConfig
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertInstanceOf
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable
import java.io.File

/**
 * The client against the real server (on the server itself, or on campus):
 * `BELIEFNAV_LIVE_KEY_FILE` names a file holding a device key, and
 * `BELIEFNAV_LIVE_URL` the base URL (default the loopback address, which the
 * certificate also names). Never runs in CI.
 */
@EnabledIfEnvironmentVariable(named = "BELIEFNAV_LIVE_KEY_FILE", matches = ".+")
class LiveServerTest {
    private val url = (System.getenv("BELIEFNAV_LIVE_URL") ?: "https://127.0.0.1:8443/").toHttpUrl()
    private val endpoint = ServerEndpoint(url, ServerEndpoint.CAMPUS.spkiPins)
    private val cfg = QueryConfig()
    private val client =
        LocalizeClient(url, File(System.getenv("BELIEFNAV_LIVE_KEY_FILE")).readText().trim(), pinnedClient(endpoint, cfg.timeoutS), cfg)

    @Test
    fun `the pinned client downloads the current bundle and gets 409 for an old map`() {
        val info = client.building("bmsce_pj")
        val bundle = client.bundle(info)
        assertEquals(info.bundleBytes, bundle.size.toLong())
        println("live: ${info.mapVersion}, ${bundle.size} bytes, sha256 ${info.bundleSha256.take(12)}")
        val fixtures = File(System.getProperty("beliefnav.fixtures"), "payloads/api")
        val old = ContractJson.decodeFromString(LocalizeMeta.serializer(), File(fixtures, "LocalizeMeta.full.json").readText())
        val out = client.localize(old.copy(mapVersion = "bmsce_pj_v1-11ea271f"), byteArrayOf(0xFF.toByte(), 0xD8.toByte()))
        assertEquals(info.mapVersion, (out as LocalizeOutcome.MapChanged).currentMapVersion)
        val unknown = client.localize(old, byteArrayOf(0xFF.toByte(), 0xD8.toByte()))
        assertInstanceOf(LocalizeOutcome.Rejected::class.java, unknown)
    }
}
