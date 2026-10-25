package org.beliefnav.app

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.beliefnav.app.settings.AppSettings
import org.beliefnav.app.settings.ThemeChoice
import org.beliefnav.app.ui.theme.ColorMode
import org.beliefnav.app.ui.theme.Tokens
import org.beliefnav.app.ui.theme.contrastRatio
import org.beliefnav.app.ui.theme.roles
import org.beliefnav.app.ui.theme.typographyFor
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File

class ThemeTest {
    private val tokens =
        Json
            .parseToJsonElement(File(System.getProperty("beliefnav.design"), "tokens.json").readText())
            .jsonObject

    @Test
    fun `generated tokens match design tokens json`() {
        val keys = mapOf("light" to ColorMode.LIGHT, "dark" to ColorMode.DARK, "highContrast" to ColorMode.HIGH_CONTRAST)
        val colours = tokens.getValue("color").jsonObject
        for ((key, mode) in keys) {
            val expected =
                colours.getValue(key).jsonObject.mapValues {
                    it.value.jsonPrimitive.content
                        .uppercase()
                }
            val actual =
                roles(mode).mapValues { (_, c) ->
                    "#%06X".format(
                        c.value
                            .toLong()
                            .ushr(32)
                            .toInt() and 0xFFFFFF,
                    )
                }
            assertEquals(expected, actual, "theme $key: run python3 design/build_tokens.py")
        }
        assertEquals(tokens.getValue("version").jsonPrimitive.int, Tokens.VERSION)
        val spacing = tokens.getValue("spacingDp").jsonArray.map { it.jsonPrimitive.int }
        assertEquals(spacing, Tokens.spacingDp.toList())
        val type = tokens.getValue("typeSp").jsonObject
        assertEquals(type.getValue("lowVisionBase").jsonPrimitive.int, Tokens.TypeSp.LOW_VISION_BASE)
    }

    @Test
    fun `text roles meet WCAG contrast, AAA in high contrast`() {
        val pairs =
            listOf(
                "onSurface" to "surface",
                "onSurfaceVariant" to "surfaceVariant",
                "onPrimary" to "primary",
                "onPrimaryContainer" to "primaryContainer",
                "onSecondary" to "secondary",
                "onSecondaryContainer" to "secondaryContainer",
                "onError" to "error",
            )
        for (mode in ColorMode.entries) {
            val r = roles(mode)
            val minimum = if (mode == ColorMode.HIGH_CONTRAST) 7.0 else 4.5
            for ((fg, bg) in pairs) {
                val ratio = contrastRatio(r.getValue(fg), r.getValue(bg))
                assertTrue(ratio >= minimum, "$mode $fg on $bg: ${"%.2f".format(ratio)}")
            }
        }
    }

    @Test
    fun `contrast matches the values quoted in UX md`() {
        assertEquals(7.4, contrastRatio(Tokens.Brand.teal, Tokens.Brand.paper), 0.05)
        // Never amber text on white.
        assertTrue(contrastRatio(Tokens.Brand.amber, Tokens.Brand.paper) < 2.5)
    }

    @Test
    fun `body text is at least 16 sp, and 22 sp in low-vision mode`() {
        val standard = typographyFor(lowVision = false)
        assertTrue(standard.bodyMedium.fontSize.value >= Tokens.TypeSp.BODY_MIN)
        assertTrue(standard.bodyLarge.fontSize.value >= Tokens.TypeSp.BODY_MIN)
        val large = typographyFor(lowVision = true)
        assertEquals(Tokens.TypeSp.LOW_VISION_BASE.toFloat(), large.bodyLarge.fontSize.value, 1e-3f)
    }

    @Test
    fun `high contrast wins over the theme choice`() {
        val dark = AppSettings(theme = ThemeChoice.DARK)
        assertEquals(ColorMode.DARK, colorMode(dark, systemDark = false))
        assertEquals(ColorMode.HIGH_CONTRAST, colorMode(dark.copy(highContrast = true), systemDark = false))
        // Midnight Glass is the default whatever the phone says (D-0212); "follow the phone" still follows it.
        assertEquals(ColorMode.DARK, colorMode(AppSettings(), systemDark = false))
        val system = AppSettings(theme = ThemeChoice.SYSTEM)
        assertEquals(ColorMode.DARK, colorMode(system, systemDark = true))
        assertEquals(ColorMode.LIGHT, colorMode(system, systemDark = false))
    }
}
