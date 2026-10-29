package org.beliefnav.net

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import org.beliefnav.contracts.api.Intrinsics
import org.beliefnav.contracts.api.LocalizeMeta
import org.beliefnav.contracts.api.LocalizeResponse
import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.config.QueryConfig
import org.beliefnav.frames.Se3
import org.beliefnav.frames.gravityInCamera
import java.util.UUID
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.Executor
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.atomic.AtomicInteger
import kotlin.math.ceil

/** One camera frame ready to send: its encoded image and the ARCore pose of the same frame (CONTRIBUTING.md rule 2). */
class QueryFrame(
    val tNs: Long,
    val arFromCamGl: Se3,
    /** Intrinsics of the encoded image, at its size. */
    val intrinsics: Intrinsics,
    val jpeg: ByteArray,
    val encodeMs: Double,
)

/** A request that was sent and what came back; never the image (PRIVACY.md). */
@Serializable
data class QueryRecord(
    val meta: LocalizeMeta,
    @SerialName("jpeg_bytes") val jpegBytes: Int,
    @SerialName("encode_ms") val encodeMs: Double,
    @SerialName("sent_unix_ms") val sentUnixMs: Long,
    /** answer, map_changed, superseded, unavailable or rejected. */
    val outcome: String,
    val status: Int? = null,
    @SerialName("rtt_ms") val rttMs: Double? = null,
    val detail: String? = null,
    val response: LocalizeResponse? = null,
)

/**
 * The phone's query path (S10.1, docs/06 §6). On the GL thread [take] asks
 * the [QueryScheduler] whether this frame goes out; the caller encodes the
 * frame elsewhere and hands it to [send], which builds the request from the
 * frame's own pose and calls the server on [network]. An HTTP 409 installs
 * the current map through [newMap] and asks for a cold query; a replaced
 * request (410) is only recorded. Every request ends in one [QueryRecord].
 *
 * While the server is unreachable the newest unanswered frame waits in an
 * [OfflineQueue] (docs/06 §9); the first answer after the outage sends it
 * again under a new request id, if its pose is still fresh, so the belief
 * also gets a fix for where the phone was during the gap.
 */
class QueryLoop(
    private val scheduler: QueryScheduler,
    private val deviceId: String,
    mapVersion: String,
    private val localize: (LocalizeMeta, ByteArray) -> LocalizeOutcome,
    private val network: Executor,
    /** Installs the given current map version; returns it, or null when that failed. */
    private val newMap: (String) -> String?,
    private val onRecord: (QueryRecord) -> Unit,
    private val requestIds: () -> String = { UUID.randomUUID().toString() },
    private val nowUnixMs: () -> Long = System::currentTimeMillis,
    /** Called with every request just before it goes to [network], for the belief's `localize_sent`. */
    private val onSent: (LocalizeMeta) -> Unit = {},
    cfg: QueryConfig = QueryConfig(),
) {
    @Volatile
    var mapVersion: String = mapVersion
        private set

    /** Stretches the routine query periods while the phone runs hot (docs/06 §6.4); set from any thread. */
    @Volatile
    var periodScale: Double = 1.0

    private val inFlight = AtomicInteger()
    private val wanted = ConcurrentLinkedQueue<QueryTrigger>()
    private val offline = OfflineQueue<Held>(cfg)

    private class Held(
        val priority: Priority,
        val frame: QueryFrame,
    )

    @Volatile
    private var previousRequestId: String? = null

    /** The right to send one request, taken on the GL thread. */
    class Ticket internal constructor(
        val priority: Priority,
        val requestId: String,
    )

    /** Any thread: asks for a query sooner (docs/06 §6.2); the scheduler sees it at the next frame. */
    fun trigger(t: QueryTrigger) {
        wanted += t
    }

    /** GL thread: a ticket when the frame at [nowNs] should be sent, else null. */
    fun take(
        nowNs: Long,
        check: FrameCheck,
        walkedM: Double,
        committed: Boolean = false,
    ): Ticket? {
        while (true) scheduler.trigger(wanted.poll() ?: break)
        val p = scheduler.due(nowNs, committed, walkedM, inFlight.get(), check, periodScale) ?: return null
        scheduler.sent(nowNs, walkedM)
        inFlight.incrementAndGet()
        return Ticket(p, requestIds())
    }

    /** The ticket's frame could not be captured or encoded: free its slot. */
    fun drop(
        @Suppress("UNUSED_PARAMETER") ticket: Ticket,
    ) {
        inFlight.decrementAndGet()
    }

    /** Any thread: sends [frame] for [ticket] on the network executor. */
    fun send(
        ticket: Ticket,
        frame: QueryFrame,
    ) = dispatch(ticket.requestId, ticket.priority, frame)

    private fun dispatch(
        requestId: String,
        priority: Priority,
        frame: QueryFrame,
    ) {
        val meta =
            LocalizeMeta(
                mapVersion = mapVersion,
                deviceId = deviceId,
                requestId = requestId,
                priority = priority,
                tNs = frame.tNs,
                intrinsics = frame.intrinsics,
                arFromCamGl = frame.arFromCamGl.toRowMajor().toList(),
                gravityCamGl = gravityInCamera(frame.arFromCamGl).toList(),
                previousRequestId = previousRequestId,
            )
        val sentAt = nowUnixMs()
        onSent(meta)
        try {
            network.execute { exchange(meta, frame, sentAt) }
        } catch (_: RejectedExecutionException) {
            inFlight.decrementAndGet()
        }
    }

    private fun exchange(
        meta: LocalizeMeta,
        frame: QueryFrame,
        sentAt: Long,
    ) {
        try {
            val outcome =
                try {
                    localize(meta, frame.jpeg)
                } catch (e: RuntimeException) {
                    LocalizeOutcome.Unavailable(null, e.javaClass.simpleName)
                }
            onRecord(record(meta, frame, sentAt, outcome))
            when (outcome) {
                is LocalizeOutcome.Answer -> {
                    if (outcome.response.hypotheses.isNotEmpty()) previousRequestId = meta.requestId
                    // The server is back: the frame held through the outage, judged against this frame's time.
                    offline.take(frame.tNs)?.let { held ->
                        inFlight.incrementAndGet()
                        dispatch(requestIds(), held.priority, held.frame)
                    }
                }

                is LocalizeOutcome.Unavailable -> {
                    offline.offer(frame.tNs, Held(meta.priority, frame))
                }

                is LocalizeOutcome.MapChanged -> {
                    newMap(outcome.currentMapVersion)?.let { mapVersion = it }
                    wanted += QueryTrigger.COLD_START
                }

                else -> {}
            }
        } finally {
            // Released last, so no query goes out on the old map while a new one installs.
            inFlight.decrementAndGet()
        }
    }

    private fun record(
        meta: LocalizeMeta,
        frame: QueryFrame,
        sentAt: Long,
        o: LocalizeOutcome,
    ): QueryRecord {
        val base = QueryRecord(meta, frame.jpeg.size, frame.encodeMs, sentAt, "")
        return when (o) {
            is LocalizeOutcome.Answer -> base.copy(outcome = "answer", status = OK, rttMs = o.rttMs, response = o.response)
            is LocalizeOutcome.MapChanged -> base.copy(outcome = "map_changed", status = CONFLICT, detail = o.currentMapVersion)
            is LocalizeOutcome.Superseded -> base.copy(outcome = "superseded", status = GONE)
            is LocalizeOutcome.Unavailable -> base.copy(outcome = "unavailable", status = o.status, detail = o.error)
            is LocalizeOutcome.Rejected -> base.copy(outcome = "rejected", status = o.status, detail = o.detail)
        }
    }

    private companion object {
        const val OK = 200
        const val CONFLICT = 409
        const val GONE = 410
    }
}

