package org.beliefnav.belief

import org.beliefnav.contracts.api.FixCalibrator
import org.beliefnav.contracts.api.LocalizeHypothesis
import org.beliefnav.contracts.api.LocalizeLatency
import org.beliefnav.contracts.api.LocalizeResponse
import org.beliefnav.contracts.api.OcrString
import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.api.WifiObservation
import org.beliefnav.contracts.belief.HypothesisSource
import org.beliefnav.contracts.belief.IntegrityFlag
import org.beliefnav.contracts.config.BeliefConfig
import org.beliefnav.contracts.config.MixtureConfig
import org.beliefnav.contracts.eventlog.ArPose
import org.beliefnav.contracts.eventlog.LocalizeResult
import org.beliefnav.contracts.eventlog.LocalizeSent
import org.beliefnav.contracts.eventlog.MotionEvent
import org.beliefnav.contracts.eventlog.MotionKind
import org.beliefnav.contracts.eventlog.OcrResult
import org.beliefnav.contracts.eventlog.SessionMode
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.contracts.eventlog.TrackingChange
import org.beliefnav.contracts.eventlog.TrackingState
import org.beliefnav.contracts.eventlog.UserAction
import org.beliefnav.contracts.eventlog.UserActionKind
import org.beliefnav.contracts.eventlog.WifiScan
import org.beliefnav.contracts.map.EdgeKind
import org.beliefnav.contracts.map.NavEdge
import org.beliefnav.contracts.map.NavNodeKind
import org.beliefnav.frames.Pose4
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.cvFromGl
import org.beliefnav.frames.headingBin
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

