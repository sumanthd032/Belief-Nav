package org.beliefnav.app.need

import org.beliefnav.contracts.api.OcrString
import org.beliefnav.contracts.api.QuestionTemplate
import org.beliefnav.contracts.api.VerifyMeta
import org.beliefnav.contracts.api.VerifyNext
import org.beliefnav.contracts.api.VerifyResponse
import org.beliefnav.contracts.map.SceneKind
import org.beliefnav.net.ServiceOutcome
import java.util.UUID

/** The check at a place of a need's plan, as guidance shows it (UX.md 5.6, docs/07 §6.3). */
sealed interface ArrivalCheck {
    val template: QuestionTemplate

    /** A frame of the place is on its way to the server. */
    data class Checking(
        override val template: QuestionTemplate,
    ) : ArrivalCheck

    /** The place looks right; the person confirms with "Works" or "Does not work". */
    data class Confirmed(
        override val template: QuestionTemplate,
    ) : ArrivalCheck

    /** The check could not decide; the person answers with one tap. */
    data class Ask(
        override val template: QuestionTemplate,
    ) : ArrivalCheck

    /** The place named [name] failed and the plan goes on to [next] (null: no place left); shown for a few seconds. */
    data class Failed(
        val name: String,
        override val template: QuestionTemplate,
        val next: String? = null,
    ) : ArrivalCheck
}

/** The question for a place: a room is open or not, anything else is there or not. */
fun questionFor(kind: SceneKind?): QuestionTemplate = if (kind == SceneKind.ROOM) QuestionTemplate.OPEN else QuestionTemplate.PRESENT

/** The request of a check at [place], with the place's probability in the plan as the prior (D-0205). */
fun verifyMeta(
    place: String,
    template: QuestionTemplate,
    prior: Double?,
    ocr: List<OcrString>,
    mapVersion: String,
    requestId: String = UUID.randomUUID().toString(),
): VerifyMeta = VerifyMeta(requestId, mapVersion, place, template, ocr, prior)

/**
 * What a check came to at the place named [name]. Without an answer
 * (offline, refused) the person decides, as for an unsure answer (docs/06 §9).
 */
fun checkOutcome(
    out: ServiceOutcome<VerifyResponse>,
    name: String,
    template: QuestionTemplate,
): ArrivalCheck =
    when ((out as? ServiceOutcome.Answer)?.response?.next) {
        VerifyNext.ARRIVED -> ArrivalCheck.Confirmed(template)
        VerifyNext.NEXT -> ArrivalCheck.Failed(name, template)
        VerifyNext.ASK, null -> ArrivalCheck.Ask(template)
    }
