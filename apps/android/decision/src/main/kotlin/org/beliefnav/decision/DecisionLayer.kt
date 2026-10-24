package org.beliefnav.decision

import org.beliefnav.active.ActiveSelector
import org.beliefnav.active.Effort
import org.beliefnav.active.WeightedView
import org.beliefnav.belief.BeliefEngine
import org.beliefnav.belief.RenderSmoother
import org.beliefnav.contracts.belief.Pose4Msg
import org.beliefnav.contracts.config.ActiveConfig
import org.beliefnav.contracts.config.DecisionConfig
import org.beliefnav.contracts.config.RenderConfig
import org.beliefnav.contracts.config.RoutingConfig
import org.beliefnav.contracts.config.TextEvidenceConfig
import org.beliefnav.contracts.eventlog.DecisionAction
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.eventlog.LocalizeResult
import org.beliefnav.contracts.eventlog.PrefixInfo
import org.beliefnav.contracts.eventlog.PrefixStep
import org.beliefnav.contracts.eventlog.PromptInfo
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.contracts.eventlog.UserAction
import org.beliefnav.contracts.eventlog.UserActionKind
import org.beliefnav.frames.Pose4
import org.beliefnav.routing.CommonPrefix
import org.beliefnav.routing.RouteConstraints
import org.beliefnav.routing.Router
import org.beliefnav.routing.Step
import kotlin.math.hypot

/**
 * The dual-belief decision layer (docs/07 §8) and the guidance state machine
 * (ARCHITECTURE.md §10). At `rate_hz` it reads the pose belief and picks one
 * action, in the order of the spec's table: initialise, disambiguate,
 * robust-guide, guide, verify (asking for clarification belongs to the need
 * side, Step 3).
 */
