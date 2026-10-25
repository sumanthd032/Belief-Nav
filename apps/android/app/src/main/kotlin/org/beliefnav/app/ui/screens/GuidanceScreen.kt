package org.beliefnav.app.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.Check
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import org.beliefnav.app.R
import org.beliefnav.app.UiConfig
import org.beliefnav.app.feedback.Cue
import org.beliefnav.app.feedback.cuesFor
import org.beliefnav.app.feedback.shouldSpeak
import org.beliefnav.app.guidance.Chip
import org.beliefnav.app.guidance.Glance
import org.beliefnav.app.guidance.GuidanceView
import org.beliefnav.app.guidance.Instruction
import org.beliefnav.app.guidance.MapPose
import org.beliefnav.app.guidance.PromptView
import org.beliefnav.app.guidance.RouteAhead
import org.beliefnav.app.guidance.Turn
import org.beliefnav.app.guidance.VerticalKind
import org.beliefnav.app.guidance.roundDistance
import org.beliefnav.app.guidance.turnOf
import org.beliefnav.app.need.ArrivalCheck
import org.beliefnav.app.ui.theme.ColorMode
import org.beliefnav.app.ui.theme.LocalColorMode
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.app.ui.theme.Tokens
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.map.NavGraph
import org.beliefnav.decision.PromptPhase
import kotlin.math.cos
import kotlin.math.sin

