package org.beliefnav.app

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import kotlinx.coroutines.flow.MutableStateFlow
import org.beliefnav.app.settings.AppSettings
import org.beliefnav.app.settings.ThemeChoice
import org.beliefnav.app.ui.AppViewModel
import org.beliefnav.app.ui.nav.AppNavHost
import org.beliefnav.app.ui.theme.BeliefNavTheme
import org.beliefnav.app.ui.theme.ColorMode

class MainActivity : ComponentActivity() {
    /**
     * A poster link (`beliefnav://code/CODE`, D-0185) this screen was opened
     * with, until the start screen takes it. One task (singleTask), so a link
     * opened while the app runs reaches this screen through [onNewIntent].
     */
    private val link = MutableStateFlow<String?>(null)

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        intent.data?.let { link.value = it.toString() }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val store = (application as BeliefNavApplication).settings
        if (savedInstanceState == null) intent?.data?.let { link.value = it.toString() }
        setContent {
            val settings: AppSettings? by store.settings.collectAsStateWithLifecycle(initialValue = null)
            val s = settings ?: return@setContent
            val mode = colorMode(s, isSystemInDarkTheme())
            LaunchedEffect(mode) {
                val bars =
                    if (mode == ColorMode.LIGHT) {
                        SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
                    } else {
                        SystemBarStyle.dark(Color.TRANSPARENT)
                    }
                enableEdgeToEdge(statusBarStyle = bars, navigationBarStyle = bars)
            }
            val vm: AppViewModel = viewModel()
            BeliefNavTheme(mode, s.lowVision) { AppNavHost(s, store, vm, link) }
        }
    }
}

/** High contrast wins; otherwise the theme choice, then the system setting. */
fun colorMode(
    s: AppSettings,
    systemDark: Boolean,
): ColorMode =
    when {
        s.highContrast -> ColorMode.HIGH_CONTRAST
        s.theme == ThemeChoice.LIGHT -> ColorMode.LIGHT
        s.theme == ThemeChoice.DARK -> ColorMode.DARK
        systemDark -> ColorMode.DARK
        else -> ColorMode.LIGHT
    }
