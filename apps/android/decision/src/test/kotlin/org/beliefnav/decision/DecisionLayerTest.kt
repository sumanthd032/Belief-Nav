package org.beliefnav.decision

import org.beliefnav.belief.BeliefEngine
import org.beliefnav.contracts.api.EmptyReason
import org.beliefnav.contracts.api.LocalizeHypothesis
import org.beliefnav.contracts.api.LocalizeLatency
import org.beliefnav.contracts.api.LocalizeResponse
import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.config.DecisionConfig
import org.beliefnav.contracts.config.PromptPolicy
import org.beliefnav.contracts.eventlog.ArPose
import org.beliefnav.contracts.eventlog.DecisionAction
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.eventlog.LocalizeResult
import org.beliefnav.contracts.eventlog.LocalizeSent
import org.beliefnav.contracts.eventlog.MotionEvent
import org.beliefnav.contracts.eventlog.MotionKind
import org.beliefnav.contracts.eventlog.SessionMode
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.contracts.eventlog.TrackingChange
import org.beliefnav.contracts.eventlog.TrackingState
import org.beliefnav.contracts.eventlog.UserAction
import org.beliefnav.contracts.eventlog.UserActionKind
import org.beliefnav.contracts.map.EdgeKind
import org.beliefnav.contracts.map.NavNodeKind
import org.beliefnav.frames.Pose4
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.cvFromGl
import org.beliefnav.frames.rotX
import org.beliefnav.frames.rotY
import org.beliefnav.frames.rotZ
import org.beliefnav.map.BuildingMap
import org.beliefnav.map.BundleLoader
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNotNull
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File
import kotlin.math.PI
import kotlin.math.abs