/** Guidance (UX.md 5.4 to 5.6): one screen whose content follows the guidance state. */
@Composable
fun GuidanceScreen(
    view: GuidanceView?,
    destination: String,
    pose: MapPose?,
    ahead: RouteAhead?,
    nav: NavGraph?,
    nextStop: Pair<String, Int>?,
    finished: Boolean,
    paused: Boolean,
    showMinimap: Boolean,
    cfg: UiConfig,
    onPause: () -> Unit,
    onEnd: () -> Unit,
    onWorks: () -> Unit,
    onDoesNotWork: () -> Unit,
    /** Speaks a sentence (null: nothing new to say) and plays the cues of a change, when given. */
    onFeedback: ((spoken: String?, cues: List<Cue>) -> Unit)? = null,
    /** The live camera view with its AR content, drawn under everything; the demo has none. */
    camera: (@Composable () -> Unit)? = null,
    /** A short note under the instruction, such as the rehearsal notice. */
    note: String? = null,
    /** How the phone is held: lowered or away shows a large arrow instead of AR (glance mode). */
    glance: Glance = Glance.RAISED,
    /** Low-vision mode's spoken tools (UX.md 9.1); null hides them. */
    lowVision: LowVisionTools? = null,
    /** The live camera prompt and its Skip (UX.md 5.5); without [onSkipPrompt] the prompt shows from [view] alone (the demo). */
    prompt: PromptView? = null,
    onSkipPrompt: (() -> Unit)? = null,
    /** The floor question's answer, null for "Not sure" (docs/07 §3.4c). */
    onFloorAnswer: (Int?) -> Unit = {},
    /** The arrival check at a place of a need's plan (UX.md 5.6); its question is answered with [onWorks] or [onDoesNotWork]. */
    check: ArrivalCheck? = null,
) {
    var steps by remember { mutableStateOf(false) }
    var skipped by remember { mutableStateOf<Double?>(null) }
    var previous by remember { mutableStateOf<GuidanceView?>(null) }
    var lastSpoken by remember { mutableStateOf<GuidanceView?>(null) }
    val spoken = view?.let { spokenText(it, destination) }
    LaunchedEffect(view) {
        val v = view ?: return@LaunchedEffect
        // Cues fire at their own moments; speech follows the glance-mode policy.
        val cues = cuesFor(previous, v)
        val say = spoken != null && shouldSpeak(lastSpoken, v)
        if (say || cues.isNotEmpty()) onFeedback?.invoke(spoken.takeIf { say }, cues)
        if (say) lastSpoken = v
        previous = v
    }
    val question = stringResource(R.string.floor_question)
    LaunchedEffect(view?.floorQuestion != null) {
        if (view?.floorQuestion != null) onFeedback?.invoke(question, emptyList())
    }
    val checkSpoken = checkText(check, destination)
    LaunchedEffect(check) {
        if (check is ArrivalCheck.Ask || check is ArrivalCheck.Failed) onFeedback?.invoke(checkSpoken, emptyList())
    }
    val holdStill = stringResource(R.string.prompt_hold_still)
    val thanks = stringResource(R.string.prompt_thanks)
    LaunchedEffect(prompt?.phase) {
        // The tick when the camera lines up, then what the capture needs (UX.md 5.5 and 10).
        when (prompt?.phase) {
            PromptPhase.HOLD -> {
                onFeedback?.invoke(null, listOf(Cue.ALIGNED))
            }

            PromptPhase.CAPTURE -> {
                onFeedback?.invoke(holdStill, emptyList())
            }

            PromptPhase.DONE -> {
                onFeedback?.invoke(thanks, emptyList())
            }

            else -> {}
        }
    }
    // The prompt gets the space between the status row and the sheet, and the
    // sheet is capped and scrolls, so at large font sizes nothing covers Skip.
    val backdrop = if (camera == null) Modifier.background(Brush.verticalGradient(listOf(Color.Black, Tokens.Brand.ink))) else Modifier
    BoxWithConstraints(Modifier.fillMaxSize().then(backdrop)) {
        camera?.invoke()
        val sheetMax = maxHeight * SHEET_MAX_SHARE
        Column(Modifier.fillMaxSize()) {
            Row(
                Modifier
                    .fillMaxWidth()
                    .windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Top + WindowInsetsSides.Horizontal))
                    .padding(Spacing.l),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.Top,
            ) {
                view?.let { StatusChip(it.chip) }
                if (showMinimap && nav != null && pose != null) Minimap(nav, pose)
            }
            Box(Modifier.weight(1f).fillMaxWidth()) {
                if (camera == null) {
                    Text(
                        stringResource(R.string.guidance_demo_backdrop),
                        color = Color.White.copy(alpha = BACKDROP_ALPHA),
                        modifier = Modifier.align(Alignment.Center).padding(Spacing.xl),
                    )
                }
                if (camera != null && view != null && glance != Glance.RAISED) {
                    GlanceCard(view, glance, instructionText(view.instruction, destination), Modifier.align(Alignment.Center))
                }
                val floors = view?.floorQuestion
                if (floors != null) {
                    FloorQuestion(floors, onFloorAnswer, Modifier.align(Alignment.Center))
                } else if (onSkipPrompt != null) {
                    prompt?.let { LivePromptOverlay(it, onSkipPrompt) }
                } else {
                    val yaw = view?.promptYawDeg
                    if (yaw != null && skipped != yaw) PromptOverlay(yaw, view) { skipped = yaw }
                }
            }
            // A floating glass sheet over the camera (D-0212).
            val glass = LocalColorMode.current != ColorMode.HIGH_CONTRAST
            Surface(
                Modifier
                    .fillMaxWidth()
                    .windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Bottom + WindowInsetsSides.Horizontal))
                    .padding(start = SHEET_INSET, end = SHEET_INSET, bottom = SHEET_INSET)
                    .heightIn(max = sheetMax),
                shape = MaterialTheme.shapes.extraLarge,
                color = MaterialTheme.colorScheme.surface.copy(alpha = if (glass) SHEET_GLASS_ALPHA else 1f),
                contentColor = MaterialTheme.colorScheme.onSurface,
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
            ) {
                Column(
                    Modifier
                        .verticalScroll(rememberScrollState())
                        .padding(start = Spacing.l, end = Spacing.l, top = Spacing.m, bottom = Spacing.l),
                    verticalArrangement = Arrangement.spacedBy(Spacing.m),
                ) {
                    Box(
                        Modifier
                            .align(Alignment.CenterHorizontally)
                            .size(HANDLE_WIDTH, HANDLE_HEIGHT)
                            .clip(CircleShape)
                            .background(MaterialTheme.colorScheme.outlineVariant),
                    )
                    GuidanceSheet(
                        view,
                        destination,
                        spoken,
                        nextStop,
                        finished,
                        paused,
                        onPause,
                        { steps = true },
                        onEnd,
                        onWorks,
                        onDoesNotWork,
                        check,
                    )
                    lowVision?.let { LowVisionButtons(it, view, pose, spoken) }
                    note?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
                }
            }
        }
    }
    if (steps) StepsDialog(ahead, cfg) { steps = false }
}

