package org.beliefnav.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import kotlinx.coroutines.launch
import org.beliefnav.app.BuildConfig
import org.beliefnav.app.R
import org.beliefnav.app.UiConfig
import org.beliefnav.app.guidance.Chip
import org.beliefnav.app.guidance.GuidanceView
import org.beliefnav.app.guidance.Instruction
import org.beliefnav.app.guidance.PromptTarget
import org.beliefnav.app.guidance.RouteAhead
import org.beliefnav.app.guidance.Turn
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.contracts.config.PromptPolicy
import org.beliefnav.contracts.eventlog.GuidanceState

/** Developer menu (UX.md 4): capture, study and diagnostics. */
@Composable
fun DeveloperScreen(
    onCapture: () -> Unit,
    onStudy: () -> Unit,
    onDiagnostics: () -> Unit,
    onOcrTest: () -> Unit,
    onSoakTest: () -> Unit,
    onLiveTest: () -> Unit,
    onRehearsal: () -> Unit,
    onGallery: () -> Unit,
    saveLogs: Boolean,
    onSaveLogs: (Boolean) -> Unit,
    recordImages: Boolean,
    onRecordImages: (Boolean) -> Unit,
    pilot: PromptPolicy?,
    onPilot: (PromptPolicy?) -> Unit,
    onExportMap: suspend () -> String?,
    tunnelUrl: String?,
    viaTunnel: Boolean,
    onTunnelUrl: (String?) -> Boolean,
    onBack: () -> Unit,
) {
    var exported by remember { mutableStateOf<String?>(null) }
    var pasted by remember { mutableStateOf("") }
    var refused by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    ScreenScaffold(stringResource(R.string.title_developer), onBack) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.m),
        ) {
            val m = Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)
            // Capture mode is for our map makers only (D-0186).
            if (BuildConfig.MAP_MAKER) Button(onCapture, m) { Text(stringResource(R.string.title_capture)) }
            Button(onStudy, m) { Text(stringResource(R.string.title_study)) }
            Button(onDiagnostics, m) { Text(stringResource(R.string.title_diagnostics)) }
            Button(onOcrTest, m) { Text(stringResource(R.string.title_t3)) }
            Button(onSoakTest, m) { Text(stringResource(R.string.title_t1)) }
            Button(onLiveTest, m) { Text(stringResource(R.string.title_live)) }
            Button(onRehearsal, m) { Text(stringResource(R.string.title_rehearsal)) }
            Toggle(stringResource(R.string.dev_save_logs), saveLogs, onSaveLogs)
            Toggle(stringResource(R.string.dev_record_images), recordImages, onRecordImages)
            Text(stringResource(R.string.dev_record_images_note), style = MaterialTheme.typography.bodySmall)
            Text(stringResource(R.string.dev_pilot), style = MaterialTheme.typography.titleSmall)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                for (c in listOf(null, PromptPolicy.NONE, PromptPolicy.RANDOM, PromptPolicy.INFO_GAIN)) {
                    FilterChip(
                        pilot == c,
                        { onPilot(c) },
                        { Text(pilotChoice(c)) },
                        Modifier.heightIn(min = LocalDimens.current.touchTarget),
                    )
                }
            }
            Text(stringResource(R.string.dev_pilot_note), style = MaterialTheme.typography.bodySmall)
            Button(onGallery, m) { Text(stringResource(R.string.title_state_gallery)) }
            val none = stringResource(R.string.dev_export_map_none)
            OutlinedButton({ scope.launch { exported = onExportMap() ?: none } }, m) { Text(stringResource(R.string.dev_export_map)) }
            exported?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
            // The quick tunnel off the campus Wi-Fi (D-0227).
            Text(stringResource(R.string.dev_tunnel), style = MaterialTheme.typography.titleSmall)
            Text(
                stringResource(if (viaTunnel) R.string.dev_tunnel_route_tunnel else R.string.dev_tunnel_route_campus),
                style = MaterialTheme.typography.bodySmall,
            )
            Text(tunnelUrl ?: stringResource(R.string.dev_tunnel_none), style = MaterialTheme.typography.bodySmall)
            OutlinedTextField(
                value = pasted,
                onValueChange = {
                    pasted = it
                    refused = false
                },
                modifier = Modifier.fillMaxWidth(),
                label = { Text(stringResource(R.string.dev_tunnel_label)) },
                singleLine = true,
                isError = refused,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Done),
            )
            if (refused) {
                Text(
                    stringResource(R.string.dev_tunnel_refused),
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                val t = Modifier.heightIn(min = LocalDimens.current.touchTarget)
                OutlinedButton({ if (onTunnelUrl(pasted)) pasted = "" else refused = true }, t, enabled = pasted.isNotBlank()) {
                    Text(stringResource(R.string.dev_tunnel_save))
                }
                OutlinedButton({ onTunnelUrl(null) }, t, enabled = tunnelUrl != null) { Text(stringResource(R.string.dev_tunnel_clear)) }
            }
            Text(stringResource(R.string.dev_tunnel_note), style = MaterialTheme.typography.bodySmall)
            Text(stringResource(R.string.dev_note))
        }
    }
}

