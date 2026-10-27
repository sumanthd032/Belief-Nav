package org.beliefnav.contracts.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Online API models (docs/06 §2.2, §2.5, §2.6), mirroring
// beliefnav_core.schemas.api. Images travel as multipart JPEG next to the
// *Meta JSON part. UUIDs and timestamps with a zone are strings.

@Serializable
enum class Priority { NORMAL, ACTIVE, COLD }

/** Pinhole intrinsics rescaled to the sent image size. */
@Serializable
data class Intrinsics(
    val fx: Double,
    val fy: Double,
    val cx: Double,
    val cy: Double,
    val w: Int,
    val h: Int,
)

@Serializable
data class OcrString(
    val text: String,
    val conf: Double,
    /** x0, y0, x1, y1 in pixels. */
    val box: List<Double>,
)

@Serializable
data class WifiObservation(
    @SerialName("bssid_hash") val bssidHash: String,
    val rssi: Double,
    /** MHz. */
    val freq: Int,
    @SerialName("age_ms") val ageMs: Long,
)

@Serializable
data class LocalizePrior(
    val floors: List<Int> = emptyList(),
    val places: List<String> = emptyList(),
)

/** JSON part of `POST /v1/localize`. */
@Serializable
data class LocalizeMeta(
    @SerialName("map_version") val mapVersion: String,
    @SerialName("device_id") val deviceId: String,
    @SerialName("request_id") val requestId: String,
    val priority: Priority,
    /** ARCore frame timestamp of the sent image. */
    @SerialName("t_ns") val tNs: Long,
    val intrinsics: Intrinsics,
    /** ARCore camera pose T_{A<-C_gl} at [tNs], row by row. */
    @SerialName("T_A_Cgl") val arFromCamGl: List<Double>,
    /** Unit gravity in the C_gl camera frame. */
    @SerialName("gravity_Cgl") val gravityCamGl: List<Double>,
    val ocr: List<OcrString> = emptyList(),
    val wifi: List<WifiObservation>? = null,
    val prior: LocalizePrior? = null,
    @SerialName("previous_request_id") val previousRequestId: String? = null,
)

@Serializable
data class LocalizeLatency(
    val retrieval: Double,
    val matching: Double,
    val pnp: Double,
    val total: Double,
)

@Serializable
data class LocalizeHypothesis(
    /** Camera pose in the map, T_{M<-C_cv}, row by row. */
    @SerialName("T_M_Ccv") val mapFromCamCv: List<Double>,
    val cov6: List<Double>,
    val floor: Int,
    @SerialName("place_node") val placeNode: String,
    val inliers: Int,
    @SerialName("inlier_ratio") val inlierRatio: Double,
    @SerialName("retrieval_sim") val retrievalSim: Double,
    @SerialName("alias_margin") val aliasMargin: Double,
    @SerialName("reproj_px") val reprojPx: Double,
    @SerialName("p_correct") val pCorrect: Double,
)

@Serializable
enum class EmptyReason { LOW_TEXTURE, NO_OVERLAP }

/** The calibrator behind every p_correct of a response; the belief compares p_correct with this base rate. */
@Serializable
data class FixCalibrator(
    @SerialName("p_correct_version") val pCorrectVersion: String,
    @SerialName("prior_correct") val priorCorrect: Double,
)

@Serializable
data class LocalizeResponse(
    @SerialName("request_id") val requestId: String,
    @SerialName("map_version") val mapVersion: String,
    @SerialName("latency_ms") val latencyMs: LocalizeLatency,
    /** Sorted by p_correct, best first. */
    val hypotheses: List<LocalizeHypothesis>,
    val reason: EmptyReason? = null,
    /** Absent when p_correct is the uncalibrated prior. */
    val calibrator: FixCalibrator? = null,
)

/** Body of an HTTP 409: the phone must download the current bundle. */
@Serializable
data class MapVersionConflict(
    val error: String = "map_version_mismatch",
    @SerialName("current_map_version") val currentMapVersion: String,
)

@Serializable
enum class HealthStatus { OK, DEGRADED }

@Serializable
data class HealthResponse(
    val status: HealthStatus,
    @SerialName("server_version") val serverVersion: String,
    /** Building id to map version. */
    @SerialName("map_versions") val mapVersions: Map<String, String>,
    @SerialName("model_hashes") val modelHashes: Map<String, String> = emptyMap(),
    val localization: List<LocalizationHealth> = emptyList(),
    /** The quick tunnel's public address while it runs (D-0227); phones learn it on the campus path. */
    @SerialName("tunnel_url") val tunnelUrl: String? = null,
)

/** One map version known to the localization service. */
@Serializable
data class LocalizationHealth(
    @SerialName("building_id") val buildingId: String,
    @SerialName("map_version") val mapVersion: String,
    val current: Boolean,
    val loaded: Boolean,
    /** p_correct and covariance files exist. */
    val calibrated: Boolean,
    /** prior-v0 when not fitted. */
    @SerialName("p_correct_version") val pCorrectVersion: String,
    @SerialName("cov_inflation") val covInflation: Double,
    /** Version the calibrators were carried from. */
    @SerialName("calibrators_from") val calibratorsFrom: String? = null,
)

/** The building a location code points to (D-0185): what a QR poster holds and a visitor types. */
@Serializable
data class LocationCode(
    val code: String,
    @SerialName("building_id") val buildingId: String,
    val name: String,
)

