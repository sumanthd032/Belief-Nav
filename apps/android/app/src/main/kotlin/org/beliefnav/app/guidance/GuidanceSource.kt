package org.beliefnav.app.guidance

import kotlinx.coroutines.flow.StateFlow
import org.beliefnav.decision.EngineSession
import org.beliefnav.map.BuildingMap

/** Where the engine places the person, for the minimap. */
data class MapPose(
    val floor: Int,
    val x: Double,
    val z: Double,
    val heading: Double,
    /** Route points (x, z) on this floor, from the person onward. */
    val route: List<Pair<Double, Double>>,
)

/** What the guidance screen follows: the recorded demo walk or the live phone. */
interface GuidanceSource {
    val view: StateFlow<GuidanceView?>
    val pose: StateFlow<MapPose?>

    /** The route ahead when committed, for the steps list. */
    val ahead: StateFlow<RouteAhead?>
    val finished: StateFlow<Boolean>

    /** Paused guidance gives no instructions or cues. */
    var paused: Boolean
}

/** The minimap pose: the committed component, else the heaviest one; null before any. */
fun mapPoseOf(
    session: EngineSession,
    map: BuildingMap,
    destination: String?,
): MapPose? {
    val c = session.belief.committed() ?: session.belief.components.maxByOrNull { it.logW } ?: return null
    val v = c.view ?: return null
    val place = v.place
    val route =
        if (destination != null && place != null) {
            session.decisions.router
                .route(place, destination)
                ?.nodes
                ?.map { map.nodes.getValue(it) }
                ?.takeWhile { it.floor == v.floor }
                ?.map { it.xyz[0] to it.xyz[2] }
                .orEmpty()
        } else {
            emptyList()
        }
    return MapPose(v.floor, v.eye.x, v.eye.z, v.heading, route)
}
