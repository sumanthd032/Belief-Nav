package org.beliefnav.active

import org.beliefnav.belief.CameraView
import org.beliefnav.contracts.config.ActiveConfig
import org.beliefnav.contracts.config.TextEvidenceConfig
import org.beliefnav.contracts.map.TextKind
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.headingBin
import org.beliefnav.frames.viewDirection
import org.beliefnav.frames.wrapAngle
import org.beliefnav.map.BuildingMap
import org.beliefnav.map.TextMatch
import org.beliefnav.routing.Step
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.ln

/** How turning the phone costs effort for this user (docs/07 §4.4, S2.5). */
enum class Effort { WALKING, WHEELCHAIR }

/** One belief component as the prompt selector sees it. */
data class WeightedView(
    val weight: Double,
    val view: CameraView,
)

/** A chosen camera prompt: turn by [yawOffsetRad] (positive is left). */
data class Prompt(
    val yawOffsetRad: Double,
    val igBits: Double,
    val costS: Double,
    val label: String?,
)

/**
 * Active disambiguation (docs/07 §4): which way to point the camera so that
 * the next fix removes the most uncertainty per second of effort.
 */
class ActiveSelector(
    private val map: BuildingMap,
    private val cfg: ActiveConfig = ActiveConfig(),
    private val text: TextEvidenceConfig = TextEvidenceConfig(),
) {
    private val halfFov = Math.toRadians(text.cameraHalfFovDeg)
    private val maxFacing = Math.toRadians(text.maxFacingDeg)

    /** What a component would see: localizability, descriptor and legible text. */
    private data class Predicted(
        val loc: Double,
        val descriptor: DoubleArray?,
        val texts: Set<String>,
        val kinds: Set<TextKind>,
    )

    private fun predict(
        eye: Vec3,
        heading: Double,
        floor: Int,
        defaultLoc: Double,
        rangeScale: Double = 1.0,
    ): Predicted {
        val place = map.nearestPlace(eye, floor)
        val bin = headingBin(heading, map.headingBins)
        val sig = place?.let { map.signature(it.id, bin) }
        val visible = map.visibleAnchors(eye, heading, floor, rangeScale, halfFov, maxFacing)
        return Predicted(
            sig?.localizability ?: defaultLoc,
            place?.let { map.descriptor(it.id, bin) },
            visible.map { TextMatch.canonical(it.textNorm) }.toSet(),
            visible.map { it.kind }.toSet(),
        )
    }

    private fun distance(
        a: Predicted,
        b: Predicted,
    ): Double {
        val g =
            if (a.descriptor != null && b.descriptor != null) {
                a.descriptor.indices.sumOf { (a.descriptor[it] - b.descriptor[it]).let { d -> d * d } }
            } else {
                0.0
            }
        val sym = (a.texts - b.texts).size + (b.texts - a.texts).size
        return g + cfg.kappaGamma * sym
    }

    /** Expected information gain (bits) of a query from views [views] (one per component). */
    private fun infoGain(
        weights: DoubleArray,
        views: List<Predicted>,
    ): Double {
        val n = weights.size
        if (n < 2) return 0.0
        // P(o = k | j) = L_j kappa_jk, P(o = none | j) = 1 - L_j.
        val p = Array(n) { DoubleArray(n + 1) }
        for (j in 0 until n) {
            val logits = DoubleArray(n) { k -> -cfg.kappaBeta * distance(views[j], views[k]) }
            val m = logits.max()
            val e = DoubleArray(n) { exp(logits[it] - m) }
            val s = e.sum()
            for (k in 0 until n) p[j][k] = views[j].loc * e[k] / s
            p[j][n] = 1.0 - views[j].loc
        }
        var expected = 0.0
        for (o in 0..n) {
            val joint = DoubleArray(n) { weights[it] * p[it][o] }
            val po = joint.sum()
            if (po <= 0.0) continue
            expected += po * entropy(DoubleArray(n) { joint[it] / po })
        }
        return (entropy(weights) - expected).coerceAtLeast(0.0)
    }

    /**
     * Expected information gain of a query after turning the camera by
     * [offsetRad]; [rangeScale] shrinks text legibility (a routine VGA frame
     * reads text at about a third of the high-resolution range).
     */
    fun infoGain(
        hyps: List<WeightedView>,
        offsetRad: Double,
        defaultLoc: Double,
        rangeScale: Double = 1.0,
    ): Double {
        val w = normalized(hyps)
        val views = hyps.map { h -> predict(h.view.eye, wrapAngle(h.view.heading + offsetRad), h.view.floor, defaultLoc, rangeScale) }
        return infoGain(w, views)
    }

    fun cost(
        offsetRad: Double,
        effort: Effort,
    ): Double {
        val speed = if (effort == Effort.WHEELCHAIR) cfg.wheelchairRotationSpeedDegS else cfg.rotationSpeedDegS
        return Math.toDegrees(abs(offsetRad)) / speed
    }

    /**
     * The action maximising IG / (cost + c0) (docs/07 §4.4), or null when its
     * information gain is below the minimum (the caller then keeps the user
     * walking the common prefix).
     */
    fun best(
        hyps: List<WeightedView>,
        effort: Effort = Effort.WALKING,
        defaultLoc: Double,
    ): Prompt? {
        if (hyps.size < 2) return null
        var best: Prompt? = null
        var bestScore = Double.NEGATIVE_INFINITY
        for (deg in cfg.yawActionsDeg) {
            val a = Math.toRadians(deg)
            val ig = infoGain(hyps, a, defaultLoc)
            val c = cost(a, effort)
            val score = ig / (c + cfg.baseCostS)
            if (score > bestScore) {
                bestScore = score
                best = Prompt(a, ig, c, label(hyps, a, defaultLoc))
            }
        }
        return best?.takeIf { it.igBits >= cfg.minInfoGainBits }
    }

    /** The prompt to turn by [offsetRad], whatever its gain: the random condition of the prompt pilot (docs/09 §3.4). */
    fun promptAt(
        hyps: List<WeightedView>,
        offsetRad: Double,
        effort: Effort,
        defaultLoc: Double,
    ): Prompt = Prompt(offsetRad, infoGain(hyps, offsetRad, defaultLoc), cost(offsetRad, effort), label(hyps, offsetRad, defaultLoc))

    /** What to tell the user to point at, from the heaviest hypothesis' view. */
    private fun label(
        hyps: List<WeightedView>,
        offsetRad: Double,
        defaultLoc: Double,
    ): String? {
        val h = hyps.maxBy { it.weight }
        val kinds = predict(h.view.eye, wrapAngle(h.view.heading + offsetRad), h.view.floor, defaultLoc).kinds
        return when {
            TextKind.ROOM_CODE in kinds -> "the room number"
            TextKind.NAME in kinds -> "the name sign"
            TextKind.GENERIC in kinds -> "the sign"
            else -> null
        }
    }

    /**
     * Expected bits collected while walking [steps] (docs/07 §7.1): each
     * hypothesis walks the same egocentric steps from its own camera, and a
     * query is assumed every `prefix_sample_m`.
     */
    fun prefixInformation(
        hyps: List<WeightedView>,
        steps: List<Step>,
        defaultLoc: Double,
    ): Double {
        val w = normalized(hyps)
        val pos = hyps.map { it.view.eye }.toMutableList()
        val heading = hyps.map { it.view.heading }.toMutableList()
        var bits = 0.0
        for (s in steps) {
            for (j in hyps.indices) heading[j] = wrapAngle(heading[j] + s.turnRad)
            var walked = 0.0
            while (walked + cfg.prefixSampleM <= s.distanceM + EPS) {
                walked += cfg.prefixSampleM
                for (j in hyps.indices) pos[j] = pos[j] + viewDirection(heading[j]) * cfg.prefixSampleM
                val views = hyps.indices.map { j -> predict(pos[j], heading[j], hyps[j].view.floor, defaultLoc) }
                bits += infoGain(w, views)
            }
        }
        return bits
    }

    /** Among usable prefixes, the one with the most expected bits per metre. */
    fun choosePrefix(
        hyps: List<WeightedView>,
        candidates: List<List<Step>>,
        defaultLoc: Double,
    ): Pair<List<Step>, Double>? =
        candidates
            .map { it to prefixInformation(hyps, it, defaultLoc) / it.sumOf { s -> s.distanceM } }
            .maxByOrNull { it.second }

    private fun normalized(hyps: List<WeightedView>): DoubleArray {
        val s = hyps.sumOf { it.weight }
        return DoubleArray(hyps.size) { hyps[it].weight / s }
    }

    companion object {
        private const val EPS = 1e-9

        fun entropy(w: DoubleArray): Double = w.sumOf { if (it > 0.0) -it * ln(it) / ln(2.0) else 0.0 }
    }
}
