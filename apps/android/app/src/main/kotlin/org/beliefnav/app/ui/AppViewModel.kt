package org.beliefnav.app.ui

import android.app.Application
import android.os.Build
import android.os.SystemClock
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.beliefnav.app.BeliefNavApplication
import org.beliefnav.app.UiConfig
import org.beliefnav.app.demo.DemoData
import org.beliefnav.app.demo.DemoWalk
import org.beliefnav.app.guidance.ArColors
import org.beliefnav.app.guidance.GuidanceSource
import org.beliefnav.app.guidance.GuidanceView
import org.beliefnav.app.guidance.roundDistance
import org.beliefnav.app.live.FixSource
import org.beliefnav.app.live.LiveGuide
import org.beliefnav.app.live.MapStore
import org.beliefnav.app.live.RehearsalServer
import org.beliefnav.app.live.SavedBuilding
import org.beliefnav.app.live.parseLocationCode
import org.beliefnav.app.need.ArrivalCheck
import org.beliefnav.app.need.FakeNeedService
import org.beliefnav.app.need.NeedQuery
import org.beliefnav.app.need.NeedState
import org.beliefnav.app.need.SurveyAnswers
import org.beliefnav.app.need.arrivalFeedback
import org.beliefnav.app.need.checkOutcome
import org.beliefnav.app.need.needRequest
import org.beliefnav.app.need.needServiceUp
import org.beliefnav.app.need.needState
import org.beliefnav.app.need.questionFor
import org.beliefnav.app.need.remainingOrder
import org.beliefnav.app.need.surveyFeedback
import org.beliefnav.app.need.verifyMeta
import org.beliefnav.app.need.waitForNeedService
import org.beliefnav.app.settings.DeviceKeyStore
import org.beliefnav.ar.ArSession
import org.beliefnav.ar.Thermal
import org.beliefnav.capture.CaptureRecorder
import org.beliefnav.capture.CaptureSettings
import org.beliefnav.capture.SessionPlan
import org.beliefnav.contracts.api.BeliefPlace
import org.beliefnav.contracts.api.FeedbackRequest
import org.beliefnav.contracts.api.NeedRequest
import org.beliefnav.contracts.api.NeedResponse
import org.beliefnav.contracts.api.NeedStatus
import org.beliefnav.contracts.api.VerifyMeta
import org.beliefnav.contracts.api.VerifyResponse
import org.beliefnav.contracts.belief.BeliefSummary
import org.beliefnav.contracts.capture.SessionKind
import org.beliefnav.contracts.config.DecisionConfig
import org.beliefnav.contracts.config.NeedFlowConfig
import org.beliefnav.contracts.config.PromptPolicy
import org.beliefnav.contracts.config.QueryConfig
import org.beliefnav.contracts.eventlog.GroundTruth
import org.beliefnav.contracts.eventlog.GuidanceState
import org.beliefnav.contracts.map.SceneKind
import org.beliefnav.decision.needBelief
import org.beliefnav.map.BuildingMap
import org.beliefnav.net.LocalizeClient
import org.beliefnav.net.NeedClient
import org.beliefnav.net.Route
import org.beliefnav.net.ServerRoutes
import org.beliefnav.net.ServiceOutcome
import org.beliefnav.net.pinnedClient
import org.beliefnav.net.retryOnWifiLoss
import org.beliefnav.routing.PlaceSearch
import org.beliefnav.routing.RouteConstraints
import org.beliefnav.routing.Router
import java.io.File
import java.time.Instant
import java.time.ZoneOffset
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.util.UUID
import kotlin.math.atan2

/** A stop of the plan: navigation node, display name and, for a need's plan, the place (scene node). */
data class Stop(
    val nav: String,
    val name: String,
    val place: String? = null,
)

/** How loading a building by its location code ended (D-0185). */
sealed interface CodeLoad {
    data class Loaded(
        val building: SavedBuilding,
    ) : CodeLoad

    /** The text holds no valid code. */
    data object BadCode : CodeLoad

    /** The server knows no such code, or it was retired. */
    data object UnknownCode : CodeLoad

    /** This phone has no device key for the server (D-0089). */
    data object NoKey : CodeLoad

    /** The server could not be reached, or the download failed its checks. */
    data object Unreachable : CodeLoad
}

/** Where an answer at a stop leaves guidance: going on, ended, or ended after live guidance, when the feedback card may follow (UX.md 5.6a). */
enum class AfterAnswer { GOING_ON, ENDED, ENDED_LIVE }

