package org.beliefnav.contracts.capture

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import org.beliefnav.contracts.api.Intrinsics
import org.beliefnav.contracts.api.QuestionTemplate

// Capture sessions (docs/08 §3), mirroring beliefnav_core.schemas.capture,
// where the folder layout is described.

/** Version of the capture contracts, separate from the API and map contracts. */
const val CAPTURE_SCHEMA_VERSION: String = "1.4.0"

@Serializable
enum class SessionKind { MAPPING, HELD_OUT, STAIR_BRIDGE, LIFT_LOBBY, TEST }

@Serializable
enum class CapturePath { JPEG, RECORDING }

@Serializable
enum class TrackingState { TRACKING, PAUSED, STOPPED }

@Serializable
data class Size(
    val width: Int,
    val height: Int,
)

@Serializable
data class CaptureDevice(
    val manufacturer: String,
    val model: String,
    @SerialName("android_release") val androidRelease: String,
    @SerialName("sdk_int") val sdkInt: Int,
    @SerialName("build_id") val buildId: String,
    val soc: String,
)

@Serializable
data class CaptureCamera(
    @SerialName("cpu_image") val cpuImage: Size,
    val texture: Size,
    @SerialName("fps_min") val fpsMin: Int,
    @SerialName("fps_max") val fpsMax: Int,
)

@Serializable
data class CaptureSession(
    @SerialName("schema_version") val schemaVersion: String = CAPTURE_SCHEMA_VERSION,
    @SerialName("session_id") val sessionId: String,
    val kind: SessionKind,
    val building: String,
    @SerialName("start_floor") val startFloor: Int,
    val device: CaptureDevice,
    @SerialName("arcore_sdk") val arcoreSdk: String,
    @SerialName("arcore_apk") val arcoreApk: String,
    @SerialName("app_version") val appVersion: String,
    val camera: CaptureCamera,
    val path: CapturePath,
    @SerialName("image_every_frames") val imageEveryFrames: Int,
    @SerialName("jpeg_quality") val jpegQuality: Int,
    val depth: Boolean,
    @SerialName("depth_every_frames") val depthEveryFrames: Int,
    @SerialName("imu_rate_hz") val imuRateHz: Int,
    @SerialName("clock_period_s") val clockPeriodS: Double,
    @SerialName("device_period_s") val devicePeriodS: Double = 10.0,
    @SerialName("started_at") val startedAt: String,
    @SerialName("ended_at") val endedAt: String? = null,
    val operator: String? = null,
)

/** One ARCore camera frame: pose T_{A<-C_gl}, tracking and intrinsics. */
@Serializable
data class CaptureFrame(
    @SerialName("t_ns") val tNs: Long,
    /** 4x4, row by row. */
    @SerialName("T_A_Cgl") val arFromCamGl: List<Double>,
    val tracking: TrackingState,
    /** TrackingFailureReason while not tracking. */
    val failure: String? = null,
    @SerialName("image_intrinsics") val imageIntrinsics: Intrinsics,
    @SerialName("texture_intrinsics") val textureIntrinsics: Intrinsics,
    /** File name in images/. */
    val image: String? = null,
    /** File name stem in depth/. */
    val depth: String? = null,
    /**
     * Timestamp of the depth image itself: ARCore depth can be older than the
     * frame that read it, so depth pairs with the pose of this time.
     */
    @SerialName("depth_t_ns") val depthTNs: Long? = null,
)

@Serializable
data class WifiResult(
    val bssid: String,
    @SerialName("ssid_hash") val ssidHash: String,
    val rssi: Int,
    @SerialName("freq_mhz") val freqMhz: Int,
    @SerialName("t_boot_ns") val tBootNs: Long,
)

/** One Wi-Fi scan; [tBootNs] is when its results arrived (boot clock). */
@Serializable
data class WifiScan(
    @SerialName("t_boot_ns") val tBootNs: Long,
    val results: List<WifiResult>,
)

@Serializable
enum class AnnotationKind { FLOOR, LIFT_DOOR, STAIRS_START, STAIRS_END, ENTRANCE, POI, VERIFY }

/** An operator tap, stamped with the ARCore frame it was made on. */
@Serializable
data class Annotation(
    @SerialName("t_ns") val tNs: Long,
    val kind: AnnotationKind,
    val floor: Int? = null,
    val note: String? = null,
    @SerialName("T_A_Cgl") val arFromCamGl: List<Double>? = null,
    /** VERIFY (S12.5, D-0202): the scene node the frame shows, the question and its true answer. */
    val place: String? = null,
    val question: QuestionTemplate? = null,
    val answer: Boolean? = null,
)

/** elapsedRealtimeNanos and nanoTime read back to back, with the latest ARCore frame time. */
@Serializable
data class ClockSample(
    @SerialName("boot_ns") val bootNs: Long,
    @SerialName("mono_ns") val monoNs: Long,
    @SerialName("arcore_ns") val arcoreNs: Long? = null,
)

/** Heat, battery and memory of the phone (tests T1 and T10, docs/17 §6). */
@Serializable
data class DeviceSample(
    @SerialName("t_boot_ns") val tBootNs: Long,
    /** PowerManager.THERMAL_STATUS_*, -1 unknown. */
    @SerialName("thermal_status") val thermalStatus: Int,
    /** Forecast thermal headroom; 1.0 means throttling. */
    val headroom: Double? = null,
    @SerialName("battery_temp_c") val batteryTempC: Double,
    @SerialName("battery_pct") val batteryPct: Int,
    val charging: Boolean,
    @SerialName("app_pss_mb") val appPssMb: Double,
)

@Serializable
data class ImuRates(
    @SerialName("accel_hz") val accelHz: Double,
    @SerialName("gyro_hz") val gyroHz: Double,
    @SerialName("mag_hz") val magHz: Double,
)

/** Counts and checks computed on the phone when the session stops. */
@Serializable
data class CaptureSummary(
    @SerialName("session_id") val sessionId: String,
    @SerialName("duration_s") val durationS: Double,
    val frames: Int,
    @SerialName("dropped_frames") val droppedFrames: Int,
    @SerialName("max_gap_ms") val maxGapMs: Double,
    val monotonic: Boolean,
    @SerialName("tracking_share") val trackingShare: Double,
    @SerialName("tracking_losses") val trackingLosses: Int,
    @SerialName("longest_loss_s") val longestLossS: Double,
    val images: Int,
    /** Images not saved because the encoder was behind. */
    @SerialName("skipped_images") val skippedImages: Int,
    @SerialName("depth_frames") val depthFrames: Int,
    @SerialName("imu_samples") val imuSamples: Long,
    @SerialName("imu_rates") val imuRates: ImuRates,
    @SerialName("wifi_scans") val wifiScans: Int,
    val annotations: Int,
    val floors: List<Int>,
    @SerialName("clock_samples") val clockSamples: Int,
    @SerialName("max_thermal_status") val maxThermalStatus: Int = -1,
    /** The recorder's own work per frame on the GL thread. */
    @SerialName("gl_work_ms_p95") val glWorkMsP95: Double = 0.0,
    @SerialName("gl_work_ms_max") val glWorkMsMax: Double = 0.0,
    val bytes: Long,
)
