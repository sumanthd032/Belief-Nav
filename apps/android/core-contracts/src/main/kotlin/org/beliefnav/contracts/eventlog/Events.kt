package org.beliefnav.contracts.eventlog

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.LocalizeResponse
import org.beliefnav.contracts.api.NeedRequest
import org.beliefnav.contracts.api.NeedResponse
import org.beliefnav.contracts.api.OcrString
import org.beliefnav.contracts.api.Priority
import org.beliefnav.contracts.api.VerifyMeta
import org.beliefnav.contracts.api.VerifyResponse
import org.beliefnav.contracts.api.WifiObservation
import org.beliefnav.contracts.belief.BeliefSummary
import org.beliefnav.contracts.belief.Pose4Msg

// Event logs for replay (ARCHITECTURE §7.4), mirroring
// beliefnav_core.schemas.eventlog. One event per line; the first is a
// session_start; tNs is in the ARCore time base and never decreases.

@Serializable
sealed class Event {
    /** ARCore time base. */
    abstract val tNs: Long
}

@Serializable
enum class SessionMode { USER, CAPTURE, STUDY, SIMULATION }

@Serializable
@SerialName("session_start")
data class SessionStart(
    @SerialName("t_ns") override val tNs: Long,
    @SerialName("schema_version") val schemaVersion: String,
    @SerialName("session_id") val sessionId: String,
    val mode: SessionMode,
    val device: String,
    @SerialName("app_version") val appVersion: String,
    @SerialName("map_version") val mapVersion: String? = null,
    @SerialName("config_hashes") val configHashes: Map<String, String> = emptyMap(),
    val configs: Map<String, JsonObject>? = null,
) : Event()

@Serializable
@SerialName("clock_pair")
data class ClockPairEvent(
    @SerialName("t_ns") override val tNs: Long,
    /** SystemClock.elapsedRealtimeNanos(). */
    @SerialName("boot_ns") val bootNs: Long,
    /** System.nanoTime(). */
    @SerialName("mono_ns") val monoNs: Long,
) : Event()

@Serializable
enum class TrackingState { TRACKING, PAUSED, STOPPED }

@Serializable
@SerialName("ar_pose")
data class ArPose(
    @SerialName("t_ns") override val tNs: Long,
    @SerialName("T_A_Cgl") val arFromCamGl: List<Double>,
    val tracking: TrackingState,
) : Event()

@Serializable
@SerialName("tracking_change")
data class TrackingChange(
    @SerialName("t_ns") override val tNs: Long,
    val state: TrackingState,
    @SerialName("failure_reason") val failureReason: String? = null,
) : Event()

@Serializable
@SerialName("localize_sent")
data class LocalizeSent(
    @SerialName("t_ns") override val tNs: Long,
    @SerialName("request_id") val requestId: String,
    val priority: Priority,
    @SerialName("frame_t_ns") val frameTNs: Long,
    /** ARCore pose of the sent frame. */
    @SerialName("T_A_Cgl") val arFromCamGl: List<Double>,
    @SerialName("high_res") val highRes: Boolean = false,
) : Event()

@Serializable
@SerialName("localize_result")
data class LocalizeResult(
    @SerialName("t_ns") override val tNs: Long,
    @SerialName("request_id") val requestId: String,
    @SerialName("http_status") val httpStatus: Int,
    @SerialName("rtt_ms") val rttMs: Double,
    val response: LocalizeResponse? = null,
    val error: String? = null,
) : Event()

@Serializable
@SerialName("ocr")
data class OcrResult(
    @SerialName("t_ns") override val tNs: Long,
    @SerialName("frame_t_ns") val frameTNs: Long,
    @SerialName("high_res") val highRes: Boolean = false,
    val strings: List<OcrString>,
) : Event()

@Serializable
@SerialName("wifi_scan")
data class WifiScan(
    @SerialName("t_ns") override val tNs: Long,
    val observations: List<WifiObservation>,
) : Event()

@Serializable
enum class MotionKind { STAIRS, LIFT }

@Serializable
@SerialName("motion")
data class MotionEvent(
    @SerialName("t_ns") override val tNs: Long,
    val kind: MotionKind,
    @SerialName("start_t_ns") val startTNs: Long,
    @SerialName("end_t_ns") val endTNs: Long,
    @SerialName("dy_m") val dyM: Double,
) : Event()

@Serializable
enum class UserActionKind {
    FLOOR_ANSWER,
    PROMPT_ALIGNED,
    PROMPT_DISMISSED,
    DESTINATION_SELECTED,
    NEED_SUBMITTED,
    CLARIFICATION_ANSWERED,
    ARRIVAL_CONFIRMED,
    ARRIVAL_REJECTED,
    CANCELLED,
}

