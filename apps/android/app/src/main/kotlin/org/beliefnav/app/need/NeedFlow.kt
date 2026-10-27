package org.beliefnav.app.need

import kotlinx.coroutines.delay
import org.beliefnav.contracts.api.BeliefPlace
import org.beliefnav.contracts.api.HealthResponse
import org.beliefnav.contracts.api.NeedCandidate
import org.beliefnav.contracts.api.NeedConstraints
import org.beliefnav.contracts.api.NeedRequest
import org.beliefnav.contracts.api.NeedResponse
import org.beliefnav.contracts.config.NeedFlowConfig
import org.beliefnav.net.ServiceOutcome
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.UUID

/** A need as the person gave it: the text, the answer to a clarifying question once given, and the route constraint. */
data class NeedQuery(
    val text: String,
    val answer: String?,
    val stepFree: Boolean,
)

/** What the results screen shows for a need (UX.md 5.3). */
sealed interface NeedState {
    data object Asking : NeedState

    /**
     * [positionKnown] is false for a plan made without the phone's position
     * (D-0204): no distances yet. [offline]: the server was out of reach and
     * the phone matched the need to place names itself (D-0213).
     */
    data class Answered(
        val response: NeedResponse,
        val positionKnown: Boolean,
        val offline: Boolean = false,
    ) : NeedState

    /** The server could not be reached or refused the request; names still work offline (UX.md 5.2). */
    data object Offline : NeedState

    /** The server has a newer map than the phone; the app is fetching it. */
    data object MapChanged : NeedState
}

/**
 * The request for [q] from [belief] (empty: position not known, D-0204), at
 * local time [now]; the places already [tried] are left out of the answer.
 */
fun needRequest(
    q: NeedQuery,
    belief: List<BeliefPlace>,
    mapVersion: String,
    sessionId: String,
    now: ZonedDateTime,
    tried: Collection<String> = emptyList(),
    requestId: String = UUID.randomUUID().toString(),
): NeedRequest =
    NeedRequest(
        requestId = requestId,
        sessionId = sessionId,
        mapVersion = mapVersion,
        text = q.text,
        timeLocal = now.truncatedTo(ChronoUnit.SECONDS).format(DateTimeFormatter.ISO_OFFSET_DATE_TIME),
        belief = belief,
        constraints = NeedConstraints(stepFree = q.stepFree),
        clarificationAnswer = q.answer,
        tried = tried.toList(),
    )

fun needState(
    out: ServiceOutcome<NeedResponse>,
    positionKnown: Boolean,
): NeedState =
    when (out) {
        is ServiceOutcome.Answer -> NeedState.Answered(out.response, positionKnown)
        is ServiceOutcome.MapChanged -> NeedState.MapChanged
        is ServiceOutcome.Unavailable, is ServiceOutcome.Rejected -> NeedState.Offline
    }

/**
 * The candidates in visiting order: the plan's order first, then the rest of
 * the set as the server listed it, so "try 1, then 2" reads down the list.
 */
fun inPlanOrder(r: NeedResponse): List<NeedCandidate> {
    val rank =
        r.plan
            ?.order
            .orEmpty()
            .withIndex()
            .associate { (i, id) -> id to i }
    return r.candidates.sortedBy { rank[it.sceneNode] ?: Int.MAX_VALUE }
}

/** The places of a new plan still to try: its order without the ones already tried. */
fun remainingOrder(
    r: NeedResponse,
    tried: Set<String>,
): List<String> =
    r.plan
        ?.order
        .orEmpty()
        .filterNot { it in tried }

/** The server names its need model in `/healthz` only once the need service is loaded. */
fun needServiceUp(h: HealthResponse): Boolean = NEED_MODEL in h.modelHashes

/**
 * While need search shows as offline (D-0225): asks [ready] every
 * [NeedFlowConfig.offlineProbeS], at most [NeedFlowConfig.offlineProbeCount]
 * times; true as soon as it says yes.
 */
suspend fun waitForNeedService(
    cfg: NeedFlowConfig,
    ready: suspend () -> Boolean,
): Boolean {
    repeat(cfg.offlineProbeCount) {
        delay((cfg.offlineProbeS * MS_PER_S).toLong())
        if (ready()) return true
    }
    return false
}

private const val NEED_MODEL = "need_model"
private const val MS_PER_S = 1000.0
