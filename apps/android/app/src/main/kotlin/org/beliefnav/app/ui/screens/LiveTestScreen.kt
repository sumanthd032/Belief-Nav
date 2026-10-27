package org.beliefnav.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.flow.MutableStateFlow
import org.beliefnav.app.BeliefNavApplication
import org.beliefnav.app.R
import org.beliefnav.app.live.LiveLocalization
import org.beliefnav.app.live.LiveState
import org.beliefnav.app.settings.DeviceKeyStore
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.ar.ArSession
import org.beliefnav.net.QueryRecord

/** Live localization against the server (S10.1, D-0173): the query path end to end, with a report. */
@Composable
fun LiveTestScreen(onBack: () -> Unit) {
    ScreenScaffold(stringResource(R.string.title_live), onBack) { padding ->
        Box(Modifier.fillMaxSize().padding(padding)) { WithAr { ar -> LivePanel(ar) } }
    }
}

@Composable
private fun LivePanel(ar: ArSession) {
    val context = LocalContext.current
    val keys = remember { DeviceKeyStore(context) }
    var hasKey by remember { mutableStateOf(keys.has()) }
    var keyText by remember { mutableStateOf("") }
    var problem by remember { mutableStateOf<Int?>(null) }
    var run by remember { mutableStateOf<LiveLocalization?>(null) }
    var saved by remember { mutableStateOf<String?>(null) }
    val idle = remember { MutableStateFlow(LiveState()) }
    val live by (run?.live ?: idle).collectAsStateWithLifecycle()

    fun finish() {
        val r = run ?: return
        run = null
        val report = r.stop()
        if (report.records.isNotEmpty() || report.map != null || report.mapError != null) {
            saved = writeReport(context, "live", report.toJson())
        }
    }
    DisposableEffect(Unit) { onDispose { finish() } }

    val panel = MaterialTheme.colorScheme.surface.copy(alpha = PANEL_ALPHA)
    val target48 = Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)
    Column(Modifier.fillMaxSize().padding(Spacing.m), verticalArrangement = Arrangement.SpaceBetween) {
        Surface(color = panel, contentColor = MaterialTheme.colorScheme.onSurface, shape = MaterialTheme.shapes.medium) {
            Column(Modifier.padding(Spacing.m), verticalArrangement = Arrangement.spacedBy(Spacing.xs)) {
                Text(stringResource(R.string.live_note), style = MaterialTheme.typography.titleMedium)
                val map = live.map
                when {
                    live.mapError != null -> {
                        Text(stringResource(R.string.live_map_failed, live.mapError.orEmpty()))
                    }

                    map != null -> {
                        Text(
                            stringResource(
                                R.string.live_map,
                                map.mapVersion,
                                map.bytes / BYTES_PER_KB,
                                map.floors.joinToString(", "),
                                map.publicPlaces,
                            ),
                        )
                    }

                    run != null -> {
                        Text(stringResource(R.string.live_map_loading))
                    }
                }
                val s = live.summary
                if (s.sent > 0) {
                    Text(stringResource(R.string.live_counts, s.sent, s.answered, s.located, s.unavailable))
                    s.rttMsP50?.let { rtt -> Text(stringResource(R.string.live_rtt, rtt, s.serverMsP50 ?: 0.0)) }
                }
                live.last?.let { Text(lastLine(it)) }
                saved?.let { Text(stringResource(R.string.diag_saved, it)) }
                problem?.let { Text(stringResource(it), color = MaterialTheme.colorScheme.error) }
            }
        }
        Surface(color = panel, contentColor = MaterialTheme.colorScheme.onSurface, shape = MaterialTheme.shapes.medium) {
            Column(Modifier.padding(Spacing.m), verticalArrangement = Arrangement.spacedBy(Spacing.s)) {
                if (!hasKey) {
                    OutlinedTextField(
                        keyText,
                        { keyText = it },
                        Modifier.fillMaxWidth(),
                        label = { Text(stringResource(R.string.live_key_label)) },
                        singleLine = true,
                        visualTransformation = PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                    )
                    Button(
                        {
                            keys.save(keyText)
                            keyText = ""
                            hasKey = true
                            problem = null
                        },
                        target48,
                        enabled = keyText.isNotBlank(),
                    ) { Text(stringResource(R.string.live_key_save)) }
                } else {
                    Text(stringResource(R.string.live_key_saved))
                    OutlinedButton(
                        {
                            keys.clear()
                            hasKey = false
                        },
                        target48,
                        enabled = run == null,
                    ) { Text(stringResource(R.string.live_key_forget)) }
                }
                Button(
                    {
                        val key = keys.read()
                        if (key == null) {
                            problem = R.string.live_key_unreadable
                            hasKey = false
                        } else {
                            saved = null
                            problem = null
                            val campus = (context.applicationContext as BeliefNavApplication).campus
                            run = LiveLocalization(context, ar, key, keys.deviceId, campus).also { it.start() }
                        }
                    },
                    target48,
                    enabled = hasKey && run == null,
                ) { Text(stringResource(R.string.live_start)) }
                OutlinedButton({ finish() }, target48, enabled = run != null) { Text(stringResource(R.string.live_stop)) }
            }
        }
    }
}

@Composable
private fun lastLine(r: QueryRecord): String {
    val response = r.response
    val best = response?.hypotheses?.firstOrNull()
    return when {
        best != null -> stringResource(R.string.live_last_fix, best.floor, best.pCorrect, best.inliers, r.rttMs ?: 0.0)
        response != null -> stringResource(R.string.live_last_empty, response.reason?.name ?: "-")
        else -> stringResource(R.string.live_last_other, r.outcome, r.detail ?: r.status?.toString().orEmpty())
    }
}

private const val PANEL_ALPHA = 0.85f
private const val BYTES_PER_KB = 1024
