package org.beliefnav.app.ui

import android.app.Application
import android.os.Build
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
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
import org.beliefnav.app.guidance.roundDistance
import org.beliefnav.app.live.FixSource
import org.beliefnav.app.live.LiveGuide
import org.beliefnav.app.live.MapStore
import org.beliefnav.app.live.RehearsalServer
import org.beliefnav.app.live.SavedBuilding
import org.beliefnav.app.live.parseLocationCode
import org.beliefnav.app.need.FakeNeedService
import org.beliefnav.app.settings.DeviceKeyStore
import org.beliefnav.ar.ArSession
import org.beliefnav.ar.Thermal
import org.beliefnav.capture.CaptureRecorder
import org.beliefnav.capture.CaptureSettings
import org.beliefnav.capture.SessionPlan
import org.beliefnav.contracts.api.NeedResponse
import org.beliefnav.contracts.capture.SessionKind
import org.beliefnav.contracts.config.DecisionConfig
import org.beliefnav.contracts.config.PromptPolicy
import org.beliefnav.contracts.config.QueryConfig
import org.beliefnav.contracts.eventlog.GroundTruth
import org.beliefnav.map.BuildingMap
import org.beliefnav.net.LocalizeClient
import org.beliefnav.net.ServerEndpoint
import org.beliefnav.net.pinnedClient
import org.beliefnav.routing.PlaceSearch
import org.beliefnav.routing.RouteConstraints
import org.beliefnav.routing.Router
import java.io.File
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import kotlin.math.atan2

/** A stop of the plan: navigation node and display name. */
data class Stop(
    val nav: String,
    val name: String,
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
    private var needs: FakeNeedService? = null
    private var demoPlaces: PlaceSearch? = null
    private var demoRouter: Router? = null

    private val maps = MapStore(app.filesDir)
    private val keys = DeviceKeyStore(app)
    private val store = (app as BeliefNavApplication).settings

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

    /** Where need searches start: the start of the demo walk. */
    private var startNav: String = DEFAULT_START

    private val _response = MutableStateFlow<NeedResponse?>(null)
    val response: StateFlow<NeedResponse?> = _response.asStateFlow()
    var needText: String = ""
        private set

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

    /** Developer: copies the current building's map files into the reports folder; returns where, or null. */
    suspend fun exportMap(): String? {
        val id = _building.value?.buildingId ?: MapStore.BUILDING
        val dest = getApplication<Application>().getExternalFilesDir(null)?.let { File(it, REPORT_DIR) } ?: return null
        return withContext(Dispatchers.IO) { runCatching { maps.export(id, dest) }.getOrNull()?.absolutePath }
    }

    /** The plan being followed; the first stop is the current destination. */
    private val _stops = MutableStateFlow<List<Stop>>(emptyList())
    val stops: StateFlow<List<Stop>> = _stops.asStateFlow()

    init {
        viewModelScope.launch {
            val d = DemoData.load(getApplication())
            val r = Router(d.map.nav)
            demoRouter = r
            needs = FakeNeedService(d.scene, r)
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
        val endpoint = ServerEndpoint.CAMPUS
        return LocalizeClient(endpoint.baseUrl, key, pinnedClient(endpoint, q.timeoutS), q)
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
        liveRouter = Router(m.nav)
        livePlaces = PlaceSearch(m.places?.places.orEmpty())
        _liveMap.value = m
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
                ?: keys.read()?.let { FixSource.Server(it, keys.deviceId, maps) }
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

    /** "Does not work": move on to the next stop of the plan. */
    fun nextStop(stepFree: Boolean) {
        val rest = _stops.value.drop(1)
        _stops.value = rest
        if (rest.isEmpty()) {
            endGuidance()
            return
        }
        when (val s = _source.value) {
            is LiveGuide -> {
                s.setDestination(rest.first().nav)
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
    }
}
