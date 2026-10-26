package org.beliefnav.app

import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.beliefnav.app.settings.AppSettings
import org.beliefnav.app.settings.Mobility
import org.beliefnav.app.settings.SettingsStore
import org.beliefnav.app.settings.ThemeChoice
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import java.io.File

class SettingsStoreTest {
    @TempDir
    lateinit var dir: File

    @Test
    fun `defaults, then changes are stored`() =
        runTest {
            val file = File(dir, "settings.preferences_pb")
            val first = SettingsStore(PreferenceDataStoreFactory.create(scope = backgroundScope) { file })
            assertEquals(AppSettings(), first.settings.first())
            first.update { it.copy(mobility = Mobility.WHEELCHAIR, lowVision = true, theme = ThemeChoice.DARK) }
            val s = first.settings.first()
            assertEquals(Mobility.WHEELCHAIR, s.mobility)
            assertTrue(s.stepFree)
            assertTrue(s.lowVision)
            assertEquals(ThemeChoice.DARK, s.theme)
            assertTrue(file.length() > 0)
            assertTrue(s.askFeedback)
            first.update { it.copy(askFeedback = false, feedbackAskedDay = "2026-10-27") }
            val f = first.settings.first()
            assertEquals(false to "2026-10-27", f.askFeedback to f.feedbackAskedDay)
        }
}
