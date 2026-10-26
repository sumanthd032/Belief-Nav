package org.beliefnav.app.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import org.beliefnav.app.R
import org.beliefnav.app.settings.AppSettings
import org.beliefnav.app.settings.Mobility
import org.beliefnav.app.settings.ThemeChoice
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing

/** Settings (UX.md 5.7): mobility, vision, voice, haptics, theme, privacy and the feedback card, about. */
@Composable
fun SettingsContent(
    settings: AppSettings,
    onChange: ((AppSettings) -> AppSettings) -> Unit,
    onAbout: () -> Unit,
    onBack: () -> Unit,
    /** The current building's name, null for the demo building. */
    buildingName: String? = null,
    onBuilding: (() -> Unit)? = null,
) {
    ScreenScaffold(stringResource(R.string.title_settings), onBack) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(Spacing.l),
        ) {
            onBuilding?.let { go ->
                Section(stringResource(R.string.settings_building))
                Choice(
                    buildingName?.let { stringResource(R.string.settings_building_change, it) }
                        ?: stringResource(R.string.settings_building_none),
                    selected = null,
                    onClick = go,
                )
                HorizontalDivider(Modifier.padding(vertical = Spacing.m))
            }
            Section(stringResource(R.string.settings_mobility))
            Column(Modifier.selectableGroup()) {
                for ((value, label) in listOf(
                    Mobility.WALKING to R.string.mobility_walking,
                    Mobility.AVOID_STAIRS to R.string.mobility_avoid_stairs,
                )) {
                    Choice(stringResource(label), settings.mobility == value) { onChange { it.copy(mobility = value) } }
                }
                // Wheelchair mode is outside the MVP (D-0112); it is listed so users know it is planned.
                Choice(stringResource(R.string.mobility_wheelchair_soon), false, enabled = false) {}
            }
            HorizontalDivider(Modifier.padding(vertical = Spacing.m))
            Section(stringResource(R.string.settings_vision))
            Toggle(stringResource(R.string.vision_low_vision), settings.lowVision) { on ->
                onChange { it.copy(lowVision = on, voiceGuidance = it.voiceGuidance || on) }
            }
            Toggle(stringResource(R.string.vision_high_contrast), settings.highContrast) { on ->
                onChange { it.copy(highContrast = on) }
            }
            HorizontalDivider(Modifier.padding(vertical = Spacing.m))
            Section(stringResource(R.string.settings_feedback))
            Toggle(stringResource(R.string.feedback_voice), settings.voiceGuidance) { on ->
                onChange { it.copy(voiceGuidance = on) }
            }
            Text(stringResource(R.string.feedback_speech_rate))
            Slider(
                value = settings.speechRate,
                onValueChange = { v -> onChange { it.copy(speechRate = v) } },
                valueRange = SPEECH_RATE_MIN..SPEECH_RATE_MAX,
                steps = SPEECH_RATE_STEPS,
                enabled = settings.voiceGuidance || settings.lowVision,
                modifier = Modifier.heightIn(min = LocalDimens.current.touchTarget),
            )
            Toggle(stringResource(R.string.feedback_haptics), settings.haptics) { on -> onChange { it.copy(haptics = on) } }
            HorizontalDivider(Modifier.padding(vertical = Spacing.m))
            Section(stringResource(R.string.settings_theme))
            Column(Modifier.selectableGroup()) {
                for ((value, label) in listOf(
                    ThemeChoice.SYSTEM to R.string.theme_system,
                    ThemeChoice.LIGHT to R.string.theme_light,
                    ThemeChoice.DARK to R.string.theme_dark,
                )) {
                    Choice(stringResource(label), settings.theme == value) { onChange { it.copy(theme = value) } }
                }
            }
            HorizontalDivider(Modifier.padding(vertical = Spacing.m))
            Section(stringResource(R.string.settings_privacy))
            Text(stringResource(R.string.privacy_summary))
            Toggle(stringResource(R.string.privacy_ask_feedback), settings.askFeedback) { on ->
                onChange { it.copy(askFeedback = on) }
            }
            HorizontalDivider(Modifier.padding(vertical = Spacing.m))
            Choice(stringResource(R.string.title_about), selected = null, onClick = onAbout)
        }
    }
}

@Composable
private fun Section(title: String) {
    Text(
        title,
        style = MaterialTheme.typography.titleMedium,
        modifier = Modifier.padding(vertical = Spacing.s).semantics { heading() },
    )
}

@Composable
internal fun Toggle(
    label: String,
    checked: Boolean,
    onToggle: (Boolean) -> Unit,
) {
    Row(
        Modifier
            .fillMaxWidth()
            .heightIn(min = LocalDimens.current.touchTarget)
            .toggleable(checked, role = Role.Switch, onValueChange = onToggle),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(label, Modifier.weight(1f))
        Switch(checked = checked, onCheckedChange = null)
    }
}

/** A radio choice, or a plain row when [selected] is null. */
@Composable
private fun Choice(
    label: String,
    selected: Boolean?,
    enabled: Boolean = true,
    onClick: () -> Unit,
) {
    Row(
        Modifier
            .fillMaxWidth()
            .heightIn(min = LocalDimens.current.touchTarget)
            .selectable(
                selected == true,
                enabled = enabled,
                role = if (selected == null) Role.Button else Role.RadioButton,
                onClick = onClick,
            ),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (selected != null) RadioButton(selected = selected, onClick = null, enabled = enabled)
        Text(
            label,
            Modifier.padding(start = if (selected != null) Spacing.s else Spacing.xs),
            color = if (enabled) Color.Unspecified else MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

private const val SPEECH_RATE_MIN = 0.5f
private const val SPEECH_RATE_MAX = 2.0f
private const val SPEECH_RATE_STEPS = 5
