package org.beliefnav.app.ui.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/** The three colour themes of UX.md section 3. */
enum class ColorMode { LIGHT, DARK, HIGH_CONTRAST }

/** The colour roles of a theme, by Material 3 role name. */
fun roles(mode: ColorMode): Map<String, Color> =
    when (mode) {
        ColorMode.LIGHT -> Tokens.Light.roles
        ColorMode.DARK -> Tokens.Dark.roles
        ColorMode.HIGH_CONTRAST -> Tokens.HighContrast.roles
    }

fun colorSchemeFor(mode: ColorMode): ColorScheme {
    val r = roles(mode)
    val base = if (mode == ColorMode.LIGHT) lightColorScheme() else darkColorScheme()
    return base.copy(
        primary = r.getValue("primary"),
        onPrimary = r.getValue("onPrimary"),
        primaryContainer = r.getValue("primaryContainer"),
        onPrimaryContainer = r.getValue("onPrimaryContainer"),
        secondary = r.getValue("secondary"),
        onSecondary = r.getValue("onSecondary"),
        secondaryContainer = r.getValue("secondaryContainer"),
        onSecondaryContainer = r.getValue("onSecondaryContainer"),
        background = r.getValue("surface"),
        onBackground = r.getValue("onSurface"),
        surface = r.getValue("surface"),
        onSurface = r.getValue("onSurface"),
        surfaceVariant = r.getValue("surfaceVariant"),
        onSurfaceVariant = r.getValue("onSurfaceVariant"),
        outline = r.getValue("outline"),
        error = r.getValue("error"),
        onError = r.getValue("onError"),
    )
}

private fun TextStyle.scaled(f: Float): TextStyle = copy(fontSize = fontSize * f, lineHeight = lineHeight * f)

/**
 * The Material 3 type scale with body text of at least 16 sp; in low-vision
 * mode every style grows so that body text starts at 22 sp (UX.md 2.3, 9.1).
 */
fun typographyFor(lowVision: Boolean): Typography {
    val base = Typography()
    val body = base.bodyLarge.fontSize
    val standard = base.copy(bodyMedium = base.bodyMedium.copy(fontSize = body, lineHeight = base.bodyLarge.lineHeight))
    if (!lowVision) return standard
    val f = Tokens.TypeSp.LOW_VISION_BASE.toFloat() / Tokens.TypeSp.BODY_MIN
    return with(standard) {
        Typography(
            displayLarge = displayLarge.scaled(f),
            displayMedium = displayMedium.scaled(f),
            displaySmall = displaySmall.scaled(f),
            headlineLarge = headlineLarge.scaled(f),
            headlineMedium = headlineMedium.scaled(f),
            headlineSmall = headlineSmall.scaled(f),
            titleLarge = titleLarge.scaled(f),
            titleMedium = titleMedium.scaled(f),
            titleSmall = titleSmall.scaled(f),
            bodyLarge = bodyLarge.scaled(f),
            bodyMedium = bodyMedium.scaled(f),
            bodySmall = bodySmall.scaled(f),
            labelLarge = labelLarge.scaled(f),
            labelMedium = labelMedium.scaled(f),
            labelSmall = labelSmall.scaled(f),
        )
    }
}

/** Sizes that change in low-vision mode. */
data class Dimens(
    val touchTarget: Dp,
    val icon: Dp,
    val cameraInstructionSp: Float,
)

fun dimensFor(lowVision: Boolean): Dimens =
    if (lowVision) {
        Dimens(Tokens.TouchTargetDp.LOW_VISION.dp, Tokens.IconDp.LOW_VISION.dp, Tokens.TypeSp.LOW_VISION_BASE.toFloat())
    } else {
        Dimens(Tokens.TouchTargetDp.STANDARD.dp, Tokens.IconDp.STANDARD.dp, Tokens.TypeSp.CAMERA_INSTRUCTION.toFloat())
    }

val LocalDimens = staticCompositionLocalOf { dimensFor(false) }

private val shapes =
    Shapes(
        medium = RoundedCornerShape(Tokens.RadiusDp.CARD.dp),
        large = RoundedCornerShape(Tokens.RadiusDp.CARD.dp),
        extraLarge = RoundedCornerShape(Tokens.RadiusDp.GUIDANCE_SHEET.dp),
    )

@Composable
fun BeliefNavTheme(
    mode: ColorMode,
    lowVision: Boolean,
    content: @Composable () -> Unit,
) {
    CompositionLocalProvider(LocalDimens provides dimensFor(lowVision)) {
        MaterialTheme(
            colorScheme = colorSchemeFor(mode),
            typography = typographyFor(lowVision),
            shapes = shapes,
            content = content,
        )
    }
}

/** Spacing steps of the 4 dp grid. */
object Spacing {
    val xs = Tokens.spacingDp[0].dp
    val s = Tokens.spacingDp[1].dp
    val m = Tokens.spacingDp[2].dp
    val l = Tokens.spacingDp[3].dp
    val xl = Tokens.spacingDp[4].dp
    val xxl = Tokens.spacingDp[5].dp
}
