package org.beliefnav.contracts.map

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Map products (docs/06 §2.3 and §2.4, docs/08 §5 to §9), mirroring
// beliefnav_core.schemas.maps. ViewSignatureSet is the logical JSON form of the
// bundle's binary view_signatures.bin.

@Serializable
enum class NavNodeKind { CORRIDOR, JUNCTION, DOOR, POI, STAIRS, LIFT, ENTRANCE }

@Serializable
data class NavNode(
    val id: String,
    val floor: Int,
    val xyz: List<Double>,
    val kind: NavNodeKind,
    @SerialName("scene_node") val sceneNode: String? = null,
)

@Serializable
enum class EdgeKind { WALK, STAIRS, LIFT, RAMP }

@Serializable
data class NavEdge(
    val id: String,
    val u: String,
    val v: String,
    @SerialName("length_m") val lengthM: Double,
    val bidirectional: Boolean = true,
    val accessible: Boolean,
    @SerialName("width_m") val widthM: Double,
    @SerialName("floor_change") val floorChange: Int,
    val kind: EdgeKind,
    /** Mean localizability along the edge. */
    @SerialName("L_mean") val localizabilityMean: Double,
)

@Serializable
data class NavGraph(
    @SerialName("schema_version") val schemaVersion: String,
    @SerialName("building_id") val buildingId: String,
    @SerialName("map_version") val mapVersion: String,
    val floors: List<Int>,
    val nodes: List<NavNode>,
    val edges: List<NavEdge>,
)

@Serializable
enum class SceneKind { FLOOR, AREA, ROOM, OBJECT, POI }

@Serializable
enum class Access { PUBLIC, STAFF, RESTRICTED }

@Serializable
data class OpeningHours(
    /** 1 is Monday. */
    val days: List<Int>,
    val open: String,
    val close: String,
)

@Serializable
data class Knowledge(
    val hours: List<OpeningHours>? = null,
    @SerialName("timetable_id") val timetableId: String? = null,
    val services: List<String> = emptyList(),
    val access: Access = Access.PUBLIC,
    @SerialName("availability_prior") val availabilityPrior: Double? = null,
)

@Serializable
data class BestView(
    @SerialName("keyframe_id") val keyframeId: String,
    val box: List<Double>,
)

@Serializable
data class SceneNode(
    val id: String,
    val kind: SceneKind,
    val parent: String? = null,
    val floor: Int,
    val xyz: List<Double>,
    val extent: List<Double>? = null,
    @SerialName("nav_node") val navNode: String,
    val label: String,
    val aliases: List<String> = emptyList(),
    val caption: String = "",
    val affordances: List<String> = emptyList(),
    @SerialName("text_anchor_ids") val textAnchorIds: List<String> = emptyList(),
    @SerialName("class_hist") val classHist: Map<String, Int> = emptyMap(),
    @SerialName("n_obs") val nObs: Int = 0,
    @SerialName("best_view") val bestView: BestView? = null,
    /** -1 when not embedded. */
    @SerialName("embedding_idx") val embeddingIdx: Int = -1,
    val knowledge: Knowledge = Knowledge(),
    val verified: Boolean = false,
    @SerialName("verified_by") val verifiedBy: String? = null,
    @SerialName("updated_at") val updatedAt: String,
)

@Serializable
data class SceneGraph(
    @SerialName("schema_version") val schemaVersion: String,
    @SerialName("building_id") val buildingId: String,
    @SerialName("map_version") val mapVersion: String,
    val nodes: List<SceneNode>,
)

@Serializable
enum class TextKind { ROOM_CODE, NAME, GENERIC }

@Serializable
data class TextAnchor(
    val id: String,
    @SerialName("text_raw") val textRaw: String,
    @SerialName("text_norm") val textNorm: String,
    val kind: TextKind,
    val floor: Int,
    val xyz: List<Double>,
    val normal: List<Double>,
    @SerialName("n_obs") val nObs: Int,
    @SerialName("legibility_m") val legibilityM: Double,
    @SerialName("char_height_m") val charHeightM: Double,
    @SerialName("ocr_conf") val ocrConf: Double,
)

@Serializable
data class TextAnchorSet(
    @SerialName("schema_version") val schemaVersion: String,
    @SerialName("building_id") val buildingId: String,
    @SerialName("map_version") val mapVersion: String,
    val anchors: List<TextAnchor>,
)