/** What low-vision mode's spoken tools need (UX.md 9.1). */
class LowVisionTools(
    /** The nearest place to the person, if any is close. */
    val nearby: String?,
    /** The newest sign text the phone read recently; null when sign reading is not running (the demo). */
    val sign: (() -> List<String>)?,
    val speak: (String) -> Unit,
)

/** "Where am I?" (floor, nearest place, next instruction) and "Read the sign", spoken (UX.md 9.1). */
@Composable
private fun LowVisionButtons(
    tools: LowVisionTools,
    view: GuidanceView?,
    pose: MapPose?,
    spoken: String?,
) {
    val next = spoken.orEmpty()
    val where =
        when {
            pose == null || view?.chip !is Chip.Committed -> stringResource(R.string.where_unsure, next)
            tools.nearby != null -> stringResource(R.string.where_near, pose.floor, tools.nearby, next)
            else -> stringResource(R.string.where_floor, pose.floor, next)
        }
    val none = stringResource(R.string.sign_none)
    val target = Modifier.heightIn(min = LocalDimens.current.touchTarget)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s), verticalArrangement = Arrangement.spacedBy(Spacing.s)) {
        OutlinedButton({ tools.speak(where) }, target) { Text(stringResource(R.string.action_where_am_i)) }
        tools.sign?.let { read ->
            OutlinedButton({ tools.speak(read().joinToString(". ").ifBlank { none }) }, target) {
                Text(stringResource(R.string.action_read_sign))
            }
        }
    }
}

