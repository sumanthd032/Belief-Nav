package org.beliefnav.replay

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import org.beliefnav.belief.BeliefEngine
import org.beliefnav.contracts.config.BeliefConfig
import org.beliefnav.contracts.eventlog.ArPose
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.GroundTruth
import org.beliefnav.contracts.eventlog.OcrResult
import org.beliefnav.frames.Se3
import org.beliefnav.frames.viewHeading
import org.beliefnav.map.BuildingMap
import kotlin.math.abs

/** How OCR attempts are joined with the truth for the fit (D-0153). */
@Serializable
data class OcrFitConfig(
    /** A truth pose counts for an attempt this close in time, as the integrity report's. */
    @SerialName("truth_max_age_s") val truthMaxAgeS: Double = 2.0,
)

/** One string an attempt read: the plates it matches (null: none close enough) and whether one is in view. */
@Serializable
data class OcrReadCheck(
    val text: String,
    val matches: List<String>?,
    @SerialName("matched_visible") val matchedVisible: Boolean,
    /** The plate texts (the map's canonical keys) of the matches. */
    val keys: List<String> = emptyList(),
)

/** One OCR attempt seen from its truth pose. */
@Serializable
data class OcrCheck(
    @SerialName("t_ns") val tNs: Long,
    @SerialName("high_res") val highRes: Boolean,
    val floor: Int,
    /** Plates readable from the truth pose, by the phone's own visibility test. */
    val visible: List<String>,
    /** Their plate texts (canonical keys), the unit of the fit. */
    @SerialName("visible_keys") val visibleKeys: List<String>,
    /** How many plate texts the map has, the other unit's total. */
    @SerialName("map_keys") val mapKeys: Int,
    val reads: List<OcrReadCheck>,
)

/**
 * The phone's OCR attempts of an event log that carries `ground_truth` with
 * `T_M_A`, each seen from its truth pose (S10.1, D-0153): which plates were
 * readable there (`BuildingMap.visibleAnchors`, the range scaled as the
 * engine scales it) and which plates each read string matches (the engine's
 * own `bestMatches`). Attempts without a pose or a truth close enough are
 * left out. The fit of `ocr_eps_read` and `ocr_eps_mis` counts these.
 */
fun ocrChecks(
    map: BuildingMap,
    events: List<Event>,
    belief: BeliefConfig = BeliefConfig(),
    cfg: OcrFitConfig = OcrFitConfig(),
): List<OcrCheck> {
    val engine = BeliefEngine(map, belief)
    val keyOf = map.anchorsByText.flatMap { (k, anchors) -> anchors.map { it.id to k } }.toMap()
    val poses = events.filterIsInstance<ArPose>()
    val truths = events.filterIsInstance<GroundTruth>().filter { it.mapFromAr != null }
    val poseTol = (belief.filter.poseMatchToleranceMs * 1e6).toLong()
    val truthTol = (cfg.truthMaxAgeS * 1e9).toLong()
    val halfFov = Math.toRadians(belief.text.cameraHalfFovDeg)
    val maxFacing = Math.toRadians(belief.text.maxFacingDeg)
    val out = ArrayList<OcrCheck>()
    for (e in events.filterIsInstance<OcrResult>()) {
        val pose = poses.minByOrNull { abs(it.tNs - e.frameTNs) }?.takeIf { abs(it.tNs - e.frameTNs) <= poseTol } ?: continue
        val truth = truths.minByOrNull { abs(it.tNs - e.frameTNs) }?.takeIf { abs(it.tNs - e.frameTNs) <= truthTol } ?: continue
        val cam = Se3.fromRowMajor(truth.mapFromAr!!.toDoubleArray()) * Se3.fromRowMajor(pose.arFromCamGl.toDoubleArray())
        val eye = cam.translation
        val floor = map.floorOfCamera(eye.y)
        val scale = if (e.highRes) 1.0 else belief.text.routineRangeScale
        val visible =
            map
                .visibleAnchors(eye, viewHeading(cam.rotation), floor, scale, halfFov, maxFacing)
                .map { it.id }
                .toSet()
        val reads =
            e.strings.map { s ->
                val m = engine.bestMatches(s.text)
                val keys = m?.mapNotNull { keyOf[it] }?.toSortedSet()?.toList() ?: emptyList()
                OcrReadCheck(s.text, m?.sorted(), m != null && m.any { it in visible }, keys)
            }
        val visibleKeys = visible.mapNotNull { keyOf[it] }.toSortedSet().toList()
        out += OcrCheck(e.tNs, e.highRes, floor, visible.sorted(), visibleKeys, map.anchorsByText.size, reads)
    }
    return out
}