class DecisionLayer(
    private val engine: BeliefEngine,
    private val cfg: DecisionConfig = DecisionConfig(),
    routing: RoutingConfig = RoutingConfig(),
    active: ActiveConfig = ActiveConfig(),
    text: TextEvidenceConfig = TextEvidenceConfig(),
    render: RenderConfig = RenderConfig(),
    private val stepFree: Boolean = false,
    /** Ablation switch: never issue camera prompts. */
    private val prompts: Boolean = true,
) {
    private val map = engine.map
    val router = Router(map.nav, routing)
    private val prefix = CommonPrefix(routing)
    private val selector = ActiveSelector(map, active, text)
    private val smoother = RenderSmoother(render)

    /** The rate-limited T_{M<-A} the AR route is drawn with (docs/07 §2.5); null before the first commit. */
    val drawAlignment: Pose4? get() = smoother.current
    private val minWeight = routing.prefixMinWeight
    private val effort = if (stepFree) Effort.WHEELCHAIR else Effort.WALKING
    private val defaultLoc = engine.cfg.mixture.defaultPDetect
    private val baseCost = active.baseCostS
    private val routineRange = text.routineRangeScale

    /**
     * The destination as a navigation node id. A new one (the next stop of a
     * plan, after the last one failed) clears an earlier arrival.
     */
    var destination: String? = null
        set(value) {
            if (value != field) arrived = false
            field = value
        }
    private var nextTickNs = Long.MIN_VALUE
    private var lastPromptNs: Long? = null
    private var failures = 0
    private var arrived = false

    /** Observe events that matter to the decision layer (server reachability, destinations). */
    fun onEvent(e: Event) {
        when (e) {
            is SessionStart -> {
                nextTickNs = Long.MIN_VALUE
                lastPromptNs = null
                failures = 0
                arrived = false
            }

            is LocalizeResult -> {
                // A new map (409) or a replaced request (410) says the server is reachable (docs/06 §9).
                failures =
                    when (e.httpStatus) {
                        HTTP_OK, HTTP_CONFLICT, HTTP_GONE -> 0
                        else -> failures + 1
                    }
            }

            is UserAction -> {
                if (e.action == UserActionKind.DESTINATION_SELECTED) e.value?.let { destination = it }
            }

            else -> {}
        }
    }

    /** A decision when one is due at [tNs] (every 1 / rate_hz seconds), else null. */
    fun maybeTick(tNs: Long): DecisionEvent? {
        if (tNs < nextTickNs) return null
        nextTickNs = tNs + (NS_PER_S / cfg.rateHz).toLong()
        return decide(tNs)
    }

    private fun hypotheses(): List<WeightedView> {
        val w = engine.weights()
        return engine.components.mapIndexedNotNull { i, c -> c.view?.let { WeightedView(w[i], it) } }
    }

    fun decide(tNs: Long): DecisionEvent {
        val dest = destination
        val hyps = hypotheses()
        if (arrived) return event(tNs, DecisionAction.ARRIVED, GuidanceState.ARRIVED)
        if (failures >= cfg.degradedAfterFailures) return event(tNs, DecisionAction.INITIALIZE, GuidanceState.DEGRADED)
        if (hyps.isEmpty() || engine.lastPose == null) return event(tNs, DecisionAction.INITIALIZE, GuidanceState.LOCATING)

        val committed = engine.committed()
        val entropy = engine.entropyBits()
        if (committed == null && prompts && entropy > cfg.disambiguateEntropyBits &&
            lastPromptNs.let { it == null || tNs - it >= (cfg.promptCooldownS * NS_PER_S).toLong() }
        ) {
            val p = selector.best(hyps, effort, defaultLoc)
            // Walking on, the next routine (VGA) query brings this much per second.
            val passiveRate = selector.infoGain(hyps, 0.0, defaultLoc, routineRange) / cfg.routineQueryPeriodS
            if (p != null && p.igBits / (p.costS + baseCost) > maxOf(cfg.minIgPerS, passiveRate)) {
                lastPromptNs = tNs
                return event(
                    tNs,
                    DecisionAction.DISAMBIGUATE,
                    GuidanceState.PROMPTING,
                    prompt = PromptInfo(Math.toDegrees(p.yawOffsetRad), p.igBits, p.costS, p.label),
                )
            }
        }
        if (committed == null) {
            val steps = if (dest != null) robustPrefix(hyps, dest) else null
            if (steps != null) {
                val info = PrefixInfo(steps.map { PrefixStep(Math.toDegrees(it.turnRad), it.distanceM) }, prefix.length(steps))
                return event(tNs, DecisionAction.ROBUST_GUIDE, GuidanceState.ROBUST_GUIDE, prefix = info)
            }
            return event(tNs, DecisionAction.INITIALIZE, GuidanceState.AMBIGUOUS)
        }

        val view = committed.view ?: return event(tNs, DecisionAction.INITIALIZE, GuidanceState.LOCATING)
        val anchor = engine.anchor
        val pose = engine.lastPose
        val drawn =
            if (anchor != null && pose != null) {
                smoother.update(anchor.mapFromAr(committed.g.pose), pose.translation, 1.0 / cfg.rateHz)
            } else {
                null
            }
        val realigning = drawn?.realigning ?: false
        val render = drawn?.mapFromAr?.let { Pose4Msg(it.tx, it.ty, it.tz, it.yaw) }
        if (dest == null) {
            return event(
                tNs,
                DecisionAction.GUIDE,
                if (realigning) GuidanceState.REALIGNING else GuidanceState.COMMITTED,
                committedFloor = view.floor,
                render = render,
            )
        }
        val target = map.nodes.getValue(dest)
        val sameFloor = target.floor == view.floor
        val dist = hypot(target.xyz[0] - view.eye.x, target.xyz[2] - view.eye.z)
        if (sameFloor && dist <= cfg.arrivalDistanceM) {
            arrived = true
            return event(tNs, DecisionAction.ARRIVED, GuidanceState.ARRIVED, committedFloor = view.floor, render = render)
        }
        if (sameFloor && dist <= cfg.verifyDistanceM) {
            return event(
                tNs,
                DecisionAction.VERIFY,
                GuidanceState.VERIFYING,
                committedFloor = view.floor,
                routeLengthM = dist,
                render = render,
            )
        }
        val start = view.place
        val route = start?.let { router.route(it, dest, RouteConstraints(stepFree), view.heading) }
        return event(
            tNs,
            DecisionAction.GUIDE,
            if (realigning) GuidanceState.REALIGNING else GuidanceState.COMMITTED,
            committedFloor = view.floor,
            routeLengthM = route?.lengthM,
            render = render,
        )
    }

    /** The information-seeking common prefix (docs/07 §7.1), or null when none is usable. */
    fun robustPrefix(
        hyps: List<WeightedView>,
        dest: String,
    ): List<Step>? {
        val strong = hyps.filter { it.weight >= minWeight }.sortedByDescending { it.weight }
        if (strong.isEmpty()) return null
        val routes =
            strong.map { h ->
                val start = h.view.place ?: return null
                val r = router.route(start, dest, RouteConstraints(stepFree), h.view.heading) ?: return null
                prefix.steps(prefix.polyline(h.view.eye, r.nodes.map { router.position(it) }), h.view.heading)
            }
        val longest = prefix.longest(routes)
        if (!prefix.usable(longest)) return null
        val candidates = prefix.candidates(longest)
        return selector.choosePrefix(strong, candidates, defaultLoc)?.first ?: longest
    }

    private fun event(
        tNs: Long,
        action: DecisionAction,
        state: GuidanceState,
        prompt: PromptInfo? = null,
        prefix: PrefixInfo? = null,
        routeLengthM: Double? = null,
        committedFloor: Int? = null,
        render: Pose4Msg? = null,
    ) = DecisionEvent(tNs, action, state, destination, prompt, prefix, routeLengthM, committedFloor, render)

    private companion object {
        const val NS_PER_S = 1e9
        const val HTTP_OK = 200
        const val HTTP_CONFLICT = 409
        const val HTTP_GONE = 410
    }
}