@Serializable
data class ViewSignature(
    val node: String,
    val bin: Int,
    /** int8 values. */
    val descriptor: List<Int>,
    val localizability: Double,
    @SerialName("alias_score") val aliasScore: Double,
    @SerialName("text_ids") val textIds: List<String> = emptyList(),
    @SerialName("n_points") val nPoints: Int,
)

@Serializable
data class ViewSignatureSet(
    @SerialName("schema_version") val schemaVersion: String,
    @SerialName("building_id") val buildingId: String,
    @SerialName("map_version") val mapVersion: String,
    /** Default matches ActiveConfig.headingBins. */
    @SerialName("heading_bins") val headingBins: Int = 8,
    @SerialName("descriptor_dim") val descriptorDim: Int,
    val signatures: List<ViewSignature>,
)

@Serializable
data class ApStat(
    @SerialName("bssid_hash") val bssidHash: String,
    /** dBm. */
    @SerialName("mean_rssi") val meanRssi: Double,
    /** dB. */
    @SerialName("sd_rssi") val sdRssi: Double,
    val n: Int,
)

@Serializable
data class PlaceFingerprint(
    @SerialName("place_node") val placeNode: String,
    val floor: Int,
    /** Strongest access points first. */
    val aps: List<ApStat>,
)

/** Per place, the strongest access points seen while mapping (docs/07 §3.4b). */
@Serializable
data class WifiFingerprintSet(
    @SerialName("schema_version") val schemaVersion: String,
    @SerialName("building_id") val buildingId: String,
    @SerialName("map_version") val mapVersion: String,
    @SerialName("max_aps_per_place") val maxApsPerPlace: Int = 20,
    val fingerprints: List<PlaceFingerprint>,
)

/** `floors/<f>.json`: how raster pixels map to the map frame. */
@Serializable
data class FloorRaster(
    val floor: Int,
    @SerialName("width_px") val widthPx: Int,
    @SerialName("height_px") val heightPx: Int,
    @SerialName("metres_per_px") val metresPerPx: Double,
    @SerialName("origin_x_m") val originXM: Double,
    @SerialName("origin_z_m") val originZM: Double,
    @SerialName("floor_y_m") val floorYM: Double,
)

@Serializable
data class PublicPlace(
    @SerialName("scene_node") val sceneNode: String,
    val name: String,
    val aliases: List<String> = emptyList(),
    val kind: SceneKind,
    val categories: List<String> = emptyList(),
    val floor: Int,
    @SerialName("nav_node") val navNode: String,
)

@Serializable
data class PublicPlaceSet(
    @SerialName("schema_version") val schemaVersion: String,
    @SerialName("building_id") val buildingId: String,
    @SerialName("map_version") val mapVersion: String,
    val places: List<PublicPlace>,
)

/** `calibration_client.json`: likelihood parameters used on the phone. */
@Serializable
data class ClientCalibration(
    @SerialName("schema_version") val schemaVersion: String,
    @SerialName("map_version") val mapVersion: String,
    @SerialName("calibrator_version") val calibratorVersion: String,
    @SerialName("ocr_eps_read") val ocrEpsRead: Double,
    @SerialName("ocr_eps_mis") val ocrEpsMis: Double,
    @SerialName("wifi_tau_db") val wifiTauDb: Double? = null,
    @SerialName("floor_answer_reliability") val floorAnswerReliability: Double? = null,
)

/** `manifest.json` of the server map store. */
@Serializable
data class MapManifest(
    @SerialName("schema_version") val schemaVersion: String,
    @SerialName("building_id") val buildingId: String,
    @SerialName("map_version") val mapVersion: String,
    @SerialName("created_at") val createdAt: String,
    @SerialName("frame_convention") val frameConvention: String = "M: metres, right-handed, +y up, gravity -y",
    val floors: List<Int>,
    val files: Map<String, String>,
    val models: Map<String, String>,
    val calibrators: Map<String, String>,
)

/** `manifest.json` of a client bundle `<building>_<version>.bnav`. */
@Serializable
data class BundleManifest(
    @SerialName("schema_version") val schemaVersion: String,
    @SerialName("building_id") val buildingId: String,
    @SerialName("map_version") val mapVersion: String,
    @SerialName("created_at") val createdAt: String,
    val floors: List<Int>,
    val files: Map<String, String>,
    @SerialName("size_bytes") val sizeBytes: Long,
)
