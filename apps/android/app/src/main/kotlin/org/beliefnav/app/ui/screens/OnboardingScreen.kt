package org.beliefnav.app.ui.screens

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import org.beliefnav.app.R
import org.beliefnav.app.settings.AppSettings
import org.beliefnav.app.settings.Mobility
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.app.ui.theme.Tokens

/** Onboarding (UX.md 5.1): three short pages, then preferences. */
@Composable
fun OnboardingScreen(
    settings: AppSettings,
    onChange: ((AppSettings) -> AppSettings) -> Unit,
    onDone: () -> Unit,
) {
    var page by rememberSaveable { mutableIntStateOf(0) }
    Box(
        Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.surface)
            .brandGlow(isMidnight()),
    ) {
        Column(
            Modifier
                .fillMaxSize()
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .verticalScroll(rememberScrollState())
                .padding(Spacing.xl),
            verticalArrangement = Arrangement.spacedBy(Spacing.l),
        ) {
            when (page) {
                0 -> {
                    BrandMark(LOGO_DP.dp)
                    Title(stringResource(R.string.onb_what_title))
                    Text(stringResource(R.string.onb_what_body), style = MaterialTheme.typography.bodyLarge)
                }

                1 -> {
                    Title(stringResource(R.string.onb_how_title))
                    Text(stringResource(R.string.onb_how_body), style = MaterialTheme.typography.bodyLarge)
                }

                2 -> {
                    Title(stringResource(R.string.onb_perm_title))
                    for (id in listOf(R.string.onb_perm_camera, R.string.onb_perm_location, R.string.onb_perm_mic)) {
                        Text(stringResource(id), style = MaterialTheme.typography.bodyLarge)
                    }
                }

                else -> {
                    Preferences(settings, onChange)
                }
            }
            Spacer(Modifier.heightIn(min = Spacing.l))
            Row(horizontalArrangement = Arrangement.spacedBy(Spacing.s), modifier = Modifier.clearAndSetSemantics {}) {
                repeat(PAGES) { i ->
                    Box(
                        Modifier
                            .size(if (i == page) DOT_ACTIVE else DOT, DOT)
                            .clip(CircleShape)
                            .background(if (i == page) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant),
                    )
                }
            }
            val last = page >= PAGES - 1
            Button(
                onClick = { if (last) onDone() else page++ },
                modifier = Modifier.fillMaxWidth().heightIn(min = BIG_BUTTON),
                shape = MaterialTheme.shapes.medium,
            ) {
                Text(
                    stringResource(if (last) R.string.action_finish_onboarding else R.string.action_next),
                    style = MaterialTheme.typography.titleMedium,
                )
            }
        }
    }
}

@Composable
private fun Preferences(
    settings: AppSettings,
    onChange: ((AppSettings) -> AppSettings) -> Unit,
) {
    Title(stringResource(R.string.onb_pref_title))
    Text(stringResource(R.string.onb_pref_mobility), style = MaterialTheme.typography.titleMedium)
    Column(Modifier.selectableGroup()) {
        for ((value, label) in listOf(
            Mobility.WALKING to R.string.mobility_walking,
            Mobility.AVOID_STAIRS to R.string.mobility_avoid_stairs,
        )) {
            Radio(stringResource(label), settings.mobility == value) { onChange { it.copy(mobility = value) } }
        }
        // Wheelchair mode is outside the MVP (D-0112); it is listed so users know it is planned.
        Radio(stringResource(R.string.mobility_wheelchair_soon), false, enabled = false) {}
    }
    Text(stringResource(R.string.onb_pref_vision), style = MaterialTheme.typography.titleMedium)
    Column(Modifier.selectableGroup()) {
        Radio(stringResource(R.string.action_yes), settings.lowVision) {
            onChange { it.copy(lowVision = true, highContrast = true, voiceGuidance = true) }
        }
        Radio(stringResource(R.string.action_no), !settings.lowVision) { onChange { it.copy(lowVision = false, highContrast = false) } }
    }
    Text(stringResource(R.string.onb_pref_note), style = MaterialTheme.typography.bodyMedium)
}

@Composable
private fun Title(text: String) {
    Text(text, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.semantics { heading() })
}

@Composable
private fun Radio(
    label: String,
    selected: Boolean,
    enabled: Boolean = true,
    onClick: () -> Unit,
) {
    GlassCard(
        Modifier.fillMaxWidth().padding(vertical = Spacing.xs),
        tint = if (selected) MaterialTheme.colorScheme.primary else null,
        shape = MaterialTheme.shapes.medium,
    ) {
        Row(
            Modifier
                .fillMaxWidth()
                .heightIn(min = LocalDimens.current.touchTarget)
                .selectable(selected, enabled = enabled, role = Role.RadioButton, onClick = onClick)
                .padding(horizontal = Spacing.m),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            RadioButton(selected = selected, onClick = null, enabled = enabled)
            Text(
                label,
                Modifier.padding(start = Spacing.s),
                color = if (enabled) Color.Unspecified else MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

private const val PAGES = 4
private const val LOGO_DP = 96
private val DOT = 8.dp
private val DOT_ACTIVE = 24.dp
private val BIG_BUTTON = 56.dp
