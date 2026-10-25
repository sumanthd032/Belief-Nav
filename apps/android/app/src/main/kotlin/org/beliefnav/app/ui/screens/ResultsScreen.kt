package org.beliefnav.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import org.beliefnav.app.R
import org.beliefnav.app.UiConfig
import org.beliefnav.app.guidance.roundDistance
import org.beliefnav.app.need.NeedState
import org.beliefnav.app.need.inPlanOrder
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.contracts.api.NeedCandidate
import org.beliefnav.contracts.api.NeedStatus
import kotlin.math.roundToInt

/**
 * Need results and plan (UX.md 5.3), the clarifying question, or the empty
 * set; while the server is out of reach, the offline note. Without the
 * phone's position the rows show floors only (D-0204).
 */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ResultsScreen(
    need: String,
    state: NeedState?,
    cfg: UiConfig,
    onAnswer: (String) -> Unit,
    onStart: () -> Unit,
    onHelpDesk: () -> Unit,
    onRetry: () -> Unit,
    onBack: () -> Unit,
) {
    var details by remember { mutableStateOf<NeedCandidate?>(null) }
    val scheme = MaterialTheme.colorScheme
    val answered = state as? NeedState.Answered
    val response = answered?.response
    ScreenScaffold(need, onBack) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.m),
        ) {
            when {
                state == null || state == NeedState.Asking -> {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(Spacing.m)) {
                        CircularProgressIndicator(Modifier.size(Spacing.xl), strokeWidth = PROGRESS_STROKE)
                        Text(stringResource(R.string.results_asking), style = MaterialTheme.typography.bodyLarge)
                    }
                }

                state == NeedState.Offline -> {
                    Notice(stringResource(R.string.home_need_offline), stringResource(R.string.action_search_by_name), onBack)
                }

                state == NeedState.MapChanged -> {
                    Notice(stringResource(R.string.results_map_changed), stringResource(R.string.action_try_again), onRetry)
                }

                response == null -> {}

                response.status == NeedStatus.CLARIFY -> {
                    Text(
                        response.clarifyingQuestion.orEmpty(),
                        style = MaterialTheme.typography.headlineSmall,
                        modifier = Modifier.semantics { heading() },
                    )
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(Spacing.s),
                        verticalArrangement = Arrangement.spacedBy(Spacing.s),
                    ) {
                        for (o in response.options.orEmpty()) {
                            GlassCard(
                                Modifier.heightIn(min = LocalDimens.current.touchTarget),
                                shape = CircleShape,
                                onClick = { onAnswer(o) },
                            ) {
                                Box(Modifier.padding(horizontal = Spacing.l, vertical = Spacing.m), contentAlignment = Alignment.Center) {
                                    Text(o, style = MaterialTheme.typography.titleSmall)
                                }
                            }
                        }
                    }
                }

                response.status == NeedStatus.EMPTY -> {
                    Notice(stringResource(R.string.results_empty), stringResource(R.string.action_go_help_desk), onHelpDesk)
                }

                else -> {
                    Text(
                        stringResource(R.string.title_results),
                        style = MaterialTheme.typography.titleLarge,
                        modifier = Modifier.semantics { heading() },
                    )
                    // A name match on the phone has no calibrated likelihoods, so no promise (D-0213).
                    if (!answered.offline) {
                        Text(
                            stringResource(R.string.results_promise),
                            style = MaterialTheme.typography.bodyMedium,
                            color = scheme.onSurfaceVariant,
                        )
                    }
                    if (answered.offline) {
                        Text(
                            stringResource(R.string.results_offline_names),
                            style = MaterialTheme.typography.bodyMedium,
                            color = scheme.secondary,
                        )
                    }
                    val known = answered.positionKnown
                    inPlanOrder(response).forEachIndexed { i, c ->
                        GlassCard(
                            Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget),
                            tint = if (i == 0) scheme.primary else null,
                            onClick = { details = c },
                        ) {
                            Row(
                                Modifier.padding(Spacing.l),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(Spacing.m),
                            ) {
                                Box(
                                    Modifier
                                        .size(RANK_SIZE)
                                        .clip(CircleShape)
                                        .background(if (i == 0) scheme.primary else scheme.surfaceVariant),
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Text(
                                        "${i + 1}",
                                        style = MaterialTheme.typography.titleMedium,
                                        color = if (i == 0) scheme.onPrimary else scheme.onSurfaceVariant,
                                    )
                                }
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                    Text(c.name, style = MaterialTheme.typography.titleMedium)
                                    Text(
                                        if (known) {
                                            stringResource(R.string.results_row, c.floor, roundDistance(c.distM, cfg))
                                        } else {
                                            stringResource(R.string.chip_floor, c.floor)
                                        },
                                        style = MaterialTheme.typography.bodySmall,
                                        color = scheme.onSurfaceVariant,
                                    )
                                }
                                if (!answered.offline) Likelihood(c.pSatisfy, cfg)
                            }
                        }
                    }
                    val plan =
                        when (response.candidates.size) {
                            1 -> R.string.results_plan_one
                            2 -> R.string.results_plan_two
                            else -> R.string.results_plan_more
                        }
                    GlassCard(Modifier.fillMaxWidth(), tint = scheme.secondary) {
                        Column(Modifier.padding(Spacing.l), verticalArrangement = Arrangement.spacedBy(Spacing.xs)) {
                            Text(stringResource(plan), style = MaterialTheme.typography.titleSmall)
                            Text(
                                if (known) {
                                    response.plan
                                        ?.let {
                                            stringResource(
                                                R.string.results_walk,
                                                roundDistance(it.expectedCostM, cfg),
                                            )
                                        }.orEmpty()
                                } else {
                                    stringResource(R.string.results_no_position)
                                },
                                style = MaterialTheme.typography.bodyMedium,
                                color = scheme.onSurfaceVariant,
                            )
                        }
                    }
                    Button(
                        onStart,
                        Modifier.fillMaxWidth().heightIn(min = BIG_BUTTON),
                        shape = MaterialTheme.shapes.medium,
                    ) {
                        Text(stringResource(R.string.action_start), style = MaterialTheme.typography.titleMedium)
                    }
                }
            }
        }
    }
    details?.let { c ->
        ModalBottomSheet(onDismissRequest = { details = null }) {
            Column(Modifier.padding(Spacing.l), verticalArrangement = Arrangement.spacedBy(Spacing.s)) {
                Text(c.name, style = MaterialTheme.typography.titleLarge)
                Text(stringResource(R.string.details_why, c.explanation))
                Text(stringResource(R.string.details_likelihood, stringResource(likelihoodWord(c.pSatisfy, cfg))))
                response?.conformal?.let {
                    val percent = ((1.0 - it.alpha) * PERCENT).roundToInt()
                    Text(pluralStringResource(R.plurals.details_coverage, percent, percent))
                }
            }
        }
    }
}

