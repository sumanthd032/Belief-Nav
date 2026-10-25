package org.beliefnav.contracts.config

import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.JsonElement

/** A named component config with its serializer and defaults. */
class ConfigComponent<T : Any>(
    val name: String,
    val serializer: KSerializer<T>,
    val defaults: T,
) {
    fun hash(value: T = defaults): String = ConfigHash.of(serializer, value)

    fun encode(value: T = defaults): JsonElement = ConfigJson.encodeToJsonElement(serializer, value)

    fun decode(element: JsonElement): T = ConfigJson.decodeFromJsonElement(serializer, element)

    fun toJson(value: T = defaults): String = ConfigJson.encodeToString(serializer, value)

    fun fromJson(text: String): T = ConfigJson.decodeFromString(serializer, text)
}

/** The phone-side components, named as in `beliefnav_core.config.PHONE_COMPONENTS`. */
object PhoneConfigs {
    val CLOCK = ConfigComponent("clock", ClockConfig.serializer(), ClockConfig())
    val BELIEF = ConfigComponent("belief", BeliefConfig.serializer(), BeliefConfig())
    val ACTIVE = ConfigComponent("active", ActiveConfig.serializer(), ActiveConfig())
    val ROUTING = ConfigComponent("routing", RoutingConfig.serializer(), RoutingConfig())
    val DECISION = ConfigComponent("decision", DecisionConfig.serializer(), DecisionConfig())
    val RENDER = ConfigComponent("render", RenderConfig.serializer(), RenderConfig())
    val QUERY = ConfigComponent("query", QueryConfig.serializer(), QueryConfig())
    val NEED_FLOW = ConfigComponent("need_flow", NeedFlowConfig.serializer(), NeedFlowConfig())

    val ALL: List<ConfigComponent<*>> = listOf(CLOCK, BELIEF, ACTIVE, ROUTING, DECISION, RENDER, QUERY, NEED_FLOW)
}