/** Counts and timings of a run of queries, for the device report. */
@Serializable
data class QuerySummary(
    val sent: Int,
    val answered: Int,
    /** Answers with at least one hypothesis. */
    val located: Int,
    @SerialName("map_changed") val mapChanged: Int,
    val superseded: Int,
    val unavailable: Int,
    val rejected: Int,
    /** Phone round trip of answered requests, including retries. */
    @SerialName("rtt_ms_p50") val rttMsP50: Double?,
    @SerialName("rtt_ms_p95") val rttMsP95: Double?,
    /** Server-side time of answered requests. */
    @SerialName("server_ms_p50") val serverMsP50: Double?,
    @SerialName("server_ms_p95") val serverMsP95: Double?,
    /** Floor of the best hypothesis, with how often. */
    @SerialName("best_floors") val bestFloors: Map<Int, Int>,
) {
    companion object {
        fun of(records: List<QueryRecord>): QuerySummary {
            val answers = records.filter { it.outcome == "answer" }
            val rtt = answers.mapNotNull { it.rttMs }
            val server = answers.mapNotNull { it.response?.latencyMs?.total }
            val best =
                answers.mapNotNull {
                    it.response
                        ?.hypotheses
                        ?.firstOrNull()
                        ?.floor
                }
            return QuerySummary(
                sent = records.size,
                answered = answers.size,
                located = answers.count { it.response?.hypotheses?.isNotEmpty() == true },
                mapChanged = records.count { it.outcome == "map_changed" },
                superseded = records.count { it.outcome == "superseded" },
                unavailable = records.count { it.outcome == "unavailable" },
                rejected = records.count { it.outcome == "rejected" },
                rttMsP50 = percentile(rtt, P50),
                rttMsP95 = percentile(rtt, P95),
                serverMsP50 = percentile(server, P50),
                serverMsP95 = percentile(server, P95),
                bestFloors = best.groupingBy { it }.eachCount().toSortedMap(),
            )
        }

        /** Nearest-rank percentile; null for no values. */
        fun percentile(
            values: List<Double>,
            q: Double,
        ): Double? {
            if (values.isEmpty()) return null
            val s = values.sorted()
            return s[(ceil(q * s.size).toInt() - 1).coerceIn(0, s.size - 1)]
        }

        private const val P50 = 0.5
        private const val P95 = 0.95
    }
}
