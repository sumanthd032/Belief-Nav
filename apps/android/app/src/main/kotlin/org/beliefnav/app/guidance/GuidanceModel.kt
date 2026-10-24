package org.beliefnav.app.guidance

import org.beliefnav.app.UiConfig
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.decision.PromptPhase
import kotlin.math.abs
import kotlin.math.roundToInt

/** Direction of a turn, positive angles being to the left (as in the prefix steps). */
enum class Turn { STRAIGHT, LEFT, RIGHT, AROUND }

/** What a camera prompt points at (the engine's labels, UX.md 5.5). */
enum class PromptTarget { ROOM_NUMBER, NAME_SIGN, SIGN, ANY }

enum class VerticalKind { STAIRS, LIFT }

/** The status chip (UX.md section 6). */
sealed interface Chip {
    data object Locating : Chip

    /** Not sure yet: the floors still in play, most likely first. */
    data class Floors(
        val floors: List<Int>,
    ) : Chip

    data class Committed(
        val floor: Int,
    ) : Chip

    data object Adjusting : Chip

    data object Offline : Chip
}

/** The main instruction, as data; the screen turns it into a sentence. */
sealed interface Instruction {
    data object HoldUp : Instruction

    data object LookAround : Instruction

    /** Turn (or not), then walk about [distanceM]: a robust prefix step. */
    data class Walk(
        val turn: Turn,
        val distanceM: Int,
    ) : Instruction

    /** Turn in [inM] metres (0 means now). */
    data class TurnIn(
        val turn: Turn,
        val inM: Int,
    ) : Instruction

    data class Vertical(
        val kind: VerticalKind,
        val toFloor: Int,
        val inM: Int,
    ) : Instruction

    data class ArriveIn(
        val inM: Int,
    ) : Instruction

    data class Point(
        val turn: Turn,
        val target: PromptTarget,
    ) : Instruction

    data object Checking : Instruction

    data object Arrived : Instruction
}

/** The route ahead of a committed position, as egocentric steps. */
data class RouteAhead(
    /** (turn in degrees, positive left; then distance in metres). */
    val steps: List<Pair<Double, Double>>,
    /** The stairs or lift that follow the steps, if the route changes floor. */
    val vertical: Pair<VerticalKind, Int>?,
    val remainingM: Double,
)

/** Everything the guidance screen shows for one decision. */
data class GuidanceView(
    val state: GuidanceState,
    val chip: Chip,
    val instruction: Instruction,
    /** The instruction is right on every floor still in play (robust guidance). */
    val robust: Boolean = false,
    /** Guidance is limited (offline). */
    val limited: Boolean = false,
    val remainingM: Int? = null,
    /** Prompt turn in degrees, positive left, when prompting. */
    val promptYawDeg: Double? = null,
    /** The one-tap floor question after a lift (docs/07 §3.4c): the floors to offer, while it is open. */
    val floorQuestion: List<Int>? = null,
)

/** A camera prompt as the person carries it out (UX.md 5.5), at frame rate. */
data class PromptView(
    /** Turn still needed in degrees, positive left. */
    val turnDeg: Double,
    /** Share of the turn made, 0 to 1, for the alignment ring. */
    val progress: Double,
    val phase: PromptPhase,
    val target: PromptTarget,
)

/** Distances as shown and spoken: to the metre below the limit, then in steps (UX.md 8). */
fun roundDistance(
    m: Double,
    cfg: UiConfig = UiConfig(),
): Int =
    if (m < cfg.fineDistanceLimitM) {
        m.roundToInt()
    } else {
        ((m / cfg.coarseStepM).roundToInt() * cfg.coarseStepM).roundToInt()
    }

fun turnOf(
    deg: Double,
    cfg: UiConfig = UiConfig(),
): Turn =
    when {
        abs(deg) <= cfg.straightMaxDeg -> Turn.STRAIGHT
        abs(deg) >= cfg.aroundMinDeg -> Turn.AROUND
        deg > 0 -> Turn.LEFT
        else -> Turn.RIGHT
    }

fun promptTarget(label: String?): PromptTarget =
    when (label) {
        "the room number" -> PromptTarget.ROOM_NUMBER
        "the name sign" -> PromptTarget.NAME_SIGN
        "the sign" -> PromptTarget.SIGN
        else -> PromptTarget.ANY
    }

