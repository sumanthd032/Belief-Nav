package org.beliefnav.decision

import org.beliefnav.active.ActiveSelector
import org.beliefnav.active.Effort
import org.beliefnav.active.WeightedView
import org.beliefnav.belief.BeliefEngine
import org.beliefnav.belief.CameraView
import org.beliefnav.belief.RenderSmoother
import org.beliefnav.contracts.belief.Pose4Msg
import org.beliefnav.contracts.config.ActiveConfig
import org.beliefnav.contracts.config.DecisionConfig
import org.beliefnav.contracts.config.PromptPolicy
import org.beliefnav.contracts.config.RenderConfig
import org.beliefnav.contracts.config.RoutingConfig
import org.beliefnav.contracts.config.TextEvidenceConfig
import org.beliefnav.contracts.eventlog.DecisionAction
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.eventlog.LocalizeResult
import org.beliefnav.contracts.eventlog.MotionEvent
import org.beliefnav.contracts.eventlog.MotionKind
import org.beliefnav.contracts.eventlog.PrefixInfo
import org.beliefnav.contracts.eventlog.PrefixStep
import org.beliefnav.contracts.eventlog.PromptInfo
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.contracts.eventlog.TrackingChange
import org.beliefnav.contracts.eventlog.TrackingState
import org.beliefnav.contracts.eventlog.UserAction
import org.beliefnav.contracts.eventlog.UserActionKind
import org.beliefnav.frames.Vec3
import org.beliefnav.routing.ActiveRoute
import org.beliefnav.routing.CommonPrefix
import org.beliefnav.routing.RouteConstraints
import org.beliefnav.routing.Router
import org.beliefnav.routing.Step
import java.util.SplittableRandom
import kotlin.math.hypot

