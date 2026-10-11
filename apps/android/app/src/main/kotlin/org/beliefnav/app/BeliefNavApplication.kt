package org.beliefnav.app

import android.app.Application
import org.beliefnav.app.settings.SettingsStore

/** Holds the app-wide objects; a single settings store per process. */
class BeliefNavApplication : Application() {
    val settings: SettingsStore by lazy { SettingsStore.create(this) }
}
