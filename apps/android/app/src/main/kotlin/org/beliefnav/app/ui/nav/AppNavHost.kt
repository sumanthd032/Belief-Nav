package org.beliefnav.app.ui.nav

import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.toRoute
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import org.beliefnav.app.R
import org.beliefnav.app.feedback.GuidanceFeedback
import org.beliefnav.app.guidance.Glance
import org.beliefnav.app.guidance.nearbyPlace
import org.beliefnav.app.live.LiveGuide
import org.beliefnav.app.need.feedbackDue
import org.beliefnav.app.settings.AppSettings
import org.beliefnav.app.settings.DEMO_BUILDING
import org.beliefnav.app.settings.SettingsStore
import org.beliefnav.app.ui.AfterAnswer
import org.beliefnav.app.ui.AppViewModel
import org.beliefnav.app.ui.screens.AboutScreen
import org.beliefnav.app.ui.screens.BuildingScreen
import org.beliefnav.app.ui.screens.CaptureScreen
import org.beliefnav.app.ui.screens.DeveloperScreen
import org.beliefnav.app.ui.screens.DiagnosticsScreen
import org.beliefnav.app.ui.screens.FeedbackScreen
import org.beliefnav.app.ui.screens.GuidanceScreen
import org.beliefnav.app.ui.screens.HomeScreen
import org.beliefnav.app.ui.screens.LiveCamera
import org.beliefnav.app.ui.screens.LiveTestScreen
import org.beliefnav.app.ui.screens.LowVisionTools
import org.beliefnav.app.ui.screens.OcrTestScreen
import org.beliefnav.app.ui.screens.OnboardingScreen
import org.beliefnav.app.ui.screens.RehearsalScreen
import org.beliefnav.app.ui.screens.ResultsScreen
import org.beliefnav.app.ui.screens.SettingsContent
import org.beliefnav.app.ui.screens.SoakTestScreen
import org.beliefnav.app.ui.screens.StateGallery
import org.beliefnav.app.ui.screens.StudyScreen
import org.beliefnav.app.ui.screens.ThanksScreen
import org.beliefnav.app.ui.screens.arColors
import org.beliefnav.app.ui.screens.pilotLetter
import org.beliefnav.net.Route
import java.time.LocalDate

