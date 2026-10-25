package org.beliefnav.decision

import org.beliefnav.contracts.api.BeliefPlace
import org.beliefnav.contracts.belief.BeliefSummary
import org.beliefnav.contracts.belief.IntegrityFlag
import org.beliefnav.contracts.config.NeedFlowConfig

/**
 * The belief as the need service sees it (docs/06 §2.5): the hypotheses'
 * places with their weights summed per place, the lightest left out, the
 * rest renormalised. Empty when the belief is lost or has no place yet, which
 * the service reads as "position not known" (D-0204).
 */
fun needBelief(
    summary: BeliefSummary,
    cfg: NeedFlowConfig = NeedFlowConfig(),
): List<BeliefPlace> {
    if (summary.integrityFlag == IntegrityFlag.LOST) return emptyList()
    val kept =
        summary.hypotheses
            .filter { it.placeNode.isNotEmpty() }
            .groupBy { it.placeNode }
            .map { (place, hs) -> BeliefPlace(place, hs.first().floor, hs.sumOf { it.weight }) }
            .filter { it.weight >= cfg.beliefMinWeight }
            .sortedByDescending { it.weight }
            .take(cfg.beliefMaxPlaces)
    val total = kept.sumOf { it.weight }
    if (total <= 0.0) return emptyList()
    return kept.map { it.copy(weight = it.weight / total) }
}
