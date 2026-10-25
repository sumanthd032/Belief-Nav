package org.beliefnav.app.need

import org.beliefnav.contracts.api.ConformalInfo
import org.beliefnav.contracts.api.NeedCandidate
import org.beliefnav.contracts.api.NeedPlan
import org.beliefnav.contracts.api.NeedRequest
import org.beliefnav.contracts.api.NeedResponse
import org.beliefnav.contracts.api.NeedStatus
import org.beliefnav.contracts.map.PublicPlace
import org.beliefnav.contracts.map.SceneGraph
import org.beliefnav.contracts.map.SceneKind
import org.beliefnav.routing.RouteConstraints
import org.beliefnav.routing.Router

/** Fixed numbers of the stand-in service. */
data class FakeNeedConfig(
    val semanticScore: Double = 0.85,
    val availability: Double = 0.9,
    val maxCandidates: Int = 3,
    /** Above this many matching places the stand-in asks which floor suits. */
    val maxBeforeQuestion: Int = 6,
    val alpha: Double = 0.1,
    val helpDesk: String = "F5-R-OFFICE",
)

/** A place the stand-in can offer: its scene node, name, floor, nav node and what it offers. */
data class StandInPlace(
    val id: String,
    val label: String,
    val floor: Int,
    val navNode: String,
    val affordances: Set<String>,
)

/**
 * A stand-in for `POST /v1/need` that runs on the phone: on the demo bundle
 * (S4.3), and on the installed map during the home rehearsal, where the phone
 * cannot reach the server (S12.6). A small keyword lexicon matches the need
 * to place affordances, and the answer has the server's exact shape
 * (docs/06 §2.5), including an empty belief meaning "position not known"
 * (D-0204), so the screens run unchanged against the real service.
 */
