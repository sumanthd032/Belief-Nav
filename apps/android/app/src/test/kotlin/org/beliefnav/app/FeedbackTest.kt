package org.beliefnav.app

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.beliefnav.app.need.SurveyAnswers
import org.beliefnav.app.need.arrivalFeedback
import org.beliefnav.app.need.feedbackDue
import org.beliefnav.app.need.surveyFeedback
import org.beliefnav.contracts.api.ArrivalAnswer
import org.beliefnav.contracts.api.BuildingChange
import org.beliefnav.contracts.api.FeedbackKind
import org.beliefnav.contracts.api.QuestionTemplate
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File
import java.time.LocalDate

/** The feedback card and the arrival answers (S14.8, D-0221). */
class FeedbackTest {
    private val today = LocalDate.of(2026, 10, 27)
    private val max = UiConfig().feedbackMaxChars

    @Test
    fun `the card shows once a day and never when turned off`() {
        assertTrue(feedbackDue(askFeedback = true, askedDay = null, today = today))
        assertTrue(feedbackDue(askFeedback = true, askedDay = "2026-10-26", today = today))
        assertFalse(feedbackDue(askFeedback = true, askedDay = "2026-10-27", today = today))
        assertFalse(feedbackDue(askFeedback = false, askedDay = null, today = today))
    }

    @Test
    fun `an arrival answer names the place and the answer only`() {
        val r = arrivalFeedback("s_w", QuestionTemplate.PRESENT, works = false, mapVersion = "v7")
        assertEquals(FeedbackKind.ARRIVAL, r.kind)
        assertEquals(ArrivalAnswer.DOES_NOT_WORK, r.answer)
        assertEquals("s_w", r.place)
        assertFalse(r.consent)
        assertNull(r.easeRating ?: r.directionsRating ?: r.suggestion)
        assertNull(r.changes)
        assertEquals(ArrivalAnswer.WORKS, arrivalFeedback("s_w", QuestionTemplate.OPEN, true, "v7").answer)
    }

    @Test
    fun `a survey carries consent and is trimmed, an empty one is not sent`() {
        assertNull(surveyFeedback(SurveyAnswers(suggestion = "   "), "s_r", "v7", max))
        val r = surveyFeedback(SurveyAnswers(easeRating = 4, suggestion = "  More signs  "), "s_r", "v7", max)!!
        assertEquals(FeedbackKind.SURVEY, r.kind)
        assertTrue(r.consent)
        assertEquals(4, r.easeRating)
        assertEquals("More signs", r.suggestion)
        assertNull(r.answer ?: r.changes)
        val long = surveyFeedback(SurveyAnswers(suggestion = "x".repeat(max + 50)), null, "v7", max)!!
        assertEquals(max, long.suggestion!!.length)
    }

    @Test
    fun `no is an empty list of changes, and changes keep one order`() {
        val no = surveyFeedback(SurveyAnswers(changes = emptySet()), null, "v7", max)!!
        assertEquals(emptyList<BuildingChange>(), no.changes)
        val picked = setOf(BuildingChange.NAME_OR_SIGN_WRONG, BuildingChange.PLACE_MOVED_OR_CLOSED)
        val some = surveyFeedback(SurveyAnswers(changes = picked), null, "v7", max)!!
        assertEquals(listOf(BuildingChange.PLACE_MOVED_OR_CLOSED, BuildingChange.NAME_OR_SIGN_WRONG), some.changes)
    }

    @Test
    fun `the suggestion limit is the server's`() {
        val defaults =
            Json
                .parseToJsonElement(File(System.getProperty("beliefnav.fixtures"), "config/defaults.json").readText())
                .jsonObject
        val server =
            defaults["components"]!!
                .jsonObject["feedback"]!!
                .jsonObject["suggestion_max_chars"]!!
                .jsonPrimitive.int
        assertEquals(server, max)
    }
}
