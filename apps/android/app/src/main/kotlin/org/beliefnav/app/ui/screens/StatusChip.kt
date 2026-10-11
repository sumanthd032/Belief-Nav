package org.beliefnav.app.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import org.beliefnav.app.guidance.Chip
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing

/**
 * The status chip (UX.md section 6): grey for locating and offline, amber
 * for "not sure yet", teal for a known floor. Every state also has an icon
 * and a word, never colour alone.
 */
@Composable
fun StatusChip(c: Chip) {
    val scheme = MaterialTheme.colorScheme
    val (container, content, outlined) =
        when (c) {
            Chip.Locating, Chip.Offline -> Triple(scheme.surfaceVariant, scheme.onSurfaceVariant, false)
            is Chip.Floors -> Triple(scheme.secondaryContainer, scheme.onSecondaryContainer, false)
            is Chip.Committed -> Triple(scheme.primary, scheme.onPrimary, false)
            Chip.Adjusting -> Triple(scheme.surface, scheme.primary, true)
        }
    val icon =
        when (c) {
            Chip.Locating -> Icons.Filled.Search
            Chip.Offline -> Icons.Filled.Warning
            is Chip.Floors -> Icons.Filled.Info
            is Chip.Committed -> Icons.Filled.CheckCircle
            Chip.Adjusting -> Icons.Filled.Refresh
        }
    Surface(
        color = container,
        contentColor = content,
        shape = CircleShape,
        border = if (outlined) BorderStroke(LocalDimens.current.icon / ICON_TO_BORDER, scheme.primary) else null,
        modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
    ) {
        Row(Modifier.padding(horizontal = Spacing.m, vertical = Spacing.s), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, contentDescription = null, modifier = Modifier.size(LocalDimens.current.icon * ICON_SCALE))
            Spacer(Modifier.width(Spacing.s))
            Text(chipText(c), style = MaterialTheme.typography.labelLarge, color = if (outlined) scheme.primary else Color.Unspecified)
        }
    }
}

private const val ICON_SCALE = 0.75f
private const val ICON_TO_BORDER = 12
