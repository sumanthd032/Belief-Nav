package org.beliefnav.app.guidance

import org.beliefnav.app.UiConfig
import org.beliefnav.ar.PathKind
import org.beliefnav.ar.RouteScene
import org.beliefnav.ar.RouteStyle
import org.beliefnav.ar.TurnMark
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.map.EdgeKind
import org.beliefnav.decision.EngineSession
import org.beliefnav.frames.Pose4
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.viewDirection
import org.beliefnav.frames.viewHeading
import org.beliefnav.frames.wrapAngle
import org.beliefnav.map.BuildingMap
import org.beliefnav.routing.CommonPrefix
import org.beliefnav.routing.RouteConstraints
import org.beliefnav.routing.Router
import kotlin.math.abs
import kotlin.math.hypot

/** ARGB colours of the AR route (UX.md 7), from the design tokens. */
data class ArColors(
    val ribbon: Int,
    val ribbonEdge: Int,
    val chevron: Int,
)

/**
 * What the AR layer draws for decision [d] (UX.md 6 and 7): while committed,
 * the world-locked ribbon along the route up to the next stairs or lift, under
 * the decision's drawn alignment, with its width and opacity following the
 * committed position error and a turn arrow at the next decision node; under
 * robust guidance, chevrons anchored to the person in ARCore's world along
 * the shared route start; otherwise nothing.
 */
fun arScene(
    d: DecisionEvent,
    session: EngineSession,
    map: BuildingMap,
    destination: String?,
    stepFree: Boolean,
    lowVision: Boolean,
    colors: ArColors,
    style: RouteStyle = RouteStyle(),
    ui: UiConfig = UiConfig(),
): RouteScene? =
    when (d.state) {
        GuidanceState.COMMITTED, GuidanceState.REALIGNING, GuidanceState.VERIFYING -> {
            ribbon(d, session, map, destination, stepFree, lowVision, colors, style, ui)
        }

        GuidanceState.ROBUST_GUIDE -> {
            chevrons(d, session, lowVision, colors, style)
        }

        else -> {
            null
        }
    }

private fun ribbon(
    d: DecisionEvent,
    session: EngineSession,
    map: BuildingMap,
    destination: String?,
    stepFree: Boolean,
    lowVision: Boolean,
    colors: ArColors,
    style: RouteStyle,
    ui: UiConfig,
): RouteScene? {
    val render = d.renderMapFromAr ?: return null
    val belief = session.belief
    val c = belief.committed() ?: return null
    val v = c.view ?: return null
    val dest = d.destination ?: destination ?: return null
    val start = v.place ?: return null
    val route = session.decisions.router.route(start, dest, RouteConstraints(stepFree), v.heading) ?: return null
    val vertical = route.arcs.indexOfFirst { it.edge.kind == EdgeKind.STAIRS || it.edge.kind == EdgeKind.LIFT }
    val nodes = if (vertical < 0) route.nodes else route.nodes.take(vertical + 1)
    val lift = Vec3(0.0, style.liftM, 0.0)
    val path = CommonPrefix().polyline(v.eye, nodes.map { map.position(it) }).map { it + lift }

    // The 95% error ellipse against the commit limit sets width and opacity.
    val pose = belief.lastPose
    val anchor = belief.anchor
    val error = if (pose != null && anchor != null) belief.horizontalErrorM(c, pose, anchor) else 0.0
    val q = (error / belief.cfg.commit.maxEllipseM).coerceIn(0.0, 1.0)
    val base = if (lowVision) style.lowVisionWidthM else style.widthM
    val width = base + (maxOf(style.maxWidthM, base) - base) * q
    var opacity = 1.0 - (1.0 - style.minOpacity) * q
    if (d.state == GuidanceState.REALIGNING) opacity *= style.realignOpacity

    val arrowM = if (lowVision) style.lowVisionTurnArrowM else style.turnArrowM
    return RouteScene(
        Pose4(render.tx, render.ty, render.tz, render.yaw).toSe3().inverse(),
        path,
        PathKind.RIBBON,
        width,
        opacity,
        colors.ribbon,
        colors.ribbonEdge,
        nextTurn(path, style, arrowM, ui),
    )
}

/** The turn arrow at the first bend sharper than "straight", with the walking distance to it. */
internal fun nextTurn(
    path: List<Vec3>,
    style: RouteStyle,
    heightM: Double,
    ui: UiConfig = UiConfig(),
): TurnMark? {
    var along = 0.0
    for (i in 1 until path.size - 1) {
        along += hypot(path[i].x - path[i - 1].x, path[i].z - path[i - 1].z)
        val hIn = Router.heading(path[i - 1], path[i]) ?: continue
        val hOut = Router.heading(path[i], path[i + 1]) ?: continue
        val turn = wrapAngle(hOut - hIn)
        if (Math.toDegrees(abs(turn)) <= ui.straightMaxDeg) continue
        val centre = Vec3(path[i].x, path[i].y - style.liftM + style.turnArrowCentreM, path[i].z)
        return TurnMark(
            at = centre,
            incoming = path[i] - path[i - 1],
            left = turn > 0,
            heightM = heightM,
            distanceM = roundDistance(along, ui),
            labelAt = centre + Vec3(0.0, heightM / 2 + style.labelGapM, 0.0),
        )
    }
    return null
}

/** The shared route start as chevrons from the camera along its egocentric steps, in ARCore's world. */
private fun chevrons(
    d: DecisionEvent,
    session: EngineSession,
    lowVision: Boolean,
    colors: ArColors,
    style: RouteStyle,
): RouteScene? {
    val steps = d.prefix?.steps?.takeIf { it.isNotEmpty() } ?: return null
    val cam = session.belief.lastPose ?: return null
    var p = Vec3(cam.translation.x, cam.translation.y - style.eyeHeightM + style.liftM, cam.translation.z)
    var heading = viewHeading(cam.rotation)
    val path = ArrayList<Vec3>(steps.size + 1).apply { add(p) }
    for (s in steps) {
        heading = wrapAngle(heading + Math.toRadians(s.turnDeg))
        p += viewDirection(heading) * s.distanceM
        path += p
    }
    return RouteScene(
        Se3.IDENTITY,
        path,
        PathKind.CHEVRONS,
        if (lowVision) style.lowVisionWidthM else style.widthM,
        1.0,
        colors.chevron,
        colors.chevron,
    )
}
