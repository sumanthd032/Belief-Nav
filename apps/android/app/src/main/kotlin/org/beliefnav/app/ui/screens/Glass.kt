package org.beliefnav.app.ui.screens

import androidx.annotation.DrawableRes
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.compositeOver
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import org.beliefnav.app.R
import org.beliefnav.app.ui.theme.ColorMode
import org.beliefnav.app.ui.theme.LocalColorMode
import org.beliefnav.app.ui.theme.Tokens

// The building blocks of the Midnight Glass look (D-0212): translucent panels
// with a thin border on a dark ground, a soft brand glow, the floor bars.

/** True in the Midnight Glass theme; the light and high-contrast themes draw no glow. */
@Composable
fun isMidnight(): Boolean = LocalColorMode.current == ColorMode.DARK

/** A soft teal glow at the top right and a faint amber one at the left, behind a screen. */
fun Modifier.brandGlow(on: Boolean): Modifier =
    if (!on) {
        this
    } else {
        drawBehind {
            val teal = Offset(size.width, 0f)
            val tealR = size.width * GLOW_TEAL_RADIUS
            drawCircle(
                Brush.radialGradient(listOf(Tokens.Brand.teal.copy(alpha = GLOW_TEAL_ALPHA), Color.Transparent), teal, tealR),
                tealR,
                teal,
            )
            val amber = Offset(0f, size.height * GLOW_AMBER_Y)
            val amberR = size.width * GLOW_AMBER_RADIUS
            drawCircle(
                Brush.radialGradient(listOf(Tokens.Brand.amber.copy(alpha = GLOW_AMBER_ALPHA), Color.Transparent), amber, amberR),
                amberR,
                amber,
            )
        }
    }

/**
 * A whole screen on the ground colour with the brand glow; it sets the text
 * colour too, which a bare background would leave black.
 */
@Composable
fun GlowScreen(content: @Composable BoxScope.() -> Unit) {
    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.surface) {
        Box(Modifier.fillMaxSize().brandGlow(isMidnight()), content = content)
    }
}

/** A glass panel: the container colour and a thin border; [tint] colours both with an accent. */
@Composable
fun GlassCard(
    modifier: Modifier = Modifier,
    tint: Color? = null,
    shape: Shape = MaterialTheme.shapes.large,
    onClick: (() -> Unit)? = null,
    content: @Composable () -> Unit,
) {
    val c = MaterialTheme.colorScheme
    val fill = tint?.copy(alpha = TINT_FILL)?.compositeOver(c.surface) ?: c.surfaceContainer
    val border = BorderStroke(1.dp, tint?.copy(alpha = TINT_BORDER) ?: c.outlineVariant)
    if (onClick != null) {
        Surface(onClick, modifier, shape = shape, color = fill, contentColor = c.onSurface, border = border, content = content)
    } else {
        Surface(modifier, shape = shape, color = fill, contentColor = c.onSurface, border = border, content = content)
    }
}

/** A rounded square holding an icon. */
@Composable
fun IconTile(
    @DrawableRes icon: Int,
    container: Color,
    tint: Color,
    size: Dp = 48.dp,
    iconSize: Dp = 24.dp,
) {
    Box(
        Modifier
            .size(size)
            .clip(MaterialTheme.shapes.small)
            .background(container),
        contentAlignment = Alignment.Center,
    ) {
        Icon(painterResource(icon), contentDescription = null, tint = tint, modifier = Modifier.size(iconSize))
    }
}

/** The floor bars of the logo, the most likely floor in amber (UX.md 2.1). */
@Composable
fun FloorBars(
    modifier: Modifier = Modifier,
    muted: Color = MaterialTheme.colorScheme.outline,
) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Box(Modifier.size(12.dp, 4.dp).clip(CircleShape).background(muted))
        Box(Modifier.size(20.dp, 4.dp).clip(CircleShape).background(MaterialTheme.colorScheme.secondary))
        Box(Modifier.size(8.dp, 4.dp).clip(CircleShape).background(muted))
    }
}

/** The BeliefNav mark for the current theme. */
@Composable
fun BrandMark(size: Dp = 30.dp) {
    val mark = if (LocalColorMode.current == ColorMode.LIGHT) R.drawable.ic_mark_light else R.drawable.ic_mark_dark
    Image(painterResource(mark), contentDescription = null, modifier = Modifier.size(size))
}

/**
 * A glass text field with a line icon in front and an optional action at
 * the end (the microphone); the search key runs [onSearch].
 */
@Composable
fun GlassField(
    value: String,
    onValueChange: (String) -> Unit,
    placeholder: String,
    @DrawableRes icon: Int,
    modifier: Modifier = Modifier,
    onSearch: (() -> Unit)? = null,
    trailing: (@Composable () -> Unit)? = null,
) {
    val c = MaterialTheme.colorScheme
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = modifier.fillMaxWidth().heightIn(min = FIELD_MIN_HEIGHT),
        placeholder = { Text(placeholder, color = c.onSurfaceVariant) },
        leadingIcon = { Icon(painterResource(icon), contentDescription = null, tint = c.onSurfaceVariant) },
        trailingIcon = trailing,
        singleLine = true,
        shape = MaterialTheme.shapes.medium,
        textStyle = MaterialTheme.typography.bodyLarge,
        keyboardOptions = KeyboardOptions(imeAction = if (onSearch != null) ImeAction.Search else ImeAction.Done),
        keyboardActions = KeyboardActions(onSearch = { onSearch?.invoke() }),
        colors =
            OutlinedTextFieldDefaults.colors(
                unfocusedContainerColor = c.surfaceContainer,
                focusedContainerColor = c.surfaceContainer,
                unfocusedBorderColor = c.outlineVariant,
                focusedBorderColor = c.primary,
            ),
    )
}

private const val TINT_FILL = 0.12f
private const val TINT_BORDER = 0.4f
private const val GLOW_TEAL_ALPHA = 0.32f
private const val GLOW_TEAL_RADIUS = 0.95f
private const val GLOW_AMBER_ALPHA = 0.10f
private const val GLOW_AMBER_RADIUS = 0.7f
private const val GLOW_AMBER_Y = 0.55f
private val FIELD_MIN_HEIGHT = 60.dp