/** The instruction with its direction tile, notes, destination and actions of the sheet (D-0212). */
@Composable
private fun GuidanceSheet(
    view: GuidanceView?,
    destination: String,
    spoken: String?,
    nextStop: Pair<String, Int>?,
    finished: Boolean,
    paused: Boolean,
    onPause: () -> Unit,
    onSteps: () -> Unit,
    onEnd: () -> Unit,
    onWorks: () -> Unit,
    onDoesNotWork: () -> Unit,
    check: ArrivalCheck?,
) {
    val c = MaterialTheme.colorScheme
    val asking = check is ArrivalCheck.Ask
    val arrived = !asking && (view?.state == GuidanceState.ARRIVED || check is ArrivalCheck.Confirmed)
    val text =
        when {
            asking -> checkText(check, destination).orEmpty()
            arrived -> stringResource(R.string.arrival_confirm, destination)
            view == null -> stringResource(R.string.chip_locating)
            else -> instructionText(view.instruction, destination)
        }
    val (icon, mirrored) =
        when {
            asking -> R.drawable.ic_search_line to false
            arrived -> R.drawable.ic_check to false
            view == null -> R.drawable.ic_search_line to false
            else -> instructionIcon(view.instruction)
        }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(Spacing.m)) {
        Box(
            Modifier
                .size(DIRECTION_TILE)
                .clip(MaterialTheme.shapes.small)
                .background(if (arrived) c.secondary else c.primary),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                painterResource(icon),
                contentDescription = null,
                tint = if (arrived) c.onSecondary else c.onPrimary,
                modifier = Modifier.size(DIRECTION_ICON).graphicsLayer { scaleX = if (mirrored) -1f else 1f },
            )
        }
        Text(
            text,
            Modifier
                .weight(1f)
                .semantics {
                    liveRegion = LiveRegionMode.Polite
                    if (spoken != null && !arrived) contentDescription = spoken
                },
            style = MaterialTheme.typography.headlineSmall,
        )
    }
    if (check is ArrivalCheck.Failed) {
        Text(checkText(check, destination).orEmpty(), Modifier.semantics { liveRegion = LiveRegionMode.Polite }, color = c.secondary)
    }
    val note = MaterialTheme.typography.bodyMedium
    if (view?.robust == true) Text(stringResource(R.string.guidance_robust_note), style = note, color = c.onSurfaceVariant)
    if (view?.limited == true) Text(stringResource(R.string.guidance_limited_note), style = note, color = c.onSurfaceVariant)
    if (view?.state == GuidanceState.PROMPTING) Text(stringResource(R.string.guidance_why_prompt), style = note, color = c.onSurfaceVariant)
    view?.remainingM?.let {
        if (!arrived) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                Icon(painterResource(R.drawable.ic_pin), contentDescription = null, tint = c.primary, modifier = Modifier.size(18.dp))
                Text(stringResource(R.string.guidance_destination, destination, it), style = MaterialTheme.typography.titleSmall)
            }
        }
    }
    if (finished && !arrived) Text(stringResource(R.string.guidance_demo_finished), style = note, color = c.onSurfaceVariant)
    val tonal = ButtonDefaults.filledTonalButtonColors(containerColor = c.surfaceVariant, contentColor = c.onSurface)
    val big = Modifier.heightIn(min = maxOf(LocalDimens.current.touchTarget, SHEET_BUTTON))
    val shape = MaterialTheme.shapes.medium
    Row(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
        if (asking) {
            Button(onWorks, big.weight(1f), shape = shape) { Text(stringResource(R.string.action_yes)) }
            FilledTonalButton(onDoesNotWork, big.weight(1f), shape = shape, colors = tonal) { Text(stringResource(R.string.action_no)) }
        } else if (arrived) {
            Button(onWorks, big.weight(1f), shape = shape) { Text(stringResource(R.string.action_works)) }
            FilledTonalButton(onDoesNotWork, big.weight(1f), shape = shape, colors = tonal) {
                Text(stringResource(R.string.action_does_not_work))
            }
        } else {
            FilledTonalButton(onPause, big.weight(1f), shape = shape, colors = tonal) {
                Text(stringResource(if (paused) R.string.action_resume else R.string.action_pause))
            }
            FilledTonalButton(onSteps, big.weight(1f), shape = shape, colors = tonal) { Text(stringResource(R.string.action_steps)) }
            Button(
                onEnd,
                big.weight(1f),
                shape = shape,
                colors = ButtonDefaults.buttonColors(containerColor = c.onSurface, contentColor = c.surface),
            ) { Text(stringResource(R.string.action_end)) }
        }
    }
    if (arrived) {
        val next =
            if (nextStop != null) {
                stringResource(R.string.arrival_next, nextStop.first, nextStop.second)
            } else {
                stringResource(R.string.arrival_none_left)
            }
        Text(next, style = note, color = c.onSurfaceVariant)
    }
}

/** The direction tile's icon for an instruction, and whether to mirror it (a left turn). */
private fun instructionIcon(i: Instruction): Pair<Int, Boolean> {
    fun turn(t: Turn) =
        when (t) {
            Turn.STRAIGHT -> R.drawable.ic_arrow_up to false
            Turn.LEFT -> R.drawable.ic_turn_right to true
            Turn.RIGHT -> R.drawable.ic_turn_right to false
            Turn.AROUND -> R.drawable.ic_u_turn to false
        }
    return when (i) {
        is Instruction.Walk -> turn(i.turn)
        is Instruction.TurnIn -> turn(i.turn)
        is Instruction.Point -> turn(i.turn)
        is Instruction.Vertical -> (if (i.kind == VerticalKind.LIFT) R.drawable.ic_lift else R.drawable.ic_stairs) to false
        is Instruction.ArriveIn, Instruction.Arrived -> R.drawable.ic_pin to false
        Instruction.HoldUp -> R.drawable.ic_phone to false
        else -> R.drawable.ic_search_line to false
    }
}

/**
 * An arrow at the screen edge toward the prompt direction, with a short label
 * and Skip (UX.md 5.5). The full sentence is in the sheet below.
 */
