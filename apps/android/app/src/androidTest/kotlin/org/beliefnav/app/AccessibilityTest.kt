package org.beliefnav.app

import android.graphics.Bitmap
import androidx.activity.ComponentActivity
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.accessibility.enableAccessibilityChecks
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.tryPerformAccessibilityChecks
import androidx.compose.ui.unit.dp
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.runBlocking
import org.beliefnav.app.demo.DemoData
import org.beliefnav.app.live.SavedBuilding
import org.beliefnav.app.need.ArrivalCheck
import org.beliefnav.app.need.NeedState
import org.beliefnav.app.settings.AppSettings
import org.beliefnav.app.ui.CodeLoad
import org.beliefnav.app.ui.screens.AboutScreen
import org.beliefnav.app.ui.screens.BuildingScreen
import org.beliefnav.app.ui.screens.CaptureScreen
import org.beliefnav.app.ui.screens.DeveloperScreen
import org.beliefnav.app.ui.screens.GuidanceScreen
import org.beliefnav.app.ui.screens.HomeScreen
import org.beliefnav.app.ui.screens.OnboardingScreen
import org.beliefnav.app.ui.screens.ResultsScreen
import org.beliefnav.app.ui.screens.SettingsContent
import org.beliefnav.app.ui.screens.StudyScreen
import org.beliefnav.app.ui.screens.galleryViews
import org.beliefnav.app.ui.theme.BeliefNavTheme
import org.beliefnav.app.ui.theme.ColorMode
import org.beliefnav.contracts.api.ConformalInfo
import org.beliefnav.contracts.api.NeedCandidate
import org.beliefnav.contracts.api.NeedPlan
import org.beliefnav.contracts.api.NeedResponse
import org.beliefnav.contracts.api.NeedStatus
import org.beliefnav.contracts.api.QuestionTemplate
import org.beliefnav.contracts.eventlog.GuidanceState
import org.junit.Assert.assertThrows
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TestName
import org.junit.runner.RunWith
import java.io.File

/**
 * Google's Accessibility Test Framework (the checks behind Accessibility
 * Scanner) on every screen in the three themes (S4.4, UX.md 11): touch
 * targets, contrast, labels and duplicate descriptions.
 */
@RunWith(AndroidJUnit4::class)
class AccessibilityTest {
    @get:Rule
    val rule = createAndroidComposeRule<ComponentActivity>()

    private val themes = listOf(ColorMode.LIGHT to false, ColorMode.DARK to false, ColorMode.HIGH_CONTRAST to true)

    @get:Rule
    val name = TestName()

    // Screenshots for a visual look at large fonts, only when asked:
    // -Pandroid.testInstrumentationRunnerArguments.shots=true
    private val shots = InstrumentationRegistry.getArguments().getString("shots") == "true"

    private fun shoot(file: String) {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val dir = File(context.getExternalFilesDir(null), "a11y-shots").apply { mkdirs() }
        File(dir, "$file.png").outputStream().use {
            rule
                .onRoot()
                .captureToImage()
                .asAndroidBitmap()
                .compress(Bitmap.CompressFormat.PNG, PNG_QUALITY, it)
        }
    }

    /** Shows [pages] one after another in every theme and checks each. */
    private fun checkAll(
        pages: Int = 1,
        content: @Composable (Int) -> Unit,
    ) {
        var theme by mutableStateOf(themes[0])
        var page by mutableIntStateOf(0)
        rule.setContent { BeliefNavTheme(theme.first, theme.second) { content(page) } }
        rule.enableAccessibilityChecks()
        for (t in themes) {
            for (p in 0 until pages) {
                theme = t
                page = p
                rule.waitForIdle()
                rule.onRoot().tryPerformAccessibilityChecks()
                if (shots) shoot("${name.methodName}-${t.first.name.lowercase()}-$p")
            }
        }
    }

    private val ok =
        NeedResponse(
            "r1",
            NeedStatus.OK,
            candidates =
                listOf(
                    NeedCandidate("F4-O-COPY", "Copy counter", 4, 0.85, 0.9, 0.77, "Copy counter, floor 4", 42.0),
                    NeedCandidate("F5-R-LAB1", "LAB 1", 5, 0.6, 0.6, 0.36, "LAB 1, floor 5", 18.0),
                ),
            conformal = ConformalInfo(0.1, 0.4, listOf("F4-O-COPY", "F5-R-LAB1"), "academic_admin"),
            plan = NeedPlan(listOf("F4-O-COPY", "F5-R-LAB1"), 50.0, "F5-R-OFFICE"),
        )

