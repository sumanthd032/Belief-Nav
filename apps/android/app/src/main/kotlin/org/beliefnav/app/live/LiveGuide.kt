package org.beliefnav.app.live

import android.os.SystemClock
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import org.beliefnav.app.UiConfig
import org.beliefnav.app.guidance.ArColors
import org.beliefnav.app.guidance.Glance
import org.beliefnav.app.guidance.GlanceConfig
import org.beliefnav.app.guidance.GlanceTracker
import org.beliefnav.app.guidance.GuidanceSource
import org.beliefnav.app.guidance.GuidanceView
import org.beliefnav.app.guidance.MapPose
import org.beliefnav.app.guidance.PromptView
import org.beliefnav.app.guidance.RouteAhead
import org.beliefnav.app.guidance.arScene
import org.beliefnav.app.guidance.guidanceView
import org.beliefnav.app.guidance.mapPoseOf
import org.beliefnav.app.guidance.promptTarget
import org.beliefnav.app.guidance.routeAhead
import org.beliefnav.ar.ArConfig
import org.beliefnav.ar.ArSession
import org.beliefnav.ar.Measured
import org.beliefnav.ar.QueryCapture
import org.beliefnav.ar.RouteScene
import org.beliefnav.ar.TextReader
import org.beliefnav.ar.Thermal
import org.beliefnav.ar.YuvPlanes
import org.beliefnav.ar.toNv21
import org.beliefnav.capture.CaptureRecorder
import org.beliefnav.contracts.api.Intrinsics
import org.beliefnav.contracts.api.LocalizeMeta
import org.beliefnav.contracts.api.OcrString
import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.belief.BeliefSummary
import org.beliefnav.contracts.config.ConfigHash
import org.beliefnav.contracts.config.DecisionConfig
import org.beliefnav.contracts.config.PhoneConfigs
import org.beliefnav.contracts.config.QueryConfig
import org.beliefnav.contracts.eventlog.BeliefUpdate
import org.beliefnav.contracts.eventlog.DecisionAction
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.EventLog
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.eventlog.MotionEvent
import org.beliefnav.contracts.eventlog.UserActionKind
import org.beliefnav.decision.EngineConfigs
import org.beliefnav.decision.EngineSession
import org.beliefnav.decision.FLOOR_QUESTION
import org.beliefnav.decision.LiveConfig
import org.beliefnav.decision.LiveEngine
import org.beliefnav.decision.PromptPhase
import org.beliefnav.decision.PromptTracker
import org.beliefnav.decision.warmUpEngine
import org.beliefnav.frames.Se3
import org.beliefnav.frames.viewHeading
import org.beliefnav.frames.viewPitch
import org.beliefnav.frames.wrapAngle
import org.beliefnav.map.BuildingMap
import org.beliefnav.net.FrameGate
import org.beliefnav.net.LocalizeClient
import org.beliefnav.net.LocalizeOutcome
import org.beliefnav.net.QueryFrame
import org.beliefnav.net.QueryLoop
import org.beliefnav.net.QueryRecord
import org.beliefnav.net.QueryScheduler
import org.beliefnav.net.QueryTrigger
import org.beliefnav.net.ServerEndpoint
import org.beliefnav.net.pinnedClient
import java.io.File
import java.io.Writer
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import kotlin.math.abs
import org.beliefnav.ar.Intrinsics as ArIntrinsics

/** Where live guidance gets its fixes. */
sealed interface FixSource {
    /** The campus server, with this phone's key (D-0089). */
    class Server(
        val apiKey: String,
        val deviceId: String,
        val maps: MapStore,
        val endpoint: ServerEndpoint = ServerEndpoint.CAMPUS,
    ) : FixSource

    /** The home rehearsal stand-in (Developer only). */
    class Rehearsal(
        val server: RehearsalServer,
    ) : FixSource
}