@Composable
private fun PromptOverlay(
    yawDeg: Double,
    view: GuidanceView,
    onSkip: () -> Unit,
) {
    Box(Modifier.fillMaxSize()) {
        val left = yawDeg > 0
        Surface(
            Modifier.align(if (left) Alignment.CenterStart else Alignment.CenterEnd).padding(Spacing.m),
            shape = MaterialTheme.shapes.extraLarge,
            color = MaterialTheme.colorScheme.secondaryContainer,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.secondary),
        ) {
            Column(
                Modifier.verticalScroll(rememberScrollState()).padding(Spacing.m),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Icon(
                    if (left) Icons.AutoMirrored.Filled.ArrowBack else Icons.AutoMirrored.Filled.ArrowForward,
                    contentDescription = null,
                    modifier = Modifier.size(LocalDimens.current.icon * ARROW_SCALE),
                )
                (view.instruction as? Instruction.Point)?.let { point ->
                    promptLabel(point.target)?.let { Text(it, Modifier.padding(Spacing.s), style = MaterialTheme.typography.titleMedium) }
                }
                TextButton(onSkip, Modifier.heightIn(min = LocalDimens.current.touchTarget)) { Text(stringResource(R.string.action_skip)) }
            }
        }
    }
}

/** "Which floor did you get off at?" after a lift, one large button per floor (UX.md 9.2) and "Not sure". */
@Composable
private fun FloorQuestion(
    floors: List<Int>,
    onAnswer: (Int?) -> Unit,
    modifier: Modifier,
) {
    Surface(
        modifier.padding(Spacing.l),
        shape = MaterialTheme.shapes.extraLarge,
        color = MaterialTheme.colorScheme.surface.copy(alpha = GLANCE_ALPHA),
        contentColor = MaterialTheme.colorScheme.onSurface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Column(
            Modifier.verticalScroll(rememberScrollState()).padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.m),
        ) {
            Text(
                stringResource(R.string.floor_question),
                style = MaterialTheme.typography.headlineSmall,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            )
            val target = Modifier.heightIn(min = LocalDimens.current.touchTarget * FLOOR_BUTTON_SCALE)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s), verticalArrangement = Arrangement.spacedBy(Spacing.s)) {
                for (f in floors) {
                    Button(
                        { onAnswer(f) },
                        target,
                    ) { Text(stringResource(R.string.chip_floor, f), style = MaterialTheme.typography.titleLarge) }
                }
            }
            OutlinedButton({ onAnswer(null) }, Modifier.heightIn(min = LocalDimens.current.touchTarget)) {
                Text(stringResource(R.string.action_not_sure))
            }
        }
    }
}

/**
 * The camera prompt as the person turns (UX.md 5.5): an arrow at the screen
 * edge toward the target inside a ring that fills with the turn, the short
 * label and Skip; once lined up the ring is full, then "Hold still" while the
 * frames are taken, then "Thanks".
 */
@Composable
private fun LivePromptOverlay(
    p: PromptView,
    onSkip: () -> Unit,
) {
    Box(Modifier.fillMaxSize()) {
        val turning = p.phase == PromptPhase.TURN
        val left = p.turnDeg > 0
        val place =
            when {
                !turning -> Alignment.Center
                left -> Alignment.CenterStart
                else -> Alignment.CenterEnd
            }
        Surface(
            Modifier.align(place).padding(Spacing.m),
            shape = MaterialTheme.shapes.extraLarge,
            color = MaterialTheme.colorScheme.secondaryContainer,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.secondary),
        ) {
            Column(
                Modifier.verticalScroll(rememberScrollState()).padding(Spacing.m),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                val ring = LocalDimens.current.icon * RING_SCALE
                Box(contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(
                        progress = { p.progress.toFloat() },
                        modifier = Modifier.size(ring),
                        strokeWidth = RING_STROKE_DP.dp,
                    )
                    val icon =
                        when {
                            turning && left -> Icons.AutoMirrored.Filled.ArrowBack
                            turning -> Icons.AutoMirrored.Filled.ArrowForward
                            p.phase == PromptPhase.DONE -> Icons.Filled.Check
                            else -> null
                        }
                    icon?.let { Icon(it, contentDescription = null, modifier = Modifier.size(LocalDimens.current.icon * ARROW_SCALE)) }
                }
                val text =
                    when (p.phase) {
                        PromptPhase.CAPTURE -> stringResource(R.string.prompt_hold_still)
                        PromptPhase.DONE -> stringResource(R.string.prompt_thanks)
                        else -> promptLabel(p.target)
                    }
                text?.let {
                    Text(
                        it,
                        Modifier.padding(Spacing.s).semantics { liveRegion = LiveRegionMode.Polite },
                        style = MaterialTheme.typography.titleMedium,
                    )
                }
                if (turning || p.phase == PromptPhase.HOLD) {
                    TextButton(
                        onSkip,
                        Modifier.heightIn(min = LocalDimens.current.touchTarget),
                    ) { Text(stringResource(R.string.action_skip)) }
                }
            }
        }
    }
}

