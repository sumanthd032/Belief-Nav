package org.beliefnav.ar

import android.app.ActivityManager
import android.content.Context
import android.os.Build
import android.os.PowerManager
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/**
 * What the phone offers ARCore and how the session runs on it (docs/10 P0.5,
 * gate G1). No images and no personal data.
 */
@Serializable
data class CapabilityReport(
    val schema: String = SCHEMA,
    @SerialName("created_utc") val createdUtc: String,
    val device: DeviceInfo,
    val arcore: ArcoreInfo,
    @SerialName("depth_automatic") val depthAutomatic: Boolean,
    @SerialName("depth_raw") val depthRaw: Boolean,
    @SerialName("image_stabilization") val imageStabilization: Boolean,
    @SerialName("camera_modes") val cameraModes: List<CameraMode>,
    @SerialName("selected_mode") val selectedMode: Int?,
    val intrinsics: IntrinsicsPair?,
    val measured: Measured,
    val thermal: Thermal,
    val config: ArConfig,
) {
    fun toJson(): String = json.encodeToString(serializer(), this)

    companion object {
        const val SCHEMA = "beliefnav.capability/1"
        private val json =
            Json {
                prettyPrint = true
                encodeDefaults = true
            }
    }
}

@Serializable
data class DeviceInfo(
    val manufacturer: String,
    val model: String,
    @SerialName("android_release") val androidRelease: String,
    @SerialName("sdk_int") val sdkInt: Int,
    @SerialName("build_id") val buildId: String,
    val soc: String,
    @SerialName("ram_mb") val ramMb: Long,
) {
    companion object {
        private const val BYTES_PER_MB = 1L shl 20

        fun of(context: Context): DeviceInfo {
            val mem = ActivityManager.MemoryInfo()
            context.getSystemService(ActivityManager::class.java)?.getMemoryInfo(mem)
            val soc = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) Build.SOC_MODEL else Build.HARDWARE
            return DeviceInfo(
                Build.MANUFACTURER,
                Build.MODEL,
                Build.VERSION.RELEASE,
                Build.VERSION.SDK_INT,
                Build.ID,
                soc,
                mem.totalMem / BYTES_PER_MB,
            )
        }
    }
}

@Serializable
data class ArcoreInfo(
    @SerialName("sdk_version") val sdkVersion: String,
    @SerialName("apk_version") val apkVersion: String,
) {
    companion object {
        private const val ARCORE_PACKAGE = "com.google.ar.core"

        fun of(context: Context): ArcoreInfo {
            val apk =
                runCatching { context.packageManager.getPackageInfo(ARCORE_PACKAGE, 0).versionName }
                    .getOrNull()
            return ArcoreInfo(BuildConfig.ARCORE_SDK, apk ?: "unknown")
        }
    }
}

@Serializable
data class Intrinsics(
    val fx: Double,
    val fy: Double,
    val cx: Double,
    val cy: Double,
    val width: Int,
    val height: Int,
) {
    /**
     * Intrinsics of the image scaled by [s] (output over input size) to
     * [w] x [h]. Pixel centres map as x' = (x + 0.5) s - 0.5.
     */
    fun scaled(
        s: Double,
        w: Int,
        h: Int,
    ): Intrinsics = Intrinsics(fx * s, fy * s, (cx + HALF) * s - HALF, (cy + HALF) * s - HALF, w, h)

    private companion object {
        const val HALF = 0.5
    }
}

/** CPU-image intrinsics and camera-texture intrinsics; queries use the one matching their image (docs/06 6.2). */
@Serializable
data class IntrinsicsPair(
    val image: Intrinsics,
    val texture: Intrinsics,
)

@Serializable
data class Thermal(
    /** PowerManager.THERMAL_STATUS_*: 0 none, 1 light, 2 moderate, 3 severe and above. */
    val status: Int,
    /** Forecast headroom (1.0 means throttling); null when the phone does not say. */
    val headroom: Double?,
) {
    companion object {
        fun of(
            context: Context,
            cfg: ArConfig,
        ): Thermal {
            val pm = context.getSystemService(PowerManager::class.java)
            val h = pm?.getThermalHeadroom(cfg.thermalForecastS)?.toDouble()
            return Thermal(pm?.currentThermalStatus ?: -1, h?.takeUnless { it.isNaN() })
        }
    }
}
