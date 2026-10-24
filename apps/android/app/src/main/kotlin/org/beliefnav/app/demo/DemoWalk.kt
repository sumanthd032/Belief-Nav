package org.beliefnav.app.demo

import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.beliefnav.app.UiConfig
import org.beliefnav.app.guidance.Glance
import org.beliefnav.app.guidance.GuidanceSource
import org.beliefnav.app.guidance.GuidanceView
import org.beliefnav.app.guidance.MapPose
import org.beliefnav.app.guidance.RouteAhead
import org.beliefnav.app.guidance.guidanceView
import org.beliefnav.app.guidance.mapPoseOf
import org.beliefnav.app.guidance.routeAhead
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.GroundTruth
import org.beliefnav.contracts.eventlog.UserAction
import org.beliefnav.contracts.eventlog.UserActionKind
import org.beliefnav.decision.EngineSession

/**
 * Plays the recorded walk through the real engine at walking speed (S4.3):
 * every event goes through [EngineSession] exactly as on a live phone, and
 * every decision becomes a [GuidanceView]. The recorded walk keeps its own
 * path; a different destination changes the instructions, not the walk.
 */
class DemoWalk(
    private val demo: DemoData,
    private val destination: String?,
    private val stepFree: Boolean,
    private val cfg: UiConfig = UiConfig(),
) : GuidanceSource {
    private val _view = MutableStateFlow<GuidanceView?>(null)
    override val view: StateFlow<GuidanceView?> = _view.asStateFlow()
    private val _pose = MutableStateFlow<MapPose?>(null)
    override val pose: StateFlow<MapPose?> = _pose.asStateFlow()
    private val _ahead = MutableStateFlow<RouteAhead?>(null)
    override val ahead: StateFlow<RouteAhead?> = _ahead.asStateFlow()
    private val _finished = MutableStateFlow(false)
    override val finished: StateFlow<Boolean> = _finished.asStateFlow()
    override val glance: StateFlow<Glance> = MutableStateFlow(Glance.RAISED).asStateFlow()

    @Volatile
    override var paused: Boolean = false

    suspend fun run() {
        val session =
            EngineSession(demo.map, stepFree = stepFree, destination = destination, device = "demo", appVersion = "app-demo")
        val events =
            demo.walk.filterNot {
                it is GroundTruth ||
                    (destination != null && it is UserAction && it.action == UserActionKind.DESTINATION_SELECTED)
            }
        var prev = events.firstOrNull()?.tNs ?: return
        for (e in events) {
            var wait = ((e.tNs - prev) / NS_PER_MS / cfg.demoSpeed).toLong()
            prev = e.tNs
            while (wait > 0 || paused) {
                delay(TICK_MS)
                if (!paused) wait -= TICK_MS
            }
            for (out in session.feed(e)) {
                if (out !is DecisionEvent) continue
                val dest = out.destination ?: destination
                val ahead = dest?.let { routeAhead(session, demo.map, it) }
                _ahead.value = ahead
                _view.value = guidanceView(out, session.belief.floorPosterior(), ahead, _view.value, cfg)
                _pose.value = mapPoseOf(session, demo.map, dest)
            }
        }
        _finished.value = true
    }

    private companion object {
        const val NS_PER_MS = 1e6
        const val TICK_MS = 50L
    }
}
