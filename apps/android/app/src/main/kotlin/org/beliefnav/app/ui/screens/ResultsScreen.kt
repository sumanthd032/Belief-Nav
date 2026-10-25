package org.beliefnav.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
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
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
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
                    Text(stringResource(R.string.results_asking))
                }

                state == NeedState.Offline -> {
                    Text(stringResource(R.string.home_need_offline), style = MaterialTheme.typography.bodyLarge)
                    Button(onBack, Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)) {
                        Text(stringResource(R.string.action_search_by_name))
                    }
                }

                state == NeedState.MapChanged -> {
                    Text(stringResource(R.string.results_map_changed), style = MaterialTheme.typography.bodyLarge)
                    Button(onRetry, Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)) {
                        Text(stringResource(R.string.action_try_again))
                    }
                }

                response == null -> {}

                response.status == NeedStatus.CLARIFY -> {
                    Text(
                        response.clarifyingQuestion.orEmpty(),
                        style = MaterialTheme.typography.headlineSmall,
                        modifier = Modifier.semantics { heading() },
                    )
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                        for (o in response.options.orEmpty()) {
                            FilterChip(selected = false, onClick = {
                                onAnswer(o)
                            }, label = { Text(o) }, modifier = Modifier.heightIn(min = LocalDimens.current.touchTarget))
                        }
                    }
                }

                response.status == NeedStatus.EMPTY -> {
                    Text(stringResource(R.string.results_empty), style = MaterialTheme.typography.bodyLarge)
                    Button(onHelpDesk, Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)) {
                        Text(stringResource(R.string.action_go_help_desk))
                    }
                }

                else -> {
                    Text(
                        stringResource(R.string.title_results),
                        style = MaterialTheme.typography.titleLarge,
                        modifier = Modifier.semantics { heading() },
                    )
                    Text(stringResource(R.string.results_promise), style = MaterialTheme.typography.bodyMedium)
                    val known = answered.positionKnown
                    inPlanOrder(response).forEachIndexed { i, c ->
                        ListItem(
                            leadingContent = { Text("${i + 1}", style = MaterialTheme.typography.titleLarge) },
                            headlineContent = { Text(c.name) },
                            supportingContent = {
                                Text(
                                    if (known) {
                                        stringResource(R.string.results_row, c.floor, roundDistance(c.distM, cfg))
                                    } else {
                                        stringResource(R.string.chip_floor, c.floor)
                                    },
                                )
                            },
                            trailingContent = { Likelihood(c.pSatisfy, cfg) },
                            modifier = Modifier.heightIn(min = LocalDimens.current.touchTarget).clickableRow { details = c },
                        )
                    }
                    val plan =
                        when (response.candidates.size) {
                            1 -> R.string.results_plan_one
                            2 -> R.string.results_plan_two
                            else -> R.string.results_plan_more
                        }
                    Text(stringResource(plan), style = MaterialTheme.typography.bodyLarge)
                    if (known) {
                        response.plan?.let { Text(stringResource(R.string.results_walk, roundDistance(it.expectedCostM, cfg))) }
                    } else {
                        Text(stringResource(R.string.results_no_position), style = MaterialTheme.typography.bodyMedium)
                    }
                    Button(onStart, Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)) {
                        Text(stringResource(R.string.action_start))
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
        shape = MaterialTheme.shapes.extraLarge,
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

private const val PERCENT = 100
