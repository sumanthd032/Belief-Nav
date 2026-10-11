package org.beliefnav.app.ui.screens

import androidx.compose.runtime.Composable
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import org.beliefnav.app.R
import org.beliefnav.app.guidance.Chip
import org.beliefnav.app.guidance.GuidanceView
import org.beliefnav.app.guidance.Instruction
import org.beliefnav.app.guidance.Turn
import org.beliefnav.app.guidance.VerticalKind
import org.beliefnav.contracts.eventlog.GuidanceState

/**
 * What is spoken, and announced by TalkBack, for a guidance view: the state
 * in words, then the instruction with distances in words (UX.md 6 and 8).
 */
@Composable
fun spokenText(
    v: GuidanceView,
    destination: String,
): String {
    val instruction = spokenInstruction(v.instruction, destination)
    val floors = (v.chip as? Chip.Floors)?.floors.orEmpty()
    val parts =
        when (v.state) {
            GuidanceState.LOCATING -> {
                listOf(stringResource(R.string.speak_locating))
            }

            GuidanceState.AMBIGUOUS, GuidanceState.ROBUST_GUIDE, GuidanceState.PROMPTING -> {
                val notSure =
                    when (floors.size) {
                        0 -> stringResource(R.string.speak_locating)
                        1 -> stringResource(R.string.speak_not_sure_one, floors[0])
                        else -> stringResource(R.string.speak_not_sure_two, floors[0], floors[1])
                    }
                when (v.state) {
                    GuidanceState.ROBUST_GUIDE -> listOf(instruction, stringResource(R.string.speak_robust))
                    GuidanceState.PROMPTING -> listOf(instruction, stringResource(R.string.speak_prompt))
                    else -> listOf(notSure, instruction)
                }
            }

            GuidanceState.COMMITTED -> {
                listOf((v.chip as? Chip.Committed)?.let { stringResource(R.string.speak_floor, it.floor) }.orEmpty(), instruction)
            }

            GuidanceState.REALIGNING -> {
                listOf(stringResource(R.string.speak_adjusting))
            }

            GuidanceState.VERIFYING, GuidanceState.ARRIVED -> {
                listOf(instruction)
            }

            GuidanceState.DEGRADED -> {
                listOf(stringResource(R.string.speak_offline))
            }
        }
    return parts.filter { it.isNotEmpty() }.joinToString(" ")
}

@Composable
private fun spokenInstruction(
    i: Instruction,
    destination: String,
): String =
    when (i) {
        is Instruction.Walk -> {
            when (i.turn) {
                Turn.STRAIGHT -> pluralStringResource(R.plurals.speak_walk_straight, i.distanceM, i.distanceM)
                Turn.LEFT -> pluralStringResource(R.plurals.speak_walk_left, i.distanceM, i.distanceM)
                Turn.RIGHT -> pluralStringResource(R.plurals.speak_walk_right, i.distanceM, i.distanceM)
                Turn.AROUND -> pluralStringResource(R.plurals.speak_walk_around, i.distanceM, i.distanceM)
            }
        }

        is Instruction.TurnIn -> {
            if (i.inM == 0) {
                instructionText(i, destination)
            } else {
                when (i.turn) {
                    Turn.LEFT -> pluralStringResource(R.plurals.speak_turn_left_in, i.inM, i.inM)
                    Turn.RIGHT -> pluralStringResource(R.plurals.speak_turn_right_in, i.inM, i.inM)
                    Turn.AROUND -> pluralStringResource(R.plurals.speak_turn_around_in, i.inM, i.inM)
                    Turn.STRAIGHT -> pluralStringResource(R.plurals.speak_straight_in, i.inM, i.inM)
                }
            }
        }

        is Instruction.Vertical -> {
            when {
                i.inM == 0 -> instructionText(i, destination)
                i.kind == VerticalKind.STAIRS -> pluralStringResource(R.plurals.speak_stairs_in, i.inM, i.toFloor, i.inM)
                else -> pluralStringResource(R.plurals.speak_lift_in, i.inM, i.toFloor, i.inM)
            }
        }

        is Instruction.ArriveIn -> {
            if (i.inM == 0) instructionText(i, destination) else pluralStringResource(R.plurals.speak_arrive_in, i.inM, i.inM)
        }

        else -> {
            instructionText(i, destination)
        }
    }
