package org.beliefnav.routing

import org.beliefnav.contracts.config.RoutingConfig
import org.beliefnav.contracts.map.PublicPlace
import org.beliefnav.map.TextMatch

/**
 * Named-destination search over the bundle's public places (offline, on the
 * phone). A query matches a place's name or an alias: exactly, by containment
 * of its words, or by edit similarity.
 */
class PlaceSearch(
    private val places: List<PublicPlace>,
    private val cfg: RoutingConfig = RoutingConfig(),
) {
    data class Hit(
        val place: PublicPlace,
        val score: Double,
    )

    fun search(
        query: String,
        limit: Int = DEFAULT_LIMIT,
    ): List<Hit> {
        val q = TextMatch.canonical(query)
        if (q.isEmpty()) return emptyList()
        val words = query.split(' ', '-', '.').map { TextMatch.canonical(it) }.filter { it.isNotEmpty() }
        return places
            .map { p -> Hit(p, (listOf(p.name) + p.aliases).maxOf { score(q, words, it) }) }
            .filter { it.score >= cfg.nameMinSimilarity }
            .sortedWith(compareByDescending<Hit> { it.score }.thenBy { it.place.sceneNode })
            .take(limit)
    }

    private fun score(
        q: String,
        words: List<String>,
        name: String,
    ): Double {
        val n = TextMatch.canonical(name)
        if (n == q) return 1.0
        val nameWords = name.split(' ', '-', '.').map { TextMatch.canonical(it) }.filter { it.isNotEmpty() }
        val contained = words.isNotEmpty() && words.all { w -> nameWords.any { it == w } }
        return maxOf(if (contained) CONTAINED_SCORE else 0.0, TextMatch.similarity(q, n))
    }

    private companion object {
        const val DEFAULT_LIMIT = 10

        // All query words appear in the name: ranks just below an exact match.
        const val CONTAINED_SCORE = 0.9
    }
}