class FakeNeedService(
    places: List<StandInPlace>,
    private val router: Router,
    private val helpDesk: String,
    private val cfg: FakeNeedConfig = FakeNeedConfig(),
) {
    private val all = places
    private val places = places.filter { it.affordances.isNotEmpty() || it.id == helpDesk }
    private val byId = all.associateBy { it.id }

    /** What the places of this building offer, so Home shows only quick needs that can be met. */
    val affordances: Set<String> = places.flatMap { it.affordances }.toSet()

    fun need(req: NeedRequest): NeedResponse {
        val words =
            req.text
                .lowercase()
                .split(Regex("[^a-z0-9]+"))
                .filter { it.isNotEmpty() }
        // Each word counts for the need with its longest matching cue, so "lecturer" asks for a
        // lecturer and not for a lecture room.
        val wanted =
            words
                .mapNotNull { w ->
                    LEXICON.entries
                        .flatMap { (need, cues) -> cues.filter { w.startsWith(it) }.map { need to it.length } }
                        .maxByOrNull { it.second }
                        ?.first
                }.toSet()
        val stepFree = req.constraints.stepFree || req.constraints.avoidStairs
        val starts = req.belief.map { (byId[it.placeNode]?.navNode ?: it.placeNode) to it.weight }
        // Places already tried are left out, as the server does (D-0205).
        var matches = places.filter { p -> p.id !in req.tried && p.affordances.any { it in wanted } }
        // A need that names a place or a person ("Dr. Guruprasad") finds it by name.
        if (matches.isEmpty()) {
            val named = words.filter { it.length >= NAME_WORD_MIN && it !in STOP_WORDS }.toSet()
            matches =
                all.filter { p ->
                    p.id !in req.tried &&
                        p.label
                            .lowercase()
                            .split(Regex("[^a-z0-9]+"))
                            .any { it in named }
                }
        }
        if (matches.isEmpty()) {
            return NeedResponse(
                req.requestId,
                NeedStatus.EMPTY,
                plan = NeedPlan(emptyList(), distance(starts, helpDesk, stepFree), helpDesk),
            )
        }
        val floors = matches.map { it.floor }.distinct().sorted()
        val answer = req.clarificationAnswer
        if (matches.size > cfg.maxBeforeQuestion && answer == null && floors.size > 1) {
            return NeedResponse(req.requestId, NeedStatus.CLARIFY, clarifyingQuestion = QUESTION, options = floors.map { "Floor $it" })
        }
        if (answer != null) {
            val floor = answer.removePrefix("Floor ").toIntOrNull()
            if (floor != null) matches = matches.filter { it.floor == floor }
        }
        val p = cfg.semanticScore * cfg.availability
        val chosen =
            matches
                .map { it to distance(starts, it.id, stepFree) }
                .sortedBy { it.second }
                .take(cfg.maxCandidates)
        val candidates =
            chosen.map { (n, d) ->
                NeedCandidate(n.id, n.label, n.floor, cfg.semanticScore, cfg.availability, p, "${n.label}, floor ${n.floor}", d)
            }
        val order = chosen.map { it.first.id }
        return NeedResponse(
            req.requestId,
            NeedStatus.OK,
            candidates = candidates,
            conformal = ConformalInfo(cfg.alpha, 1.0 - p, order, "demo"),
            plan = NeedPlan(order, expectedWalk(starts, order, p, stepFree), helpDesk),
        )
    }

    /** Expected walking of the plan: each leg is walked only if the places before failed. */
    private fun expectedWalk(
        starts: List<Pair<String, Double>>,
        order: List<String>,
        p: Double,
        stepFree: Boolean,
    ): Double {
        var reach = 1.0
        var total = 0.0
        var here: String? = null
        for (id in order) {
            total += reach * (here?.let { distance(listOf(it to 1.0), id, stepFree) } ?: distance(starts, id, stepFree))
            reach *= 1.0 - p
            here = byId.getValue(id).navNode
        }
        return total
    }

    /** Belief-averaged walking to a place; 0 when the position is not known. */
    private fun distance(
        starts: List<Pair<String, Double>>,
        to: String,
        stepFree: Boolean,
    ): Double {
        val total = starts.sumOf { it.second }
        if (total <= 0.0) return 0.0
        val toNav = byId[to]?.navNode ?: to
        return starts.sumOf { (from, w) -> w * (router.route(from, toNav, RouteConstraints(stepFree))?.lengthM ?: 0.0) } / total
    }

    /** The navigation node of a place in a response. */
    fun navNodeOf(sceneNode: String): String? = byId[sceneNode]?.navNode

    companion object {
        private const val QUESTION = "Which floor would suit you?"
        private const val NAME_WORD_MIN = 4
        private val STOP_WORDS = setOf("need", "want", "where", "find", "meet", "with", "room", "please", "floor", "near")
        private val LEXICON =
            mapOf(
                "drinking water" to listOf("water", "thirst", "drink", "bottle"),
                "washroom" to listOf("washroom", "toilet", "restroom", "loo"),
                "printing" to listOf("print"),
                "computers" to listOf("computer", "pc", "lab"),
                "submit forms" to listOf("form", "certificate", "office", "document", "fee", "admission", "submit"),
                "meet lecturer" to listOf("lecturer", "teacher", "professor", "faculty", "hod"),
                "lecture" to listOf("class", "lecture"),
                "seating" to listOf("sit", "seat", "wait", "bench", "study"),
            )

        /**
         * What a place of the installed map offers, guessed from its name: the
         * bundle carries no affordances, and the rehearsal only needs some
         * plausible matches to exercise the screens.
         */
        private val NAME_HINTS =
            mapOf(
                "drinking water" to listOf("water"),
                "washroom" to listOf("rest room", "restroom", "toilet"),
                "computers" to listOf("lab"),
                "submit forms" to listOf("office"),
                "meet lecturer" to listOf("dr. ", "prof. ", "faculty", "(s-", "head of the department"),
                "lecture" to listOf("class room", "cr ", "cr-", "tutorial", "seminar"),
                "seating" to listOf("bench", "sitting"),
            )

        /** The stand-in on the demo bundle's scene graph. */
        fun ofScene(
            scene: SceneGraph,
            router: Router,
            cfg: FakeNeedConfig = FakeNeedConfig(),
        ): FakeNeedService {
            val places =
                scene.nodes
                    .filter { it.kind == SceneKind.ROOM || it.kind == SceneKind.POI }
                    .map { StandInPlace(it.id, it.label, it.floor, it.navNode, it.affordances.toSet()) }
            return FakeNeedService(places, router, cfg.helpDesk, cfg)
        }

        /** The stand-in on an installed map's public places; an office stands in for the help desk. */
        fun ofPlaces(
            public: List<PublicPlace>,
            router: Router,
            cfg: FakeNeedConfig = FakeNeedConfig(),
        ): FakeNeedService? {
            val places =
                public.map { p ->
                    val name = p.name.lowercase()
                    val offers = NAME_HINTS.filter { (_, hints) -> hints.any { it in name } }.keys
                    StandInPlace(p.sceneNode, p.name, p.floor, p.navNode, offers)
                }
            val desk = places.firstOrNull { "submit forms" in it.affordances } ?: places.firstOrNull() ?: return null
            return FakeNeedService(places, router, desk.id, cfg)
        }
    }
}
