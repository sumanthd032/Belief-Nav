package org.beliefnav.app.ui.screens

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.DrawableRes
import androidx.annotation.StringRes
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.beliefnav.app.R
import org.beliefnav.app.demo.DemoData
import org.beliefnav.app.ui.Stop
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.app.voice.VoiceInput
import org.beliefnav.routing.PlaceSearch

/**
 * Home (UX.md 5.2) in the Midnight Glass look (D-0212): a need, typed or
 * spoken, a bento of quick needs, or a place by name; names work offline
 * from the bundle.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun HomeScreen(
    demo: DemoData?,
    /** The current building's name and map version; place search and guidance use its map (S10.3). */
    liveBuilding: Pair<String, String>?,
    /** False after a need search found the server out of reach: the field stays, with the offline note (UX.md 5.2). */
    needOnline: Boolean,
    onNeed: (String) -> Unit,
    searchPlaces: (String) -> List<PlaceSearch.Hit>,
    onPlace: (Stop) -> Unit,
    onDemoWalk: () -> Unit,
    onSettings: () -> Unit,
    onBuilding: () -> Unit = {},
    /** What the building's places offer (affordance names); Home shows only the quick needs they meet. */
    quickNeeds: Set<String> = emptySet(),
) {
    var need by rememberSaveable { mutableStateOf("") }
    var place by rememberSaveable { mutableStateOf("") }
    var lecturer by rememberSaveable { mutableStateOf(false) }
    val placeFocus = remember { FocusRequester() }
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
    val c = MaterialTheme.colorScheme
    val target = LocalDimens.current.touchTarget
    val buildingName = liveBuilding?.first ?: stringResource(R.string.home_demo_building)
    GlowScreen {
        Column(
            Modifier
                .fillMaxSize()
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = Spacing.l, vertical = Spacing.m),
            verticalArrangement = Arrangement.spacedBy(Spacing.l),
        ) {
            // The building pill and settings wrap under the name when text is large (low-vision mode).
            FlowRow(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalArrangement = Arrangement.spacedBy(Spacing.s),
            ) {
                Row(
                    Modifier.heightIn(min = target),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(Spacing.s),
                ) {
                    BrandMark()
                    Text(stringResource(R.string.title_home), style = MaterialTheme.typography.titleLarge, maxLines = 1)
                }
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                    val changeBuilding = stringResource(R.string.home_change_building, buildingName)
                    GlassCard(
                        Modifier
                            .heightIn(min = target)
                            .semantics { contentDescription = changeBuilding },
                        shape = CircleShape,
                        onClick = onBuilding,
                    ) {
                        Row(
                            Modifier.padding(horizontal = Spacing.m).heightIn(min = target),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            Icon(
                                painterResource(R.drawable.ic_pin),
                                contentDescription = null,
                                tint = c.primary,
                                modifier = Modifier.size(16.dp),
                            )
                            Text(
                                buildingName,
                                Modifier.width(BUILDING_PILL_TEXT),
                                style = MaterialTheme.typography.labelLarge,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                    }
                    val settings = stringResource(R.string.action_settings)
                    GlassCard(
                        Modifier.size(target).semantics { contentDescription = settings },
                        shape = CircleShape,
                        onClick = onSettings,
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Icon(painterResource(R.drawable.ic_sliders), contentDescription = null, modifier = Modifier.size(20.dp))
                        }
                    }
                }
            }
            if (demo == null) {
                Text(stringResource(R.string.home_loading))
                return@Column
            }
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(
                    stringResource(R.string.home_where, buildingName),
                    style = MaterialTheme.typography.bodyMedium,
                    color = c.onSurfaceVariant,
                )
                Text(
                    stringResource(R.string.home_need_label),
                    style = MaterialTheme.typography.headlineMedium,
                    modifier = Modifier.semantics { heading() },
                )
            }
            if (!needOnline) Text(stringResource(R.string.home_need_offline), color = c.secondary)
            GlassField(
                value = need,
                onValueChange = { need = it },
                placeholder = stringResource(R.string.home_need_hint),
                icon = R.drawable.ic_search_line,
                onSearch = { if (need.isNotBlank()) onNeed(need) },
                trailing = {
                    val speak = need.isBlank() && voice.available
                    FilledIconButton(
                        onClick = {
                            if (!speak) {
                                if (need.isNotBlank()) onNeed(need)
                            } else {
                                val granted =
                                    context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
                                if (granted) listen() else permission.launch(Manifest.permission.RECORD_AUDIO)
                            }
                        },
                        enabled = !listening,
                        modifier = Modifier.padding(end = Spacing.s).size(target),
                        shape = RoundedCornerShape(Spacing.l),
                        colors = IconButtonDefaults.filledIconButtonColors(containerColor = c.primary, contentColor = c.onPrimary),
                    ) {
                        Icon(
                            painterResource(if (speak) R.drawable.ic_mic_line else R.drawable.ic_search_line),
                            contentDescription = stringResource(if (speak) R.string.action_speak else R.string.action_search),
                        )
                    }
                },
            )
            if (listening) Text(stringResource(R.string.voice_listening), color = c.primary)
            if (denied) Text(stringResource(R.string.voice_no_permission))

            Text(
                stringResource(R.string.home_suggestions),
                style = MaterialTheme.typography.titleSmall,
                color = c.onSurfaceVariant,
                modifier = Modifier.semantics { heading() },
            )
            // Only needs this building's places can meet; the first is the featured tile.
            val shown = Quick.entries.filter { it.affordance in quickNeeds }.ifEmpty { Quick.DEFAULT }
            val needs = shown.associateWith { stringResource(it.need) }
            val featured = shown.first()
            val side = shown.drop(1).take(2)
            if (side.isEmpty()) {
                NeedTile(featured, needs.getValue(featured), c.primary, onNeed = onNeed)
            } else {
                Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(Spacing.m)) {
                    NeedTile(
                        featured,
                        needs.getValue(featured),
                        c.primary,
                        tall = true,
                        onNeed = onNeed,
                        modifier = Modifier.weight(1f).fillMaxHeight(),
                    )
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(Spacing.m)) {
                        for (q in side) NeedTile(q, needs.getValue(q), null, onNeed = onNeed)
                    }
                }
            }
            for (q in shown.drop(1 + side.size)) NeedTile(q, needs.getValue(q), null, onNeed = onNeed)
            // A lecturer is found by name: the tile opens the place search for it.
            if (quickNeeds.isEmpty() || LECTURER in quickNeeds) {
                GlassCard(
                    Modifier.fillMaxWidth().heightIn(min = WIDE_TILE_HEIGHT),
                    tint = c.secondary,
                    onClick = {
                        lecturer = true
                        placeFocus.requestFocus()
                    },
                ) {
                    Row(
                        Modifier.padding(horizontal = Spacing.l, vertical = Spacing.m),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(Spacing.m),
                    ) {
                        IconTile(R.drawable.ic_person, c.secondary, c.onSecondary, size = 44.dp, iconSize = 22.dp)
                        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(stringResource(R.string.tile_lecturer), style = MaterialTheme.typography.titleMedium)
                            Text(
                                stringResource(R.string.tile_lecturer_note),
                                style = MaterialTheme.typography.bodySmall,
                                color = c.onSurfaceVariant,
                            )
                        }
                        Icon(painterResource(R.drawable.ic_chevron_right), contentDescription = null, tint = c.secondary)
                    }
                }
            }

            Text(
                stringResource(R.string.home_place_label),
                style = MaterialTheme.typography.titleSmall,
                color = c.onSurfaceVariant,
                modifier = Modifier.semantics { heading() },
            )
            GlassField(
                value = place,
                onValueChange = { place = it },
                placeholder = stringResource(if (lecturer) R.string.home_lecturer_hint else R.string.home_place_hint),
                icon = if (lecturer) R.drawable.ic_person else R.drawable.ic_pin,
                modifier = Modifier.focusRequester(placeFocus),
            )
            if (place.isNotBlank()) {
                val hits = searchPlaces(place)
                if (hits.isEmpty()) Text(stringResource(R.string.home_no_places), color = c.onSurfaceVariant)
                Column(verticalArrangement = Arrangement.spacedBy(Spacing.s)) {
                    for (h in hits) {
                        GlassCard(
                            Modifier.fillMaxWidth().heightIn(min = target),
                            shape = MaterialTheme.shapes.medium,
                            onClick = { onPlace(Stop(h.place.navNode, h.place.name)) },
                        ) {
                            Row(
                                Modifier.padding(horizontal = Spacing.m, vertical = Spacing.s),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(Spacing.m),
                            ) {
                                IconTile(R.drawable.ic_pin, c.primaryContainer, c.onPrimaryContainer, size = 40.dp, iconSize = 20.dp)
                                Column(Modifier.weight(1f)) {
                                    Text(h.place.name, style = MaterialTheme.typography.titleSmall)
                                    Text(
                                        stringResource(R.string.chip_floor, h.place.floor),
                                        style = MaterialTheme.typography.bodySmall,
                                        color = c.onSurfaceVariant,
                                    )
                                }
                                Icon(painterResource(R.drawable.ic_chevron_right), contentDescription = null, tint = c.onSurfaceVariant)
                            }
                        }
                    }
                }
            }
            Spacer(Modifier.height(Spacing.s))
            TextButton(onDemoWalk, Modifier.heightIn(min = target)) { Text(stringResource(R.string.action_demo_walk)) }
            Text(
                if (liveBuilding != null) {
                    stringResource(R.string.home_building, liveBuilding.first, liveBuilding.second)
                } else {
                    stringResource(R.string.home_building, stringResource(R.string.home_demo_building), demo.map.mapVersion)
                },
                style = MaterialTheme.typography.bodySmall,
                color = c.onSurfaceVariant,
            )
        }
    }
}