/** Floors in play, most likely first, for the "Floor 4 or 5?" chip. */
fun floorsInPlay(
    posterior: Map<Int, Double>,
    cfg: UiConfig = UiConfig(),
): List<Int> =
    posterior.entries
        .filter { it.value >= cfg.chipFloorMinWeight }
        .sortedByDescending { it.value }
        .map { it.key }

/** The instruction for a committed position from the route ahead. */
fun committedInstruction(
    ahead: RouteAhead?,
    cfg: UiConfig = UiConfig(),
): Instruction {
    if (ahead == null) return Instruction.LookAround
    val steps = ahead.steps
    if (steps.isEmpty()) {
        return ahead.vertical?.let { Instruction.Vertical(it.first, it.second, 0) } ?: Instruction.ArriveIn(0)
    }
    val (firstTurn, firstDist) = steps[0]
    val first = turnOf(firstTurn, cfg)
    if (first != Turn.STRAIGHT) return Instruction.TurnIn(first, 0)
    val inM = roundDistance(firstDist, cfg)
    if (steps.size > 1) return Instruction.TurnIn(turnOf(steps[1].first, cfg), inM)
    return ahead.vertical?.let { Instruction.Vertical(it.first, it.second, inM) } ?: Instruction.ArriveIn(inM)
}

/**
 * Maps one decision of the engine to what the guidance screen shows
 * (ARCHITECTURE.md §10, UX.md section 6). [last] carries the previous
 * instruction through re-aligning and offline states.
 */
fun guidanceView(
    d: DecisionEvent,
    posterior: Map<Int, Double>,
    ahead: RouteAhead?,
    last: GuidanceView?,
    cfg: UiConfig = UiConfig(),
): GuidanceView {
    val floors = Chip.Floors(floorsInPlay(posterior, cfg))
    val remaining = ahead?.let { roundDistance(it.remainingM, cfg) }
    val committedChip = d.committedFloor?.let { Chip.Committed(it) } ?: floors
    val view = byState(d, floors, committedChip, remaining, ahead, last, cfg)
    return if (d.floorQuestion != null) view.copy(floorQuestion = d.floorQuestion) else view
}

private fun byState(
    d: DecisionEvent,
    floors: Chip,
    committedChip: Chip,
    remaining: Int?,
    ahead: RouteAhead?,
    last: GuidanceView?,
    cfg: UiConfig,
): GuidanceView =
    when (d.state) {
        GuidanceState.LOCATING -> {
            GuidanceView(d.state, Chip.Locating, Instruction.HoldUp)
        }

        GuidanceState.AMBIGUOUS, GuidanceState.ROBUST_GUIDE -> {
            val step = d.prefix?.steps?.firstOrNull()
            val instruction =
                step?.let { Instruction.Walk(turnOf(it.turnDeg, cfg), roundDistance(it.distanceM, cfg)) }
                    ?: Instruction.LookAround
            GuidanceView(d.state, floors, instruction, robust = d.state == GuidanceState.ROBUST_GUIDE && step != null)
        }

        GuidanceState.PROMPTING -> {
            val p = d.prompt
            val instruction = Instruction.Point(turnOf(p?.yawOffsetDeg ?: 0.0, cfg), promptTarget(p?.label))
            GuidanceView(d.state, floors, instruction, promptYawDeg = p?.yawOffsetDeg)
        }

        GuidanceState.COMMITTED -> {
            GuidanceView(d.state, committedChip, committedInstruction(ahead, cfg), remainingM = remaining)
        }

        GuidanceState.REALIGNING -> {
            GuidanceView(d.state, Chip.Adjusting, last?.instruction ?: Instruction.HoldUp, remainingM = remaining)
        }

        GuidanceState.VERIFYING -> {
            GuidanceView(d.state, committedChip, Instruction.Checking, remainingM = remaining)
        }

        GuidanceState.ARRIVED -> {
            GuidanceView(d.state, committedChip, Instruction.Arrived)
        }

        GuidanceState.DEGRADED -> {
            GuidanceView(d.state, Chip.Offline, last?.instruction ?: Instruction.HoldUp, limited = true)
        }
    }
