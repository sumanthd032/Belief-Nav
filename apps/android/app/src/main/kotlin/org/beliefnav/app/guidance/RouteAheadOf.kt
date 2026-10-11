package org.beliefnav.app.guidance

import org.beliefnav.contracts.map.EdgeKind
import org.beliefnav.decision.EngineSession
import org.beliefnav.map.BuildingMap
import org.beliefnav.routing.CommonPrefix
import org.beliefnav.routing.RouteConstraints

/**
 * The route ahead of the committed position: egocentric steps up to the first
 * staircase or lift, and where that leads. Null when the belief is not
 * committed or no route exists.
 */
fun routeAhead(
    session: EngineSession,
    map: BuildingMap,
    destination: String,
    stepFree: Boolean,
    prefix: CommonPrefix = CommonPrefix(),
): RouteAhead? {
    val view = session.belief.committed()?.view ?: return null
    val start = view.place ?: return null
    val route = session.decisions.router.route(start, destination, RouteConstraints(stepFree), view.heading) ?: return null
    val polyline = prefix.polyline(view.eye, route.nodes.map { map.position(it) })
    val steps = prefix.steps(polyline, view.heading).map { Math.toDegrees(it.turnRad) to it.distanceM }
    val firstVertical = route.arcs.indexOfFirst { it.edge.kind == EdgeKind.STAIRS || it.edge.kind == EdgeKind.LIFT }
    val vertical =
        if (firstVertical < 0) {
            null
        } else {
            val kind = route.arcs[firstVertical].edge.kind
            val run = route.arcs.drop(firstVertical).takeWhile { it.edge.kind == kind }
            val toFloor = map.nodes.getValue(run.last().to).floor
            (if (kind == EdgeKind.LIFT) VerticalKind.LIFT else VerticalKind.STAIRS) to toFloor
        }
    return RouteAhead(steps, vertical, route.lengthM)
}
