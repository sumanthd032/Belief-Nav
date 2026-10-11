package org.beliefnav.app.ui.screens

import android.os.Build
import android.os.SystemClock
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import org.beliefnav.app.R
import org.beliefnav.app.study.StudyLog
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.capture.CaptureRecorder
import org.beliefnav.contracts.study.StudyCondition
import org.beliefnav.contracts.study.TaskOutcome
import java.io.File
import java.time.Instant

/**
 * Study mode stub (UX.md 5.9, docs/06 6.6): the experimenter sets a random
 * participant code and locks the condition, the participant gives consent,
 * then tasks are started and ended. Participants never see the condition.
 * Nothing is written before consent. Completed in Step 14.
 */
@Composable
fun StudyScreen(onBack: () -> Unit) {
    val context = LocalContext.current
    val appVersion =
        remember {
            context.packageManager
                .getPackageInfo(context.packageName, 0)
                .versionName
                .orEmpty()
        }
    var code by remember { mutableStateOf(StudyLog.participantCode()) }
    var condition by remember { mutableStateOf<StudyCondition?>(null) }
    var locked by remember { mutableStateOf(false) }
    var log by remember { mutableStateOf<StudyLog?>(null) }
    var ended by remember { mutableStateOf<String?>(null) }
    var running by remember { mutableStateOf(false) }
    var taskNo by remember { mutableIntStateOf(1) }
    val target = Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)

    fun end() {
        log?.let {
            it.end(END_REASON)
            ended = it.dir.absolutePath
        }
        log = null
    }
    // Leaving mid-session closes it cleanly.
    DisposableEffect(Unit) { onDispose { log?.end(END_REASON) } }
    BackHandler(enabled = log != null) { end() }
    ScreenScaffold(stringResource(R.string.title_study), onBack) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.m),
        ) {
            val current = log
            val done = ended
            when {
                done != null -> {
                    Text(stringResource(R.string.study_saved), style = MaterialTheme.typography.headlineSmall)
                    Text(stringResource(R.string.diag_saved, done))
                    Button(onBack, target) { Text(stringResource(R.string.cap_done)) }
                }

                current != null -> {
                    Text(stringResource(R.string.study_task, taskNo), style = MaterialTheme.typography.headlineSmall)
                    if (!running) {
                        Button({
                            current.startTask("T$taskNo")
                            running = true
                        }, target) { Text(stringResource(R.string.study_start_task)) }
                    } else {
                        Button({
                            current.endTask(TaskOutcome.COMPLETED)
                            running = false
                            taskNo++
                        }, target) { Text(stringResource(R.string.study_task_done)) }
                        OutlinedButton({
                            current.endTask(TaskOutcome.GAVE_UP)
                            running = false
                            taskNo++
                        }, target) { Text(stringResource(R.string.study_gave_up)) }
                    }
                    OutlinedButton(::end, target) { Text(stringResource(R.string.study_end)) }
                }

                locked -> {
                    Text(stringResource(R.string.study_consent_title), style = MaterialTheme.typography.headlineSmall)
                    Text(stringResource(R.string.study_consent_text))
                    Button({
                        val root = File(context.getExternalFilesDir(null), STUDIES_DIR)
                        log =
                            StudyLog(
                                root,
                                CaptureRecorder.sessionIdNow(),
                                code,
                                checkNotNull(condition),
                                CONSENT_VERSION,
                                Instant.now(),
                                Build.MODEL,
                                appVersion,
                                SystemClock::elapsedRealtimeNanos,
                            )
                    }, target) { Text(stringResource(R.string.study_agree)) }
                    OutlinedButton({
                        locked = false
                        code = StudyLog.participantCode()
                    }, target) { Text(stringResource(R.string.study_decline)) }
                }

                else -> {
                    Text(stringResource(R.string.study_experimenter), style = MaterialTheme.typography.titleMedium)
                    Text(stringResource(R.string.study_code, code), style = MaterialTheme.typography.headlineSmall)
                    OutlinedButton({ code = StudyLog.participantCode() }, target) { Text(stringResource(R.string.study_new_code)) }
                    Text(stringResource(R.string.study_condition), style = MaterialTheme.typography.titleSmall)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                        for (c in StudyCondition.entries) {
                            FilterChip(
                                condition == c,
                                { condition = c },
                                { Text(conditionText(c)) },
                                Modifier.heightIn(min = LocalDimens.current.touchTarget),
                            )
                        }
                    }
                    Button({ locked = true }, target, enabled = condition != null) { Text(stringResource(R.string.study_lock)) }
                }
            }
        }
    }
}

@Composable
private fun conditionText(c: StudyCondition): String =
    stringResource(
        when (c) {
            StudyCondition.BASELINE -> R.string.study_cond_baseline
            StudyCondition.AR_ONLY -> R.string.study_cond_ar
            StudyCondition.FULL -> R.string.study_cond_full
        },
    )

private const val STUDIES_DIR = "studies"
private const val CONSENT_VERSION = "draft-0"
private const val END_REASON = "experimenter"
