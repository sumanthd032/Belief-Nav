package org.beliefnav.decision

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.beliefnav.belief.BeliefEngine
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.SCHEMA_VERSION
import org.beliefnav.contracts.api.LocalizeHypothesis
import org.beliefnav.contracts.api.LocalizeLatency
import org.beliefnav.contracts.api.LocalizeResponse
import org.beliefnav.contracts.api.OcrString
import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.config.ActiveConfig
import org.beliefnav.contracts.config.BeliefConfig
import org.beliefnav.contracts.config.DecisionConfig
import org.beliefnav.contracts.config.PhoneConfigs
import org.beliefnav.contracts.config.RenderConfig
import org.beliefnav.contracts.config.RoutingConfig
import org.beliefnav.contracts.eventlog.ArPose
import org.beliefnav.contracts.eventlog.BeliefUpdate
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.GroundTruth
import org.beliefnav.contracts.eventlog.LocalizeResult
import org.beliefnav.contracts.eventlog.LocalizeSent
import org.beliefnav.contracts.eventlog.OcrResult
import org.beliefnav.contracts.eventlog.SessionMode
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.contracts.eventlog.TrackingState
import org.beliefnav.contracts.map.NavNodeKind
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.cvFromGl
import org.beliefnav.frames.rotX
import org.beliefnav.frames.rotY
import org.beliefnav.frames.rotZ
import org.beliefnav.map.BuildingMap
import kotlin.math.PI

/** The engine settings of a session: one config per phone component. */
data class EngineConfigs(
    val belief: BeliefConfig = BeliefConfig(),
    val routing: RoutingConfig = RoutingConfig(),
    val active: ActiveConfig = ActiveConfig(),
    val decision: DecisionConfig = DecisionConfig(),
    val render: RenderConfig = RenderConfig(),
) {
    fun hashes(): Map<String, String> =
        mapOf(
            "belief" to PhoneConfigs.BELIEF.hash(belief),
            "routing" to PhoneConfigs.ROUTING.hash(routing),
            "active" to PhoneConfigs.ACTIVE.hash(active),
            "decision" to PhoneConfigs.DECISION.hash(decision),
            "render" to PhoneConfigs.RENDER.hash(render),
        )

    fun json(): Map<String, JsonObject> =
        mapOf(
            "belief" to PhoneConfigs.BELIEF.encode(belief).jsonObject,
            "routing" to PhoneConfigs.ROUTING.encode(routing).jsonObject,
            "active" to PhoneConfigs.ACTIVE.encode(active).jsonObject,
            "decision" to PhoneConfigs.DECISION.encode(decision).jsonObject,
            "render" to PhoneConfigs.RENDER.encode(render).jsonObject,
        )

    companion object {
        /** Reads `{"belief": {...}, "routing": {...}, ...}`; missing components keep their defaults. */
        fun parse(text: String): EngineConfigs {
            val o = ContractJson.parseToJsonElement(text).jsonObject
            val known = setOf("belief", "routing", "active", "decision", "render")
            val unknown = o.keys - known
            require(unknown.isEmpty()) { "unknown config components: $unknown" }
            return EngineConfigs(
                o["belief"]?.let { PhoneConfigs.BELIEF.decode(it) } ?: BeliefConfig(),
                o["routing"]?.let { PhoneConfigs.ROUTING.decode(it) } ?: RoutingConfig(),
                o["active"]?.let { PhoneConfigs.ACTIVE.decode(it) } ?: ActiveConfig(),
                o["decision"]?.let { PhoneConfigs.DECISION.decode(it) } ?: DecisionConfig(),
                o["render"]?.let { PhoneConfigs.RENDER.decode(it) } ?: RenderConfig(),
            )
        }
    }
}

/**
 * Drives the engine modules over a stream of events, in the app and in the
 * replay runner alike, and produces the trace: a `session_start` describing
 * the session, then a belief summary and a decision at every decision tick.
 * Ground-truth events never reach the engine.
 */
