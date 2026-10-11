package org.beliefnav.app.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import org.beliefnav.app.UiConfig
import org.beliefnav.app.demo.DemoData
import org.beliefnav.app.demo.DemoWalk
import org.beliefnav.app.guidance.roundDistance
import org.beliefnav.app.need.FakeNeedService
import org.beliefnav.contracts.api.NeedResponse
import org.beliefnav.contracts.eventlog.GroundTruth
import org.beliefnav.routing.PlaceSearch
import org.beliefnav.routing.RouteConstraints
import org.beliefnav.routing.Router

/** A stop of the plan: navigation node and display name. */
data class Stop(
    val nav: String,
    val name: String,
)

/**
 * App state shared by the screens: the demo map and walk, the stand-in need
 * service, the current results and the active guidance (S4.3).
 */
class AppViewModel(
    app: Application,
) : AndroidViewModel(app) {
    val cfg = UiConfig()

    private val _demo = MutableStateFlow<DemoData?>(null)
    val demo: StateFlow<DemoData?> = _demo.asStateFlow()
    private var needs: FakeNeedService? = null
    private var places: PlaceSearch? = null
    private var router: Router? = null

    /** Where need searches start: the start of the demo walk. */
    private var startNav: String = DEFAULT_START

    private val _response = MutableStateFlow<NeedResponse?>(null)
    val response: StateFlow<NeedResponse?> = _response.asStateFlow()
    var needText: String = ""
        private set

    private val _walk = MutableStateFlow<DemoWalk?>(null)
    val walk: StateFlow<DemoWalk?> = _walk.asStateFlow()
    private var walkJob: Job? = null

    /** The plan being followed; the first stop is the current destination. */
    private val _stops = MutableStateFlow<List<Stop>>(emptyList())
    val stops: StateFlow<List<Stop>> = _stops.asStateFlow()

    init {
        viewModelScope.launch {
            val d = DemoData.load(getApplication())
            val r = Router(d.map.nav)
            router = r
            needs = FakeNeedService(d.scene, r)
            places =
                PlaceSearch(
                    d.map.places
                        ?.places
                        .orEmpty(),
                )
            startNav = d.walk.filterIsInstance<GroundTruth>().firstNotNullOfOrNull { it.placeNode } ?: DEFAULT_START
            _demo.value = d
        }
    }

    fun askNeed(
        text: String,
        stepFree: Boolean,
        answer: String? = null,
    ) {
        val svc = needs ?: return
        needText = text
        _response.value = svc.query(text, startNav, stepFree, answer)
    }

    fun searchPlaces(query: String): List<PlaceSearch.Hit> = places?.search(query).orEmpty()

    /** Walking distance between two stops, rounded as shown (UX.md 8). */
    fun legDistance(
        from: Stop,
        to: Stop,
        stepFree: Boolean,
    ): Int? {
        val r = router ?: return null
        val m = r.route(from.nav, to.nav, RouteConstraints(stepFree))?.lengthM ?: return null
        return roundDistance(m, cfg)
    }

    /** The stops of the current results, in plan order. */
    fun planStops(): List<Stop> {
        val r = _response.value ?: return emptyList()
        val svc = needs ?: return emptyList()
        val names = r.candidates.associate { it.sceneNode to it.name }
        return r.plan
            ?.order
            .orEmpty()
            .mapNotNull { id -> svc.navNodeOf(id)?.let { Stop(it, names[id] ?: id) } }
    }

    fun helpDesk(): Stop? {
        val r = _response.value ?: return null
        val nav = needs?.navNodeOf(r.plan?.fallback ?: return null) ?: return null
        return Stop(nav, "")
    }

    fun startGuidance(
        stops: List<Stop>,
        stepFree: Boolean,
    ) {
        val d = _demo.value ?: return
        _stops.value = stops
        play(d, stops.firstOrNull()?.nav, stepFree)
    }

    /** The demo walk to its own recorded destination. */
    fun startDemoWalk(stepFree: Boolean) {
        val d = _demo.value ?: return
        val dest = d.walkDestination
        val name =
            dest?.let { nav ->
                d.map.places
                    ?.places
                    ?.firstOrNull { it.navNode == nav }
                    ?.name
            } ?: dest.orEmpty()
        _stops.value = listOfNotNull(dest?.let { Stop(it, name) })
        play(d, null, stepFree)
    }

    /** "Does not work": move on to the next stop of the plan. */
    fun nextStop(stepFree: Boolean) {
        val rest = _stops.value.drop(1)
        _stops.value = rest
        val d = _demo.value ?: return
        if (rest.isNotEmpty()) play(d, rest.first().nav, stepFree) else endGuidance()
    }

    fun endGuidance() {
        walkJob?.cancel()
        walkJob = null
        _walk.value = null
    }

    private fun play(
        d: DemoData,
        destination: String?,
        stepFree: Boolean,
    ) {
        walkJob?.cancel()
        val w = DemoWalk(d, destination, stepFree, cfg)
        _walk.value = w
        walkJob = viewModelScope.launch { w.run() }
    }

    private companion object {
        const val DEFAULT_START = "F5-C-03"
    }
}
