package org.beliefnav.app.need

import org.beliefnav.contracts.api.ArrivalAnswer
import org.beliefnav.contracts.api.BuildingChange
import org.beliefnav.contracts.api.FeedbackKind
import org.beliefnav.contracts.api.FeedbackRequest
import org.beliefnav.contracts.api.QuestionTemplate
import java.time.LocalDate
import java.util.UUID

/** Whether the feedback card (UX.md 5.6a) shows today: it is on in Settings and has not shown today (D-0221). */
fun feedbackDue(
    askFeedback: Boolean,
    askedDay: String?,
    today: LocalDate,
): Boolean = askFeedback && askedDay != today.toString()

/** The answer at a place of a need's plan, for the change flags in Map Studio (docs/06 §2.6b). */
fun arrivalFeedback(
    place: String,
    template: QuestionTemplate,
    works: Boolean,
    mapVersion: String,
    requestId: String = UUID.randomUUID().toString(),
): FeedbackRequest =
    FeedbackRequest(
        requestId = requestId,
        mapVersion = mapVersion,
        kind = FeedbackKind.ARRIVAL,
        place = place,
        questionTemplate = template,
        answer = if (works) ArrivalAnswer.WORKS else ArrivalAnswer.DOES_NOT_WORK,
    )

/**
 * The feedback page's answers (UX.md 5.6a). [changes] is null when "Was
 * anything different from the app?" was not answered, and empty for "No".
 */
data class SurveyAnswers(
    val easeRating: Int? = null,
    val directionsRating: Int? = null,
    val changes: Set<BuildingChange>? = null,
    val suggestion: String = "",
) {
    val any: Boolean get() = easeRating != null || directionsRating != null || changes != null || suggestion.isNotBlank()
}

/**
 * The page's answers, sent only after the person agreed; null when nothing was
 * answered. The suggestion is trimmed and cut to [maxChars].
 */
fun surveyFeedback(
    a: SurveyAnswers,
    place: String?,
    mapVersion: String,
    maxChars: Int,
    requestId: String = UUID.randomUUID().toString(),
): FeedbackRequest? {
    val text =
        a.suggestion
            .trim()
            .take(maxChars)
            .trim()
            .ifEmpty { null }
    if (!a.copy(suggestion = text.orEmpty()).any) return null
    return FeedbackRequest(
        requestId = requestId,
        mapVersion = mapVersion,
        kind = FeedbackKind.SURVEY,
        place = place,
        consent = true,
        easeRating = a.easeRating,
        directionsRating = a.directionsRating,
        changes = a.changes?.sortedBy { it.ordinal },
        suggestion = text,
    )
}
