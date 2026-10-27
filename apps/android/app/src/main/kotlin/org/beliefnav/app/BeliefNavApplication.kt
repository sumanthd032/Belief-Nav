package org.beliefnav.app

import android.app.Application
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import org.beliefnav.app.live.WifiNetwork
import org.beliefnav.app.settings.SettingsStore
import org.beliefnav.contracts.config.PromptPolicy
import org.beliefnav.contracts.config.QueryConfig
import org.beliefnav.net.ServerEndpoint
import org.beliefnav.net.ServerRoutes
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

    /** Work that lasts as long as the process: keeping the tunnel's address. */
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    /**
     * The campus server over the Wi-Fi (D-0225), and the quick tunnel behind it for when the phone has no
     * Wi-Fi or the campus address does not answer (D-0227). A tunnel address learned on the campus path is
     * kept in the settings, so the phone still has it off campus after an app start.
     */
    val routes: ServerRoutes by lazy {
        ServerRoutes(
            ServerEndpoint.CAMPUS.copy(sockets = WifiSocketFactory(wifi)),
            wifi,
            QueryConfig(),
            onLearned = { url -> scope.launch { settings.update { it.copy(tunnelUrl = url) } } },
        )
    }

    /** The server endpoint every client uses: the campus address with the tunnel to fall back to. */
    val campus: ServerEndpoint by lazy { routes.endpoint }

    override fun onCreate() {
        super.onCreate()
        wifi = WifiNetwork(this)
        scope.launch {
            settings.settings
                .map { it.tunnelUrl }
                .distinctUntilChanged()
                .collect { routes.setTunnel(it) }
        }
        routes.start()
    }
}
