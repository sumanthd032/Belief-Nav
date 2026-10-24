package org.beliefnav.app

import android.app.Application
import kotlinx.coroutines.flow.MutableStateFlow
import org.beliefnav.app.settings.SettingsStore

/**
 * Developer choices that last as long as the process: they survive the Back
 * button closing the screen, but never an app start, so a forgotten home
 * rehearsal or image recording cannot carry over to a real walk (D-0183).
 */
class DevSession {
    /** Start place of the home rehearsal, or null for the real server. */
    val rehearsalStart = MutableStateFlow<String?>(null)

    /** Record camera images during live guidance (S10.7). */
    val recordImages = MutableStateFlow(false)
}

/** Holds the app-wide objects; a single settings store per process. */
class BeliefNavApplication : Application() {
    val settings: SettingsStore by lazy { SettingsStore.create(this) }
    val dev = DevSession()

    /** A poster link (`beliefnav://code/CODE`) the app was opened with, until the start screen takes it. */
    val link = MutableStateFlow<String?>(null)
}
