package org.beliefnav.app

import android.app.Application
import kotlinx.coroutines.flow.MutableStateFlow
import org.beliefnav.app.live.WifiNetwork
import org.beliefnav.app.settings.SettingsStore
import org.beliefnav.contracts.config.PromptPolicy
import org.beliefnav.net.ServerEndpoint
import org.beliefnav.net.WifiSocketFactory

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

    /** The phone's Wi-Fi, followed from the start so the first server call already knows it (D-0225). */
    lateinit var wifi: WifiNetwork
        private set

    /** The campus server, reached over the Wi-Fi even when Android prefers mobile data (D-0225). */
    val campus: ServerEndpoint by lazy { ServerEndpoint.CAMPUS.copy(sockets = WifiSocketFactory(wifi)) }

    override fun onCreate() {
        super.onCreate()
        wifi = WifiNetwork(this)
    }
}
