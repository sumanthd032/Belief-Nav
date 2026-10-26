package org.beliefnav.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import org.beliefnav.app.R
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing

/**
 * The thank-you card after live guidance ends at its destination, on the days
 * the feedback page does not open by itself (UX.md 5.6a). [onFeedback] is the
 * "Help us improve this map" link, null when feedback is off in Settings; when
 * no place of the plan worked ([found] false), [onHelpDesk] offers the help desk.
 */
@Composable
fun ThanksScreen(
    name: String,
    found: Boolean,
    onFeedback: (() -> Unit)?,
    onHelpDesk: (() -> Unit)?,
    onDone: () -> Unit,
) {
    ScreenScaffold(stringResource(R.string.title_thanks), onDone) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.m),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            val c = MaterialTheme.colorScheme
            val target = Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)
            val shape = MaterialTheme.shapes.medium
            if (found) {
                Box(
                    Modifier
                        .size(BADGE)
                        .clip(CircleShape)
                        .background(c.secondary),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(painterResource(R.drawable.ic_check), contentDescription = null, tint = c.onSecondary)
                }
            }
            Text(
                if (found) stringResource(R.string.thanks_arrived, name) else stringResource(R.string.thanks_not_found),
                Modifier.semantics {
                    heading()
                    liveRegion = LiveRegionMode.Polite
                },
                style = MaterialTheme.typography.headlineSmall,
            )
            Text(stringResource(if (found) R.string.thanks_body else R.string.thanks_help_desk))
            if (!found && onHelpDesk != null) {
                Button(onHelpDesk, target, shape = shape) { Text(stringResource(R.string.action_go_help_desk)) }
                OutlinedButton(onDone, target, shape = shape) { Text(stringResource(R.string.action_done)) }
            } else {
                Button(onDone, target, shape = shape) { Text(stringResource(R.string.action_done)) }
            }
            onFeedback?.let { TextButton(it, target) { Text(stringResource(R.string.thanks_improve)) } }
        }
    }
}

private val BADGE = 72.dp
