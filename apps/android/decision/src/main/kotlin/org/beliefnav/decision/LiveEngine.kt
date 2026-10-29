package org.beliefnav.decision

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import org.beliefnav.belief.MotionDetector
import org.beliefnav.contracts.SCHEMA_VERSION
import org.beliefnav.contracts.api.LocalizeResponse
import org.beliefnav.contracts.api.OcrString
import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.eventlog.ArPose
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.LocalizeResult
import org.beliefnav.contracts.eventlog.LocalizeSent
import org.beliefnav.contracts.eventlog.OcrResult
import org.beliefnav.contracts.eventlog.SessionEnd
import org.beliefnav.contracts.eventlog.SessionMode
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.contracts.eventlog.TrackingChange
import org.beliefnav.contracts.eventlog.TrackingState
import org.beliefnav.contracts.eventlog.UserAction
import org.beliefnav.contracts.eventlog.UserActionKind
import org.beliefnav.frames.Se3

/** The event stream the phone builds for the engine (S10.2); the same pose rate as `session_replay`. */
@Serializable
data class LiveConfig(
    /** ARCore poses reach the engine at this period, and at every query frame. */
    @SerialName("pose_period_s") val posePeriodS: Double = 0.1,
)

/**
 * Turns what the live phone sees into engine input (S10.1, S10.2): camera
 * frames from the GL thread, and the query path's requests and answers. The
 * first frame starts the session; then every frame that changes the tracking
 * state, every [LiveConfig.posePeriodS] and every query frame becomes an
 * `ar_pose`. Event times are on the ARCore clock and never decrease: a request,
 * an answer or a user action takes the time of the newest frame seen, which
 * is at most one frame late. User actions before the first frame wait for it.
 *
 * Not thread-safe: call it from one thread (the app's engine thread), in the
 * order things happened. Each call returns the trace events it produced.
 */
class LiveEngine(
    private val session: EngineSession,
    private val sessionId: String,
    private val mode: SessionMode = SessionMode.USER,
    /** Hashes of the phone configs outside the engine (query, live), for `session_start`. */
    private val configHashes: Map<String, String> = emptyMap(),
    private val cfg: LiveConfig = LiveConfig(),
    /** Every input event in order, for the session's event log. */
    private val onInput: (Event) -> Unit = {},
    /** Stairs and lift episodes from the tracked height (S11.3); null leaves floor changes to other evidence. */
    private val motion: MotionDetector? = MotionDetector(),
) {
    private val periodNs = (cfg.posePeriodS * NS_PER_S).toLong()
    private var lastNs: Long? = null
    private var lastPoseNs: Long? = null
    private var tracking: TrackingState? = null
    private val early = ArrayList<Pair<UserActionKind, String?>>()

    /** The latest decision, null until the first tick. */
    var lastDecision: DecisionEvent? = null
        private set

    val started: Boolean get() = lastNs != null

    /**
     * One camera frame. [queryFrame] marks the frame of a request or a text
     * read, whose pose the engine always gets. Frames older than the newest
     * one are ignored.
     */
    fun frame(
        tNs: Long,
        arFromCamGl: Se3,
        tracking: Boolean,
        failureReason: String? = null,
        queryFrame: Boolean = false,
    ): List<Event> {
        val last = lastNs
        if (last != null && tNs < last) return emptyList()
        val out = ArrayList<Event>()
        lastNs = tNs
        if (last == null) {
            // The log's first line names the phone, the app and the map, as the schema asks (D-0229).
            val start =
                SessionStart(tNs, SCHEMA_VERSION, sessionId, mode, session.device, session.appVersion, session.mapVersion, configHashes)
            out += feed(start)
            for ((action, value) in early) out += feed(UserAction(tNs, action, value))
            early.clear()
        }
        val state = if (tracking) TrackingState.TRACKING else TrackingState.PAUSED
        val changed = state != this.tracking
        if (changed) {
            out += feed(TrackingChange(tNs, state, failureReason.takeIf { !tracking }))
            this.tracking = state
        }
        val due = lastPoseNs.let { it == null || tNs - it >= periodNs }
        if (due || changed || queryFrame) {
            out += feed(ArPose(tNs, arFromCamGl.toRowMajor().toList(), state))
            lastPoseNs = tNs
        }
        motion?.onPose(tNs, arFromCamGl.translation, tracking)?.let { out += feed(it) }
        return out
    }

    /** A request left for the server with the pose of its own frame (CONTRIBUTING.md rule 2). */
    fun sent(
        requestId: String,
        priority: Priority,
        frameTNs: Long,
        arFromCamGl: List<Double>,
    ): List<Event> = feedAtNow { LocalizeSent(it, requestId, priority, frameTNs, arFromCamGl) }

    /**
     * A request ended: [httpStatus] 0 means no HTTP answer (timeout, no
     * network). Only answered requests carry a [response].
     */
    fun result(
        requestId: String,
        httpStatus: Int,
        rttMs: Double,
        response: LocalizeResponse? = null,
        error: String? = null,
    ): List<Event> = feedAtNow { LocalizeResult(it, requestId, httpStatus, rttMs.coerceAtLeast(0.0), response, error) }

    /**
     * Text the phone read in the frame at [frameTNs] (docs/07 §4); empty reads
     * count too, for the fit of the reader's miss rate (D-0153). [highRes]
     * marks an image at the high-resolution size, whose legibility ranges apply.
     */
    fun ocr(
        frameTNs: Long,
        strings: List<OcrString>,
        highRes: Boolean,
    ): List<Event> = feedAtNow { OcrResult(it, frameTNs, highRes, strings) }

    fun user(
        action: UserActionKind,
        value: String? = null,
    ): List<Event> {
        if (lastNs == null) {
            early += action to value
            return emptyList()
        }
        return feedAtNow { UserAction(it, action, value) }
    }

    fun end(reason: String): List<Event> = feedAtNow { SessionEnd(it, reason) }

    /** Requests, answers and the end have no time on the ARCore clock before the first frame, and are dropped. */
    private fun feedAtNow(make: (Long) -> Event): List<Event> {
        val t = lastNs ?: return emptyList()
        return feed(make(t))
    }

    private fun feed(e: Event): List<Event> {
        onInput(e)
        val out = session.feed(e)
        out.filterIsInstance<DecisionEvent>().lastOrNull()?.let { lastDecision = it }
        return out
    }

    private companion object {
        const val NS_PER_S = 1e9
    }
}
