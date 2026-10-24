package org.beliefnav.app.guidance

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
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

/** The nearest public place to [pose] on its floor within [maxM], for "Where am I?" (UX.md 9.1). */
fun nearbyPlace(
    map: BuildingMap,
    pose: MapPose,
    maxM: Double,
): String? =
    map.places
        ?.places
        ?.filter { it.floor == pose.floor && it.navNode in map.nodes }
        ?.map { p -> p to map.nodes.getValue(p.navNode).let { kotlin.math.hypot(it.xyz[0] - pose.x, it.xyz[2] - pose.z) } }
        ?.filter { it.second <= maxM }
        ?.minByOrNull { it.second }
        ?.first
        ?.name

/** What the guidance screen follows: the recorded demo walk or the live phone. */
interface GuidanceSource {
    val view: StateFlow<GuidanceView?>
    val pose: StateFlow<MapPose?>

    /** The route ahead when committed, for the steps list. */
    val ahead: StateFlow<RouteAhead?>
    val finished: StateFlow<Boolean>

    /** How the phone is held (glance mode); the demo is always raised. */
    val glance: StateFlow<Glance>

    /** Paused guidance gives no instructions or cues. */
    var paused: Boolean

    /** The camera prompt being carried out, null without one; the demo shows its prompts from [view] alone. */
    val prompt: StateFlow<PromptView?> get() = NO_PROMPT

    /** The person skipped the camera prompt. */
    fun skipPrompt() {}

    /** The person answered the floor question with [floor], or null for "Not sure". */
    fun answerFloor(floor: Int?) {}
}

private val NO_PROMPT: StateFlow<PromptView?> = MutableStateFlow<PromptView?>(null).asStateFlow()

/**
 * The minimap pose: the committed component, else the heaviest one; null
 * before any. The route drawn is the active one while committed.
 */
fun mapPoseOf(
    session: EngineSession,
    map: BuildingMap,
    destination: String?,
): MapPose? {
    val c = session.belief.committed() ?: session.belief.components.maxByOrNull { it.logW } ?: return null
    val v = c.view ?: return null
    val place = v.place
    val active = destination?.let { activeAhead(session, map, it) }
    val route =
        if (active != null) {
            val floors = listOf(v.floor) + active.nodes.map { map.nodes.getValue(it).floor }
            active.points
                .zip(floors)
                .takeWhile { it.second == v.floor }
                .map { it.first.x to it.first.z }
        } else if (destination != null && place != null) {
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