/** A quick need: what it offers, its tile and the need it asks for. */
private enum class Quick(
    val affordance: String,
    @StringRes val title: Int,
    @StringRes val note: Int?,
    @DrawableRes val icon: Int,
    @StringRes val need: Int,
) {
    WATER("drinking water", R.string.tile_water, R.string.tile_water_note, R.drawable.ic_drop, R.string.need_water),
    WASHROOM("washroom", R.string.tile_washroom, null, R.drawable.ic_door, R.string.need_washroom),
    OFFICE("submit forms", R.string.tile_office, R.string.tile_office_note, R.drawable.ic_form, R.string.need_office),
    SEAT("seating", R.string.tile_seat, R.string.tile_seat_note, R.drawable.ic_seat, R.string.need_seat),
    PRINT("printing", R.string.tile_print, null, R.drawable.ic_print, R.string.need_print),
    ;

    companion object {
        /** Before the building's places are read. */
        val DEFAULT = listOf(WATER, WASHROOM, OFFICE)
    }
}

private const val LECTURER = "meet lecturer"

/** A quick need tile; [tint] marks the featured one. */
@Composable
private fun NeedTile(
    q: Quick,
    need: String,
    tint: Color?,
    tall: Boolean = false,
    onNeed: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val c = MaterialTheme.colorScheme
    GlassCard(modifier.fillMaxWidth().heightIn(min = SMALL_TILE_HEIGHT), tint = tint, onClick = { onNeed(need) }) {
        Column(
            (if (tall) Modifier.fillMaxSize() else Modifier).padding(Spacing.l),
            verticalArrangement = if (tall) Arrangement.SpaceBetween else Arrangement.spacedBy(Spacing.m),
        ) {
            if (tall) {
                IconTile(q.icon, tint ?: c.primary, c.onPrimary)
            } else {
                Icon(painterResource(q.icon), contentDescription = null, tint = c.primary)
            }
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    stringResource(q.title),
                    style = if (tall) MaterialTheme.typography.titleLarge else MaterialTheme.typography.titleMedium,
                )
                q.note?.let { Text(stringResource(it), style = MaterialTheme.typography.bodySmall, color = c.onSurfaceVariant) }
            }
        }
    }
}

private val SMALL_TILE_HEIGHT = 100.dp
private val WIDE_TILE_HEIGHT = 80.dp
private val BUILDING_PILL_TEXT = 96.dp
