package org.beliefnav.app.settings

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.floatPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStoreFile
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

/** How the person gets around (UX.md 5.1, 9.2). */
enum class Mobility { WALKING, AVOID_STAIRS, WHEELCHAIR }

/** Colour theme choice; high contrast is a separate vision setting. */
enum class ThemeChoice { SYSTEM, LIGHT, DARK }

/** [AppSettings.currentBuilding] for someone who chose the demo building on the start screen. */
const val DEMO_BUILDING = "demo"

/** Everything the settings screen and onboarding store (UX.md 5.7). */
data class AppSettings(
    val onboardingDone: Boolean = false,
    val mobility: Mobility = Mobility.WALKING,
    /** Low-vision mode: larger text and spoken guidance (UX.md 9.1). */
    val lowVision: Boolean = false,
    val highContrast: Boolean = false,
    val voiceGuidance: Boolean = true,
    val speechRate: Float = 1.0f,
    val haptics: Boolean = true,
    // Midnight Glass is the look (D-0212), whatever the phone's setting, until the person picks another.
    val theme: ThemeChoice = ThemeChoice.DARK,
    val developerUnlocked: Boolean = false,
    /** Developer: live guidance writes its engine input to `reports/` (team phones, PRIVACY.md). */
    val saveGuidanceLogs: Boolean = false,
    /** The building chosen on the start screen (D-0185); null before the first one. */
    val currentBuilding: String? = null,
    /** The feedback card after arrival (UX.md 5.6a, D-0221), and the day it last showed. */
    val askFeedback: Boolean = true,
    val feedbackAskedDay: String? = null,
    /** The quick tunnel's address, learned on the campus path or pasted in Developer settings (D-0227). */
    val tunnelUrl: String? = null,
) {
    /** Routes avoid stairs for both stair-avoiding and wheelchair users. */
    val stepFree: Boolean get() = mobility != Mobility.WALKING
}

/** Settings persisted with DataStore on the phone only (never backed up, PRIVACY.md). */
class SettingsStore(
    private val store: DataStore<Preferences>,
) {
    val settings: Flow<AppSettings> = store.data.map { it.toSettings() }

    suspend fun update(transform: (AppSettings) -> AppSettings) {
        store.edit { prefs -> prefs.write(transform(prefs.toSettings())) }
    }

    private object Keys {
        val onboardingDone = booleanPreferencesKey("onboarding_done")
        val mobility = stringPreferencesKey("mobility")
        val lowVision = booleanPreferencesKey("low_vision")
        val highContrast = booleanPreferencesKey("high_contrast")
        val voiceGuidance = booleanPreferencesKey("voice_guidance")
        val speechRate = floatPreferencesKey("speech_rate")
        val haptics = booleanPreferencesKey("haptics")
        val theme = stringPreferencesKey("theme")
        val developerUnlocked = booleanPreferencesKey("developer_unlocked")
        val saveGuidanceLogs = booleanPreferencesKey("save_guidance_logs")
        val currentBuilding = stringPreferencesKey("current_building")
        val askFeedback = booleanPreferencesKey("ask_feedback")
        val feedbackAskedDay = stringPreferencesKey("feedback_asked_day")
        val tunnelUrl = stringPreferencesKey("tunnel_url")
    }

    private fun Preferences.toSettings(): AppSettings {
        val d = AppSettings()
        return AppSettings(
            onboardingDone = this[Keys.onboardingDone] ?: d.onboardingDone,
            mobility = this[Keys.mobility]?.let { v -> Mobility.entries.firstOrNull { it.name == v } } ?: d.mobility,
            lowVision = this[Keys.lowVision] ?: d.lowVision,
            highContrast = this[Keys.highContrast] ?: d.highContrast,
            voiceGuidance = this[Keys.voiceGuidance] ?: d.voiceGuidance,
            speechRate = this[Keys.speechRate] ?: d.speechRate,
            haptics = this[Keys.haptics] ?: d.haptics,
            theme = this[Keys.theme]?.let { v -> ThemeChoice.entries.firstOrNull { it.name == v } } ?: d.theme,
            developerUnlocked = this[Keys.developerUnlocked] ?: d.developerUnlocked,
            saveGuidanceLogs = this[Keys.saveGuidanceLogs] ?: d.saveGuidanceLogs,
            currentBuilding = this[Keys.currentBuilding] ?: d.currentBuilding,
            askFeedback = this[Keys.askFeedback] ?: d.askFeedback,
            feedbackAskedDay = this[Keys.feedbackAskedDay] ?: d.feedbackAskedDay,
            tunnelUrl = this[Keys.tunnelUrl] ?: d.tunnelUrl,
        )
    }

    private fun androidx.datastore.preferences.core.MutablePreferences.write(s: AppSettings) {
        this[Keys.onboardingDone] = s.onboardingDone
        this[Keys.mobility] = s.mobility.name
        this[Keys.lowVision] = s.lowVision
        this[Keys.highContrast] = s.highContrast
        this[Keys.voiceGuidance] = s.voiceGuidance
        this[Keys.speechRate] = s.speechRate
        this[Keys.haptics] = s.haptics
        this[Keys.theme] = s.theme.name
        this[Keys.developerUnlocked] = s.developerUnlocked
        this[Keys.saveGuidanceLogs] = s.saveGuidanceLogs
        s.currentBuilding?.let { this[Keys.currentBuilding] = it } ?: remove(Keys.currentBuilding)
        this[Keys.askFeedback] = s.askFeedback
        s.feedbackAskedDay?.let { this[Keys.feedbackAskedDay] = it } ?: remove(Keys.feedbackAskedDay)
        s.tunnelUrl?.let { this[Keys.tunnelUrl] = it } ?: remove(Keys.tunnelUrl)
    }

    companion object {
        fun create(context: Context): SettingsStore =
            SettingsStore(PreferenceDataStoreFactory.create { context.preferencesDataStoreFile("settings") })
    }
}
