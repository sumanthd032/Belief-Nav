package org.beliefnav.app

import org.beliefnav.app.guidance.ArColors
import org.beliefnav.app.guidance.arScene
import org.beliefnav.app.guidance.nextTurn
import org.beliefnav.app.live.RehearsalServer
import org.beliefnav.ar.PathKind
import org.beliefnav.ar.RouteStyle
import org.beliefnav.contracts.api.Intrinsics
import org.beliefnav.contracts.api.LocalizeMeta
import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.eventlog.DecisionAction
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.eventlog.PrefixInfo
import org.beliefnav.contracts.eventlog.PrefixStep
import org.beliefnav.decision.EngineSession
import org.beliefnav.decision.LiveEngine
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.rotX
import org.beliefnav.frames.rotY
import org.beliefnav.frames.rotZ
import org.beliefnav.frames.viewDirection
import org.beliefnav.frames.viewHeading
import org.beliefnav.map.BundleLoader
import org.beliefnav.net.LocalizeOutcome
import org.beliefnav.routing.Router
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNotNull
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File
import kotlin.math.PI
import kotlin.math.atan2
import kotlin.math.hypot

/** The AR scene built from guidance decisions (UX.md 6, 7). */
class ArSceneTest {
    private val map = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))
    private val colors = ArColors(1, 2, 3)
    private val style = RouteStyle()

    @Test
    fun `the turn arrow stands at the first real bend, with the distance to it`() {
        val y = style.liftM
        val path = listOf(Vec3(0.0, y, 0.0), Vec3(0.0, y, -6.0), Vec3(0.3, y, -9.0), Vec3(4.0, y, -9.0))
        val t = nextTurn(path, style, style.turnArrowM)!!
        // The 6 degree bend at z = -6 counts as straight; the right turn at (0.3, -9) is the arrow.
        assertEquals(0.3, t.at.x, 1e-9)
        assertEquals(style.turnArrowCentreM, t.at.y, 1e-9)
        assertTrue(!t.left)
        assertEquals(9, t.distanceM)
        assertEquals(style.turnArrowCentreM + style.turnArrowM / 2 + style.labelGapM, t.labelAt.y, 1e-9)
        assertNull(nextTurn(path.take(2), style, style.turnArrowM))
    }

    @Test
    fun `robust guidance draws chevrons from the camera along the shared steps`() {
        val session = EngineSession(map)
        val live = LiveEngine(session, "chevrons")
        val cam = Se3(rotY(0.4) * rotZ(PI / 2), Vec3(1.0, 1.5, 2.0))
        live.frame(1_000_000_000L, cam, tracking = true)
        val d =
            DecisionEvent(
                1_000_000_000L,
                DecisionAction.ROBUST_GUIDE,
                GuidanceState.ROBUST_GUIDE,
                prefix = PrefixInfo(listOf(PrefixStep(0.0, 4.0), PrefixStep(90.0, 2.0)), 6.0),
            )
        val s = arScene(d, session, map, null, false, colors, style)!!
        assertEquals(PathKind.CHEVRONS, s.kind)
        assertEquals(Se3.IDENTITY, s.arFromScene)
        assertEquals(3, s.path.size)
        assertEquals(1.5 - style.eyeHeightM + style.liftM, s.path[0].y, 1e-9)
        val h = viewHeading(cam.rotation)
        val first = s.path[1] - s.path[0]
        assertEquals(viewDirection(h).x * 4.0, first.x, 1e-9)
        // Then 90 degrees left for 2 m.
        val second = s.path[2] - s.path[1]
        assertEquals(viewDirection(h + PI / 2).z * 2.0, second.z, 1e-9)
        assertEquals(colors.chevron, s.edge)
        assertNull(
            arScene(
                d.copy(state = GuidanceState.AMBIGUOUS, action = DecisionAction.INITIALIZE),
                session,
                map,
                null,
                false,
                colors,
                style,
            ),
        )
    }

    @Test
    fun `committed guidance draws the world-locked ribbon from the person along the route`() {
        val start = "F5-C-03"
        // Look along the route's first leg, as the app's rehearsal does, and walk it slowly.
        val firstLeg =
            Router(map.nav)
                .route(start, "F4-D-LAB5")!!
                .nodes
                .take(2)
                .map { map.position(it) }
        val heading = atan2(-(firstLeg[1].x - firstLeg[0].x), -(firstLeg[1].z - firstLeg[0].z))
        val server = RehearsalServer(map, start, heading, sleep = {})
        val session = EngineSession(map, destination = "F4-D-LAB5")
        val live = LiveEngine(session, "ribbon")
        val k = Intrinsics(500.0, 500.0, 320.0, 240.0, 640, 480)
        var cam = Se3(rotY(0.7) * rotX(-0.1) * rotZ(PI / 2), Vec3(0.5, 1.2, -0.3))
        val forward = viewDirection(viewHeading(cam.rotation))
        var t = 1_000_000_000_000L
        repeat(10) { q ->
            val id = "r$q"
            live.frame(t, cam, tracking = true, queryFrame = true)
            live.sent(id, Priority.NORMAL, t, cam.toRowMajor().toList())
            val meta = LocalizeMeta(map.mapVersion, "test", id, Priority.NORMAL, t, k, cam.toRowMajor().toList(), listOf(0.0, -1.0, 0.0))
            val answer = server.localize(meta, ByteArray(0)) as LocalizeOutcome.Answer
            repeat(45) { i ->
                t += 33_333_333L
                cam = Se3(cam.rotation, cam.translation + forward * WALK_PER_FRAME_M)
                live.frame(t, cam, tracking = true)
                if (i == 5) live.result(id, 200, answer.rttMs, answer.response)
            }
        }
        val d = live.lastDecision!!
        assertNotNull(d.renderMapFromAr, "state ${d.state}")
        val s = arScene(d, session, map, "F4-D-LAB5", false, colors, style)!!
        assertEquals(PathKind.RIBBON, s.kind)
        assertTrue(s.widthM >= style.widthM && s.widthM <= style.maxWidthM)
        assertTrue(s.opacity > style.minOpacity)
        // The ribbon starts under the person: its first point, carried into ARCore's world, is below the camera.
        val first = s.arFromScene.transformPoint(s.path.first())
        assertTrue(hypot(first.x - cam.translation.x, first.z - cam.translation.z) < 1.5, "first $first camera ${cam.translation}")
        assertEquals(map.floorY.getValue(5) + style.liftM, s.path.first().y, 0.2)
    }

    private companion object {
        // 0.3 m/s at 30 fps: the walk stays on the first leg.
        const val WALK_PER_FRAME_M = 0.01
    }
}