/** The `PROMPT_DISMISSED` value that closes the floor question rather than a camera prompt. */
const val FLOOR_QUESTION = "floor_question"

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
    private val routing: RoutingConfig = RoutingConfig(),
    active: ActiveConfig = ActiveConfig(),
    text: TextEvidenceConfig = TextEvidenceConfig(),
    render: RenderConfig = RenderConfig(),
    private val stepFree: Boolean = false,
    /** Ablation switch: never issue camera prompts, whatever `prompt_policy` says. */
    private val prompts: Boolean = true,
) {
    private val map = engine.map
    val router = Router(map.nav, routing)
    private val prefix = CommonPrefix(routing)
    private val selector = ActiveSelector(map, active, text)
    private val smoother = RenderSmoother(render)
    private val minWeight = routing.prefixMinWeight
    private val effort = if (stepFree) Effort.WHEELCHAIR else Effort.WALKING
    private val defaultLoc = engine.cfg.mixture.defaultPDetect
    private val baseCost = active.baseCostS
    private val routineRange = text.routineRangeScale
    private val promptTimeoutNs = (active.promptTimeoutS * NS_PER_S).toLong()
    private val yawActions = active.yawActionsDeg
    private val policy = if (prompts) cfg.promptPolicy else PromptPolicy.NONE
    private var random = SplittableRandom(cfg.randomPromptSeed.toLong())
    private val questionNs = (cfg.floorQuestionS * NS_PER_S).toLong()
    private val questionMinNs = (cfg.floorQuestionMinS * NS_PER_S).toLong()
    private val questionLossNs = (cfg.floorQuestionLossS * NS_PER_S).toLong()
    private val liftRecentNs = (cfg.floorQuestionLiftRecentS * NS_PER_S).toLong()
    private val liftRadius = engine.cfg.motion.liftDoorRadiusM

    // Floors some lift joins to another mapped floor: what the floor question
    // offers when the ridden lift is unknown.
    private val servedFloors =
        map.liftDoors.values
            .flatten()
            .map { d -> map.liftLandings(d.id).map { it.floor } }
            .filter { it.size >= 2 }
            .flatten()
            .distinct()
            .sorted()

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

    // The open camera prompt and when the last one closed (docs/07 §4.5).
    private var promptOpenNs: Long? = null
    private var lastPromptNs: Long? = null

    // The floor question (docs/07 §3.4c): the floors offered and when it
    // opened, whether a fix came since, the last tick the likeliest camera
    // stood near a lift door (with the floors of that shaft), and when tracking
    // was lost.
    private var floorQuestion: List<Int>? = null
    private var floorQuestionNs = 0L
    private var answeredSinceQuestion = false
    private var nearLift: Pair<Long, List<Int>>? = null
    private var lostNs: Long? = null
    private var failures = 0
    private var arrived = false

    /** The route being followed while committed (docs/07 §7.3); the app draws and reads out this one. */
    var activeRoute: ActiveRoute? = null
        private set

    /**
     * A camera prompt is on screen: issued and not yet carried out, skipped,
     * timed out (`prompt_timeout_s`) or made moot by commitment. No other
     * prompt is issued meanwhile.
     */
    val promptOpen: Boolean get() = promptOpenNs != null

    /**
     * The one-tap floor question is on screen (docs/07 §3.4c): after a lift
     * ride, or a long tracking loss near a lift, until it is answered or
     * dismissed, `floor_question_s` passes, or, once it has shown for
     * `floor_question_min_s`, a fix since it opened leaves the belief
     * committed. No camera prompt is issued meanwhile.
     */
    val floorQuestionOpen: Boolean get() = floorQuestion != null

    /** Times the person left the active route and it was planned again; each wants a fresh fix (docs/06 §6.2). */
    var offRouteReplans = 0
        private set

    /** Observe events that matter to the decision layer (server reachability, destinations). */
    fun onEvent(e: Event) {
        when (e) {
            is SessionStart -> {
                nextTickNs = Long.MIN_VALUE
                promptOpenNs = null
                lastPromptNs = null
                random = SplittableRandom(cfg.randomPromptSeed.toLong() xor e.sessionId.hashCode().toLong())
                floorQuestion = null
                nearLift = null
                lostNs = null
                failures = 0
                activeRoute = null
                offRouteReplans = 0
                arrived = false
            }

            is LocalizeResult -> {
                // A new map (409) or a replaced request (410) says the server is reachable (docs/06 §9).
                failures =
                    when (e.httpStatus) {
                        HTTP_OK, HTTP_CONFLICT, HTTP_GONE -> 0
                        else -> failures + 1
                    }
                if (e.httpStatus == HTTP_OK && floorQuestionOpen) answeredSinceQuestion = true
            }

            is MotionEvent -> {
                if (e.kind == MotionKind.LIFT) openFloorQuestion(e.tNs, nearLift?.takeIf { e.startTNs - it.first <= liftRecentNs })
            }

            is TrackingChange -> {
                if (e.state != TrackingState.TRACKING) {
                    if (lostNs == null) lostNs = e.tNs
                } else {
                    val lost = lostNs
                    lostNs = null
                    // A ride ARCore did not track through gives no motion event.
                    val near = nearLift?.takeIf { lost != null && lost - it.first <= liftRecentNs }
                    if (lost != null && near != null && e.tNs - lost >= questionLossNs) openFloorQuestion(e.tNs, near)
                }
            }

            is UserAction -> {
                when (e.action) {
                    UserActionKind.DESTINATION_SELECTED -> {
                        e.value?.let { destination = it }
                    }

                    UserActionKind.FLOOR_ANSWER -> {
                        floorQuestion = null
                    }

                    UserActionKind.PROMPT_DISMISSED -> {
                        if (e.value == FLOOR_QUESTION) {
                            floorQuestion = null
                        } else if (promptOpen) {
                            closePrompt(e.tNs)
                        }
                    }

                    UserActionKind.PROMPT_ALIGNED -> {
                        if (promptOpen) closePrompt(e.tNs)
                    }

                    else -> {}
                }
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

    private fun closePrompt(tNs: Long) {
        promptOpenNs = null
        lastPromptNs = tNs
    }

    /**
     * Opens the floor question with the floors the lift [near] the camera
     * was at stops on, or, with that lift unknown, every floor some lift joins
     * to another; not when fewer than two mapped floors are possible (D-0199).
     */
    private fun openFloorQuestion(
        tNs: Long,
        near: Pair<Long, List<Int>>?,
    ) {
        val floors = near?.second ?: servedFloors
        if (floors.size < 2) return
        floorQuestion = floors
        floorQuestionNs = tNs
        answeredSinceQuestion = false
    }

    /**
     * Each tick: closes a floor question that timed out or that a fresh fix
     * made moot, and remembers when the likeliest camera stood within
     * `lift_door_radius_m` of a lift door, with the floors of its shaft.
     */
    private fun watchLifts(
        tNs: Long,
        hyps: List<WeightedView>,
    ) {
        if (floorQuestionOpen &&
            (
                tNs - floorQuestionNs >= questionNs ||
                    (answeredSinceQuestion && tNs - floorQuestionNs >= questionMinNs && engine.committed() != null)
            )
        ) {
            floorQuestion = null
        }
        if (engine.lastPose == null) return
        val v = hyps.maxByOrNull { it.weight }?.view ?: return
        val door = map.liftDoors[v.floor].orEmpty().minByOrNull { hypot(it.xyz[0] - v.eye.x, it.xyz[2] - v.eye.z) } ?: return
        if (hypot(door.xyz[0] - v.eye.x, door.xyz[2] - v.eye.z) > liftRadius) return
        nearLift = tNs to map.liftLandings(door.id).map { it.floor }
    }

    fun decide(tNs: Long): DecisionEvent {
        promptOpenNs?.let { if (tNs - it >= promptTimeoutNs) closePrompt(tNs) }
        val dest = destination
        val hyps = hypotheses()
        watchLifts(tNs, hyps)
        if (arrived) return event(tNs, DecisionAction.ARRIVED, GuidanceState.ARRIVED)
        if (failures >= cfg.degradedAfterFailures) return event(tNs, DecisionAction.INITIALIZE, GuidanceState.DEGRADED)
        if (hyps.isEmpty() || engine.lastPose == null) return event(tNs, DecisionAction.INITIALIZE, GuidanceState.LOCATING)

        val committed = engine.committed()
        if (committed != null && promptOpen) closePrompt(tNs)
        val entropy = engine.entropyBits()
        val canPrompt = policy != PromptPolicy.NONE && !promptOpen && !floorQuestionOpen
        if (committed == null && canPrompt && entropy > cfg.disambiguateEntropyBits &&
            lastPromptNs.let { it == null || tNs - it >= (cfg.promptCooldownS * NS_PER_S).toLong() }
        ) {
            val p = selector.best(hyps, effort, defaultLoc)
            // Walking on, the next routine (VGA) query brings this much per second.
            val passiveRate = selector.infoGain(hyps, 0.0, defaultLoc, routineRange) / cfg.routineQueryPeriodS
            if (p != null && p.igBits / (p.costS + baseCost) > maxOf(cfg.minIgPerS, passiveRate)) {
                // The random condition prompts at the same moments, in a direction drawn from the same actions.
                val shown =
                    if (policy == PromptPolicy.RANDOM) {
                        selector.promptAt(hyps, Math.toRadians(yawActions[random.nextInt(yawActions.size)]), effort, defaultLoc)
                    } else {
                        p
                    }
                promptOpenNs = tNs
                return event(
                    tNs,
                    DecisionAction.DISAMBIGUATE,
                    GuidanceState.PROMPTING,
                    prompt = PromptInfo(Math.toDegrees(shown.yawOffsetRad), shown.igBits, shown.costS, shown.label),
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
        val ahead = follow(tNs, view, dest)
        return event(
            tNs,
            DecisionAction.GUIDE,
            if (realigning) GuidanceState.REALIGNING else GuidanceState.COMMITTED,
            committedFloor = view.floor,
            routeLengthM = ahead?.remainingM,
            render = render,
        )
    }

    /**
     * The rest of the active route for [view] (docs/07 §7.3). It is planned
     * when there is none or the destination changed, and planned again from
     * the person's place only when they leave it, so the heading at planning
     * time picks the way round once.
     */
    private fun follow(
        tNs: Long,
        view: CameraView,
        dest: String,
    ): ActiveRoute.Ahead? {
        val feet = Vec3(view.eye.x, map.floorY.getValue(view.floor), view.eye.z)
        val current = activeRoute?.takeIf { it.destination == dest }
        if (current != null) {
            if (!current.update(tNs, feet)) return current.ahead(feet)
            offRouteReplans++
        }
        val planned =
            view.place
                ?.let { router.route(it, dest, RouteConstraints(stepFree), view.heading) }
                ?.let { ActiveRoute.of(it, dest, router::position, routing) }
        activeRoute = planned
        planned?.update(tNs, feet)
        return planned?.ahead(feet)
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
    ) = DecisionEvent(tNs, action, state, destination, prompt, prefix, routeLengthM, committedFloor, render, floorQuestion)

    private companion object {
        const val NS_PER_S = 1e9
        const val HTTP_OK = 200
        const val HTTP_CONFLICT = 409
        const val HTTP_GONE = 410
    }
}