/** The app's navigation graph (UX.md section 4). */
@Composable
fun AppNavHost(
    settings: AppSettings,
    store: SettingsStore,
    vm: AppViewModel,
    /** A poster link to open, taken (set to null) when the start screen shows it. */
    link: MutableStateFlow<String?> = MutableStateFlow(null),
) {
    val nav = rememberNavController()
    val scope = rememberCoroutineScope()
    val back: () -> Unit = { nav.popBackStack() }
    val change: ((AppSettings) -> AppSettings) -> Unit = { f -> scope.launch { store.update(f) } }
    val demo by vm.demo.collectAsStateWithLifecycle()
    val needState by vm.need.collectAsStateWithLifecycle()
    val needOffline by vm.needOffline.collectAsStateWithLifecycle()
    val quickNeeds by vm.quickNeeds.collectAsStateWithLifecycle()
    val stops by vm.stops.collectAsStateWithLifecycle()
    val liveMap by vm.liveMap.collectAsStateWithLifecycle()
    val rehearsalStart by vm.rehearsalStart.collectAsStateWithLifecycle()
    val building by vm.building.collectAsStateWithLifecycle()
    val buildings by vm.buildings.collectAsStateWithLifecycle()
    val ready by vm.ready.collectAsStateWithLifecycle()
    val pendingLink by link.collectAsStateWithLifecycle()
    val recordImages by vm.recordImages.collectAsStateWithLifecycle()
    val pilot by vm.pilotCondition.collectAsStateWithLifecycle()
    val helpDeskName = stringResource(R.string.action_go_help_desk)
    val context = LocalContext.current
    val feedback = remember { GuidanceFeedback(context) }
    DisposableEffect(feedback) { onDispose { feedback.release() } }
    // Low-vision mode is audio first (UX.md 9.1).
    val speak = settings.voiceGuidance || settings.lowVision

    // The first screen needs to know whether a building is chosen.
    if (!ready) return
    val noBuilding = building == null && settings.currentBuilding != DEMO_BUILDING
    val afterBuilding: () -> Unit = {
        nav.navigate(if (settings.onboardingDone) Home else Onboarding) { popUpTo(nav.graph.id) { inclusive = true } }
    }
    // Live guidance that ended at its destination opens the feedback page at most once a day, else the thank-you card (UX.md 5.6a).
    val afterStop: (AfterAnswer) -> Unit = { a ->
        val today = LocalDate.now()
        when {
            a == AfterAnswer.GOING_ON -> {}

            a == AfterAnswer.ENDED_LIVE && feedbackDue(settings.askFeedback, settings.feedbackAskedDay, today) -> {
                change { it.copy(feedbackAskedDay = today.toString()) }
                nav.navigate(FeedbackCard) { popUpTo(Home) }
            }

            a == AfterAnswer.ENDED_LIVE -> {
                nav.navigate(ThanksCard) { popUpTo(Home) }
            }

            else -> {
                nav.popBackStack(Home, inclusive = false)
            }
        }
    }
    LaunchedEffect(pendingLink) {
        val l = pendingLink ?: return@LaunchedEffect
        link.value = null
        nav.navigate(BuildingRoute(l))
    }
    NavHost(
        nav,
        startDestination =
            when {
                noBuilding -> BuildingRoute()
                settings.onboardingDone -> Home
                else -> Onboarding
            },
    ) {
        composable<BuildingRoute> { entry ->
            val route = entry.toRoute<BuildingRoute>()
            val first = nav.previousBackStackEntry == null
            BuildingScreen(
                buildings = buildings,
                current = building,
                initialCode = route.code,
                cfg = vm.cfg,
                load = vm::loadCode,
                onSelect = vm::selectBuilding,
                onDemo = {
                    change { it.copy(currentBuilding = DEMO_BUILDING) }
                    afterBuilding()
                },
                onDone = { if (first) afterBuilding() else nav.popBackStack() },
                onBack = if (first) null else back,
            )
        }
        composable<Onboarding> {
            OnboardingScreen(settings, change) {
                change { it.copy(onboardingDone = true) }
                nav.navigate(Home) { popUpTo(Onboarding) { inclusive = true } }
            }
        }
        composable<Home> {
            HomeScreen(
                demo = demo,
                liveBuilding = building?.let { b -> liveMap?.let { b.name to it.mapVersion } },
                needOnline = !needOffline,
                onNeed = { text ->
                    vm.askNeed(text, settings.stepFree)
                    nav.navigate(Results)
                },
                searchPlaces = vm::searchPlaces,
                onPlace = { stop ->
                    vm.startGuidance(listOf(stop), settings.stepFree, live = vm.placesAreLive)
                    nav.navigate(Guidance)
                },
                onDemoWalk = {
                    vm.startDemoWalk(settings.stepFree)
                    nav.navigate(Guidance)
                },
                onSettings = { nav.navigate(SettingsScreen) },
                onBuilding = { nav.navigate(BuildingRoute()) },
                quickNeeds = quickNeeds,
            )
        }
        composable<Results> {
            ResultsScreen(
                need = vm.needText,
                state = needState,
                cfg = vm.cfg,
                onAnswer = { vm.askNeed(vm.needText, settings.stepFree, it) },
                onStart = {
                    vm.startPlan(settings.stepFree)
                    nav.navigate(Guidance)
                },
                onHelpDesk = {
                    vm.startHelpDesk(helpDeskName, settings.stepFree)
                    nav.navigate(Guidance)
                },
                onRetry = { vm.askNeed(vm.needText, settings.stepFree) },
                onBack = back,
            )
        }
        composable<Guidance> {
            val source by vm.source.collectAsStateWithLifecycle()
            val plan by vm.livePlan.collectAsStateWithLifecycle()
            val w = source
            val live = plan
            val view by (w?.view ?: remember { MutableStateFlow(null) }).collectAsStateWithLifecycle()
            val pose by (w?.pose ?: remember { MutableStateFlow(null) }).collectAsStateWithLifecycle()
            val ahead by (w?.ahead ?: remember { MutableStateFlow(null) }).collectAsStateWithLifecycle()
            val finished by (w?.finished ?: remember { MutableStateFlow(false) }).collectAsStateWithLifecycle()
            val glance by (w?.glance ?: remember { MutableStateFlow(Glance.RAISED) }).collectAsStateWithLifecycle()
            val prompt by (w?.prompt ?: remember { MutableStateFlow(null) }).collectAsStateWithLifecycle()
            val check by vm.check.collectAsStateWithLifecycle()
            var paused by remember(w) { mutableStateOf(false) }
            val next = stops.getOrNull(1)
            GuidanceScreen(
                view = view,
                destination = stops.firstOrNull()?.name.orEmpty(),
                pose = pose,
                ahead = ahead,
                nav = if (live != null) liveMap?.nav else demo?.map?.nav,
                nextStop =
                    next?.let { n ->
                        stops.firstOrNull()?.let { here -> vm.legDistance(here, n, settings.stepFree) }?.let { n.name to it }
                    },
                finished = finished,
                paused = paused,
                showMinimap = !settings.lowVision,
                cfg = vm.cfg,
                onPause = {
                    paused = !paused
                    w?.paused = paused
                },
                onEnd = {
                    vm.endGuidance()
                    nav.popBackStack(Home, inclusive = false)
                },
                onWorks = { afterStop(vm.answerStop(true, settings.stepFree)) },
                onDoesNotWork = { afterStop(vm.answerStop(false, settings.stepFree)) },
                onFeedback = { spoken, cues ->
                    if (speak && spoken != null) feedback.speak(spoken, settings.speechRate)
                    for (c in cues) feedback.cue(c, sound = speak, haptics = settings.haptics)
                },
                camera =
                    live?.let {
                        {
                            LiveCamera(
                                lowVision = settings.lowVision,
                                attach = { ar ->
                                    vm.attachLive(ar, settings.saveGuidanceLogs, settings.lowVision, arColors(settings.lowVision))
                                },
                                detach = vm::detachLive,
                            )
                        }
                    },
                note =
                    listOfNotNull(
                        stringResource(R.string.guidance_rehearsal_banner).takeIf { live?.rehearsalStart != null },
                        pilot?.let { stringResource(R.string.pilot_banner, pilotLetter(it)) }.takeIf { live != null },
                    ).joinToString(". ").ifEmpty { null },
                glance = glance,
                prompt = prompt,
                onSkipPrompt = if (live != null) ({ w?.skipPrompt() }) else null,
                onFloorAnswer = { w?.answerFloor(it) },
                check = check,
                lowVision =
                    if (settings.lowVision) {
                        val map = if (live != null) liveMap else demo?.map
                        LowVisionTools(
                            nearby = pose?.let { p -> map?.let { nearbyPlace(it, p, vm.cfg.nearbyPlaceMaxM) } },
                            sign =
                                (w as? LiveGuide)?.let { g ->
                                    {
                                        val (at, lines) = g.lastSign
                                        if ((System.nanoTime() - at) / NS_PER_S <= vm.cfg.signFreshS) lines else emptyList()
                                    }
                                },
                            speak = { feedback.speak(it, settings.speechRate) },
                        )
                    } else {
                        null
                    },
            )
        }
        composable<ThanksCard> {
            val a = vm.arrival
            ThanksScreen(
                name = a?.name.orEmpty(),
                found = a?.found != false,
                onFeedback = if (settings.askFeedback) ({ nav.navigate(FeedbackCard) { popUpTo(Home) } }) else null,
                onHelpDesk =
                    if (vm.helpDeskKnown) {
                        {
                            vm.startHelpDesk(helpDeskName, settings.stepFree)
                            nav.navigate(Guidance) { popUpTo(Home) }
                        }
                    } else {
                        null
                    },
                onDone = { nav.popBackStack(Home, inclusive = false) },
            )
        }
        composable<FeedbackCard> {
            val home: () -> Unit = { nav.popBackStack(Home, inclusive = false) }
            FeedbackScreen(
                cfg = vm.cfg,
                rehearsal = vm.feedbackRehearsal,
                onSend = vm::sendSurvey,
                onNever = {
                    change { it.copy(askFeedback = false) }
                    home()
                },
                onDone = home,
            )
        }
        composable<SettingsScreen> {
            SettingsContent(
                settings = settings,
                onChange = change,
                onAbout = { nav.navigate(About) },
                onBack = back,
                buildingName = building?.name,
                onBuilding = { nav.navigate(BuildingRoute()) },
            )
        }
        composable<About> {
            AboutScreen(
                mapVersion = liveMap?.mapVersion ?: demo?.map?.mapVersion,
                developerUnlocked = settings.developerUnlocked,
                taps = vm.cfg.developerTaps,
                onUnlock = { change { it.copy(developerUnlocked = true) } },
                onDeveloper = { nav.navigate(Developer) },
                onBack = back,
            )
        }
        composable<Developer> {
            DeveloperScreen(
                onCapture = { nav.navigate(Capture) },
                onStudy = { nav.navigate(Study) },
                onDiagnostics = { nav.navigate(Diagnostics) },
                onOcrTest = { nav.navigate(OcrTestRoute) },
                onSoakTest = { nav.navigate(SoakTestRoute) },
                onLiveTest = { nav.navigate(LiveTestRoute) },
                onRehearsal = { nav.navigate(RehearsalRoute) },
                onGallery = { nav.navigate(StateGallery) },
                saveLogs = settings.saveGuidanceLogs,
                onSaveLogs = { on -> change { it.copy(saveGuidanceLogs = on) } },
                recordImages = recordImages,
                onRecordImages = vm::setRecordImages,
                pilot = pilot,
                onPilot = vm::setPilotCondition,
                onExportMap = vm::exportMap,
                tunnelUrl = settings.tunnelUrl,
                viaTunnel = vm.serverRoute() == Route.TUNNEL,
                onTunnelUrl = vm::setTunnelUrl,
                onBack = back,
            )
        }
        composable<StateGallery> { StateGallery(vm.cfg, !settings.lowVision, back) }
        composable<Capture> { CaptureScreen(vm::searchLivePlaces, back) }
        composable<Study> { StudyScreen(back) }
        composable<Diagnostics> { DiagnosticsScreen(back) }
        composable<OcrTestRoute> { OcrTestScreen(back) }
        composable<SoakTestRoute> { SoakTestScreen(back) }
        composable<LiveTestRoute> { LiveTestScreen(back) }
        composable<RehearsalRoute> {
            val lookAlike by vm.rehearsalLookAlike.collectAsStateWithLifecycle()
            RehearsalScreen(
                liveMap,
                rehearsalStart,
                vm::searchLivePlaces,
                vm::setRehearsalStart,
                lookAlike,
                vm::setRehearsalLookAlike,
                back,
            )
        }
    }
}

private const val NS_PER_S = 1e9
