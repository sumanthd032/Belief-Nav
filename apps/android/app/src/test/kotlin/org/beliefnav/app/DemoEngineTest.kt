package org.beliefnav.app

import org.beliefnav.app.guidance.GuidanceView
import org.beliefnav.app.guidance.guidanceView
import org.beliefnav.app.guidance.routeAhead
import org.beliefnav.app.need.FakeNeedService
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.NeedStatus
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.EventLog
import org.beliefnav.contracts.eventlog.GroundTruth
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.map.SceneGraph
import org.beliefnav.decision.EngineSession
import org.beliefnav.map.BundleLoader
import org.beliefnav.routing.Router
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File

/** The demo data (the synthetic PJ bundle and a simulated walk) through the real engine. */
class DemoEngineTest {
    private val fixtures = File(System.getProperty("beliefnav.fixtures"))
    private val bundle = File(fixtures, "buildings/pj_sim_worst")
    private val map = BundleLoader.load(bundle)
    private val scene = ContractJson.decodeFromString(SceneGraph.serializer(), File(bundle, "scene_graph.json").readText())

    @Test
    fun `the demo walk reaches committed guidance and arrives`() {
        val events = EventLog.parse(File(fixtures, "eventlogs/pj_worst_stairs.jsonl").readText())
        val session = EngineSession(map)
        val views = ArrayList<GuidanceView>()
        for (e in events.filterNot { it is GroundTruth }) {
            for (out in session.feed(e)) {
                if (out !is DecisionEvent) continue
                val ahead = out.destination?.let { routeAhead(session, map, it, stepFree = false) }
                views += guidanceView(out, session.belief.floorPosterior(), ahead, views.lastOrNull())
            }
        }
        val states = views.map { it.state }.toSet()
        assertTrue(GuidanceState.LOCATING in states, "states $states")
        assertTrue(GuidanceState.COMMITTED in states, "states $states")
        assertEquals(GuidanceState.ARRIVED, views.last().state)
    }

    @Test
    fun `the demo need service answers in the server's shape`() {
        val svc = FakeNeedService(scene, Router(map.nav))
        val water = svc.query("I need drinking water", "F5-C-03", stepFree = false)
        assertEquals(NeedStatus.OK, water.status)
        assertTrue(water.candidates.isNotEmpty())
        assertEquals(water.plan!!.order, water.candidates.map { it.sceneNode })
        val dists = water.candidates.map { it.distM }
        assertEquals(dists.sorted(), dists, "nearest first")

        val labs = svc.query("I need a computer", "F5-C-03", stepFree = false)
        assertEquals(NeedStatus.CLARIFY, labs.status)
        val floor5 = svc.query("I need a computer", "F5-C-03", stepFree = false, answer = "Floor 5")
        assertEquals(NeedStatus.OK, floor5.status)
        assertTrue(floor5.candidates.all { it.floor == 5 })

        val nothing = svc.query("xyzzy", "F5-C-03", stepFree = false)
        assertEquals(NeedStatus.EMPTY, nothing.status)
        assertEquals("F5-R-OFFICE", nothing.plan!!.fallback)
    }
}
