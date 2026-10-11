package org.beliefnav.capture

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import org.beliefnav.contracts.capture.CapturePath

/** Capture-mode settings (docs/08 3); each session writes them into session.json. */
@Serializable
data class CaptureSettings(
    val path: CapturePath = CapturePath.JPEG,
    /** A CPU-image JPEG every this many frames: 5 fps at 30 fps. */
    @SerialName("image_every_frames") val imageEveryFrames: Int = 6,
    @SerialName("jpeg_quality") val jpegQuality: Int = 90,
    val depth: Boolean = true,
    @SerialName("depth_every_frames") val depthEveryFrames: Int = 6,
    @SerialName("imu_rate_hz") val imuRateHz: Int = 200,
    @SerialName("clock_period_s") val clockPeriodS: Double = 60.0,
    /** Heat, battery and memory every this many seconds (device.jsonl). */
    @SerialName("device_period_s") val devicePeriodS: Double = 10.0,
    /** Forecast horizon of the thermal headroom reading. */
    @SerialName("thermal_forecast_s") val thermalForecastS: Int = 10,
    /** Shortest wait between Wi-Fi scans; the OS decides the rest (throttling off on the scanning phone). */
    @SerialName("wifi_min_gap_ms") val wifiMinGapMs: Long = 1_000,
    @SerialName("nominal_fps") val nominalFps: Int = 30,
    /** A frame interval this many times the nominal one counts as a dropped frame. */
    @SerialName("drop_factor") val dropFactor: Double = 1.5,
    /** Images waiting for the encoder above which new ones are skipped (and counted). */
    @SerialName("max_queued_images") val maxQueuedImages: Int = 8,
    /** Hex characters kept of each SSID's SHA-256. */
    @SerialName("ssid_hash_chars") val ssidHashChars: Int = 16,
)