class EngineSession(
    private val map: BuildingMap,
    private val configs: EngineConfigs = EngineConfigs(),
    private val stepFree: Boolean = false,
    private val prompts: Boolean = true,
    destination: String? = null,
    /** Written into the trace's `session_start`, and into the live event log's (D-0229). */
    val device: String = "replay",
    val appVersion: String = "replay-0.1",
) {
    /** The map this session runs on. */
    val mapVersion: String get() = map.mapVersion

    /** The belief engine, for views the decision event does not carry. */
    val belief: BeliefEngine get() = engine

    /** The decision layer (destination, router). */
    val decisions: DecisionLayer get() = decision

    private var engine = BeliefEngine(map, configs.belief)
    private var decision = newDecision(destination)

    private fun newDecision(destination: String?) =
        DecisionLayer(
            engine,
            configs.decision,
            configs.routing,
            configs.active,
            configs.belief.text,
            configs.render,
            stepFree,
            prompts,
        ).also { it.destination = destination }

    /** Feeds one input event; returns the trace events it produced, in order. */
    fun feed(e: Event): List<Event> {
        if (e is GroundTruth) return emptyList()
        val out = ArrayList<Event>()
        if (e is SessionStart) {
            val dest = decision.destination
            engine = BeliefEngine(map, configs.belief)
            decision = newDecision(dest)
            out +=
                SessionStart(
                    tNs = e.tNs,
                    schemaVersion = SCHEMA_VERSION,
                    sessionId = e.sessionId,
                    mode = e.mode,
                    device = device,
                    appVersion = appVersion,
                    mapVersion = map.mapVersion,
                    configHashes = configs.hashes() + e.configHashes,
                    configs = configs.json(),
                )
        }
        engine.onEvent(e)
        decision.onEvent(e)
        decision.maybeTick(e.tNs)?.let { d ->
            out += BeliefUpdate(e.tNs, engine.summary(e.tNs))
            out += d
        }
        return out
    }

    fun replay(events: List<Event>): List<Event> = events.flatMap { feed(it) }
}

/**
 * Runs a short throwaway session through a fresh engine on [map]: a two-floor
 * answer at a corridor place, a second of poses, a text read. The phone calls
 * it when guidance starts, so the runtime has compiled the belief, decision
 * and prompt code before the first real answer arrives (cold, that answer
 * held the engine thread for 0.8 s on the A56; docs/10 P6.2). Returns the
 * number of decisions it made.
 */
fun warmUpEngine(
    map: BuildingMap,
    configs: EngineConfigs = EngineConfigs(),
): Int {
    val nodes =
        map.floors
            .mapNotNull { f -> map.nav.nodes.firstOrNull { it.floor == f && it.kind == NavNodeKind.CORRIDOR } }
            .take(2)
    if (nodes.isEmpty()) return 0
    val s = EngineSession(map, configs, destination = nodes.first().id, device = "warm-up", appVersion = "warm-up")
    val start = map.position(nodes.first())

    // ARCore's world is the map's here: a portrait camera at eye height, tilted down a little.
    fun cam(dz: Double) = Se3(rotY(0.0) * rotX(WARM_TILT_RAD) * rotZ(PI / 2), Vec3(start.x, start.y + WARM_EYE_M, start.z - dz))
    var t = WARM_T0_NS
    val out = ArrayList<Event>()
    out += s.feed(SessionStart(t, SCHEMA_VERSION, "warm-up", SessionMode.SIMULATION, "warm-up", "warm-up", map.mapVersion))
    out += s.feed(ArPose(t, cam(0.0).toRowMajor().toList(), TrackingState.TRACKING))
    out += s.feed(LocalizeSent(t, WARM_REQUEST, Priority.COLD, t, cam(0.0).toRowMajor().toList()))
    val hyps =
        nodes.map { n ->
            val c = cam(0.0)
            val p = Se3(c.rotation, Vec3(c.translation.x, map.floorY.getValue(n.floor) + WARM_EYE_M, c.translation.z))
            LocalizeHypothesis(
                cvFromGl(p).toRowMajor().toList(),
                WARM_COV,
                n.floor,
                n.id,
                WARM_INLIERS,
                0.5,
                0.8,
                0.0,
                1.0,
                1.0 / nodes.size,
            )
        }
    t += WARM_STEP_NS
    out +=
        s.feed(
            LocalizeResult(
                t,
                WARM_REQUEST,
                HTTP_OK,
                0.0,
                LocalizeResponse(WARM_REQUEST, map.mapVersion, LocalizeLatency(0.0, 0.0, 0.0, 0.0), hyps),
            ),
        )
    repeat(WARM_POSES) { k ->
        t += WARM_STEP_NS
        out += s.feed(ArPose(t, cam(k * WARM_WALK_M).toRowMajor().toList(), TrackingState.TRACKING))
    }
    val plate =
        map.anchors.anchors
            .firstOrNull()
            ?.textNorm ?: "A"
    out += s.feed(OcrResult(t, t, true, listOf(OcrString(plate, 1.0, listOf(0.0, 0.0, 1.0, 1.0)))))
    s.belief.summary(t)
    return out.count { it is DecisionEvent }
}

private const val WARM_T0_NS = 1_000_000_000L
private const val WARM_STEP_NS = 100_000_000L
private const val WARM_POSES = 12
private const val WARM_WALK_M = 0.1
private const val WARM_EYE_M = 1.4
private const val WARM_TILT_RAD = -0.17
private const val WARM_INLIERS = 150
private const val WARM_REQUEST = "warm-up"
private const val HTTP_OK = 200
private val WARM_COV = DoubleArray(36).also { c -> for (i in 0..5) c[i * 7] = if (i < 3) 0.01 else 4e-4 }.toList()