@Composable
private fun StepsDialog(
    ahead: RouteAhead?,
    cfg: UiConfig,
    onClose: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onClose,
        confirmButton = { TextButton(onClose) { Text(stringResource(R.string.action_close)) } },
        title = { Text(stringResource(R.string.guidance_steps_title)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(Spacing.s)) {
                if (ahead == null || (ahead.steps.isEmpty() && ahead.vertical == null)) {
                    Text(stringResource(R.string.guidance_no_steps))
                } else {
                    for ((turn, d) in ahead.steps) {
                        Text(instructionText(Instruction.Walk(turnOf(turn, cfg), roundDistance(d, cfg)), ""))
                    }
                    ahead.vertical?.let { (kind, floor) -> Text(instructionText(Instruction.Vertical(kind, floor, 0), "")) }
                }
            }
        },
    )
}

/**
 * Glance mode with the phone held low or put away (docs/06 §6.4, UX.md 2): a
 * large arrow and distance that read at a glance, or the hint to raise the
 * phone. The sheet below says the same for TalkBack.
 */
@Composable
private fun GlanceCard(
    view: GuidanceView,
    glance: Glance,
    fallback: String,
    modifier: Modifier,
) {
    Surface(
        modifier.padding(Spacing.l).clearAndSetSemantics {},
        shape = MaterialTheme.shapes.extraLarge,
        color = MaterialTheme.colorScheme.surface.copy(alpha = GLANCE_ALPHA),
        contentColor = MaterialTheme.colorScheme.onSurface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Column(Modifier.padding(Spacing.l), horizontalAlignment = Alignment.CenterHorizontally) {
            if (glance == Glance.AWAY) {
                Text(stringResource(R.string.glance_raise), style = MaterialTheme.typography.headlineSmall)
                return@Column
            }
            val (turn, metres) = glanceOf(view.instruction)
            if (turn == null) {
                Text(fallback, style = MaterialTheme.typography.headlineSmall)
                return@Column
            }
            val color = MaterialTheme.colorScheme.primary
            Canvas(Modifier.size(GLANCE_ARROW_DP.dp)) {
                rotate(glanceRotation(turn)) {
                    val w = size.width
                    val h = size.height
                    val head =
                        Path().apply {
                            moveTo(w / 2, 0f)
                            lineTo(w, h * HEAD_SHARE)
                            lineTo(0f, h * HEAD_SHARE)
                            close()
                        }
                    drawPath(head, color)
                    drawRect(color, Offset(w * (1 - SHAFT_SHARE) / 2, h * HEAD_SHARE), Size(w * SHAFT_SHARE, h * (1 - HEAD_SHARE)))
                }
            }
            metres?.let { Text(stringResource(R.string.ar_distance, it), style = MaterialTheme.typography.displaySmall) }
        }
    }
}

/** The direction and distance a glance shows for an instruction, or no direction. */
internal fun glanceOf(i: Instruction): Pair<Turn?, Int?> =
    when (i) {
        is Instruction.TurnIn -> i.turn to i.inM
        is Instruction.Walk -> i.turn to i.distanceM
        is Instruction.ArriveIn -> Turn.STRAIGHT to i.inM
        is Instruction.Vertical -> Turn.STRAIGHT to i.inM
        else -> null to null
    }

