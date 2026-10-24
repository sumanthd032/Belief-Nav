package org.beliefnav.app.guidance

import org.beliefnav.contracts.map.EdgeKind
import org.beliefnav.decision.EngineSession
import org.beliefnav.frames.Vec3
import org.beliefnav.map.BuildingMap
import org.beliefnav.routing.ActiveRoute
import org.beliefnav.routing.CommonPrefix

/**
 * The rest of the decision layer's active route from the committed position
 * (docs/07 §7.3), or null when not committed or no route is active for
 * [destination]. Every view of the route (steps, ribbon, minimap) reads this
 * one, so they agree and none of them re-plans.
 */
fun activeAhead(
    session: EngineSession,
    map: BuildingMap,
    destination: String,
): ActiveRoute.Ahead? {
    val view = session.belief.committed()?.view ?: return null
    val active = session.decisions.activeRoute?.takeIf { it.destination == destination } ?: return null
    return active.ahead(Vec3(view.eye.x, map.floorY.getValue(view.floor), view.eye.z))
}

/**
 * The route ahead of the committed position: egocentric steps up to the first
 * staircase or lift, and where that leads. Null when the belief is not
 * committed or no route is active.
 */
fun routeAhead(
    session: EngineSession,
    map: BuildingMap,
    destination: String,
    prefix: CommonPrefix = CommonPrefix(),
): RouteAhead? {
    val view = session.belief.committed()?.view ?: return null
    val ahead = activeAhead(session, map, destination) ?: return null
    val steps = prefix.steps(ahead.points, view.heading).map { Math.toDegrees(it.turnRad) to it.distanceM }
    val firstVertical = ahead.arcs.indexOfFirst { it.edge.kind == EdgeKind.STAIRS || it.edge.kind == EdgeKind.LIFT }
    val vertical =
        if (firstVertical < 0) {
            null
        } else {
            val kind = ahead.arcs[firstVertical].edge.kind
            val run = ahead.arcs.drop(firstVertical).takeWhile { it.edge.kind == kind }
            val toFloor = map.nodes.getValue(run.last().to).floor
            (if (kind == EdgeKind.LIFT) VerticalKind.LIFT else VerticalKind.STAIRS) to toFloor
        }
    return RouteAhead(steps, vertical, ahead.remainingM)
}