/** Rates of the live loop's own work and how heat slows it (docs/06 §6.4 and §8). */
@Serializable
data class GuideConfig(
    /** On-device text reading at most this often (docs/06 §8: at most 1 Hz). */
    @SerialName("ocr_period_s") val ocrPeriodS: Double = 1.0,
    /** From this PowerManager thermal status (2: moderate) the thermal policy slows the reading. */
    @SerialName("hot_thermal_status") val hotThermalStatus: Int = 2,
    /** The reading period when hot: the first step of the thermal policy, 1 to 0.3 Hz. */
    @SerialName("hot_ocr_period_s") val hotOcrPeriodS: Double = 3.3,
    /** The second step: routine query periods stretch by this factor when hot (1.5 s to 3 s). */
    @SerialName("hot_query_period_scale") val hotQueryPeriodScale: Double = 2.0,
    /** How often the thermal state is read. */
    @SerialName("thermal_check_s") val thermalCheckS: Double = 5.0,
)

/** The phone while guiding, once per statistics window: frame rate and heat (S10.4, docs/06 §6.4). */
@Serializable
data class GuideSample(
    /** Seconds since the first frame. */
    @SerialName("t_s") val tS: Double,
    val measured: Measured,
    val thermal: Thermal?,
)

/** Written beside the event log when guidance ends (`-summary.json`). */
@Serializable
data class GuideSummary(
    @SerialName("session_id") val sessionId: String,
    val device: String,
    @SerialName("app_version") val appVersion: String,
    @SerialName("map_version") val mapVersion: String,
    val rehearsal: Boolean,
    val samples: List<GuideSample>,
    @SerialName("ar_config") val arConfig: ArConfig,
    @SerialName("guide_config") val guideConfig: GuideConfig,
    /** Text reads sent to the engine and their median time; thermal checks (one per thermal_check_s) that found the phone hot. */
    @SerialName("ocr_reads") val ocrReads: Int,
    @SerialName("ocr_ms_p50") val ocrMsP50: Double?,
    @SerialName("hot_checks") val hotChecks: Int,
    /** Per camera prompt, from its decision's frame to the prompt on screen (docs/10 P6.2: under 100 ms). */
    @SerialName("prompt_latency_ms") val promptLatencyMs: List<Double> = emptyList(),
    /** Of each, the engine's work on the frame that produced the prompt; the rest is waiting for the engine thread. */
    @SerialName("prompt_compute_ms") val promptComputeMs: List<Double> = emptyList(),
    /** Camera frame time to its handling on the engine thread, over all frames: median, 95th percentile, largest. */
    @SerialName("frame_to_engine_ms") val frameToEngineMs: List<Double> = emptyList(),
)

/**
 * Live guidance (S10.1, S10.2, S10.4): camera frames and the query path feed
 * the engine through [LiveEngine], and every decision becomes what the
 * guidance screen shows, as the demo walk does from a recording, and the AR
 * route the renderer draws. Three threads: the
 * GL thread takes frames and query tickets, the network thread talks to the
 * server, and one engine thread runs the belief and decisions in order.
 *
 * With [eventLog] set (team phones, PRIVACY.md) the engine input goes to
 * that file as an event log the replay runner reads, the engine output to
 * `-trace.jsonl` and frame rate and heat samples to `-summary.json`; they hold
 * poses and answers, never images. With [recorder] set (the Developer switch
 * of D-0183, team phones only) the frames also go to a capture session with
 * images, for the S10.7 registration walk.
 */