/** Scripted multi-floor scenarios on the PJ worst-case building (docs/06 §10). */
class BeliefEngineTest {
    private val map = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))
    private val floorH = 3.6

    /**
     * A person on floor 5 walking along the corridor (+x). The AR frame starts
     * at the first camera pose; [truth] is T_{M<-A}.
     */
    private inner class Script(
        val truth: Pose4 = Pose4(3.0, 18.0, 0.0, PI / 2),
        cfg: BeliefConfig = BeliefConfig(),
        val m: BuildingMap = map,
    ) {
        val engine = BeliefEngine(m, cfg)
        var t = 1_000_000_000_000L
        var x = 3.0
        var y = 18.0
        var z = 0.0
        var heading = -PI / 2
        private var req = 0

        init {
            engine.onEvent(SessionStart(t, "1.1.0", "test", SessionMode.SIMULATION, "test", "0", map.mapVersion))
        }

        fun camMap(): Se3 {
            val r = rotY(heading) * rotX(-0.17) * rotZ(PI / 2)
            return Se3(r, Vec3(x, y + 1.4, z))
        }

        fun camAr(): Se3 = truth.toSe3().inverse() * camMap()

        fun step(
            dx: Double = 0.0,
            dt: Double = 0.2,
        ) {
            x += dx
            t += (dt * 1e9).toLong()
            engine.onEvent(ArPose(t, camAr().toRowMajor().toList(), TrackingState.TRACKING))
        }

        fun hyp(
            dyFloors: Int,
            p: Double,
            tiltRad: Double = 0.0,
        ): LocalizeHypothesis {
            val cam = camMap()
            val shifted = Se3(rotX(tiltRad) * cam.rotation, cam.translation + Vec3(0.0, dyFloors * floorH, 0.0))
            val cov = DoubleArray(36).also { c -> for (i in 0..2) c[i * 7] = 0.01 }.also { c -> for (i in 3..5) c[i * 7] = 4e-4 }
            // The floor of the hypothesis' own height, as the server labels it.
            val floor = m.floorOfCamera(shifted.translation.y)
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

        fun fix(vararg hyps: LocalizeHypothesis) = fixWith(null, *hyps)

        fun fixWith(
            calibrator: FixCalibrator?,
            vararg hyps: LocalizeHypothesis,
        ) {
            val id = "req-${req++}"
            engine.onEvent(LocalizeSent(t, id, Priority.NORMAL, t, camAr().toRowMajor().toList()))
            t += 300_000_000L
            val sorted = hyps.sortedByDescending { it.pCorrect }
            val reason = if (sorted.isEmpty()) org.beliefnav.contracts.api.EmptyReason.LOW_TEXTURE else null
            engine.onEvent(
                LocalizeResult(
                    t,
                    id,
                    200,
                    300.0,
                    LocalizeResponse(id, map.mapVersion, LocalizeLatency(1.0, 1.0, 1.0, 3.0), sorted, reason, calibrator),
                ),
            )
        }

        fun floorP(f: Int): Double = engine.floorPosterior()[f] ?: 0.0
    }

    @Test
    fun `starts with every returned floor and converges to the true one`() {
        val s = Script()
        s.step()
        s.fix(s.hyp(0, 0.6), s.hyp(1, 0.4))
        // Both fixes and their floor twins, merged per floor.
        assertEquals(
            setOf(4, 5, 6),
            s.engine.components
                .mapNotNull { it.view?.floor }
                .toSet(),
        )
        assertTrue(s.floorP(5) > s.floorP(6) && s.floorP(6) > s.floorP(4))
        assertNull(s.engine.committed())
        repeat(12) { k ->
            repeat(10) { s.step(0.24) }
            if (k % 3 == 2) s.fix(s.hyp(0, 0.6), s.hyp(1, 0.45)) else s.fix(s.hyp(0, 0.65))
        }
        assertTrue(s.floorP(5) > 0.97, "P(floor 5) = ${s.floorP(5)}")
        val c = s.engine.committed()
        assertNotNull(c)
        assertEquals(5, c!!.view!!.floor)
        val summary = s.engine.summary()
        assertEquals(IntegrityFlag.OK, summary.integrityFlag)
        // The protection level is the bound the commit rule tested.
        val pl = summary.horizontalErrorM!!
        assertEquals(s.engine.horizontalErrorM(c, s.engine.lastPose!!, s.engine.anchor!!), pl, 1e-12)
        assertTrue(pl <= s.engine.cfg.commit.maxEllipseM)
    }

    @Test
    fun `p_correct is read against the base rate of its calibrator`() {
        // The same answers count for more when the calibrator says right
        // answers are rare; without a calibrator the config default applies.
        fun run(calibrator: FixCalibrator?): Double {
            val s = Script()
            s.step()
            s.fixWith(calibrator, s.hyp(0, 0.6), s.hyp(1, 0.4))
            repeat(3) {
                repeat(5) { s.step(0.24) }
                s.fixWith(calibrator, s.hyp(0, 0.8))
            }
            return s.floorP(5)
        }
        val rare = run(FixCalibrator("logistic-v1", 0.3))
        val usual = run(FixCalibrator("logistic-v1", 0.9))
        val default = run(null)
        assertTrue(rare > default && default > usual, "rare $rare, default $default, usual $usual")
        assertEquals(default, run(FixCalibrator("logistic-v1", BeliefConfig().mixture.fixPriorCorrect)), 1e-12)
    }

    @Test
    fun `a lone confuser does not wipe out the true floor`() {
        val s = Script()
        s.step()
        s.fix(s.hyp(0, 0.6))
        repeat(3) {
            repeat(5) { s.step(0.24) }
            s.fix(s.hyp(0, 0.6))
        }
        repeat(5) { s.step(0.24) }
        s.fix(s.hyp(1, 0.55))
        assertTrue(s.floorP(5) > 0.5, "P(floor 5) = ${s.floorP(5)}")
        assertTrue(s.engine.components.any { it.view?.floor == 6 }, "the confuser spawned an alternative")
    }

    @Test
    fun `a room plate settles the floor and a repeated lab sign does not`() {
        val s = Script()
        s.x = 33.0
        s.step()
        s.fix(s.hyp(0, 0.5), s.hyp(1, 0.5))
        val before = s.floorP(5)
        // Face the plate of CR 504 (north wall of the top corridor, x = 33.6) and read it at
        // high resolution.
        s.heading = 0.0
        s.step()
        val plate = listOf(OcrString("CR 504", 0.9, listOf(0.0, 0.0, 1.0, 1.0)))
        s.engine.onEvent(OcrResult(s.t + 1, s.t, true, plate))
        // One read of a floor-deciding plate waits for a second (D-0191).
        assertEquals(before, s.floorP(5), 1e-9)
        s.step()
        s.engine.onEvent(OcrResult(s.t + 1, s.t, true, plate))
        assertTrue(s.floorP(5) > 0.9 && s.floorP(5) > before, "after plate P(floor 5) = ${s.floorP(5)}")

        // LAB 1 faces the west vertical corridor at z = 9 on every floor of the worst case.
        val s2 = Script()
        s2.x = 15.0
        s2.z = 9.0
        s2.step()
        s2.fix(s2.hyp(0, 0.5), s2.hyp(1, 0.5))
        val b2 = s2.floorP(5)
        s2.heading = PI / 2
        s2.step()
        s2.engine.onEvent(OcrResult(s2.t + 1, s2.t, true, listOf(OcrString("LAB 1", 0.9, listOf(0.0, 0.0, 1.0, 1.0)))))
        // The sign rules out the half-turn twins (they would read LAB 4), whose weight differs
        // a little between floors, but it says nothing about the floor itself.
        assertEquals(b2, s2.floorP(5), 0.05)
        assertTrue(s2.floorP(5) < 0.9)
    }

    @Test
    fun `a single floor-digit misread does not move the floor, and repeats of one plate count once`() {
        val s = Script()
        s.x = 33.0
        s.step()
        s.fix(s.hyp(0, 0.5), s.hyp(1, 0.5))
        val before = s.floorP(5)
        s.heading = 0.0
        s.step()
        // CR 504 read as CR 604 (the floor-6 plate) once.
        s.engine.onEvent(OcrResult(s.t + 1, s.t, true, listOf(OcrString("CR 604", 0.9, listOf(0.0, 0.0, 1.0, 1.0)))))
        assertEquals(before, s.floorP(5), 1e-9)
        // The true plate read twice settles floor 5; three more reads change nothing.
        val plate = listOf(OcrString("CR 504", 0.9, listOf(0.0, 0.0, 1.0, 1.0)))
        repeat(2) {
            s.step()
            s.engine.onEvent(OcrResult(s.t + 1, s.t, true, plate))
        }
        val settled = s.engine.components.map { it.logW }
        repeat(3) {
            s.engine.onEvent(OcrResult(s.t + 1, s.t, true, plate))
        }
        assertEquals(settled, s.engine.components.map { it.logW })
    }

    @Test
    fun `wifi and a floor answer favour the floor they point to`() {
        val s = Script()
        s.x = 9.0
        s.step()
        s.fix(s.hyp(0, 0.5), s.hyp(1, 0.5))
        val fp = map.fingerprint("F5-C-03")!!
        s.engine.onEvent(WifiScan(s.t + 1, fp.aps.map { WifiObservation(it.bssidHash, it.meanRssi + 1.0, 5180, 500) }))
        assertTrue(s.floorP(5) > 0.9, "after Wi-Fi P(floor 5) = ${s.floorP(5)}")

        val a = Script()
        a.step()
        a.fix(a.hyp(0, 0.5), a.hyp(1, 0.5))
        val prior5 = a.floorP(5)
        a.engine.onEvent(UserAction(a.t + 2, UserActionKind.FLOOR_ANSWER, "5"))
        // Reliability 0.95 against 0.05 / 2 for each other floor: odds times 38, or more when
        // look-alike twins on the other floors fall below the prune weight.
        val odds = a.floorP(5) / (1 - a.floorP(5))
        assertTrue(odds >= 38.0 * prior5 / (1 - prior5) - 1e-6, "odds $odds")
    }

    @Test
    fun `the gravity gate keeps tilted fixes out`() {
        val s = Script()
        s.step()
        s.fix(s.hyp(0, 0.7), s.hyp(1, 0.6, tiltRad = Math.toRadians(8.0)))
        // Only the untilted fix spawned: one component and its look-alike twins.
        val first =
            s.engine.components
                .first()
                .view!!
        val twins = map.lookAlikes(first.place!!, headingBin(first.heading, map.headingBins), 0.85, 5, 10.0)
        assertEquals(1 + twins.size, s.engine.components.size)
        assertEquals(
            5,
            s.engine.components
                .maxBy { it.logW }
                .view!!
                .floor,
        )
        assertTrue(s.floorP(5) > 0.5)
    }

    private fun rideLift(dy: Double): Script {
        val s = Script()
        s.x = 0.0
        s.step()
        s.fix(s.hyp(0, 0.8))
        s.engine.onEvent(TrackingChange(s.t + 1, TrackingState.PAUSED))
        s.t += 10_000_000_000L
        s.engine.onEvent(TrackingChange(s.t, TrackingState.TRACKING))
        s.engine.onEvent(MotionEvent(s.t, MotionKind.LIFT, s.t - 9_000_000_000L, s.t, dy))
        s.step()
        return s
    }

    /** Five steps along the corridor, then one answer. */
    private fun Script.walkAndFix(vararg hyps: () -> LocalizeHypothesis) {
        repeat(5) { step(0.24) }
        fix(*hyps.map { it() }.toTypedArray())
    }

    /** Floor 5 corridor, up the stairs, floor 6 corridor, then four answers one storey down; the floor after each. */
    private fun stairTop(cfg: BeliefConfig): List<Pair<Double, Int?>> {
        val s = Script(cfg = cfg)
        s.step()
        repeat(6) { s.walkAndFix({ s.hyp(0, 0.9) }) }
        repeat(20) {
            s.y += floorH / 20
            s.step(dt = 0.3)
        }
        repeat(6) { s.walkAndFix({ s.hyp(0, 0.9) }) }
        return List(4) {
            s.step()
            s.fix(s.hyp(-1, 0.93))
            s.floorP(6) to
                s.engine
                    .committed()
                    ?.view
                    ?.floor
        }
    }

    @Test
    fun `without the floor history the stacked look-alike wins (the D-0178 failure)`() {
        val off = stairTop(BeliefConfig(mixture = MixtureConfig(floorHistory = false)))
        assertTrue(off.last().first < 0.5, "P(6) after the stacked answers without history: ${off.map { it.first }}")
        val on = stairTop(BeliefConfig())
        assertTrue(on.all { it.first > 0.5 && it.second != 5 }, "with history: $on")
    }

    @Test
    fun `a stacked look-alike at the stair top does not move the floor the climb leads to`() {
        val s = Script()
        s.step()
        repeat(6) { s.walkAndFix({ s.hyp(0, 0.9) }) }
        assertTrue(s.floorP(5) > 0.9, "floor 5 corridor: P(5) = ${s.floorP(5)}")
        // Up one storey by the stairs, ARCore tracking all the way.
        repeat(20) {
            s.y += floorH / 20
            s.step(dt = 0.3)
        }
        repeat(6) { s.walkAndFix({ s.hyp(0, 0.9) }) }
        assertTrue(s.floorP(6) > 0.9, "floor 6 corridor: P(6) = ${s.floorP(6)}")
        // At the stair top, confident answers from the same view one storey down (E-10-02).
        repeat(4) {
            s.step()
            s.fix(s.hyp(-1, 0.93))
            assertTrue(s.floorP(6) > 0.5, "after a stacked answer P(6) = ${s.floorP(6)}")
            assertTrue(
                s.engine
                    .committed()
                    ?.view
                    ?.floor != 5,
                "never committed to floor 5",
            )
        }
    }

    @Test
    fun `a short break on a stairwell landing keeps the floor history`() {
        val s = Script()
        s.step()
        repeat(6) { s.walkAndFix({ s.hyp(0, 0.9) }) }
        repeat(10) {
            s.y += floorH / 20
            s.step(dt = 0.3)
        }
        // 1.5 s without features on the landing (E-11-01), then the second flight.
        s.engine.onEvent(TrackingChange(s.t + 1, TrackingState.PAUSED))
        s.t += 1_500_000_000L
        s.engine.onEvent(TrackingChange(s.t, TrackingState.TRACKING))
        repeat(10) {
            s.y += floorH / 20
            s.step(dt = 0.3)
        }
        repeat(6) { s.walkAndFix({ s.hyp(0, 0.9) }) }
        repeat(4) {
            s.step()
            s.fix(s.hyp(-1, 0.93))
            assertTrue(s.floorP(6) > 0.5, "after a stacked answer P(6) = ${s.floorP(6)}")
        }
    }

    @Test
    fun `a wrong start on a stacked floor still gives way to the true floor`() {
        val s = Script()
        s.step()
        // The first answers are confident confusers from the floor above.
        repeat(3) { s.walkAndFix({ s.hyp(1, 0.9) }) }
        assertTrue(s.floorP(6) > 0.5, "wrong start: P(6) = ${s.floorP(6)}")
        repeat(10) { s.walkAndFix({ s.hyp(0, 0.9) }) }
        assertTrue(s.floorP(5) > 0.9, "recovered: P(5) = ${s.floorP(5)}")
        assertEquals(
            5,
            s.engine
                .committed()
                ?.view
                ?.floor,
        )
    }

    @Test
    fun `a long break in tracking clears the floor history`() {
        val s = Script()
        s.step()
        repeat(6) { s.walkAndFix({ s.hyp(0, 0.9) }) }
        s.engine.onEvent(TrackingChange(s.t + 1, TrackingState.PAUSED))
        s.t += 5_000_000_000L
        s.engine.onEvent(TrackingChange(s.t, TrackingState.TRACKING))
        // After the break, floor 6 answers are not held against the long floor 5 history.
        repeat(4) { s.walkAndFix({ s.hyp(1, 0.9) }) }
        assertTrue(s.floorP(6) > 0.5, "after the break P(6) = ${s.floorP(6)}")
    }

    @Test
    fun `after a lift ride every served floor gets a component`() {
        val near = rideLift(1.0)
        assertEquals(
            setOf(4, 5, 6),
            near.engine.components
                .mapNotNull { it.view?.floor }
                .toSet(),
        )
        assertTrue(near.engine.components.all { it.source == HypothesisSource.LIFT_REINIT })
        // From floor 5, a 3.5 m rise points to floor 6; floor 4 is pruned.
        val up = rideLift(3.5)
        assertTrue(up.floorP(6) > 0.5 && up.floorP(6) > up.floorP(5))
        assertTrue(up.floorP(4) < 0.05)
    }

    @Test
    fun `a lift ride restarts only at the doors of the shaft it began by`() {
        // A second shaft 30 m west of the simulated one (x = 42), listed after it.
        val second =
            map.liftDoors.values
                .flatten()
                .map { it.copy(id = it.id + "-B", xyz = listOf(it.xyz[0] - 30.0, it.xyz[1], it.xyz[2])) }
        val shaftEdges =
            map.nav.edges
                .filter { it.kind == EdgeKind.LIFT }
                .map { it.copy(id = it.id + "-B", u = it.u + "-B", v = it.v + "-B") }
        val toCorridor =
            second.map { d ->
                val near =
                    map.nav.nodes
                        .filter { it.floor == d.floor && it.kind == NavNodeKind.CORRIDOR }
                        .minBy { kotlin.math.hypot(it.xyz[0] - d.xyz[0], it.xyz[2] - d.xyz[2]) }
                NavEdge("W-${d.id}", d.id, near.id, 2.5, true, true, 1.6, 0, EdgeKind.WALK, 0.4)
            }
        val nav = map.nav.copy(nodes = map.nav.nodes + second, edges = map.nav.edges + shaftEdges + toCorridor)
        val twoShafts = BuildingMap(nav, map.anchors, map.signatures, map.wifi, map.calibration, map.places)
        // The ride starts on the corridor beside the original shaft.
        val s = Script(m = twoShafts)
        s.x = 42.0
        s.step()
        s.fix(s.hyp(0, 0.8))
        s.engine.onEvent(TrackingChange(s.t + 1, TrackingState.PAUSED))
        s.t += 10_000_000_000L
        s.engine.onEvent(TrackingChange(s.t, TrackingState.TRACKING))
        s.engine.onEvent(MotionEvent(s.t, MotionKind.LIFT, s.t - 9_000_000_000L, s.t, floorH))
        s.step()
        val xs = s.engine.components.mapNotNull { it.view?.eye?.x }
        assertTrue(xs.isNotEmpty() && xs.all { kotlin.math.abs(it - 42.0) < 6.0 }, "restart positions x = $xs")
    }

    @Test
    fun `a map with lift doors on one floor still restarts on every floor`() {
        val s = Script(m = floor5Lifts(map))
        s.x = 42.0
        s.step()
        s.fix(s.hyp(0, 0.8))
        s.engine.onEvent(TrackingChange(s.t + 1, TrackingState.PAUSED))
        s.t += 10_000_000_000L
        s.engine.onEvent(TrackingChange(s.t, TrackingState.TRACKING))
        s.engine.onEvent(MotionEvent(s.t, MotionKind.LIFT, s.t - 9_000_000_000L, s.t, floorH))
        s.step()
        assertEquals(
            setOf(4, 5, 6),
            s.engine.components
                .mapNotNull { it.view?.floor }
                .toSet(),
        )
        assertTrue(s.floorP(6) > s.floorP(5), "a 3.6 m rise points up: P(6) = ${s.floorP(6)}")
    }

    @Test
    fun `a ride ARCore tracks through starts from the floor it began on`() {
        val s = Script()
        s.step()
        // An early tracking loss while the belief favours floor 6.
        s.fix(s.hyp(1, 0.9))
        s.engine.onEvent(TrackingChange(s.t + 1, TrackingState.PAUSED))
        s.t += 1_000_000_000L
        s.engine.onEvent(TrackingChange(s.t, TrackingState.TRACKING))
        // Fixes then settle floor 5.
        repeat(8) {
            repeat(5) { s.step(0.24) }
            s.fix(s.hyp(0, 0.9))
        }
        assertTrue(s.floorP(5) > 0.9, "before the ride P(floor 5) = ${s.floorP(5)}")
        // A lift ride one floor down with no tracking loss.
        val start = s.t
        s.y -= floorH
        s.step(dt = 10.0)
        s.engine.onEvent(MotionEvent(s.t, MotionKind.LIFT, start, s.t, -floorH))
        s.step()
        assertTrue(s.floorP(4) > 0.5 && s.floorP(4) > s.floorP(5), "after the ride P(4) = ${s.floorP(4)}, P(5) = ${s.floorP(5)}")
    }

    @Test
    fun `summary follows the contract`() {
        val s = Script()
        s.step()
        s.fix(s.hyp(0, 0.6), s.hyp(1, 0.3), s.hyp(-1, 0.2))
        val sum = s.engine.summary()
        assertTrue(sum.hypotheses.size <= 6)
        assertEquals(1.0, sum.hypotheses.sumOf { it.weight }, 1e-9)
        assertEquals(IntegrityFlag.AMBIGUOUS, sum.integrityFlag)
        // The reported alignment is T_{M<-A}: it maps the AR camera into the map.
        val h = sum.hypotheses.maxBy { it.weight }
        val est = Pose4(h.comp.mean.tx, h.comp.mean.ty, h.comp.mean.tz, h.comp.mean.yaw).toSe3() * s.camAr()
        assertTrue((est.translation - s.camMap().translation).norm() < 0.3)
    }
}

/** The test building with lift doors on floor 5 only and no lift edges, as map v3 (D-0195). */
private fun floor5Lifts(map: BuildingMap): BuildingMap {
    val gone =
        map.liftDoors.values
            .flatten()
            .filter { it.floor != 5 }
            .map { it.id }
            .toSet()
    return BuildingMap(
        map.nav.copy(
            nodes = map.nav.nodes.filter { it.id !in gone },
            edges = map.nav.edges.filter { it.kind != EdgeKind.LIFT && it.u !in gone && it.v !in gone },
        ),
        map.anchors,
        map.signatures,
        map.wifi,
        map.calibration,
        map.places,
    )
}
