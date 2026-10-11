package org.beliefnav.replay

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.beliefnav.belief.BeliefEngine
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.SCHEMA_VERSION
import org.beliefnav.contracts.config.ActiveConfig
import org.beliefnav.contracts.config.BeliefConfig
import org.beliefnav.contracts.config.DecisionConfig
import org.beliefnav.contracts.config.PhoneConfigs
import org.beliefnav.contracts.config.RenderConfig
import org.beliefnav.contracts.config.RoutingConfig
import org.beliefnav.contracts.eventlog.BeliefUpdate
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.GroundTruth
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.decision.DecisionLayer
import org.beliefnav.map.BuildingMap

/** The engine settings of a replay: one config per phone component. */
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
 * Drives the engine modules over a stream of events exactly as the app does,
 * and produces the trace: a `session_start` describing the replay, then a
 * belief summary and a decision at every decision tick. Ground-truth events
 * never reach the engine.
 */
class ReplaySession(
    private val map: BuildingMap,
    private val configs: EngineConfigs = EngineConfigs(),
    private val stepFree: Boolean = false,
    private val prompts: Boolean = true,
    destination: String? = null,
) {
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
                    device = "replay",
                    appVersion = APP_VERSION,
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

    companion object {
        const val APP_VERSION = "replay-0.1"
    }
}
