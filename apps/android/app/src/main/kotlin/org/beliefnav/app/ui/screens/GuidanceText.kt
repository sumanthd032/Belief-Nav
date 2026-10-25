package org.beliefnav.app.ui.screens

import androidx.compose.runtime.Composable
import androidx.compose.ui.res.stringResource
import org.beliefnav.app.R
import org.beliefnav.app.guidance.Chip
import org.beliefnav.app.guidance.Instruction
import org.beliefnav.app.guidance.PromptTarget
import org.beliefnav.app.guidance.Turn
import org.beliefnav.app.guidance.VerticalKind
import org.beliefnav.app.need.ArrivalCheck
import org.beliefnav.contracts.api.QuestionTemplate

/** The sentence for an instruction (UX.md section 8: full sentences, no concatenation). */
@Composable
fun instructionText(
    i: Instruction,
    destination: String,
): String =
    when (i) {
        Instruction.HoldUp -> {
            stringResource(R.string.instr_hold_up)
        }

        Instruction.LookAround -> {
            stringResource(R.string.instr_look_around)
        }

        is Instruction.Walk -> {
            when (i.turn) {
                Turn.STRAIGHT -> stringResource(R.string.instr_walk_straight, i.distanceM)
                Turn.LEFT -> stringResource(R.string.instr_walk_left, i.distanceM)
                Turn.RIGHT -> stringResource(R.string.instr_walk_right, i.distanceM)
                Turn.AROUND -> stringResource(R.string.instr_walk_around, i.distanceM)
            }
        }

        is Instruction.TurnIn -> {
            if (i.inM == 0) {
                when (i.turn) {
                    Turn.LEFT -> stringResource(R.string.instr_turn_left_now)
                    Turn.RIGHT -> stringResource(R.string.instr_turn_right_now)
                    Turn.AROUND -> stringResource(R.string.instr_turn_around_now)
                    Turn.STRAIGHT -> stringResource(R.string.instr_look_around)
                }
            } else {
                when (i.turn) {
                    Turn.LEFT -> stringResource(R.string.instr_turn_left_in, i.inM)
                    Turn.RIGHT -> stringResource(R.string.instr_turn_right_in, i.inM)
                    Turn.AROUND -> stringResource(R.string.instr_turn_around_in, i.inM)
                    Turn.STRAIGHT -> stringResource(R.string.instr_straight_in, i.inM)
                }
            }
        }

        is Instruction.Vertical -> {
            when {
                i.kind == VerticalKind.STAIRS && i.inM > 0 -> stringResource(R.string.instr_stairs_in, i.toFloor, i.inM)
                i.kind == VerticalKind.STAIRS -> stringResource(R.string.instr_stairs_now, i.toFloor)
                i.inM > 0 -> stringResource(R.string.instr_lift_in, i.toFloor, i.inM)
                else -> stringResource(R.string.instr_lift_now, i.toFloor)
            }
        }

        is Instruction.ArriveIn -> {
            if (i.inM > 0) stringResource(R.string.instr_arrive_in, i.inM) else stringResource(R.string.instr_arrive_here)
        }

        is Instruction.Point -> {
            stringResource(pointText(i.turn, i.target))
        }

        Instruction.Checking -> {
            stringResource(R.string.instr_checking, destination)
        }

        Instruction.Arrived -> {
            stringResource(R.string.instr_arrived, destination)
        }
    }

private fun pointText(
    turn: Turn,
    target: PromptTarget,
): Int =
    when (target) {
        PromptTarget.ROOM_NUMBER -> {
            when (turn) {
                Turn.STRAIGHT -> R.string.instr_point_ahead_room
                Turn.LEFT -> R.string.instr_point_left_room
                Turn.RIGHT -> R.string.instr_point_right_room
                Turn.AROUND -> R.string.instr_point_behind_room
            }
        }

        PromptTarget.NAME_SIGN -> {
            when (turn) {
                Turn.STRAIGHT -> R.string.instr_point_ahead_name
                Turn.LEFT -> R.string.instr_point_left_name
                Turn.RIGHT -> R.string.instr_point_right_name
                Turn.AROUND -> R.string.instr_point_behind_name
            }
        }

        PromptTarget.SIGN -> {
            when (turn) {
                Turn.STRAIGHT -> R.string.instr_point_ahead_sign
                Turn.LEFT -> R.string.instr_point_left_sign
                Turn.RIGHT -> R.string.instr_point_right_sign
                Turn.AROUND -> R.string.instr_point_behind_sign
            }
        }

        PromptTarget.ANY -> {
            when (turn) {
                Turn.STRAIGHT -> R.string.instr_point_ahead_any
                Turn.LEFT -> R.string.instr_point_left_any
                Turn.RIGHT -> R.string.instr_point_right_any
                Turn.AROUND -> R.string.instr_point_behind_any
            }
        }
    }

/** The short label on the prompt arrow (UX.md 5.5), or null when any view will do. */
@Composable
fun promptLabel(target: PromptTarget): String? =
    when (target) {
        PromptTarget.ROOM_NUMBER -> stringResource(R.string.prompt_label_room)
        PromptTarget.NAME_SIGN -> stringResource(R.string.prompt_label_name)
        PromptTarget.SIGN -> stringResource(R.string.prompt_label_sign)
        PromptTarget.ANY -> null
    }

@Composable
fun chipText(c: Chip): String =
    when (c) {
        Chip.Locating -> {
            stringResource(R.string.chip_locating)
        }

        is Chip.Floors -> {
            when (c.floors.size) {
                0 -> stringResource(R.string.chip_locating)
                1 -> stringResource(R.string.chip_floor_maybe, c.floors[0])
                else -> stringResource(R.string.chip_floor_or, c.floors[0], c.floors[1])
            }
        }

        is Chip.Committed -> {
            stringResource(R.string.chip_floor, c.floor)
        }

        Chip.Adjusting -> {
            stringResource(R.string.chip_adjusting)
        }

        Chip.Offline -> {
            stringResource(R.string.chip_offline)
        }
    }

/**
 * The one-tap question or the failure note of an arrival check at
 * [destination] (UX.md 5.6); null for other checks.
 */
@Composable
fun checkText(
    check: ArrivalCheck?,
    destination: String,
): String? =
    when (check) {
        is ArrivalCheck.Ask -> {
            stringResource(askText(check.template), destination)
        }

        is ArrivalCheck.Failed -> {
            val failed = stringResource(failedText(check.template), check.name)
            val then = check.next?.let { stringResource(R.string.check_failed_next, it) } ?: stringResource(R.string.arrival_none_left)
            "$failed $then"
        }

        else -> {
            null
        }
    }

private fun askText(t: QuestionTemplate): Int =
    when (t) {
        QuestionTemplate.OPEN -> R.string.check_ask_open
        QuestionTemplate.PRESENT -> R.string.check_ask_present
        QuestionTemplate.WORKING -> R.string.check_ask_working
        QuestionTemplate.FREE_SEAT -> R.string.check_ask_seat
    }

private fun failedText(t: QuestionTemplate): Int =
    when (t) {
        QuestionTemplate.OPEN -> R.string.check_failed_open
        QuestionTemplate.PRESENT -> R.string.check_failed_present
        QuestionTemplate.WORKING -> R.string.check_failed_working
        QuestionTemplate.FREE_SEAT -> R.string.check_failed_seat
    }
