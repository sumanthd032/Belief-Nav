package org.beliefnav.app.ui.nav

import kotlinx.serialization.Serializable

// Destinations of the navigation map (UX.md section 4).

@Serializable
object Onboarding

@Serializable
object Home

@Serializable
object Results

@Serializable
object Guidance

@Serializable
object Arrival

@Serializable
object FeedbackCard

@Serializable
object ThanksCard

@Serializable
object SettingsScreen

@Serializable
object About

@Serializable
object Developer

@Serializable
object Capture

@Serializable
object Study

@Serializable
object Diagnostics

@Serializable
object StateGallery

@Serializable
object OcrTestRoute

@Serializable
object SoakTestRoute

@Serializable
object LiveTestRoute

@Serializable
object RehearsalRoute

/** Choose a building (D-0185); [code] from a poster link loads at once. */
@Serializable
data class BuildingRoute(
    val code: String? = null,
)
