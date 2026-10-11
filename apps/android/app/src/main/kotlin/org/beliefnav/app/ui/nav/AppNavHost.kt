package org.beliefnav.app.ui.nav

import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.res.stringResource
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import kotlinx.coroutines.launch
import org.beliefnav.app.R
import org.beliefnav.app.settings.AppSettings
import org.beliefnav.app.settings.SettingsStore
import org.beliefnav.app.ui.screens.PlaceholderScreen
import org.beliefnav.app.ui.screens.SettingsContent

/** The app's navigation graph (UX.md section 4). */
@Composable
fun AppNavHost(
    settings: AppSettings,
    store: SettingsStore,
) {
    val nav = rememberNavController()
    val scope = rememberCoroutineScope()
    val back: () -> Unit = { nav.popBackStack() }

    @Composable
    fun label(id: Int) = stringResource(id)

    NavHost(nav, startDestination = if (settings.onboardingDone) Home else Onboarding) {
        composable<Onboarding> {
            PlaceholderScreen(
                label(R.string.title_onboarding),
                null,
                listOf(
                    label(R.string.action_finish_onboarding) to {
                        scope.launch { store.update { it.copy(onboardingDone = true) } }
                        nav.navigate(Home) { popUpTo(Onboarding) { inclusive = true } }
                    },
                ),
            )
        }
        composable<Home> {
            PlaceholderScreen(
                label(R.string.title_home),
                null,
                listOf(
                    label(R.string.title_results) to { nav.navigate(Results) },
                    label(R.string.title_settings) to { nav.navigate(SettingsScreen) },
                ),
            )
        }
        composable<Results> {
            PlaceholderScreen(label(R.string.title_results), back, listOf(label(R.string.title_guidance) to { nav.navigate(Guidance) }))
        }
        composable<Guidance> {
            PlaceholderScreen(label(R.string.title_guidance), back, listOf(label(R.string.title_arrival) to { nav.navigate(Arrival) }))
        }
        composable<Arrival> {
            PlaceholderScreen(
                label(R.string.title_arrival),
                back,
                listOf(label(R.string.title_home) to { nav.navigate(Home) { popUpTo(Home) { inclusive = true } } }),
            )
        }
        composable<SettingsScreen> {
            SettingsContent(
                settings = settings,
                onChange = { change -> scope.launch { store.update(change) } },
                onAbout = { nav.navigate(About) },
                onBack = back,
            )
        }
        composable<About> {
            PlaceholderScreen(
                label(R.string.title_about),
                back,
                if (settings.developerUnlocked) listOf(label(R.string.title_developer) to { nav.navigate(Developer) }) else emptyList(),
            )
        }
        composable<Developer> {
            PlaceholderScreen(
                label(R.string.title_developer),
                back,
                listOf(
                    label(R.string.title_capture) to { nav.navigate(Capture) },
                    label(R.string.title_study) to { nav.navigate(Study) },
                    label(R.string.title_diagnostics) to { nav.navigate(Diagnostics) },
                ),
            )
        }
        composable<Capture> { PlaceholderScreen(label(R.string.title_capture), back, emptyList()) }
        composable<Study> { PlaceholderScreen(label(R.string.title_study), back, emptyList()) }
        composable<Diagnostics> { PlaceholderScreen(label(R.string.title_diagnostics), back, emptyList()) }
    }
}
