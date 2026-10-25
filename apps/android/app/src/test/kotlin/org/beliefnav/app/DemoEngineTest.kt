package org.beliefnav.app

import org.beliefnav.app.guidance.GuidanceView
import org.beliefnav.app.guidance.guidanceView
import org.beliefnav.app.guidance.routeAhead
import org.beliefnav.app.need.FakeNeedService
import org.beliefnav.app.need.NeedQuery
import org.beliefnav.app.need.needRequest
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.BeliefPlace
import org.beliefnav.contracts.api.NeedStatus
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.EventLog
import org.beliefnav.contracts.eventlog.GroundTruth
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.map.PublicPlace
import org.beliefnav.contracts.map.SceneGraph
import org.beliefnav.contracts.map.SceneKind
import org.beliefnav.decision.EngineSession
import org.beliefnav.map.BundleLoader
import org.beliefnav.routing.Router
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File
import java.time.ZonedDateTime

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
                val ahead = out.destination?.let { routeAhead(session, map, it) }
                views += guidanceView(out, session.belief.floorPosterior(), ahead, views.lastOrNull())
            }
        }
        val states = views.map { it.state }.toSet()
        assertTrue(GuidanceState.LOCATING in states, "states $states")
        assertTrue(GuidanceState.COMMITTED in states, "states $states")
        assertEquals(GuidanceState.ARRIVED, views.last().state)
    }

    private val here = listOf(BeliefPlace("F5-C-03", 5, 1.0))

    private fun ask(
        text: String,
        belief: List<BeliefPlace> = here,
        answer: String? = null,
    ) = needRequest(NeedQuery(text, answer, stepFree = false), belief, map.mapVersion, "test", ZonedDateTime.now())

    @Test
    fun `the demo need service answers in the server's shape`() {
        val svc = FakeNeedService.ofScene(scene, Router(map.nav))
        val water = svc.need(ask("I need drinking water"))
        assertEquals(NeedStatus.OK, water.status)
        assertTrue(water.candidates.isNotEmpty())
        assertEquals(water.plan!!.order, water.candidates.map { it.sceneNode })
        val dists = water.candidates.map { it.distM }
        assertEquals(dists.sorted(), dists, "nearest first")
        assertTrue(dists.last() > 0.0)

        val labs = svc.need(ask("I need a computer"))
        assertEquals(NeedStatus.CLARIFY, labs.status)
        val floor5 = svc.need(ask("I need a computer", answer = "Floor 5"))
        assertEquals(NeedStatus.OK, floor5.status)
        assertTrue(floor5.candidates.all { it.floor == 5 })

        val nothing = svc.need(ask("xyzzy"))
        assertEquals(NeedStatus.EMPTY, nothing.status)
        assertEquals("F5-R-OFFICE", nothing.plan!!.fallback)

        val first = water.plan!!.order.first()
        val rest = svc.need(ask("I need drinking water").copy(tried = listOf(first)))
        assertTrue(first !in rest.plan!!.order)

        // Without a position (D-0204) the places come back without distances.
        val unknown = svc.need(ask("I need drinking water", belief = emptyList()))
        assertEquals(water.candidates.map { it.sceneNode }.toSet(), unknown.candidates.map { it.sceneNode }.toSet())
        assertTrue(unknown.candidates.all { it.distM == 0.0 })
    }

    @Test
    fun `the rehearsal stand-in finds places on a map's public places`() {
        val places =
            listOf(
                PublicPlace("s_1", "Drinking water", kind = SceneKind.POI, floor = 5, navNode = "F5-C-03"),
                PublicPlace("s_2", "ISE office (UG and PG)", kind = SceneKind.ROOM, floor = 5, navNode = "F5-C-05"),
                PublicPlace("s_3", "Notice board", kind = SceneKind.POI, floor = 5, navNode = "F5-C-04"),
            )
        val svc = FakeNeedService.ofPlaces(places, Router(map.nav))!!
        assertEquals(listOf("s_1"), svc.need(ask("I am thirsty")).plan!!.order)
        // Found by its name, though it offers nothing the lexicon knows.
        assertEquals(listOf("s_3"), svc.need(ask("a notice")).plan!!.order)
        val none = svc.need(ask("xyzzy"))
        assertEquals(NeedStatus.EMPTY, none.status)
        assertEquals("s_2", none.plan!!.fallback)
        assertEquals("F5-C-05", svc.navNodeOf("s_2"))
    }

    @Test
    fun `a lecturer need finds faculty rooms, a name finds the person, fees go to the office`() {
        val places =
            listOf(
                PublicPlace("s_dr", "Dr. H S Guruprasad", kind = SceneKind.ROOM, floor = 5, navNode = "F5-C-03"),
                PublicPlace("s_cr", "ISE-UG-CR 501", kind = SceneKind.ROOM, floor = 5, navNode = "F5-C-04"),
                PublicPlace("s_of", "ISE office (UG and PG)", kind = SceneKind.ROOM, floor = 5, navNode = "F5-C-05"),
            )
        val svc = FakeNeedService.ofPlaces(places, Router(map.nav))!!
        assertEquals(setOf("meet lecturer", "lecture", "submit forms"), svc.affordances)
        assertEquals(listOf("s_dr"), svc.need(ask("I want to meet a lecturer")).plan!!.order)
        assertEquals(listOf("s_cr"), svc.need(ask("Where is my class")).plan!!.order)
        assertEquals(listOf("s_dr"), svc.need(ask("I want to see Guruprasad")).plan!!.order)
        assertEquals(listOf("s_of"), svc.need(ask("I need to pay my fees")).plan!!.order)
    }
}