class LiveGuide(
    private val ar: ArSession,
    private val map: BuildingMap,
    destination: String?,
    private val stepFree: Boolean,
    private val fixes: FixSource,
    private val sessionId: String,
    private val device: String,
    private val appVersion: String,
    private val colors: ArColors,
    private val lowVision: Boolean = false,
    private val eventLog: File? = null,
    private val recorder: CaptureRecorder? = null,
    /** The phone's thermal state now, for the summary. */
    private val thermal: () -> Thermal? = { null },
    private val ui: UiConfig = UiConfig(),
    private val query: QueryConfig = QueryConfig(),
    private val liveCfg: LiveConfig = LiveConfig(),
    glanceCfg: GlanceConfig = GlanceConfig(),
    private val guide: GuideConfig = GuideConfig(),
    /** The decision layer's settings; the prompt pilot sets its condition here (S11.8). */
    decision: DecisionConfig = DecisionConfig(),
) : GuidanceSource {
    private val _view = MutableStateFlow<GuidanceView?>(null)
    override val view: StateFlow<GuidanceView?> = _view.asStateFlow()
    private val _pose = MutableStateFlow<MapPose?>(null)
    override val pose: StateFlow<MapPose?> = _pose.asStateFlow()
    private val _ahead = MutableStateFlow<RouteAhead?>(null)
    override val ahead: StateFlow<RouteAhead?> = _ahead.asStateFlow()

    // Live guidance ends when the person ends it, not with a recording.
    override val finished: StateFlow<Boolean> = MutableStateFlow(false).asStateFlow()
    private val _glance = MutableStateFlow(Glance.RAISED)
    override val glance: StateFlow<Glance> = _glance.asStateFlow()
    private val _prompt = MutableStateFlow<PromptView?>(null)
    override val prompt: StateFlow<PromptView?> = _prompt.asStateFlow()

    /** The belief at the newest decision tick; a need search starts from it (D-0204). */
    private val _belief = MutableStateFlow<BeliefSummary?>(null)
    val belief: StateFlow<BeliefSummary?> = _belief.asStateFlow()

    /** Paused guidance sends no queries and keeps the last instruction, so no new cues play. */
    @Volatile
    override var paused: Boolean = false

    private val engineThread: ExecutorService = Executors.newSingleThreadExecutor { Thread(it, "beliefnav-engine") }
    private val network: ExecutorService = Executors.newSingleThreadExecutor { Thread(it, "beliefnav-network") }

    // Text reading has its own thread, so query encoding never waits behind it.
    private val ocrThread: ExecutorService = Executors.newSingleThreadExecutor { Thread(it, "beliefnav-ocr") }
    private val ocrBusy = AtomicBoolean(false)
    private var reader: TextReader? = null

    // GL thread only.
    private var lastOcrNs: Long? = null

    @Volatile
    private var hot = false

    /** The text of the newest sign read and when (System.nanoTime), for "Read the sign" (UX.md 9.1). */
    @Volatile
    var lastSign: Pair<Long, List<String>> = 0L to emptyList()
        private set

    // The newest read as sent to the engine, for an arrival check (System.nanoTime).
    @Volatile
    private var lastRead: Pair<Long, List<OcrString>> = 0L to emptyList()

    // An arrival check waiting for its frame (S12.5): the next tracked frame with the phone raised.
    private val checkWanted = AtomicReference<((ByteArray, List<OcrString>) -> Unit)?>(null)
    private val capture = QueryCapture(ar.cfg.capture)
    private val engineCfg = EngineConfigs(decision = decision)
    private val session =
        EngineSession(map, engineCfg, stepFree = stepFree, destination = destination, device = device, appVersion = appVersion)

    // A camera prompt's text read goes on the next frame the reader is free (GL thread reads, engine thread sets).
    @Volatile
    private var wantPromptOcr = false

    // Engine thread only.
    private var dest: String? = destination
    private var input: Writer? = null
    private var trace: Writer? = null
    private lateinit var live: LiveEngine
    private var replans = 0
    private val glances = GlanceTracker(glanceCfg)
    private var scene: RouteScene? = null

    // The camera prompt being carried out (docs/07 §4.5), the guidance view
    // shown meanwhile, the newest decision's view, and which of the prompt's
    // two frames (query, text) were taken.
    private var tracker: PromptTracker? = null
    private var promptView: GuidanceView? = null
    private var decisionView: GuidanceView? = null
    private var promptQueryTaken = false
    private var promptOcrTaken = false
    private val promptMs = ArrayList<Double>()

    // Of that, the engine's own work on the frame that produced the prompt.
    private val promptComputeMs = ArrayList<Double>()
    private val queueMs = ArrayList<Double>()

    @Volatile
    private var loop: QueryLoop? = null
    private val samples = ArrayList<GuideSample>()
    private val ocrMs = ArrayList<Double>()
    private var lastHeatNs: Long? = null
    private var hotChecks = 0
    private var firstNs: Long? = null
    private var lastSampleNs: Long? = null
    private val sampleNs = (ar.cfg.statsWindow.toDouble() / ar.cfg.targetFps * NS_PER_S).toLong()

    @Volatile
    private var committed = false
    private val stopped = AtomicBoolean(false)

    @Volatile
    var lastDecision: DecisionEvent? = null
        private set

    /** Starts taking frames; the ARCore session must be the one the camera view runs. */
    fun start() {
        engineThread.execute {
            eventLog?.let { f ->
                f.parentFile?.mkdirs()
                input = f.bufferedWriter()
                trace = File(f.parentFile, f.name.replace(EVENTS_SUFFIX, TRACE_SUFFIX)).bufferedWriter()
            }
            val hashes =
                mapOf(
                    PhoneConfigs.QUERY.name to PhoneConfigs.QUERY.hash(query),
                    LIVE_COMPONENT to ConfigHash.of(LiveConfig.serializer(), liveCfg),
                )
            live =
                LiveEngine(session, sessionId, configHashes = hashes, cfg = liveCfg, onInput = { e ->
                    write(input, e)
                    // A ride or a climb ended: the floor may have changed (docs/06 §6.2).
                    if (e is MotionEvent) loop?.trigger(QueryTrigger.FLOOR_CHANGE)
                })
            warmUpEngine(map, engineCfg)
        }
        val localize: (LocalizeMeta, ByteArray) -> LocalizeOutcome
        val newMap: (String) -> String?
        val deviceId: String
        when (val f = fixes) {
            is FixSource.Server -> {
                val client = LocalizeClient(f.endpoint.baseUrl, f.apiKey, pinnedClient(f.endpoint, query.timeoutS), query)
                localize = client::localize
                // The engine keeps the map it started with; the next guidance uses the new one.
                newMap = {
                    runCatching {
                        f.maps
                            .download(client, map.buildingId)
                            .second.mapVersion
                    }.getOrNull()
                }
                deviceId = f.deviceId
            }

            is FixSource.Rehearsal -> {
                localize = f.server::localize
                newMap = { null }
                deviceId = REHEARSAL_DEVICE
            }
        }
        val loop =
            QueryLoop(
                QueryScheduler(query),
                deviceId,
                map.mapVersion,
                localize,
                network,
                newMap,
                ::onRecord,
                onSent = { m -> post { publish(live.sent(m.requestId, m.priority, m.tNs, m.arFromCamGl)) } },
                cfg = query,
            )
        this.loop = loop
        reader = runCatching { TextReader() }.getOrNull()
        recorder?.start(listen = false)
        val gate = FrameGate()
        ar.frameListener = { frame, record ->
            recorder?.frame(frame, record)
            val check = gate.update(record.tNs, record.arFromCamGl, record.tracking)
            val ticket = if (paused) null else loop.take(record.tNs, check, gate.walkedM, committed)
            val t = record.tNs
            val pose = record.arFromCamGl
            // Signs are read while the camera looks along the corridor (glance mode), at most once a period.
            val period = ((if (hot) guide.hotOcrPeriodS else guide.ocrPeriodS) * NS_PER_S).toLong()
            // A camera prompt's read ignores the period and the glance (docs/07 §4.5).
            val forced = wantPromptOcr && reader != null && record.tracking && !ocrBusy.get()
            val ocrDue =
                forced ||
                    (
                        reader != null && !paused && record.tracking && _glance.value == Glance.RAISED &&
                            !ocrBusy.get() && lastOcrNs.let { it == null || t - it >= period }
                    )
            val checkDue = !paused && record.tracking && _glance.value == Glance.RAISED && checkWanted.get() != null
            val planes = if (ticket != null || ocrDue || checkDue) capture.grab(frame) else null
            if (checkDue && planes != null) {
                checkWanted.getAndSet(null)?.let { onCheck -> ar.frameWorker.execute { encodeCheck(planes, record.image, onCheck) } }
            }
            val ocrNow = ocrDue && planes != null
            val promptOcr = forced && ocrNow
            if (promptOcr) wantPromptOcr = false
            val promptQuery = ticket?.priority == Priority.ACTIVE && planes != null
            post {
                // Camera frame to engine thread: ARCore's own delay plus the queue.
                queueMs += (SystemClock.elapsedRealtimeNanos() - t) / NS_PER_MS
                val f0 = System.nanoTime()
                val out = live.frame(t, pose, record.tracking, record.failure, ticket != null || ocrNow)
                if (out.any { it is DecisionEvent && it.action == DecisionAction.DISAMBIGUATE }) {
                    promptComputeMs += (System.nanoTime() - f0) / NS_PER_MS
                }
                publish(out)
                sample(t)
                heat(t)
                val g = glances.update(t, record.tracking, Math.toDegrees(viewPitch(pose.rotation)))
                if (g != _glance.value) {
                    _glance.value = g
                    showRoute()
                }
                trackPrompt(t, pose, record.tracking, promptQuery, promptOcr)
            }
            if (ocrNow) {
                lastOcrNs = t
                ocrBusy.set(true)
                val rotation = ar.imageRotationDeg()
                ocrThread.execute { readText(t, planes!!, rotation) }
            }
            if (ticket != null) {
                if (planes == null) {
                    loop.drop(ticket)
                } else {
                    ar.frameWorker.execute {
                        val e = runCatching { capture.encode(planes, record.image) }.getOrNull()
                        if (e ==
                            null
                        ) {
                            loop.drop(ticket)
                        } else {
                            loop.send(ticket, QueryFrame(t, pose, e.intrinsics.toContract(), e.jpeg, e.encodeMs))
                        }
                    }
                }
            }
        }
    }

    /**
     * Takes one frame for an arrival check (docs/07 §6.3): the next frame
     * while tracking with the phone raised, as a query-sized JPEG, with the
     * text read in the last `UiConfig.signFreshS`. [onFrame] runs on a
     * worker thread; a newer request replaces one still waiting.
     */
    fun takeCheckFrame(onFrame: (jpeg: ByteArray, ocr: List<OcrString>) -> Unit) {
        checkWanted.set(onFrame)
    }

    private fun encodeCheck(
        planes: YuvPlanes,
        image: ArIntrinsics,
        onFrame: (ByteArray, List<OcrString>) -> Unit,
    ) {
        val e = runCatching { capture.encode(planes, image) }.getOrNull()
        if (e == null) {
            // Try again on a later frame.
            checkWanted.compareAndSet(null, onFrame)
            return
        }
        val (at, read) = lastRead
        val fresh = (System.nanoTime() - at) / NS_PER_S <= ui.signFreshS
        onFrame(e.jpeg, if (fresh) read else emptyList())
    }

    /** The floor question's answer, or "Not sure" (null); the question leaves the screen at once (docs/07 §3.4c). */
    override fun answerFloor(floor: Int?) {
        post {
            if (floor != null) {
                publish(live.user(UserActionKind.FLOOR_ANSWER, floor.toString()))
            } else {
                publish(live.user(UserActionKind.PROMPT_DISMISSED, FLOOR_QUESTION))
            }
            decisionView = decisionView?.copy(floorQuestion = null)
            _view.value = _view.value?.copy(floorQuestion = null)
        }
    }

    /** The person skipped the camera prompt (UX.md 5.5). */
    override fun skipPrompt() {
        post {
            if (tracker?.active == true) {
                publish(live.user(UserActionKind.PROMPT_DISMISSED))
                endPrompt()
            }
        }
    }

    /**
     * Engine thread: a camera prompt from decision [d] (docs/07 §4.5). Its
     * target is fixed in ARCore's world from the pose the decision was made on.
     */
    private fun startPrompt(
        d: DecisionEvent,
        view: GuidanceView,
    ) {
        val info = d.prompt ?: return
        val cam = session.belief.lastPose ?: return
        val target = wrapAngle(viewHeading(cam.rotation) + Math.toRadians(info.yawOffsetDeg))
        tracker = PromptTracker(target, d.tNs, engineCfg.active)
        promptView = view
        promptQueryTaken = false
        promptOcrTaken = false
        // ARCore frame times are on the boot clock (D-0071).
        promptMs += (SystemClock.elapsedRealtimeNanos() - d.tNs) / NS_PER_MS
        _prompt.value = PromptView(info.yawOffsetDeg, 0.0, PromptPhase.TURN, promptTarget(info.label))
    }

    /**
     * Engine thread, every frame: the prompt follows the camera's heading.
     * Held aligned, it logs `PROMPT_ALIGNED`, asks for a query (ACTIVE) and a
     * text read; when both frames are taken it says thanks, then ends.
     */
    private fun trackPrompt(
        tNs: Long,
        pose: Se3,
        tracking: Boolean,
        queryFrame: Boolean,
        ocrFrame: Boolean,
    ) {
        val p = tracker ?: return
        if (paused) {
            endPrompt()
            return
        }
        when (p.update(tNs, viewHeading(pose.rotation), tracking)) {
            PromptPhase.CAPTURE -> {
                publish(live.user(UserActionKind.PROMPT_ALIGNED))
                promptOcrTaken = reader == null
                wantPromptOcr = reader != null
                loop?.trigger(QueryTrigger.PROMPT_ALIGNED)
            }

            PromptPhase.TIMED_OUT -> {
                endPrompt()
                return
            }

            else -> {}
        }
        if (p.phase == PromptPhase.CAPTURE) {
            promptQueryTaken = promptQueryTaken || queryFrame
            promptOcrTaken = promptOcrTaken || ocrFrame
            if (promptQueryTaken && promptOcrTaken) p.captured(tNs)
        }
        val end = p.endNs
        if (end != null && tNs - end >= ui.promptThanksS * NS_PER_S) {
            endPrompt()
            return
        }
        val shown = _prompt.value
        val next = PromptView(Math.toDegrees(p.residual), p.progress, p.phase, shown?.target ?: promptTarget(null))
        if (shown == null || shown.phase != next.phase ||
            abs(shown.turnDeg - next.turnDeg) >= ui.promptTurnStepDeg ||
            abs(shown.progress - next.progress) >= ui.promptRingStep
        ) {
            _prompt.value = next
        }
    }

    /** Engine thread: the prompt leaves the screen and guidance shows the newest decision again. */
    private fun endPrompt() {
        tracker = null
        promptView = null
        wantPromptOcr = false
        _prompt.value = null
        if (!paused) decisionView?.let { _view.value = it }
    }

    /** The next stop of the plan becomes the destination. */
    fun setDestination(nav: String) {
        post {
            dest = nav
            publish(live.user(UserActionKind.DESTINATION_SELECTED, nav))
        }
    }

    /** Stops taking frames and closes the event log; returns at once. Later calls do nothing. */
    fun stop(reason: String = "user") {
        if (!stopped.compareAndSet(false, true)) return
        ar.frameListener = null
        ar.route = null
        network.shutdown()
        runCatching { ocrThread.execute { reader?.close() } }
        ocrThread.shutdown()
        // Draining the image encoder can take seconds: not on the caller's thread.
        recorder?.let { r -> Thread({ runCatching { r.stop() } }, "beliefnav-recorder-stop").start() }
        post {
            if (::live.isInitialized) publish(live.end(reason))
            input?.close()
            trace?.close()
            input = null
            trace = null
            writeSummary()
        }
        engineThread.shutdown()
    }

    private fun onRecord(r: QueryRecord) {
        val status =
            when (r.outcome) {
                "answer" -> HTTP_OK
                "map_changed" -> HTTP_CONFLICT
                "superseded" -> HTTP_GONE
                else -> r.status ?: NO_HTTP
            }
        val rtt = r.rttMs ?: (System.currentTimeMillis() - r.sentUnixMs).toDouble()
        post { publish(live.result(r.meta.requestId, status, rtt, r.response, r.detail)) }
    }

    /** OCR thread: the full camera image read upright (high resolution, E-04-06), sent to the engine even when empty. */
    private fun readText(
        frameTNs: Long,
        planes: YuvPlanes,
        rotationDeg: Int,
    ) {
        try {
            val r = reader ?: return
            val read = r.read(planes.toNv21(1), rotationDeg)
            lastSign = System.nanoTime() to read.lines
            val strings = read.read.map { OcrString(it.text, it.confidence, it.box) }
            lastRead = System.nanoTime() to strings
            post {
                ocrMs += read.ms
                publish(live.ocr(frameTNs, strings, highRes = true))
            }
        } catch (_: Exception) {
            // A failed read is skipped; the next period tries again.
        } finally {
            ocrBusy.set(false)
        }
    }

    /** Engine thread: the thermal policy reads signs and queries less often when the phone runs hot. */
    private fun heat(tNs: Long) {
        val last = lastHeatNs
        if (last != null && tNs - last < guide.thermalCheckS * NS_PER_S) return
        lastHeatNs = tNs
        hot = (thermal()?.status ?: 0) >= guide.hotThermalStatus
        loop?.periodScale = if (hot) guide.hotQueryPeriodScale else 1.0
        if (hot) hotChecks++
    }

    /** Engine thread: AR only while the phone is raised (glance mode, docs/06 §6.4). */
    private fun showRoute() {
        if (!stopped.get()) ar.route = scene.takeIf { _glance.value == Glance.RAISED }
    }

    /** Engine thread: a frame rate and heat sample once per statistics window. */
    private fun sample(tNs: Long) {
        if (eventLog == null) return
        val first = firstNs ?: tNs.also { firstNs = it }
        val last = lastSampleNs
        if (last != null && tNs - last < sampleNs) return
        if (last == null && tNs - first < sampleNs) return
        lastSampleNs = tNs
        samples += GuideSample((tNs - first) / NS_PER_S, ar.measured(), thermal())
    }

    private fun writeSummary() {
        val f = eventLog ?: return
        val end = samples.lastOrNull()?.tS ?: 0.0
        val tail = GuideSample(end, ar.measured(), thermal())
        val sorted = ocrMs.sorted()
        val p50 = sorted.getOrNull(sorted.size / 2)
        val s =
            GuideSummary(
                sessionId,
                device,
                appVersion,
                map.mapVersion,
                fixes is FixSource.Rehearsal,
                samples + tail,
                ar.cfg,
                guide,
                ocrMs.size,
                p50,
                hotChecks,
                promptMs.toList(),
                promptComputeMs.toList(),
                queueMs.sorted().let { q ->
                    if (q.isEmpty()) emptyList() else listOf(q[q.size / 2], q[(q.size * P95).toInt().coerceAtMost(q.size - 1)], q.last())
                },
            )
        runCatching {
            File(
                f.parentFile,
                f.name.replace(EVENTS_SUFFIX, SUMMARY_SUFFIX),
            ).writeText(summaryJson.encodeToString(GuideSummary.serializer(), s))
        }
    }

    /** Runs [block] on the engine thread; after [stop] has shut it down, late frames and answers are dropped. */
    private fun post(block: () -> Unit) {
        try {
            engineThread.execute(block)
        } catch (_: RejectedExecutionException) {
        }
    }

    /** Engine thread: logs the trace and turns the newest decision into the screen's state. */
    private fun publish(out: List<Event>) {
        for (e in out) write(trace, e)
        out.filterIsInstance<BeliefUpdate>().lastOrNull()?.let { _belief.value = it.summary }
        val d = out.filterIsInstance<DecisionEvent>().lastOrNull() ?: return
        lastDecision = d
        committed = d.committedFloor != null
        // Leaving the route asks for a fix at once (docs/06 §6.2).
        val n = session.decisions.offRouteReplans
        if (n > replans) loop?.trigger(QueryTrigger.OFF_ROUTE)
        replans = n
        if (paused) return
        val target = d.destination ?: dest
        val ahead = target?.let { routeAhead(session, map, it) }
        _ahead.value = ahead
        val v = guidanceView(d, session.belief.floorPosterior(), ahead, decisionView, ui)
        decisionView = v
        // Commitment makes a prompt not yet lined up moot.
        val p = tracker
        if (p != null && d.committedFloor != null && (p.phase == PromptPhase.TURN || p.phase == PromptPhase.HOLD)) endPrompt()
        if (tracker == null && d.action == DecisionAction.DISAMBIGUATE) startPrompt(d, v)
        // While a prompt runs the screen keeps it, with the floors in play kept current.
        _view.value = promptView?.copy(chip = v.chip) ?: v
        _pose.value = mapPoseOf(session, map, target)
        // Offline keeps the ribbon drawn before, if any (UX.md 6).
        if (d.state != GuidanceState.DEGRADED) {
            scene = arScene(d, session, map, target, lowVision, colors, ar.cfg.route, ui)
            showRoute()
        }
    }

    private fun write(
        w: Writer?,
        e: Event,
    ) {
        w ?: return
        w.write(EventLog.formatLine(e))
        w.write("\n")
    }

    private fun ArIntrinsics.toContract() = Intrinsics(fx, fy, cx, cy, width, height)

    private companion object {
        const val HTTP_OK = 200
        const val HTTP_CONFLICT = 409
        const val HTTP_GONE = 410

        /** No HTTP answer: a timeout or no network. */
        const val NO_HTTP = 0
        const val LIVE_COMPONENT = "live"
        const val REHEARSAL_DEVICE = "rehearsal"
        const val EVENTS_SUFFIX = "-events.jsonl"
        const val TRACE_SUFFIX = "-trace.jsonl"
        const val SUMMARY_SUFFIX = "-summary.json"
        const val NS_PER_S = 1e9
        const val NS_PER_MS = 1e6
        const val P95 = 0.95
        val summaryJson = Json { encodeDefaults = true }
    }
}
