package org.beliefnav.app.need

import org.beliefnav.contracts.api.ConformalInfo
import org.beliefnav.contracts.api.NeedCandidate
import org.beliefnav.contracts.api.NeedPlan
import org.beliefnav.contracts.api.NeedResponse
import org.beliefnav.contracts.api.NeedStatus
import org.beliefnav.contracts.map.SceneGraph
import org.beliefnav.contracts.map.SceneKind
import org.beliefnav.routing.RouteConstraints
import org.beliefnav.routing.Router
import java.util.UUID

/** Fixed numbers of the demo service (it stands in for the Step 5 server). */
data class FakeNeedConfig(
    val semanticScore: Double = 0.85,
    val availability: Double = 0.9,
    val maxCandidates: Int = 3,
    /** Above this many matching places the demo asks which floor suits. */
    val maxBeforeQuestion: Int = 6,
    val alpha: Double = 0.1,
    val helpDesk: String = "F5-R-OFFICE",
)

/**
 * A stand-in for `POST /v1/need` that runs on the phone with the demo bundle
 * (S4.3): a small keyword lexicon matches the need to place affordances, and
 * the answer has the server's exact shape (docs/06 §2.5), so the screens
 * work unchanged against the real service in Step 5.
 */
class FakeNeedService(
    private val scene: SceneGraph,
    private val router: Router,
    private val cfg: FakeNeedConfig = FakeNeedConfig(),
) {
    private val places = scene.nodes.filter { it.kind == SceneKind.ROOM || it.kind == SceneKind.POI }
    private val byId = places.associateBy { it.id }

    fun query(
        text: String,
        startNav: String,
        stepFree: Boolean,
        answer: String? = null,
    ): NeedResponse {
        val words = text.lowercase().split(Regex("[^a-z0-9]+")).filter { it.isNotEmpty() }
        val wanted = LEXICON.filter { (_, cues) -> cues.any { cue -> words.any { it.startsWith(cue) } } }.keys
        val id = UUID.randomUUID().toString()
        var matches = places.filter { p -> p.affordances.any { it in wanted } }
        if (matches.isEmpty()) {
            return NeedResponse(
                id,
                NeedStatus.EMPTY,
                plan = NeedPlan(emptyList(), distance(startNav, cfg.helpDesk, stepFree), cfg.helpDesk),
            )
        }
        val floors = matches.map { it.floor }.distinct().sorted()
        if (matches.size > cfg.maxBeforeQuestion && answer == null && floors.size > 1) {
            return NeedResponse(id, NeedStatus.CLARIFY, clarifyingQuestion = QUESTION, options = floors.map { "Floor $it" })
        }
        if (answer != null) {
            val floor = answer.removePrefix("Floor ").toIntOrNull()
            if (floor != null) matches = matches.filter { it.floor == floor }
        }
        val p = cfg.semanticScore * cfg.availability
        val chosen =
            matches
                .map { it to distance(startNav, it.navNode, stepFree) }
                .sortedBy { it.second }
                .take(cfg.maxCandidates)
        val candidates =
            chosen.map { (n, d) ->
                NeedCandidate(n.id, n.label, n.floor, cfg.semanticScore, cfg.availability, p, "${n.label}, floor ${n.floor}", d)
            }
        val order = chosen.map { it.first.id }
        return NeedResponse(
            id,
            NeedStatus.OK,
            candidates = candidates,
            conformal = ConformalInfo(cfg.alpha, 1.0 - p, order, "demo"),
            plan = NeedPlan(order, expectedWalk(startNav, order, p, stepFree), cfg.helpDesk),
        )
    }

    /** Expected walking of the plan: each leg is walked only if the places before failed. */
    private fun expectedWalk(
        start: String,
        order: List<String>,
        p: Double,
        stepFree: Boolean,
    ): Double {
        var here = start
        var reach = 1.0
        var total = 0.0
        for (id in order) {
            val nav = byId.getValue(id).navNode
            total += reach * distance(here, nav, stepFree)
            reach *= 1.0 - p
            here = nav
        }
        return total
    }

    private fun distance(
        from: String,
        to: String,
        stepFree: Boolean,
    ): Double {
        val toNav = byId[to]?.navNode ?: to
        return router.route(from, toNav, RouteConstraints(stepFree))?.lengthM ?: 0.0
    }

    /** The navigation node of a place in a response. */
    fun navNodeOf(sceneNode: String): String? = byId[sceneNode]?.navNode

    private companion object {
        const val QUESTION = "Which floor would suit you?"
        val LEXICON =
            mapOf(
                "drinking water" to listOf("water", "thirst", "drink", "bottle"),
                "washroom" to listOf("washroom", "toilet", "restroom", "loo"),
                "printing" to listOf("print"),
                "computers" to listOf("computer", "pc", "lab"),
                "submit forms" to listOf("form", "certificate", "office", "document"),
                "meet lecturer" to listOf("lecturer", "teacher", "professor"),
                "lecture" to listOf("class", "lecture"),
                "seating" to listOf("sit", "seat", "wait"),
            )
    }
}
