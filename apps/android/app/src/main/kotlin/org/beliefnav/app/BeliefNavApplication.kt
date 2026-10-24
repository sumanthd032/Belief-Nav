package org.beliefnav.app

import android.app.Application
import kotlinx.coroutines.flow.MutableStateFlow
import org.beliefnav.app.settings.SettingsStore
import org.beliefnav.contracts.config.PromptPolicy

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

    /** The rehearsal answers with a look-alike floor too, so camera prompts can be tried (S11.6). */
    val rehearsalLookAlike = MutableStateFlow(false)

    /** The prompt pilot's condition for the next guidance (S11.8, docs/18); null outside the pilot. */
    val pilotCondition = MutableStateFlow<PromptPolicy?>(null)
}

/** Holds the app-wide objects; a single settings store per process. */
class BeliefNavApplication : Application() {
    val settings: SettingsStore by lazy { SettingsStore.create(this) }
    val dev = DevSession()
}