/** The current map of a building and its client bundle (docs/08 §9). */
@Serializable
data class BuildingInfo(
    @SerialName("building_id") val buildingId: String,
    @SerialName("map_version") val mapVersion: String,
    val floors: List<Int>,
    @SerialName("bundle_bytes") val bundleBytes: Long,
    @SerialName("bundle_sha256") val bundleSha256: String,
)

@Serializable
data class NeedConstraints(
    @SerialName("step_free") val stepFree: Boolean = false,
    @SerialName("avoid_stairs") val avoidStairs: Boolean = false,
)

/** One belief component as the need service sees it: place and weight. */
@Serializable
data class BeliefPlace(
    @SerialName("place_node") val placeNode: String,
    val floor: Int,
    val weight: Double,
)

@Serializable
data class NeedRequest(
    @SerialName("request_id") val requestId: String,
    @SerialName("session_id") val sessionId: String,
    @SerialName("map_version") val mapVersion: String,
    val text: String,
    val lang: String = "en",
    @SerialName("time_local") val timeLocal: String,
    val belief: List<BeliefPlace>,
    val constraints: NeedConstraints = NeedConstraints(),
    val alpha: Double = 0.1,
    @SerialName("clarification_answer") val clarificationAnswer: String? = null,
    /** Places of this search already tried; the plan is solved over the rest (docs/07 §6.3). */
    val tried: List<String> = emptyList(),
)

@Serializable
enum class NeedStatus { OK, CLARIFY, EMPTY }

@Serializable
data class NeedCandidate(
    @SerialName("scene_node") val sceneNode: String,
    val name: String,
    val floor: Int,
    @SerialName("s_semantic") val sSemantic: Double,
    @SerialName("a_avail") val aAvail: Double,
    @SerialName("p_satisfy") val pSatisfy: Double,
    val explanation: String,
    @SerialName("dist_m") val distM: Double,
)

@Serializable
data class ConformalInfo(
    val alpha: Double,
    val qhat: Double,
    val set: List<String>,
    @SerialName("need_class") val needClass: String,
)

@Serializable
data class NeedPlan(
    val order: List<String>,
    @SerialName("expected_cost_m") val expectedCostM: Double,
    val fallback: String,
)

@Serializable
data class NeedResponse(
    @SerialName("request_id") val requestId: String,
    val status: NeedStatus,
    @SerialName("clarifying_question") val clarifyingQuestion: String? = null,
    val options: List<String>? = null,
    val candidates: List<NeedCandidate> = emptyList(),
    val conformal: ConformalInfo? = null,
    val plan: NeedPlan? = null,
)

@Serializable
enum class QuestionTemplate { OPEN, PRESENT, WORKING, FREE_SEAT }

/** JSON part of `POST /v1/verify`. */
@Serializable
data class VerifyMeta(
    @SerialName("request_id") val requestId: String,
    @SerialName("map_version") val mapVersion: String,
    @SerialName("scene_node") val sceneNode: String,
    @SerialName("question_template") val questionTemplate: QuestionTemplate,
    val ocr: List<OcrString> = emptyList(),
    /** The place's p_satisfy in the plan being followed; the server turns it into the posterior and the next step (docs/07 §6.3). */
    val prior: Double? = null,
)

@Serializable
enum class VerifyAnswer { YES, NO, UNSURE }

/** What the phone does after a check (docs/07 §6.3): confirm the arrival, ask the person with one tap, or go on to the next place. */
@Serializable
enum class VerifyNext { ARRIVED, ASK, NEXT }

@Serializable
data class VerifyResponse(
    @SerialName("request_id") val requestId: String,
    @SerialName("p_yes") val pYes: Double,
    val answer: VerifyAnswer,
    val evidence: String,
    /** The person decides when a server without this field answers. */
    val next: VerifyNext = VerifyNext.ASK,
    /** P(the place satisfies | answer) from the request's prior. */
    @SerialName("p_after") val pAfter: Double? = null,
)

@Serializable
enum class FeedbackKind { ARRIVAL, SURVEY }

@Serializable
enum class ArrivalAnswer { WORKS, DOES_NOT_WORK }

/** An answer to "Was anything different from the app?"; none is "No". */
@Serializable
enum class BuildingChange { PLACE_MOVED_OR_CLOSED, PATH_BLOCKED, NAME_OR_SIGN_WRONG }

/** `POST /v1/feedback` (S14.8, D-0221): an arrival answer, or ratings and a suggestion given with consent; no device identifier. */
@Serializable
data class FeedbackRequest(
    @SerialName("request_id") val requestId: String,
    @SerialName("map_version") val mapVersion: String,
    val kind: FeedbackKind,
    /** Scene node: the place answered (ARRIVAL) or the destination (SURVEY). */
    val place: String? = null,
    @SerialName("question_template") val questionTemplate: QuestionTemplate? = null,
    val answer: ArrivalAnswer? = null,
    val consent: Boolean = false,
    /** How easy was it to find your way? 1 to 5. */
    @SerialName("ease_rating") val easeRating: Int? = null,
    /** How clear were the directions? 1 to 5. */
    @SerialName("directions_rating") val directionsRating: Int? = null,
    /** Was anything different from the app? An empty list is "No". */
    val changes: List<BuildingChange>? = null,
    val suggestion: String? = null,
)