class DecisionLayerTest {
    private val map = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))

    /** Drives a belief engine with scripted poses and fixes on the PJ building, floor 5. */
    private inner class Script(
        prompts: Boolean = true,
        cfg: DecisionConfig = DecisionConfig(),
        sessionId: String = "test",
        val m: BuildingMap = map,
    ) {
        val truth = Pose4(3.0, 18.0, 0.0, PI / 2)
        val engine = BeliefEngine(m)
        val decision = DecisionLayer(engine, cfg, prompts = prompts)
        var t = 1_000_000_000_000L
        var x = 12.0
        var heading = -PI / 2
        private var req = 0

        init {
            feed(SessionStart(t, "1.1.0", sessionId, SessionMode.SIMULATION, "test", "0", m.mapVersion))
        }

        fun feed(e: org.beliefnav.contracts.eventlog.Event) {
            engine.onEvent(e)
            decision.onEvent(e)
        }

        fun camMap(): Se3 = Se3(rotY(heading) * rotX(-0.17) * rotZ(PI / 2), Vec3(x, 19.4, 0.0))

        fun camAr(): Se3 = truth.toSe3().inverse() * camMap()

        fun step() {
            t += 200_000_000L
            feed(ArPose(t, camAr().toRowMajor().toList(), TrackingState.TRACKING))
        }

        fun hyp(
            dyFloors: Int,
            p: Double,
        ): LocalizeHypothesis {
            val cam = camMap()
            val shifted = Se3(cam.rotation, cam.translation + Vec3(0.0, dyFloors * 3.6, 0.0))
            val cov = DoubleArray(36).also { c -> for (i in 0..2) c[i * 7] = 0.01 }.also { c -> for (i in 3..5) c[i * 7] = 4e-4 }
            val floor = 5 + dyFloors
            return LocalizeHypothesis(
                cvFromGl(shifted).toRowMajor().toList(),
                cov.toList(),
                floor,
                m.nearestPlace(shifted.translation, floor)!!.id,
                150,
                0.5,
                0.8,
                0.0,
                1.5,
                p,
            )
        }

        fun fix(
            vararg hyps: LocalizeHypothesis,
            status: Int = 200,
        ) {
            val id = "r${req++}"
            feed(LocalizeSent(t, id, Priority.NORMAL, t, camAr().toRowMajor().toList()))
            t += 300_000_000L
            val sorted = hyps.sortedByDescending { it.pCorrect }
            val response =
                if (status == 200) {
                    LocalizeResponse(
                        id,
                        m.mapVersion,
                        LocalizeLatency(1.0, 1.0, 1.0, 3.0),
                        sorted,
                        if (sorted.isEmpty()) EmptyReason.LOW_TEXTURE else null,
                    )
                } else {
                    null
                }
            feed(LocalizeResult(t, id, status, 300.0, response))
        }

        fun commitOnFloor5() {
            step()
            repeat(25) {
                fix(hyp(0, 0.75))
                step()
            }
        }
    }

    @Test
    fun `an empty belief asks the user to look around`() {
        val s = Script()
        s.step()
        val d = s.decision.decide(s.t)
        assertEquals(DecisionAction.INITIALIZE, d.action)
        assertEquals(GuidanceState.LOCATING, d.state)
    }

    @Test
    fun `an ambiguous belief gets a camera prompt`() {
        val s = Script()
        s.decision.destination = "F5-D-CR508"
        // At x = 33 facing east, the floor-deciding plate of CR 504 is 45 degrees to the left.
        s.x = 33.0
        s.step()
        s.fix(s.hyp(0, 0.5), s.hyp(1, 0.5))
        val d = s.decision.decide(s.t)
        assertEquals(DecisionAction.DISAMBIGUATE, d.action)
        assertEquals(GuidanceState.PROMPTING, d.state)
        assertEquals(45.0, d.prompt!!.yawOffsetDeg, 1e-9)
        // The cooldown stops an immediate second prompt.
        assertTrue(s.decision.decide(s.t + 1).action != DecisionAction.DISAMBIGUATE)
    }

    @Test
    fun `the random condition prompts at the same moment in a drawn direction, and none never prompts`() {
        fun first(
            policy: PromptPolicy,
            session: String = "pilot-1",
        ): org.beliefnav.contracts.eventlog.DecisionEvent {
            val s = Script(cfg = DecisionConfig(promptPolicy = policy), sessionId = session)
            s.decision.destination = "F5-D-CR508"
            s.x = 33.0
            s.step()
            s.fix(s.hyp(0, 0.5), s.hyp(1, 0.5))
            return s.decision.decide(s.t)
        }
        val actions =
            org.beliefnav.contracts.config
                .ActiveConfig()
                .yawActionsDeg
        val draws =
            (1..12).map { i ->
                val d = first(PromptPolicy.RANDOM, "pilot-$i")
                assertEquals(DecisionAction.DISAMBIGUATE, d.action)
                d.prompt!!.yawOffsetDeg
            }
        assertTrue(draws.all { it in actions }, "draws $draws")
        assertTrue(draws.toSet().size >= 3, "draws $draws")
        // The same session replays to the same direction.
        assertEquals(first(PromptPolicy.RANDOM).prompt, first(PromptPolicy.RANDOM).prompt)
        assertTrue(first(PromptPolicy.NONE).action != DecisionAction.DISAMBIGUATE)
        assertEquals(45.0, first(PromptPolicy.INFO_GAIN).prompt!!.yawOffsetDeg, 1e-9)
    }

    @Test
    fun `one prompt at a time, and the cooldown runs from when it closes`() {
        val s = Script()
        s.decision.destination = "F5-D-CR508"
        s.x = 33.0
        s.step()
        s.fix(s.hyp(0, 0.5), s.hyp(1, 0.5))
        val t = s.t
        val sec = 1_000_000_000L
        assertEquals(DecisionAction.DISAMBIGUATE, s.decision.decide(t).action)
        // Still open after the cooldown: the person is turning.
        assertTrue(s.decision.decide(t + 5 * sec).action != DecisionAction.DISAMBIGUATE)
        assertTrue(s.decision.promptOpen)
        s.decision.onEvent(UserAction(t + 6 * sec, UserActionKind.PROMPT_ALIGNED))
        assertTrue(!s.decision.promptOpen)
        assertTrue(s.decision.decide(t + 9 * sec).action != DecisionAction.DISAMBIGUATE)
        assertEquals(DecisionAction.DISAMBIGUATE, s.decision.decide(t + 10 * sec + 1).action)
        // Nobody follows this one: it closes after prompt_timeout_s, then the cooldown.
        assertTrue(s.decision.decide(t + 19 * sec).action != DecisionAction.DISAMBIGUATE)
        assertTrue(s.decision.decide(t + 20 * sec + 1).action != DecisionAction.DISAMBIGUATE)
        assertTrue(!s.decision.promptOpen)
        assertEquals(DecisionAction.DISAMBIGUATE, s.decision.decide(t + 24 * sec + 2).action)
    }

    @Test
    fun `a lift ride asks which floor until the answer, and holds camera prompts back`() {
        val s = Script()
        s.decision.destination = "F5-D-CR508"
        // At x = 40 the lift door (x = 42, z = -5.5) is about 6 m away.
        s.x = 40.0
        s.step()
        s.fix(s.hyp(0, 0.5), s.hyp(1, 0.5))
        s.decision.decide(s.t)
        val sec = 1_000_000_000L
        val start = s.t + sec
        s.t += 20 * sec
        s.feed(MotionEvent(s.t, MotionKind.LIFT, start, s.t - sec, 3.6))
        s.step()
        val d = s.decision.decide(s.t)
        assertEquals(listOf(4, 5, 6), d.floorQuestion)
        assertTrue(d.action != DecisionAction.DISAMBIGUATE)
        s.feed(UserAction(s.t, UserActionKind.FLOOR_ANSWER, "6"))
        assertNull(s.decision.decide(s.t + 1).floorQuestion)

        // Dismissed ("Not sure") it closes too, and on its own after floor_question_s.
        s.feed(MotionEvent(s.t + 2, MotionKind.LIFT, s.t - 10 * sec, s.t, 3.6))
        assertTrue(s.decision.floorQuestionOpen)
        s.feed(UserAction(s.t + 3, UserActionKind.PROMPT_DISMISSED, FLOOR_QUESTION))
        assertTrue(!s.decision.floorQuestionOpen)
        s.feed(MotionEvent(s.t + 4, MotionKind.LIFT, s.t - 10 * sec, s.t, 3.6))
        assertNotNull(s.decision.decide(s.t + 29 * sec).floorQuestion)
        assertNull(s.decision.decide(s.t + 30 * sec + 4).floorQuestion)
    }

    @Test
    fun `a long tracking loss by the lift asks, a short one or one far from it does not`() {
        val sec = 1_000_000_000L

        fun lossAt(
            x: Double,
            lossS: Long,
            m: BuildingMap = map,
        ): List<Int>? {
            val s = Script(m = m)
            s.x = x
            s.step()
            s.fix(s.hyp(0, 0.5), s.hyp(1, 0.5))
            s.decision.decide(s.t)
            s.feed(TrackingChange(s.t + sec, TrackingState.PAUSED, "INSUFFICIENT_FEATURES"))
            s.t += (1 + lossS) * sec
            s.feed(TrackingChange(s.t, TrackingState.TRACKING))
            s.step()
            return s.decision.decide(s.t).floorQuestion
        }
        assertEquals(listOf(4, 5, 6), lossAt(40.0, 12))
        assertNull(lossAt(40.0, 3))
        assertNull(lossAt(12.0, 12))
        // A map linking floors by stairs only still knows the stacked doors (map v4).
        val stairsOnly =
            BuildingMap(
                map.nav.copy(edges = map.nav.edges.filter { it.kind != EdgeKind.LIFT }),
                map.anchors,
                map.signatures,
                map.wifi,
                map.calibration,
                map.places,
            )
        assertEquals(listOf(4, 5, 6), lossAt(40.0, 12, stairsOnly))
        // Lift doors on one floor only (map v3): every mapped floor is offered.
        val oneFloor =
            BuildingMap(
                stairsOnly.nav.copy(
                    nodes = stairsOnly.nav.nodes.filter { it.kind != NavNodeKind.LIFT || it.floor == 5 },
                    edges = stairsOnly.nav.edges.filter { e -> listOf(e.u, e.v).none { it == "F4-LIFT" || it == "F6-LIFT" } },
                ),
                map.anchors,
                map.signatures,
                map.wifi,
                map.calibration,
                map.places,
            )
        assertEquals(listOf(4, 5, 6), lossAt(40.0, 12, oneFloor))
    }

    @Test
    fun `the floor question stays readable before a settled floor closes it`() {
        val s = Script()
        s.x = 40.0
        s.commitOnFloor5()
        s.decision.decide(s.t)
        val sec = 1_000_000_000L
        s.feed(TrackingChange(s.t + sec, TrackingState.PAUSED, "INSUFFICIENT_FEATURES"))
        s.t += 13 * sec
        val opened = s.t
        s.feed(TrackingChange(s.t, TrackingState.TRACKING))
        // Answers agree with the floor at once, as the rehearsal's do.
        while (s.t - opened < 9 * sec) {
            s.step()
            s.fix(s.hyp(0, 0.9))
        }
        assertNotNull(s.decision.decide(s.t).floorQuestion)
        while (s.t - opened < 11 * sec) {
            s.step()
            s.fix(s.hyp(0, 0.9))
        }
        assertNotNull(s.engine.committed())
        assertNull(s.decision.decide(s.t).floorQuestion)
    }

    @Test
    fun `without prompts, a shared route start becomes robust guidance`() {
        val s = Script(prompts = false)
        // LAB 5 on floor 4 is at the east end: every floor hypothesis (4, 5, 6) walks east first.
        s.decision.destination = "F4-D-LAB5"
        s.step()
        s.fix(s.hyp(0, 0.5), s.hyp(1, 0.5))
        val d = s.decision.decide(s.t)
        assertEquals(DecisionAction.ROBUST_GUIDE, d.action)
        val prefix = d.prefix!!
        assertTrue(prefix.lengthM >= 20.0, "prefix $prefix")
        assertTrue(abs(prefix.steps.first().turnDeg) < 30.0)
    }

    @Test
    fun `committed guidance, then verify and arrive`() {
        val s = Script()
        s.decision.destination = "F5-D-CR504"
        s.commitOnFloor5()
        val guide = s.decision.decide(s.t)
        assertEquals(DecisionAction.GUIDE, guide.action)
        assertEquals(5, guide.committedFloor)
        assertTrue(guide.routeLengthM!! > 15.0)
        // Walk to x = 28, within 6 m of the door of CR 504 at x = 33.
        while (s.x < 28.0) {
            s.x += 0.25
            s.step()
            if (s.x.toInt() % 2 == 0) s.fix(s.hyp(0, 0.75))
        }
        assertEquals(DecisionAction.VERIFY, s.decision.decide(s.t).action)
        while (s.x < 32.5) {
            s.x += 0.25
            s.step()
            s.fix(s.hyp(0, 0.75))
        }
        val last = s.decision.decide(s.t)
        assertEquals(DecisionAction.ARRIVED, last.action)
        assertEquals(GuidanceState.ARRIVED, last.state)
        // The place did not work: the next stop of the plan is guided again.
        s.feed(UserAction(s.t, UserActionKind.DESTINATION_SELECTED, "F4-D-LAB5"))
        val next = s.decision.decide(s.t)
        assertEquals(DecisionAction.GUIDE, next.action)
        assertEquals("F4-D-LAB5", next.destination)
    }

    @Test
    fun `failed requests mean degraded, and decisions keep their rate`() {
        val s = Script()
        s.step()
        repeat(3) { s.fix(status = 504) }
        assertEquals(GuidanceState.DEGRADED, s.decision.decide(s.t).state)
        val first = s.decision.maybeTick(s.t)
        assertNotNull(first)
        assertNull(s.decision.maybeTick(s.t + 100_000_000L))
        assertNotNull(s.decision.maybeTick(s.t + 500_000_000L))
    }

    @Test
    fun `turning on the spot keeps the active route, walking the wrong way plans it again`() {
        val s = Script()
        s.decision.destination = "F5-D-CR504"
        s.commitOnFloor5()
        s.decision.decide(s.t)
        val route = s.decision.activeRoute!!
        // Face the other way at the same place: the route stays.
        s.heading += PI
        s.step()
        s.fix(s.hyp(0, 0.75))
        val turned = s.decision.decide(s.t)
        assertTrue(s.decision.activeRoute === route)
        assertEquals(0, s.decision.offRouteReplans)
        assertTrue(turned.routeLengthM!! > 15.0)
        // Walk 8 m back west, away from CR 504: past the 5 m backtrack limit.
        repeat(32) {
            s.x -= 0.25
            s.step()
            if (it % 4 == 0) s.fix(s.hyp(0, 0.75))
            s.decision.decide(s.t)
        }
        assertEquals(1, s.decision.offRouteReplans)
        assertTrue(s.decision.activeRoute !== route)
    }

    @Test
    fun `a new map or a replaced request is not a server failure`() {
        val s = Script()
        s.step()
        repeat(2) { s.fix(status = 504) }
        s.fix(status = 409)
        s.fix(status = 410)
        repeat(2) { s.fix(status = 504) }
        assertEquals(GuidanceState.LOCATING, s.decision.decide(s.t).state)
        s.fix(status = 0)
        assertEquals(GuidanceState.DEGRADED, s.decision.decide(s.t).state)
    }

    @Test
    fun `once committed, the AR route is drawn with the committed alignment`() {
        val s = Script()
        s.decision.destination = "F5-D-CR504"
        s.step()
        assertNull(s.decision.decide(s.t).renderMapFromAr)
        s.commitOnFloor5()
        val drawn = s.decision.decide(s.t).renderMapFromAr!!
        assertEquals(s.truth.tx, drawn.tx, 0.3)
        assertEquals(s.truth.tz, drawn.tz, 0.3)
        assertEquals(s.truth.yaw, drawn.yaw, 0.05)
    }
}