@Serializable
@SerialName("user_action")
data class UserAction(
    @SerialName("t_ns") override val tNs: Long,
    val action: UserActionKind,
    val value: String? = null,
) : Event()

@Serializable
@SerialName("need_plan")
data class NeedPlanEvent(
    @SerialName("t_ns") override val tNs: Long,
    val request: NeedRequest,
    val response: NeedResponse,
) : Event()

@Serializable
@SerialName("verify")
data class VerifyOutcome(
    @SerialName("t_ns") override val tNs: Long,
    val request: VerifyMeta,
    val response: VerifyResponse,
) : Event()

/** Belief after an update: written by the app and by the replay runner. */
@Serializable
@SerialName("belief")
data class BeliefUpdate(
    @SerialName("t_ns") override val tNs: Long,
    val summary: BeliefSummary,
) : Event()

/** Actions of the decision layer (docs/07 §8). */
@Serializable
enum class DecisionAction { INITIALIZE, DISAMBIGUATE, ROBUST_GUIDE, GUIDE, VERIFY, ASK, ARRIVED }

/** States of the guidance state machine (ARCHITECTURE.md §10). */
@Serializable
enum class GuidanceState { LOCATING, AMBIGUOUS, PROMPTING, ROBUST_GUIDE, COMMITTED, REALIGNING, VERIFYING, ARRIVED, DEGRADED }

/** A camera prompt: turn by [yawOffsetDeg] from the current heading. */
@Serializable
data class PromptInfo(
    @SerialName("yaw_offset_deg") val yawOffsetDeg: Double,
    @SerialName("expected_ig_bits") val expectedIgBits: Double,
    @SerialName("cost_s") val costS: Double,
    val label: String? = null,
)

/** Turn by [turnDeg] (positive is left), then walk [distanceM]. */
@Serializable
data class PrefixStep(
    @SerialName("turn_deg") val turnDeg: Double,
    @SerialName("distance_m") val distanceM: Double,
)

@Serializable
data class PrefixInfo(
    val steps: List<PrefixStep>,
    @SerialName("length_m") val lengthM: Double,
)

/** Output of the decision layer: written by the app and the replay runner. */
@Serializable
@SerialName("decision")
data class DecisionEvent(
    @SerialName("t_ns") override val tNs: Long,
    val action: DecisionAction,
    val state: GuidanceState,
    val destination: String? = null,
    val prompt: PromptInfo? = null,
    val prefix: PrefixInfo? = null,
    @SerialName("route_length_m") val routeLengthM: Double? = null,
    @SerialName("committed_floor") val committedFloor: Int? = null,
    /** The rate-limited T_{M<-A} the guidance is drawn with (docs/07 §2.5), while committed. */
    @SerialName("render_T_M_A") val renderMapFromAr: Pose4Msg? = null,
    /** The one-tap floor question after a lift (docs/07 §3.4c): the floors offered, while it is open. */
    @SerialName("floor_question") val floorQuestion: List<Int>? = null,
) : Event()

@Serializable
enum class TruthSource { SIMULATED, SURVEYED }

/** True state, in simulated or surveyed sessions only. */
@Serializable
@SerialName("ground_truth")
data class GroundTruth(
    @SerialName("t_ns") override val tNs: Long,
    val source: TruthSource,
    val floor: Int,
    @SerialName("place_node") val placeNode: String? = null,
    @SerialName("T_M_A") val mapFromAr: List<Double>? = null,
) : Event()

@Serializable
@SerialName("session_end")
data class SessionEnd(
    @SerialName("t_ns") override val tNs: Long,
    val reason: String,
) : Event()

class EventLogException(
    message: String,
) : IllegalArgumentException(message)

/** Reads and writes JSON-lines event logs. */
object EventLog {
    fun parseLine(line: String): Event = ContractJson.decodeFromString(Event.serializer(), line)

    fun formatLine(event: Event): String = ContractJson.encodeToString(Event.serializer(), event)

    fun check(events: List<Event>) {
        if (events.firstOrNull() !is SessionStart) throw EventLogException("an event log starts with session_start")
        events.zipWithNext().forEach { (prev, cur) ->
            if (cur.tNs < prev.tNs) throw EventLogException("t_ns decreases at ${cur::class.simpleName}")
        }
    }

    fun parse(text: String): List<Event> =
        text
            .lineSequence()
            .filter { it.isNotBlank() }
            .map(::parseLine)
            .toList()
            .also(::check)

    fun format(events: List<Event>): String {
        check(events)
        return events.joinToString("") { formatLine(it) + "\n" }
    }
}