/** Degrees to turn an upward arrow to [t]. */
internal fun glanceRotation(t: Turn): Float =
    when (t) {
        Turn.STRAIGHT -> 0f
        Turn.LEFT -> -QUARTER_DEG
        Turn.RIGHT -> QUARTER_DEG
        Turn.AROUND -> 2 * QUARTER_DEG
    }

/** The floor's corridors, the route ahead and the person (hidden in low-vision mode, UX.md 9.1). */
@Composable
private fun Minimap(
    nav: NavGraph,
    pose: MapPose,
) {
    val nodes = remember(nav) { nav.nodes.associateBy { it.id } }
    val edges =
        remember(nav, pose.floor) {
            nav.edges.filter {
                nodes.getValue(it.u).floor == pose.floor &&
                    nodes.getValue(it.v).floor == pose.floor
            }
        }
    val description = stringResource(R.string.guidance_minimap)
    val line = MaterialTheme.colorScheme.outline
    val route = MaterialTheme.colorScheme.primary
    val me = MaterialTheme.colorScheme.secondary
    Surface(
        shape = MaterialTheme.shapes.large,
        color = MaterialTheme.colorScheme.surface.copy(alpha = MINIMAP_ALPHA),
        contentColor = MaterialTheme.colorScheme.onSurface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Canvas(Modifier.size(MINIMAP_DP.dp).padding(Spacing.s).semantics { contentDescription = description }) {
            val xs = edges.flatMap { listOf(nodes.getValue(it.u).xyz[0], nodes.getValue(it.v).xyz[0]) }
            val zs = edges.flatMap { listOf(nodes.getValue(it.u).xyz[2], nodes.getValue(it.v).xyz[2]) }
            if (xs.isEmpty()) return@Canvas
            val minX = xs.min()
            val minZ = zs.min()
            val scale =
                minOf(
                    size.width / (xs.max() - minX).coerceAtLeast(1.0),
                    size.height / (zs.max() - minZ).coerceAtLeast(1.0),
                ).toFloat()

            fun at(
                x: Double,
                z: Double,
            ) = Offset(((x - minX) * scale).toFloat(), ((z - minZ) * scale).toFloat())
            for (e in edges) {
                val a = nodes.getValue(e.u).xyz
                val b = nodes.getValue(e.v).xyz
                drawLine(line, at(a[0], a[2]), at(b[0], b[2]), strokeWidth = STROKE)
            }
            pose.route.zipWithNext { a, b -> drawLine(route, at(a.first, a.second), at(b.first, b.second), strokeWidth = STROKE * 2) }
            val p = at(pose.x, pose.z)
            drawCircle(me, radius = DOT, center = p)
            val look = Offset(-sin(pose.heading).toFloat(), -cos(pose.heading).toFloat()) * (DOT * 2)
            drawLine(me, p, p + look, strokeWidth = STROKE * 2)
        }
    }
}

private const val BACKDROP_ALPHA = 0.6f
private const val GLANCE_ALPHA = 0.9f
private const val GLANCE_ARROW_DP = 120
private const val HEAD_SHARE = 0.5f
private const val SHAFT_SHARE = 0.36f
private const val QUARTER_DEG = 90f

// Largest share of the screen height the sheet takes before it scrolls.
private const val SHEET_MAX_SHARE = 0.55f
private const val ARROW_SCALE = 2f
private const val RING_SCALE = 3f
private const val FLOOR_BUTTON_SCALE = 1.25f
private const val RING_STROKE_DP = 6
private const val MINIMAP_DP = 140
private const val MINIMAP_ALPHA = 0.9f
private const val STROKE = 3f
private const val DOT = 9f
private val SHEET_INSET = 10.dp
private const val SHEET_GLASS_ALPHA = 0.88f
private val HANDLE_WIDTH = 40.dp
private val HANDLE_HEIGHT = 5.dp
private val DIRECTION_TILE = 60.dp
private val DIRECTION_ICON = 30.dp
private val SHEET_BUTTON = 52.dp
