package org.beliefnav.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ListItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import org.beliefnav.app.R
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.map.BuildingMap
import org.beliefnav.routing.PlaceSearch

/**
 * Home rehearsal (Developer, D-0177): pick the place the stand-in server puts
 * the phone at; live guidance then runs off campus with simulated answers.
 */
@Composable
fun RehearsalScreen(
    map: BuildingMap?,
    start: String?,
    search: (String) -> List<PlaceSearch.Hit>,
    onStart: (String?) -> Unit,
    lookAlike: Boolean,
    onLookAlike: (Boolean) -> Unit,
    onBack: () -> Unit,
) {
    var query by rememberSaveable { mutableStateOf("") }
    ScreenScaffold(stringResource(R.string.title_rehearsal), onBack) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.m),
        ) {
            Text(stringResource(R.string.rehearsal_note))
            if (map == null) {
                Text(stringResource(R.string.rehearsal_no_map))
                return@Column
            }
            val name =
                start?.let { s ->
                    map.places
                        ?.places
                        ?.firstOrNull { it.navNode == s }
                        ?.name ?: s
                }
            Text(if (name != null) stringResource(R.string.rehearsal_current, name) else stringResource(R.string.rehearsal_off))
            val target = Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)
            if (start != null) OutlinedButton({ onStart(null) }, target) { Text(stringResource(R.string.action_rehearsal_off)) }
            Toggle(stringResource(R.string.rehearsal_look_alike), lookAlike, onLookAlike)
            OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                modifier = Modifier.fillMaxWidth(),
                label = { Text(stringResource(R.string.rehearsal_start_label)) },
                singleLine = true,
            )
            if (query.isNotBlank()) {
                for (h in search(query)) {
                    ListItem(
                        headlineContent = { Text(h.place.name) },
                        supportingContent = { Text(stringResource(R.string.chip_floor, h.place.floor)) },
                        modifier =
                            Modifier
                                .heightIn(min = LocalDimens.current.touchTarget)
                                .clickableRow {
                                    onStart(h.place.navNode)
                                    query = ""
                                },
                    )
                }
            }
        }
    }
}
