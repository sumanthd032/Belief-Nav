package org.beliefnav.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import kotlinx.coroutines.delay
import org.beliefnav.app.R
import org.beliefnav.app.UiConfig
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing

/**
 * The feedback card after arrival (UX.md 5.6a, D-0221): consent first, and
 * only then two ratings and a suggestion. [onSend] gets the answers; during the
 * home [rehearsal] the caller sends nothing, and the card says so.
 */
@Composable
fun FeedbackScreen(
    cfg: UiConfig,
    rehearsal: Boolean,
    onSend: (mapRating: Int?, routeRating: Int?, suggestion: String) -> Unit,
    onNever: () -> Unit,
    onDone: () -> Unit,
) {
    var agreed by rememberSaveable { mutableStateOf(false) }
    var sent by rememberSaveable { mutableStateOf(false) }
    var mapRating by rememberSaveable { mutableStateOf<Int?>(null) }
    var routeRating by rememberSaveable { mutableStateOf<Int?>(null) }
    var suggestion by rememberSaveable { mutableStateOf("") }
    LaunchedEffect(sent) {
        if (!sent) return@LaunchedEffect
        delay((cfg.feedbackThanksS * MS_PER_S).toLong())
        onDone()
    }
    ScreenScaffold(stringResource(R.string.title_feedback), onDone) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.m),
        ) {
            val target = Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)
            val shape = MaterialTheme.shapes.medium
            when {
                sent -> {
                    Text(
                        stringResource(R.string.feedback_thanks),
                        Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                        style = MaterialTheme.typography.headlineSmall,
                    )
                }

                !agreed -> {
                    Text(
                        stringResource(R.string.feedback_consent_title),
                        Modifier.semantics { heading() },
                        style = MaterialTheme.typography.headlineSmall,
                    )
                    Text(stringResource(R.string.feedback_consent_body))
                    if (rehearsal) {
                        Text(stringResource(R.string.feedback_rehearsal), color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Button({ agreed = true }, target, shape = shape) { Text(stringResource(R.string.feedback_consent_yes)) }
                    OutlinedButton(onDone, target, shape = shape) { Text(stringResource(R.string.feedback_not_now)) }
                    TextButton(onNever, target) { Text(stringResource(R.string.feedback_never)) }
                }

                else -> {
                    Rating(stringResource(R.string.feedback_q_map), mapRating) { mapRating = it }
                    Rating(stringResource(R.string.feedback_q_route), routeRating) { routeRating = it }
                    OutlinedTextField(
                        value = suggestion,
                        onValueChange = { suggestion = it.take(cfg.feedbackMaxChars) },
                        modifier = Modifier.fillMaxWidth(),
                        shape = shape,
                        label = { Text(stringResource(R.string.feedback_q_suggestion)) },
                        supportingText = {
                            Text(stringResource(R.string.feedback_chars, suggestion.length, cfg.feedbackMaxChars))
                        },
                        minLines = SUGGESTION_LINES,
                    )
                    val any = mapRating != null || routeRating != null || suggestion.isNotBlank()
                    Button(
                        {
                            onSend(mapRating, routeRating, suggestion)
                            sent = true
                        },
                        target,
                        enabled = any,
                        shape = shape,
                    ) { Text(stringResource(R.string.feedback_send)) }
                    OutlinedButton(onDone, target, shape = shape) { Text(stringResource(R.string.feedback_skip)) }
                }
            }
        }
    }
}

/** One question with five rating tiles, read by TalkBack as "Rating 4 of 5". */
@Composable
private fun Rating(
    question: String,
    value: Int?,
    onPick: (Int) -> Unit,
) {
    val c = MaterialTheme.colorScheme
    Text(question, Modifier.semantics { heading() }, style = MaterialTheme.typography.titleMedium)
    Row(Modifier.fillMaxWidth().selectableGroup(), horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
        for (k in 1..RATING_MAX) {
            val picked = value == k
            val cd = stringResource(R.string.feedback_rating_cd, k)
            Box(
                Modifier
                    .weight(1f)
                    .heightIn(min = LocalDimens.current.touchTarget)
                    .clip(MaterialTheme.shapes.small)
                    .background(if (picked) c.primary else c.surfaceVariant)
                    .selectable(picked, role = Role.RadioButton) { onPick(k) }
                    .semantics { contentDescription = "$question $cd" },
                contentAlignment = Alignment.Center,
            ) {
                Text("$k", style = MaterialTheme.typography.titleMedium, color = if (picked) c.onPrimary else c.onSurface)
            }
        }
    }
    Text(stringResource(R.string.feedback_scale), style = MaterialTheme.typography.bodySmall, color = c.onSurfaceVariant)
}

private const val RATING_MAX = 5
private const val SUGGESTION_LINES = 3
private const val MS_PER_S = 1000.0
