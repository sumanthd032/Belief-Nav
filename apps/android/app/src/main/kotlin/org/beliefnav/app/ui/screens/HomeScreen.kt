package org.beliefnav.app.ui.screens

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import org.beliefnav.app.R
import org.beliefnav.app.demo.DemoData
import org.beliefnav.app.ui.Stop
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.app.voice.VoiceInput
import org.beliefnav.routing.PlaceSearch

/** Home (UX.md 5.2): a need, or a place by name; names work offline from the bundle. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun HomeScreen(
    demo: DemoData?,
    /** The building map installed on the phone; place search and guidance use it (S10.3). */
    liveMapVersion: String?,
    needOnline: Boolean,
    onNeed: (String) -> Unit,
    searchPlaces: (String) -> List<PlaceSearch.Hit>,
    onPlace: (Stop) -> Unit,
    onDemoWalk: () -> Unit,
    onSettings: () -> Unit,
) {
    var need by rememberSaveable { mutableStateOf("") }
    var place by rememberSaveable { mutableStateOf("") }
    val context = LocalContext.current
    val voice = remember { VoiceInput(context) }
    DisposableEffect(voice) { onDispose { voice.stop() } }
    var listening by remember { mutableStateOf(false) }
    var denied by remember { mutableStateOf(false) }
    val listen = {
        listening = true
        voice.listen(onText = { text ->
            need = text
            onNeed(text)
        }, onDone = { listening = false })
    }
    val permission =
        rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            denied = !granted
            if (granted) listen()
        }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.title_home)) },
                actions = {
                    IconButton(onSettings) { Icon(Icons.Filled.Settings, stringResource(R.string.action_settings)) }
                },
            )
        },
    ) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.m),
        ) {
            if (demo == null) {
                Text(stringResource(R.string.home_loading))
                return@Column
            }
            Text(
                stringResource(R.string.home_need_label),
                style = MaterialTheme.typography.titleLarge,
                modifier = Modifier.semantics { heading() },
            )
            if (needOnline) {
                OutlinedTextField(
                    value = need,
                    onValueChange = { need = it },
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text(stringResource(R.string.home_need_hint)) },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                    keyboardActions = KeyboardActions(onSearch = { if (need.isNotBlank()) onNeed(need) }),
                    trailingIcon = {
                        IconButton({ if (need.isNotBlank()) onNeed(need) }) {
                            Icon(Icons.Filled.Search, stringResource(R.string.action_search))
                        }
                    },
                )
                if (voice.available) {
                    OutlinedButton(
                        onClick = {
                            val granted = context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
                            if (granted) listen() else permission.launch(Manifest.permission.RECORD_AUDIO)
                        },
                        enabled = !listening,
                        modifier = Modifier.heightIn(min = LocalDimens.current.touchTarget),
                    ) {
                        Icon(painterResource(R.drawable.ic_mic), contentDescription = null)
                        Text(
                            stringResource(if (listening) R.string.voice_listening else R.string.action_speak),
                            Modifier.padding(start = Spacing.s),
                        )
                    }
                    if (denied) Text(stringResource(R.string.voice_no_permission))
                }
                Text(stringResource(R.string.home_suggestions), style = MaterialTheme.typography.labelLarge)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                    for (id in listOf(
                        R.string.suggest_water,
                        R.string.suggest_printer,
                        R.string.suggest_washroom,
                        R.string.suggest_seat,
                        R.string.suggest_lecturer,
                    )) {
                        val text = stringResource(id)
                        SuggestionChip(
                            onClick = { onNeed(text) },
                            label = { Text(text) },
                            modifier = Modifier.heightIn(min = LocalDimens.current.touchTarget),
                        )
                    }
                }
            } else {
                Text(stringResource(R.string.home_need_offline))
            }
            Text(
                stringResource(R.string.home_place_label),
                style = MaterialTheme.typography.titleLarge,
                modifier = Modifier.semantics { heading() },
            )
            OutlinedTextField(
                value = place,
                onValueChange = { place = it },
                modifier = Modifier.fillMaxWidth(),
                placeholder = { Text(stringResource(R.string.home_place_hint)) },
                singleLine = true,
            )
            if (place.isNotBlank()) {
                val hits = searchPlaces(place)
                if (hits.isEmpty()) Text(stringResource(R.string.home_no_places))
                for (h in hits) {
                    ListItem(
                        headlineContent = { Text(h.place.name) },
                        supportingContent = { Text(stringResource(R.string.chip_floor, h.place.floor)) },
                        modifier =
                            Modifier
                                .heightIn(min = LocalDimens.current.touchTarget)
                                .padding(vertical = Spacing.xs)
                                .clickableRow { onPlace(Stop(h.place.navNode, h.place.name)) },
                    )
                }
            }
            OutlinedButton(onDemoWalk, Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)) {
                Text(stringResource(R.string.action_demo_walk))
            }
            Text(
                if (liveMapVersion != null) {
                    stringResource(R.string.home_building, stringResource(R.string.home_live_building), liveMapVersion)
                } else {
                    stringResource(R.string.home_building, stringResource(R.string.home_demo_building), demo.map.mapVersion)
                },
                style = MaterialTheme.typography.bodyMedium,
            )
        }
    }
}
