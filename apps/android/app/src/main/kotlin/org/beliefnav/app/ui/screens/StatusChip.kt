package org.beliefnav.app.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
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
import androidx.compose.ui.unit.dp
import org.beliefnav.app.guidance.Chip
import org.beliefnav.app.ui.theme.ColorMode
import org.beliefnav.app.ui.theme.LocalColorMode
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing

/**
 * The status chip (UX.md section 6) as a glass pill over the camera
 * (D-0212): the floor bars and a teal edge for a known floor, an amber edge
 * for "not sure yet", a plain edge for locating and offline. Every state
 * also has an icon or the bars and a word, never colour alone.
 */
@Composable
fun StatusChip(c: Chip) {
    val scheme = MaterialTheme.colorScheme
    val edge =
        when (c) {
            Chip.Locating, Chip.Offline -> scheme.outlineVariant
            is Chip.Floors -> scheme.secondary
            is Chip.Committed, Chip.Adjusting -> scheme.primary
        }
    val icon =
        when (c) {
            Chip.Locating -> Icons.Filled.Search
            Chip.Offline -> Icons.Filled.Warning
            is Chip.Floors -> Icons.Filled.Info
            is Chip.Committed -> null
            Chip.Adjusting -> Icons.Filled.Refresh
        }
    val fill = if (LocalColorMode.current == ColorMode.HIGH_CONTRAST) scheme.surface else scheme.surface.copy(alpha = CAMERA_GLASS_ALPHA)
    Surface(
        color = fill,
        contentColor = scheme.onSurface,
        shape = CircleShape,
        border = BorderStroke(EDGE, edge),
    ) {
        Row(
            Modifier.heightIn(min = CHIP_MIN_HEIGHT).padding(horizontal = Spacing.l, vertical = Spacing.s),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (icon != null) {
                Icon(icon, contentDescription = null, tint = edge, modifier = Modifier.size(LocalDimens.current.icon * ICON_SCALE))
            } else {
                FloorBars()
            }
            Spacer(Modifier.width(Spacing.s))
            Text(chipText(c), style = MaterialTheme.typography.labelLarge)
        }
    }
}

/** How opaque a glass panel is over the camera picture. */
const val CAMERA_GLASS_ALPHA = 0.78f

private const val ICON_SCALE = 0.75f
private val EDGE = 1.5.dp
private val CHIP_MIN_HEIGHT = 44.dp