fun likelihoodWord(
    p: Double,
    cfg: UiConfig,
): Int =
    when {
        p >= cfg.likelyMin -> R.string.likelihood_likely
        p >= cfg.possibleMin -> R.string.likelihood_possible
        else -> R.string.likelihood_unlikely
    }

/** Likelihood in words with a filled-pill indicator, never a percentage (UX.md 5.3). */
@Composable
private fun Likelihood(
    p: Double,
    cfg: UiConfig,
) {
    val word = likelihoodWord(p, cfg)
    val filled = word == R.string.likelihood_likely
    Surface(
        shape = CircleShape,
        color = if (filled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant,
        contentColor = if (filled) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                stringResource(word),
                Modifier.padding(horizontal = Spacing.m, vertical = Spacing.xs),
                style = MaterialTheme.typography.labelLarge,
            )
        }
    }
}

/** A glass card with a message and the one action that helps. */
@Composable
private fun Notice(
    text: String,
    action: String,
    onAction: () -> Unit,
) {
    GlassCard(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(Spacing.l), verticalArrangement = Arrangement.spacedBy(Spacing.l)) {
            Text(text, style = MaterialTheme.typography.bodyLarge)
            Button(onAction, Modifier.fillMaxWidth().heightIn(min = BIG_BUTTON), shape = MaterialTheme.shapes.medium) {
                Text(action, style = MaterialTheme.typography.titleMedium)
            }
        }
    }
}

private const val PERCENT = 100
private val RANK_SIZE = 36.dp
private val BIG_BUTTON = 56.dp
private val PROGRESS_STROKE = 3.dp