    @Test
    fun home() {
        val demo = runBlocking { DemoData.load(InstrumentationRegistry.getInstrumentation().targetContext) }
        checkAll { HomeScreen(demo, null, true, {}, { emptyList() }, {}, {}, {}) }
    }

    @Test
    fun onboarding() = checkAll { OnboardingScreen(AppSettings(), {}, {}) }

    @Test
    fun results() =
        checkAll(pages = 6) { p ->
            val s =
                when (p) {
                    0 -> {
                        NeedState.Answered(ok, positionKnown = true)
                    }

                    1 -> {
                        NeedState.Answered(ok, positionKnown = false)
                    }

                    2 -> {
                        NeedState.Answered(
                            NeedResponse(
                                "r2",
                                NeedStatus.CLARIFY,
                                clarifyingQuestion = "Which floor would suit you?",
                                options = listOf("Floor 4", "Floor 5"),
                            ),
                            positionKnown = true,
                        )
                    }

                    3 -> {
                        NeedState.Answered(
                            NeedResponse("r3", NeedStatus.EMPTY, plan = NeedPlan(emptyList(), 30.0, "F5-R-OFFICE")),
                            positionKnown = true,
                        )
                    }

                    4 -> {
                        NeedState.Offline
                    }

                    else -> {
                        NeedState.MapChanged
                    }
                }
            ResultsScreen("printer", s, UiConfig(), {}, {}, {}, {}, {})
        }

    @Test
    fun guidanceStates() =
        checkAll(pages = galleryViews.size) { p ->
            GuidanceScreen(
                view = galleryViews[p],
                destination = "LAB 1",
                pose = null,
                ahead = null,
                nav = null,
                nextStop = null,
                finished = false,
                paused = false,
                showMinimap = false,
                cfg = UiConfig(),
                onPause = {},
                onEnd = {},
                onWorks = {},
                onDoesNotWork = {},
            )
        }

    @Test
    fun arrivalChecks() =
        checkAll(pages = 3) { p ->
            val check =
                when (p) {
                    0 -> ArrivalCheck.Ask(QuestionTemplate.OPEN)
                    1 -> ArrivalCheck.Confirmed(QuestionTemplate.PRESENT)
                    else -> ArrivalCheck.Failed("Copy counter", QuestionTemplate.OPEN, "LAB 1")
                }
            GuidanceScreen(
                view = galleryViews.first { it.state == GuidanceState.VERIFYING },
                destination = "Copy counter",
                pose = null,
                ahead = null,
                nav = null,
                nextStop = "LAB 1" to 40,
                finished = false,
                paused = false,
                showMinimap = false,
                cfg = UiConfig(),
                onPause = {},
                onEnd = {},
                onWorks = {},
                onDoesNotWork = {},
                check = check,
            )
        }

    @Test
    fun settings() = checkAll { SettingsContent(AppSettings(), {}, {}, {}, "PJ block, BMSCE", {}) }

    @Test
    fun building() =
        checkAll {
            BuildingScreen(
                listOf(SavedBuilding("bmsce_pj", "PJ block, BMSCE", "PJBMSC")),
                null,
                null,
                UiConfig(),
                { CodeLoad.UnknownCode },
                {},
                {},
                {},
                null,
            )
        }

    @Test
    fun aboutAndDeveloper() =
        checkAll(pages = 2) { p ->
            if (p ==
                0
            ) {
                AboutScreen("pj_sim_worst_v0", true, UiConfig().developerTaps, {}, {}, {})
            } else {
                DeveloperScreen({}, {}, {}, {}, {}, {}, {}, {}, false, {}, false, {}, null, {}, { null }, {})
            }
        }

    // Setup screens of the operator and experimenter modes; their camera parts need ARCore.
    @Test
    fun captureSetup() = checkAll { CaptureScreen {} }

    @Test
    fun studySetup() = checkAll { StudyScreen {} }

    /** A control: an unlabelled 20 dp button must fail, so a pass above means something. */
    @Test
    fun checksCatchAProblem() {
        rule.setContent { Box(Modifier.size(20.dp).clickable {}) }
        rule.enableAccessibilityChecks()
        assertThrows(Throwable::class.java) { rule.onRoot().tryPerformAccessibilityChecks() }
    }
}

private const val PNG_QUALITY = 100
