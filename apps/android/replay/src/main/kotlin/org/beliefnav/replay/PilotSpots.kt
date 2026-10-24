package org.beliefnav.replay

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import org.beliefnav.contracts.config.TextEvidenceConfig
import org.beliefnav.contracts.map.NavNodeKind
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.wrapAngle
import org.beliefnav.map.BuildingMap
import org.beliefnav.routing.Router
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.hypot

/** How the prompt pilot's start spots are picked (docs/18 §3). */
@Serializable
data class PilotSpotConfig(
    /** Another floor counts as a look-alike when it has a corridor place within this, horizontally. */
    @SerialName("stack_radius_m") val stackRadiusM: Double = 3.0,
    /** At most this many of the heading bins may show a floor-deciding plate, so random turns rarely find one. */
    @SerialName("max_text_bins") val maxTextBins: Int = 2,
    @SerialName("eye_height_m") val eyeHeightM: Double = 1.35,
)

/** A candidate start spot: stacked on look-alike floors, with floor-deciding plates in few directions. */
@Serializable
data class SpotCandidate(
    val node: String,
    val floor: Int,
    val x: Double,
    val z: Double,
    /** Floors with a corridor place within `stack_radius_m`, horizontally. */
    @SerialName("stacked_floors") val stackedFloors: List<Int>,
    /** Map headings (degrees) from which a floor-deciding plate reads at full resolution. */
    @SerialName("text_headings_deg") val textHeadingsDeg: List<Double>,
    /** The heading farthest from every plate direction, to start facing. */
    @SerialName("start_heading_deg") val startHeadingDeg: Double,
    /** The neighbouring node nearest that heading, to say on site which way to face. */
    @SerialName("start_toward") val startToward: String?,
)

/**
 * Candidate start spots for the prompt pilot (S11.9, docs/18 §3): corridor
 * places with a look-alike place on another floor, from which a
 * floor-deciding plate (one whose text is not on every floor) reads at full
 * resolution in at least one and at most `max_text_bins` of the map's heading
 * bins. Visibility is the phone's own `BuildingMap.visibleAnchors`. Fewest
 * plate directions first.
 */
fun pilotSpots(
    map: BuildingMap,
    cfg: PilotSpotConfig = PilotSpotConfig(),
    text: TextEvidenceConfig = TextEvidenceConfig(),
): List<SpotCandidate> {
    val halfFov = Math.toRadians(text.cameraHalfFovDeg)
    val maxFacing = Math.toRadians(text.maxFacingDeg)
    val bins = map.headingBins
    val deciding =
        map.anchorsByText.values
            .filter { set -> !set.map { it.floor }.toSet().containsAll(map.floors) }
            .flatten()
            .map { it.id }
            .toSet()
    val places = map.nav.nodes.filter { it.kind == NavNodeKind.CORRIDOR || it.kind == NavNodeKind.JUNCTION }
    val out = ArrayList<SpotCandidate>()
    for (n in places) {
        val eye = Vec3(n.xyz[0], map.floorY.getValue(n.floor) + cfg.eyeHeightM, n.xyz[2])
        val stacked =
            map.floors.filter { f ->
                f != n.floor &&
                    map.nearestPlace(eye, f)?.let { hypot(it.xyz[0] - eye.x, it.xyz[2] - eye.z) <= cfg.stackRadiusM } == true
            }
        if (stacked.isEmpty()) continue
        val headings = (0 until bins).map { 2 * PI * it / bins }
        val withText =
            headings.filter { h ->
                map.visibleAnchors(eye, h, n.floor, 1.0, halfFov, maxFacing).any { it.id in deciding }
            }
        if (withText.isEmpty() || withText.size > cfg.maxTextBins) continue
        val start = headings.filter { it !in withText }.maxBy { h -> withText.minOf { abs(wrapAngle(h - it)) } }
        val toward =
            map.nav.edges
                .mapNotNull { e ->
                    if (e.u == n.id) {
                        e.v
                    } else if (e.v == n.id) {
                        e.u
                    } else {
                        null
                    }
                }.filter { map.nodes.getValue(it).floor == n.floor }
                .minByOrNull { m -> Router.heading(map.position(n), map.position(m))?.let { abs(wrapAngle(it - start)) } ?: PI }
        out +=
            SpotCandidate(
                n.id,
                n.floor,
                n.xyz[0],
                n.xyz[2],
                stacked,
                withText.map { Math.toDegrees(wrapAngle(it)) },
                Math.toDegrees(wrapAngle(start)),
                toward,
            )
    }
    return out.sortedWith(compareBy({ it.textHeadingsDeg.size }, { -it.stackedFloors.size }, { it.node }))
}