/** Live guidance the guidance screen should run with the camera (the stops are on the live map). */
data class LivePlan(
    val stepFree: Boolean,
    /** Set when the home rehearsal stand-in answers instead of the server. */
    val rehearsalStart: String?,
)

/**
 * App state shared by the screens: the demo map and walk, the building map
 * installed on the phone, the stand-in need service, the current results and
 * the active guidance (S4.3, S10.1).
 */
class AppViewModel(
    app: Application,
) : AndroidViewModel(app) {
    val cfg = UiConfig()

    private val _demo = MutableStateFlow<DemoData?>(null)
    val demo: StateFlow<DemoData?> = _demo.asStateFlow()
    private var demoNeeds: FakeNeedService? = null
    private var demoPlaces: PlaceSearch? = null
    private var demoRouter: Router? = null

    private val maps = MapStore(app.filesDir)
    private val keys = DeviceKeyStore(app)
    private val store = (app as BeliefNavApplication).settings

    /** The campus server over the Wi-Fi, and the Wi-Fi itself (D-0225). */
    private val campus = (app as BeliefNavApplication).campus
    private val wifi = (app as BeliefNavApplication).wifi

    /** The campus path and the quick tunnel behind it (D-0227). */
    private val routes = (app as BeliefNavApplication).routes

    /** Buildings with a map on the phone, and the current one (PRODUCT.md §4, D-0185). */
    private val _buildings = MutableStateFlow<List<SavedBuilding>>(emptyList())
    val buildings: StateFlow<List<SavedBuilding>> = _buildings.asStateFlow()
    private val _building = MutableStateFlow<SavedBuilding?>(null)
    val building: StateFlow<SavedBuilding?> = _building.asStateFlow()

    /** False until the saved buildings have been read, so the first screen is the right one. */
    private val _ready = MutableStateFlow(false)
    val ready: StateFlow<Boolean> = _ready.asStateFlow()

    /** The current building's map, downloaded on campus (D-0132); place search and live guidance use it. */
    private val _liveMap = MutableStateFlow<BuildingMap?>(null)
    val liveMap: StateFlow<BuildingMap?> = _liveMap.asStateFlow()
    private var livePlaces: PlaceSearch? = null
    private var liveRouter: Router? = null

    /** The live map's places by scene node (need answers name scene nodes), and the rehearsal's need stand-in. */
    private var livePlaceNav: Map<String, String> = emptyMap()
    private var livePlaceKind: Map<String, SceneKind> = emptyMap()

    /** What the current building's places offer, so Home shows only quick needs that can be met. */
    private val _quickNeeds = MutableStateFlow<Set<String>>(emptySet())
    val quickNeeds: StateFlow<Set<String>> = _quickNeeds.asStateFlow()
    private var rehearsalNeeds: FakeNeedService? = null

    /** Where need searches start: the start of the demo walk. */
    private var startNav: String = DEFAULT_START

    private val needCfg = NeedFlowConfig()

    /** The session id of this app run's need requests. */
    private val needSession = "app-" + UUID.randomUUID()
    private val _need = MutableStateFlow<NeedState?>(null)
    val need: StateFlow<NeedState?> = _need.asStateFlow()

    /** The last need search found the server out of reach (UX.md 5.2). */
    private val _needOffline = MutableStateFlow(false)
    val needOffline: StateFlow<Boolean> = _needOffline.asStateFlow()

    /** Checks the server while need search shows as offline, so the note clears once it is back (D-0225). */
    private var needProbe: Job? = null
    var needText: String = ""
        private set
    private var needQuery: NeedQuery? = null

    /** The current need answer is for the live map (server or rehearsal), not the demo. */
    private var needIsLive = false

    /** The newest belief of live guidance as need places, and when (elapsedRealtimeNanos). */
    private var lastBelief: Pair<Long, List<BeliefPlace>>? = null

    /** The plan was made without a position: ask again once guidance commits one (D-0204). */
    private var pendingReplan = false

    /** Places of the plan already tried ("Does not work"); a re-plan leaves them out. */
    private val tried = mutableSetOf<String>()
    private var beliefJob: Job? = null

    /** The arrival check at the current stop of a need's plan (UX.md 5.6). */
    private val _check = MutableStateFlow<ArrivalCheck?>(null)
    val check: StateFlow<ArrivalCheck?> = _check.asStateFlow()

    /** The place whose check has started, so each stop is checked once. */
    private var checkedPlace: String? = null
    private var viewJob: Job? = null

    private val _source = MutableStateFlow<GuidanceSource?>(null)
    val source: StateFlow<GuidanceSource?> = _source.asStateFlow()
    private var walkJob: Job? = null

    private val _livePlan = MutableStateFlow<LivePlan?>(null)
    val livePlan: StateFlow<LivePlan?> = _livePlan.asStateFlow()

    /** Developer: the start place of the home rehearsal, or null for the real server. */
    private val _rehearsalStart = (app as BeliefNavApplication).dev.rehearsalStart
    val rehearsalStart: StateFlow<String?> = _rehearsalStart.asStateFlow()

    /** Developer, process only: the prompt pilot's condition (S11.8, docs/18), null outside the pilot. */
    private val _pilotCondition = (app as BeliefNavApplication).dev.pilotCondition
    val pilotCondition: StateFlow<PromptPolicy?> = _pilotCondition.asStateFlow()

    fun setPilotCondition(c: PromptPolicy?) {
        _pilotCondition.value = c
    }

    /** Developer, process only: the rehearsal also answers with a look-alike floor (S11.6). */
    private val _rehearsalLookAlike = (app as BeliefNavApplication).dev.rehearsalLookAlike
    val rehearsalLookAlike: StateFlow<Boolean> = _rehearsalLookAlike.asStateFlow()

    fun setRehearsalLookAlike(on: Boolean) {
        _rehearsalLookAlike.value = on
    }

    /**
     * Developer (D-0183): record camera images during live guidance, for the
     * S10.7 registration walk. Held for the process only, so it is off
     * whenever the app starts and cannot be left on by accident.
     */
    private val _recordImages = (app as BeliefNavApplication).dev.recordImages
    val recordImages: StateFlow<Boolean> = _recordImages.asStateFlow()

    fun setRecordImages(on: Boolean) {
        _recordImages.value = on
    }

    /** Developer: the route server calls take now, campus Wi-Fi or the quick tunnel (D-0227). */
    fun serverRoute(): Route = routes.route()

    /** Developer: keeps a pasted tunnel address (null clears it); false when it is not a quick tunnel's address. */
    fun setTunnelUrl(url: String?): Boolean {
        val clean = url?.takeIf { it.isNotBlank() }?.let { ServerRoutes.tunnelUrlOrNull(it)?.toString() ?: return false }
        viewModelScope.launch { store.update { it.copy(tunnelUrl = clean) } }
        return true
    }

    /** Developer: copies the current building's map files into the reports folder; returns where, or null. */
    suspend fun exportMap(): String? {
        val id = _building.value?.buildingId ?: MapStore.BUILDING
        val dest = getApplication<Application>().getExternalFilesDir(null)?.let { File(it, REPORT_DIR) } ?: return null
        return withContext(Dispatchers.IO) { runCatching { maps.export(id, dest) }.getOrNull()?.absolutePath }
    }

    /** The live guidance that last ended at its destination, for the thank-you and feedback cards (UX.md 5.6a). */
    data class Arrival(
        val name: String,
        /** False when "Does not work" ended the plan. */
        val found: Boolean,
        val mapVersion: String,
        val place: String?,
        /** False after the rehearsal, whose answers are simulated. */
        val send: Boolean,
    )

    var arrival: Arrival? = null
        private set

    /** The plan being followed; the first stop is the current destination. */
    private val _stops = MutableStateFlow<List<Stop>>(emptyList())
    val stops: StateFlow<List<Stop>> = _stops.asStateFlow()

    init {
        viewModelScope.launch {
            val d = DemoData.load(getApplication())
            val r = Router(d.map.nav)
            demoRouter = r
            demoNeeds = FakeNeedService.ofScene(d.scene, r).also { if (_liveMap.value == null) _quickNeeds.value = it.affordances }
            demoPlaces =
                PlaceSearch(
                    d.map.places
                        ?.places
                        .orEmpty(),
                )
            startNav = d.walk.filterIsInstance<GroundTruth>().firstNotNullOfOrNull { it.placeNode } ?: DEFAULT_START
            _demo.value = d
        }
        viewModelScope.launch {
            val saved = withContext(Dispatchers.IO) { maps.buildings() }
            _buildings.value = saved
            // A map installed before buildings were chosen counts as chosen when it is the only one.
            val current = store.settings.first().currentBuilding ?: saved.singleOrNull()?.buildingId
            current?.takeIf { id -> saved.any { it.buildingId == id } }?.let { show(it) }
            _ready.value = true
            _building.value?.let { refreshLiveMap(it.buildingId) }
        }
    }

    private fun client(key: String): LocalizeClient {
        val q = QueryConfig()
        return LocalizeClient(campus.baseUrl, key, pinnedClient(campus, q.timeoutS), q)
    }

    /** On campus, installs the server's current map; off campus the request fails quietly and the installed one stays. */
    private suspend fun refreshLiveMap(buildingId: String) {
        val key = keys.read() ?: return
        val fresh =
            withContext(Dispatchers.IO) {
                runCatching {
                    val c = client(key)
                    val current = _liveMap.value?.mapVersion
                    if (c.building(buildingId).mapVersion == current) null else maps.download(c, buildingId).first
                }.getOrNull()
            }
        if (fresh != null && _building.value?.buildingId == buildingId) useLiveMap(fresh)
    }

    /** Makes an installed building the current one. */
    private suspend fun show(buildingId: String) {
        val map = withContext(Dispatchers.IO) { maps.installed(buildingId) } ?: return
        useLiveMap(map)
        _building.value = maps.saved(buildingId)
        store.update { it.copy(currentBuilding = buildingId) }
    }

    /** Switches to a saved building (offline), then refreshes its map when the server is in reach. */
    fun selectBuilding(buildingId: String) {
        viewModelScope.launch {
            show(buildingId)
            refreshLiveMap(buildingId)
        }
    }

    /**
     * Loads the building of a typed or scanned location code (D-0185): the
     * server resolves the code, then the map downloads, is checked and
     * becomes the current building.
     */
    suspend fun loadCode(text: String): CodeLoad {
        val code = parseLocationCode(text) ?: return CodeLoad.BadCode
        val key = keys.read() ?: return CodeLoad.NoKey
        return withContext(Dispatchers.IO) {
            val c = client(key)
            val found =
                try {
                    c.code(code) ?: return@withContext CodeLoad.UnknownCode
                } catch (_: Exception) {
                    return@withContext CodeLoad.Unreachable
                }
            val record = SavedBuilding(found.buildingId, found.name, found.code)
            runCatching { maps.download(c, found.buildingId, record) }.getOrNull() ?: return@withContext CodeLoad.Unreachable
            _buildings.value = maps.buildings()
            show(found.buildingId)
            CodeLoad.Loaded(record)
        }
    }

    private fun useLiveMap(m: BuildingMap) {
        val r = Router(m.nav)
        val places = m.places?.places.orEmpty()
        liveRouter = r
        livePlaces = PlaceSearch(places)
        livePlaceNav = places.associate { it.sceneNode to it.navNode }
        livePlaceKind = places.associate { it.sceneNode to it.kind }
        rehearsalNeeds = FakeNeedService.ofPlaces(places, r)
        _quickNeeds.value = rehearsalNeeds?.affordances.orEmpty()
        _liveMap.value = m
    }

    /** Asks for [text] (with the [answer] to a clarifying question); the results screen follows [need]. */
    fun askNeed(
        text: String,
        stepFree: Boolean,
        answer: String? = null,
    ) {
        val q = NeedQuery(text, answer, stepFree)
        needQuery = q
        needText = text
        _need.value = NeedState.Asking
        viewModelScope.launch {
            val s = ask(q)
            if (needQuery === q) _need.value = s
        }
    }

    private suspend fun ask(q: NeedQuery): NeedState {
        val map = _liveMap.value
        if (map == null) {
            needIsLive = false
            val d = _demo.value ?: return NeedState.Offline
            val svc = demoNeeds ?: return NeedState.Offline
            val start = BeliefPlace(startNav, d.map.nodes[startNav]?.floor ?: d.map.floors.first(), 1.0)
            return NeedState.Answered(svc.need(needRequest(q, listOf(start), d.map.mapVersion, needSession, ZonedDateTime.now())), true)
        }
        needIsLive = true
        val belief = freshBelief()
        val req = needRequest(q, belief, map.mapVersion, needSession, ZonedDateTime.now())
        val out = callNeed(req)
        val offline = out is ServiceOutcome.Unavailable || out is ServiceOutcome.Rejected
        setNeedOffline(offline)
        if (out is ServiceOutcome.MapChanged) _building.value?.let { refreshLiveMap(it.buildingId) }
        // Out of reach of the server, the phone matches the need to the map's place names (D-0213).
        val names = rehearsalNeeds
        if (offline && names != null) return NeedState.Answered(names.need(req), belief.isNotEmpty(), offline = true)
        return needState(out, positionKnown = belief.isNotEmpty())
    }

    private fun setNeedOffline(offline: Boolean) {
        _needOffline.value = offline
        needProbe?.cancel()
        if (offline) {
            needProbe =
                viewModelScope.launch {
                    if (waitForNeedService(needCfg) { needServiceReachable() }) _needOffline.value = false
                }
        }
    }

    /** Asked on Wi-Fi only: off campus the server cannot answer, so no check is sent. */
    private suspend fun needServiceReachable(): Boolean {
        if (wifi.sockets() == null) return false
        val key = keys.read() ?: return false
        return withContext(Dispatchers.IO) { runCatching { needServiceUp(client(key).health()) }.getOrDefault(false) }
    }

    /** The live belief when it is recent enough, else empty: position not known (D-0204). */
    private fun freshBelief(): List<BeliefPlace> {
        val (at, places) = lastBelief ?: return emptyList()
        return if ((SystemClock.elapsedRealtimeNanos() - at) / NS_PER_S <= needCfg.beliefMaxAgeS) places else emptyList()
    }

    /** The need service: the stand-in during the home rehearsal, else the server with the phone's key. */
    private suspend fun callNeed(req: NeedRequest): ServiceOutcome<NeedResponse> {
        if (_rehearsalStart.value != null) {
            val svc = rehearsalNeeds ?: return ServiceOutcome.Unavailable(null, "no places on the map")
            return ServiceOutcome.Answer(svc.need(req), 0.0)
        }
        val key = keys.read() ?: return ServiceOutcome.Rejected(HTTP_UNAUTHORIZED, "no device key")
        return withContext(Dispatchers.IO) {
            val q = QueryConfig()
            val e = campus
            runCatching {
                val client = NeedClient(e.baseUrl, key, pinnedClient(e, q.needTimeoutS, q.timeoutS), q)
                retryOnWifiLoss(wifi, q, routes::hasTunnel) { client.need(req) }
            }.getOrElse { ServiceOutcome.Unavailable(null, it.javaClass.simpleName) }
        }
    }

    /** The verifier: the server with the phone's key; the rehearsal cannot reach it, so there the person decides. */
    private suspend fun callVerify(
        meta: VerifyMeta,
        jpeg: ByteArray,
    ): ServiceOutcome<VerifyResponse> {
        if (_rehearsalStart.value != null) return ServiceOutcome.Unavailable(null, "rehearsal")
        val key = keys.read() ?: return ServiceOutcome.Rejected(HTTP_UNAUTHORIZED, "no device key")
        return withContext(Dispatchers.IO) {
            val q = QueryConfig()
            val e = campus
            runCatching {
                val client = NeedClient(e.baseUrl, key, pinnedClient(e, q.verifyTimeoutS, q.timeoutS), q)
                retryOnWifiLoss(wifi, q, routes::hasTunnel) { client.verify(meta, jpeg) }
            }.getOrElse { ServiceOutcome.Unavailable(null, it.javaClass.simpleName) }
        }
    }

    /**
     * Near a place of a need's plan, one frame of it goes to the verifier and
     * the server's step follows (docs/07 §6.3, D-0205). A named room is not
     * checked: the person reads its door plate.
     */
    private fun onView(
        guide: LiveGuide,
        v: GuidanceView,
    ) {
        if (v.state != GuidanceState.VERIFYING && v.state != GuidanceState.ARRIVED) return
        val stop = _stops.value.firstOrNull() ?: return
        val place = stop.place ?: return
        if (place == checkedPlace) return
        val r = (_need.value as? NeedState.Answered)?.response ?: return
        if (r.conformal == null) return
        val map = _liveMap.value ?: return
        checkedPlace = place
        val template = questionFor(livePlaceKind[place])
        val prior = r.candidates.firstOrNull { it.sceneNode == place }?.pSatisfy
        _check.value = ArrivalCheck.Checking(template)
        guide.takeCheckFrame { jpeg, ocr ->
            viewModelScope.launch {
                val out = callVerify(verifyMeta(place, template, prior, ocr, map.mapVersion), jpeg)
                if (_stops.value.firstOrNull()?.place != place) return@launch
                when (val c = checkOutcome(out, stop.name, template)) {
                    is ArrivalCheck.Failed -> failed(c)
                    else -> _check.value = c
                }
            }
        }
    }

    /**
     * The verifier failed the current place: guidance goes on to the next one
     * with a short note (UX.md 5.6). At the last place the note stays, so the
     * person can end or go to the help desk.
     */
    private fun failed(c: ArrivalCheck.Failed) {
        val next = _stops.value.getOrNull(1)
        if (next == null) {
            _check.value = c
            return
        }
        nextStop(_livePlan.value?.stepFree ?: false)
        val shown = c.copy(next = next.name)
        _check.value = shown
        viewModelScope.launch {
            delay((cfg.checkNoteS * MS_PER_S).toLong())
            if (_check.value === shown) _check.value = null
        }
    }

    /** Live guidance's belief: kept for the next need search, and the trigger of a pending re-plan. */
    private fun onBelief(s: BeliefSummary) {
        val places = needBelief(s, needCfg)
        if (places.isEmpty()) return
        lastBelief = SystemClock.elapsedRealtimeNanos() to places
        if (s.committed && pendingReplan) {
            pendingReplan = false
            replan(places)
        }
    }

    /**
     * Sends the need again from the committed position and follows the new
     * order for the places not yet tried (D-0204); a failed or changed answer
     * keeps the plan being followed.
     */
    private fun replan(places: List<BeliefPlace>) {
        val q = needQuery ?: return
        val map = _liveMap.value ?: return
        viewModelScope.launch {
            val out = callNeed(needRequest(q, places, map.mapVersion, needSession, ZonedDateTime.now(), tried))
            val r = (out as? ServiceOutcome.Answer)?.response ?: return@launch
            if (r.status != NeedStatus.OK || needQuery !== q || _livePlan.value == null) return@launch
            val stops = stopsOf(r, tried)
            if (stops.isEmpty()) return@launch
            _need.value = NeedState.Answered(r, positionKnown = true)
            val before = _stops.value.firstOrNull()?.nav
            _stops.value = stops
            if (stops.first().nav != before) (_source.value as? LiveGuide)?.setDestination(stops.first().nav)
        }
    }

    /** Places of the live map when one is installed, else of the demo map. */
    fun searchPlaces(query: String): List<PlaceSearch.Hit> = (livePlaces ?: demoPlaces)?.search(query).orEmpty()

    /** Places of the live map only, for the rehearsal start. */
    fun searchLivePlaces(query: String): List<PlaceSearch.Hit> = livePlaces?.search(query).orEmpty()

    fun setRehearsalStart(nav: String?) {
        _rehearsalStart.value = nav
    }

    /** Walking distance between two stops, rounded as shown (UX.md 8). */
    fun legDistance(
        from: Stop,
        to: Stop,
        stepFree: Boolean,
    ): Int? {
        val r = (if (_livePlan.value != null) liveRouter else demoRouter) ?: return null
        val m = r.route(from.nav, to.nav, RouteConstraints(stepFree))?.lengthM ?: return null
        return roundDistance(m, cfg)
    }

    private fun navOf(place: String): String? = if (needIsLive) livePlaceNav[place] else demoNeeds?.navNodeOf(place)

    private fun stopsOf(
        r: NeedResponse,
        tried: Set<String>,
    ): List<Stop> {
        val names = r.candidates.associate { it.sceneNode to it.name }
        return remainingOrder(r, tried).mapNotNull { id -> navOf(id)?.let { Stop(it, names[id] ?: id, id) } }
    }

    /** Guidance along the current results' plan; a plan made without a position is redone once guidance has one. */
    fun startPlan(stepFree: Boolean) {
        val s = _need.value as? NeedState.Answered ?: return
        tried.clear()
        startGuidance(stopsOf(s.response, emptySet()), stepFree, live = needIsLive)
        pendingReplan = needIsLive && !s.positionKnown
    }

    /** Whether the last need search names a help desk on the map, for [startHelpDesk]. */
    val helpDeskKnown: Boolean
        get() =
            (_need.value as? NeedState.Answered)
                ?.response
                ?.plan
                ?.fallback
                ?.let(::navOf) != null

    /** Guidance to the help desk of the current results, named [name]. */
    fun startHelpDesk(
        name: String,
        stepFree: Boolean,
    ) {
        val s = _need.value as? NeedState.Answered ?: return
        val nav = navOf(s.response.plan?.fallback ?: return) ?: return
        startGuidance(listOf(Stop(nav, name)), stepFree, live = needIsLive)
    }

    /**
     * Guidance to [stops]. Stops of the live map ([live]) run with the camera
     * once the guidance screen attaches it; demo stops play the recorded walk.
     */
    fun startGuidance(
        stops: List<Stop>,
        stepFree: Boolean,
        live: Boolean = false,
    ) {
        endGuidance()
        _stops.value = stops
        if (live && _liveMap.value != null) {
            _livePlan.value = LivePlan(stepFree, _rehearsalStart.value)
        } else {
            val d = _demo.value ?: return
            play(d, stops.firstOrNull()?.nav, stepFree)
        }
    }

    /** Place search results come from the live map when one is installed. */
    val placesAreLive: Boolean get() = livePlaces != null

    /**
     * The guidance screen's camera is running: start live guidance on [ar].
     * The rehearsal stand-in answers when a start is set, else the server with
     * the phone's key. [eventLog] (team phones) receives the engine input.
     */
    fun attachLive(
        ar: ArSession,
        eventLog: Boolean,
        lowVision: Boolean,
        colors: ArColors,
    ): LiveGuide? {
        val plan = _livePlan.value ?: return null
        val map = _liveMap.value ?: return null
        val dest = _stops.value.firstOrNull()?.nav
        val fixes =
            plan.rehearsalStart?.let { start ->
                FixSource.Rehearsal(RehearsalServer(map, start, startHeading(map, start, dest), lookAlike = _rehearsalLookAlike.value))
            }
                ?: keys.read()?.let { FixSource.Server(it, keys.deviceId, maps, campus) }
                ?: return null
        val stamp = DateTimeFormatter.ofPattern(STAMP).withZone(ZoneOffset.UTC).format(Instant.now())
        val kind =
            when {
                plan.rehearsalStart != null -> "rehearsal"
                _pilotCondition.value != null -> "pilot"
                else -> "guide"
            }
        val log =
            if (eventLog) {
                getApplication<Application>()
                    .getExternalFilesDir(
                        null,
                    )?.let { File(it, "$REPORT_DIR/$kind-${Build.MODEL}-$stamp-events.jsonl") }
            } else {
                null
            }
        val app = getApplication<Application>()
        val recorder =
            if (_recordImages.value) {
                val floor = dest?.let { map.nodes[it]?.floor } ?: map.floors.first()
                val plan = SessionPlan(SessionKind.TEST, map.buildingId, floor, "$kind-$stamp", appVersion())
                app
                    .getExternalFilesDir(
                        null,
                    )?.let { CaptureRecorder(app, ar, CaptureSettings(depth = false), plan, File(it, SESSIONS_DIR)) }
            } else {
                null
            }
        val guide =
            LiveGuide(
                ar,
                map,
                dest,
                plan.stepFree,
                fixes,
                "$kind-$stamp",
                Build.MODEL,
                appVersion(),
                colors,
                lowVision,
                log,
                recorder,
                { runCatching { Thermal.of(getApplication(), ar.cfg) }.getOrNull() },
                cfg,
                decision = DecisionConfig(promptPolicy = _pilotCondition.value ?: PromptPolicy.INFO_GAIN),
            )
        guide.start()
        _source.value = guide
        beliefJob?.cancel()
        beliefJob = viewModelScope.launch { guide.belief.collect { s -> s?.let(::onBelief) } }
        viewJob?.cancel()
        viewJob = viewModelScope.launch { guide.view.collect { v -> v?.let { onView(guide, it) } } }
        return guide
    }

    /** The rehearsal looks along the first leg of the route, so the route starts ahead of the phone. */
    private fun startHeading(
        map: BuildingMap,
        start: String,
        dest: String?,
    ): Double {
        val nodes = dest?.let { liveRouter?.route(start, it)?.nodes }.orEmpty()
        if (nodes.size < 2) return 0.0
        val a = map.position(nodes[0])
        val b = map.position(nodes[1])
        // Heading h looks along (-sin h, 0, -cos h), as frames.viewDirection.
        return atan2(-(b.x - a.x), -(b.z - a.z))
    }

    /** The guidance screen left: stop [guide] if it is still the running one. */
    fun detachLive(guide: LiveGuide) {
        guide.stop()
        if (_source.value === guide) _source.value = null
    }

    /** The demo walk to its own recorded destination. */
    fun startDemoWalk(stepFree: Boolean) {
        val d = _demo.value ?: return
        endGuidance()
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

    /**
     * "Works" or "Does not work" (also Yes or No) at the current stop. At a
     * place of a need's plan the answer goes to the server for the change
     * flags (docs/06 §2.6b, D-0221); then guidance ends or goes on.
     */
    fun answerStop(
        works: Boolean,
        stepFree: Boolean,
    ): AfterAnswer {
        val stop = _stops.value.firstOrNull()
        val place = stop?.place
        val version = _liveMap.value?.mapVersion?.takeIf { _livePlan.value != null }
        // The demo and the rehearsal answer with simulated positions: nothing of theirs is sent.
        val send = version != null && _livePlan.value?.rehearsalStart == null
        if (send && version != null && place != null) {
            post(arrivalFeedback(place, questionFor(livePlaceKind[place]), works, version))
        }
        val last = works || _stops.value.size <= 1
        if (works) endGuidance() else nextStop(stepFree)
        if (!last) return AfterAnswer.GOING_ON
        arrival = version?.let { Arrival(stop?.name.orEmpty(), works, it, place, send) }
        return if (version != null) AfterAnswer.ENDED_LIVE else AfterAnswer.ENDED
    }

    /** True when the feedback card follows the rehearsal, whose answers are not sent. */
    val feedbackRehearsal: Boolean get() = arrival?.send == false

    /** The feedback page's answers, given after the person agreed (UX.md 5.6a). */
    fun sendSurvey(answers: SurveyAnswers) {
        val a = arrival?.takeIf { it.send } ?: return
        surveyFeedback(answers, a.place, a.mapVersion, cfg.feedbackMaxChars)?.let(::post)
    }

    /** Sends a feedback record in the background; off campus the record is lost, never retried (D-0221). */
    private fun post(req: FeedbackRequest) {
        viewModelScope.launch {
            val key = keys.read() ?: return@launch
            withContext(Dispatchers.IO) {
                val q = QueryConfig()
                val e = campus
                runCatching { NeedClient(e.baseUrl, key, pinnedClient(e, q.timeoutS), q).feedback(req) }
            }
        }
    }

    /** "Does not work": move on to the next stop of the plan. */
    fun nextStop(stepFree: Boolean) {
        _stops.value
            .firstOrNull()
            ?.place
            ?.let { tried += it }
        _check.value = null
        val rest = _stops.value.drop(1)
        _stops.value = rest
        if (rest.isEmpty()) {
            endGuidance()
            return
        }
        when (val s = _source.value) {
            is LiveGuide -> {
                s.setDestination(rest.first().nav)
                // The server solves the plan again from here over the places not yet tried (D-0205).
                if (needIsLive) freshBelief().takeIf { it.isNotEmpty() }?.let(::replan)
            }

            else -> {
                val d = _demo.value ?: return
                play(d, rest.first().nav, stepFree)
            }
        }
    }

    fun endGuidance() {
        walkJob?.cancel()
        walkJob = null
        beliefJob?.cancel()
        beliefJob = null
        viewJob?.cancel()
        viewJob = null
        pendingReplan = false
        _check.value = null
        checkedPlace = null
        (_source.value as? LiveGuide)?.stop()
        _source.value = null
        _livePlan.value = null
    }

    override fun onCleared() {
        endGuidance()
    }

    private fun play(
        d: DemoData,
        destination: String?,
        stepFree: Boolean,
    ) {
        walkJob?.cancel()
        val w = DemoWalk(d, destination, stepFree, cfg)
        _source.value = w
        walkJob = viewModelScope.launch { w.run() }
    }

    private fun appVersion(): String {
        val app = getApplication<Application>()
        return runCatching { app.packageManager.getPackageInfo(app.packageName, 0).versionName }.getOrNull() ?: UNKNOWN_VERSION
    }

    private companion object {
        const val DEFAULT_START = "F5-C-03"
        const val REPORT_DIR = "reports"

        /** Where capture mode keeps sessions; `tools/pull-sessions.sh` copies them. */
        const val SESSIONS_DIR = "sessions"
        const val STAMP = "yyyyMMdd-HHmmss"
        const val UNKNOWN_VERSION = "unknown"
        const val HTTP_UNAUTHORIZED = 401
        const val NS_PER_S = 1e9
        const val MS_PER_S = 1000.0
    }
}