@Composable
private fun pilotChoice(c: PromptPolicy?): String =
    stringResource(
        when (c) {
            null -> R.string.dev_pilot_off
            PromptPolicy.NONE -> R.string.dev_pilot_passive
            PromptPolicy.RANDOM -> R.string.dev_pilot_random
            PromptPolicy.INFO_GAIN -> R.string.dev_pilot_info
        },
    )

/** The prompt pilot's condition letter (docs/18): P passive, R random, I information gain. */
fun pilotLetter(c: PromptPolicy): String =
    when (c) {
        PromptPolicy.NONE -> "P"
        PromptPolicy.RANDOM -> "R"
        PromptPolicy.INFO_GAIN -> "I"
    }

/** Every guidance state with sample content, for reviews and screenshots in each theme. */
val galleryViews: List<GuidanceView> =
    listOf(
        GuidanceView(GuidanceState.LOCATING, Chip.Locating, Instruction.HoldUp),
        GuidanceView(GuidanceState.AMBIGUOUS, Chip.Floors(listOf(5, 4)), Instruction.LookAround),
        GuidanceView(
            GuidanceState.PROMPTING,
            Chip.Floors(listOf(5, 4)),
            Instruction.Point(Turn.LEFT, PromptTarget.ROOM_NUMBER),
            promptYawDeg = 45.0,
        ),
        GuidanceView(GuidanceState.ROBUST_GUIDE, Chip.Floors(listOf(5, 4)), Instruction.Walk(Turn.STRAIGHT, 15), robust = true),
        GuidanceView(GuidanceState.AMBIGUOUS, Chip.Floors(listOf(5, 6, 4)), Instruction.LookAround, floorQuestion = listOf(4, 5, 6)),
        GuidanceView(GuidanceState.COMMITTED, Chip.Committed(5), Instruction.TurnIn(Turn.RIGHT, 12), remainingM = 48),
        GuidanceView(GuidanceState.REALIGNING, Chip.Adjusting, Instruction.TurnIn(Turn.RIGHT, 12), remainingM = 48),
        GuidanceView(GuidanceState.VERIFYING, Chip.Committed(5), Instruction.Checking, remainingM = 3),
        GuidanceView(GuidanceState.ARRIVED, Chip.Committed(5), Instruction.Arrived),
        GuidanceView(GuidanceState.DEGRADED, Chip.Offline, Instruction.TurnIn(Turn.RIGHT, 12), limited = true),
    )

@Composable
fun StateGallery(
    cfg: UiConfig,
    showMinimap: Boolean,
    onBack: () -> Unit,
) {
    val pager = rememberPagerState { galleryViews.size }
    HorizontalPager(pager) { i ->
        GuidanceScreen(
            view = galleryViews[i],
            destination = "LAB 1",
            pose = null,
            ahead = RouteAhead(listOf(0.0 to 12.0, -90.0 to 36.0), null, 48.0),
            nav = null,
            nextStop = if (galleryViews[i].state == GuidanceState.ARRIVED) "Copy counter" to 40 else null,
            finished = false,
            paused = false,
            showMinimap = showMinimap,
            cfg = cfg,
            onPause = {},
            onEnd = onBack,
            onWorks = onBack,
            onDoesNotWork = {},
        )
    }
}
