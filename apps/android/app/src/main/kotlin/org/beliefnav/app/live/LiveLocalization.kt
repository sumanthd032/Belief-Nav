package org.beliefnav.app.live

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import org.beliefnav.ar.ArSession
import org.beliefnav.ar.DeviceInfo
import org.beliefnav.ar.QueryCapture
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.Intrinsics
import org.beliefnav.contracts.config.QueryConfig
import org.beliefnav.map.BundleArchive
import org.beliefnav.net.FrameGate
import org.beliefnav.net.LocalizeClient
import org.beliefnav.net.QueryFrame
import org.beliefnav.net.QueryLoop
import org.beliefnav.net.QueryRecord
import org.beliefnav.net.QueryScheduler
import org.beliefnav.net.QuerySummary
import org.beliefnav.net.ServerEndpoint
import org.beliefnav.net.pinnedClient
import java.io.File
import java.time.Instant
import java.util.Collections
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import org.beliefnav.ar.Intrinsics as ArIntrinsics

/** The map the test downloaded (D-0132), as the report records it. */
@Serializable
data class MapDownload(
    @SerialName("map_version") val mapVersion: String,
    val bytes: Int,
    val sha256: String,
    @SerialName("download_ms") val downloadMs: Double,
    val floors: List<Int>,
    @SerialName("public_places") val publicPlaces: Int,
)

/** What the screen shows while the test runs. */
data class LiveState(
    val map: MapDownload? = null,
    val mapError: String? = null,
    val running: Boolean = false,
    val last: QueryRecord? = null,
    val summary: QuerySummary = QuerySummary.of(emptyList()),
)

/** The device report of one run (`live-*.json`): every request without its image, every answer. */
@Serializable
data class LiveReport(
    @SerialName("created_utc") val createdUtc: String,
    val device: DeviceInfo,
    val server: String,
    @SerialName("building_id") val buildingId: String,
    val map: MapDownload?,
    @SerialName("map_error") val mapError: String?,
    val summary: QuerySummary,
    val records: List<QueryRecord>,
    val config: QueryConfig,
) {
    fun toJson(): String = json.encodeToString(serializer(), this)

    private companion object {
        val json = Json(from = ContractJson) { encodeDefaults = true }
    }
}

/**
 * The query path against the real server (S10.1, D-0173): download and
 * install the building's current bundle, then send camera frames as the
 * [QueryScheduler] decides, each with the ARCore pose of its own frame. The
 * answers are recorded, not yet fed to the belief (S10.2). Off campus the
 * server is unreachable and every request ends as "unavailable".
 */
class LiveLocalization(
    private val context: Context,
    private val ar: ArSession,
    apiKey: String,
    private val deviceId: String,
    private val endpoint: ServerEndpoint = ServerEndpoint.CAMPUS,
    private val buildingId: String = BUILDING,
    private val cfg: QueryConfig = QueryConfig(),
) {
    private val network: ExecutorService = Executors.newSingleThreadExecutor { Thread(it, "beliefnav-network") }
    private val client = LocalizeClient(endpoint.baseUrl, apiKey, pinnedClient(endpoint, cfg.timeoutS), cfg)
    private val capture = QueryCapture(ar.cfg.capture)
    private val records: MutableList<QueryRecord> = Collections.synchronizedList(mutableListOf())
    private val state = MutableStateFlow(LiveState())
    val live: StateFlow<LiveState> = state.asStateFlow()

    /** Downloads the map, then starts sending queries; returns at once. */
    fun start() {
        network.execute {
            val version =
                try {
                    installMap()
                } catch (e: Exception) {
                    state.update { it.copy(mapError = e.javaClass.simpleName + (e.message?.let { m -> ": $m" } ?: "")) }
                    return@execute
                }
            val gate = FrameGate()
            val loop =
                QueryLoop(
                    QueryScheduler(cfg),
                    deviceId,
                    version,
                    client::localize,
                    network,
                    { runCatching { installMap() }.getOrNull() },
                    ::onRecord,
                )
            ar.frameListener = { frame, record ->
                val check = gate.update(record.tNs, record.arFromCamGl, record.tracking)
                loop.take(record.tNs, check, gate.walkedM)?.let { ticket ->
                    val planes = capture.grab(frame)
                    if (planes == null) {
                        loop.drop(ticket)
                    } else {
                        ar.frameWorker.execute {
                            val e = runCatching { capture.encode(planes, record.image) }.getOrNull()
                            if (e == null) {
                                loop.drop(ticket)
                            } else {
                                loop.send(ticket, QueryFrame(record.tNs, record.arFromCamGl, e.intrinsics.toContract(), e.jpeg, e.encodeMs))
                            }
                        }
                    }
                }
            }
            state.update { it.copy(running = true) }
        }
    }

    /** Stops sending and returns the report of the run. */
    fun stop(createdUtc: String = Instant.now().toString()): LiveReport {
        ar.frameListener = null
        network.shutdown()
        state.update { it.copy(running = false) }
        val s = state.value
        val all = synchronized(records) { records.toList() }
        return LiveReport(
            createdUtc,
            DeviceInfo.of(context),
            endpoint.baseUrl.toString(),
            buildingId,
            s.map,
            s.mapError,
            QuerySummary.of(all),
            all,
            cfg,
        )
    }

    private fun onRecord(r: QueryRecord) {
        records += r
        val summary = QuerySummary.of(synchronized(records) { records.toList() })
        state.update { it.copy(last = r, summary = summary) }
    }

    /** The current bundle, checked and installed under the app's files; older versions are removed. */
    private fun installMap(): String {
        val t0 = System.nanoTime()
        val info = client.building(buildingId)
        val bytes = client.bundle(info)
        val root = File(context.filesDir, "$MAPS_DIR/$buildingId")
        val map = BundleArchive.install(bytes, File(root, info.mapVersion))
        root.listFiles()?.filter { it.name != info.mapVersion }?.forEach { it.deleteRecursively() }
        val download =
            MapDownload(
                info.mapVersion,
                bytes.size,
                info.bundleSha256,
                (System.nanoTime() - t0) / NS_PER_MS,
                map.floors,
                map.places?.places?.size ?: 0,
            )
        state.update { it.copy(map = download, mapError = null) }
        return info.mapVersion
    }

    private fun ArIntrinsics.toContract() = Intrinsics(fx, fy, cx, cy, width, height)

    companion object {
        /** The MVP building (PRODUCT.md, D-0099). */
        const val BUILDING = "bmsce_pj"
        private const val MAPS_DIR = "maps"
        private const val NS_PER_MS = 1e6
    }
}
