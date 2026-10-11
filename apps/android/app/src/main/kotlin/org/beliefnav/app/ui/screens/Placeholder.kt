package org.beliefnav.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import org.beliefnav.app.R
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing

/** A screen whose content arrives in a later sub-task, with links onward. */
@Composable
fun PlaceholderScreen(
    title: String,
    onBack: (() -> Unit)?,
    links: List<Pair<String, () -> Unit>>,
) {
    ScreenScaffold(title, onBack) { padding ->
        Column(
            Modifier.fillMaxSize().padding(padding).padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.m),
        ) {
            Text(stringResource(R.string.placeholder_note))
            for ((label, go) in links) {
                Button(go, Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)) { Text(label) }
            }
        }
    }
}
