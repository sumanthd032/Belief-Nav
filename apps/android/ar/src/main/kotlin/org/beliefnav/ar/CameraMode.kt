package org.beliefnav.ar

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class Size(
    val width: Int,
    val height: Int,
) {
    val pixels: Long get() = width.toLong() * height

    override fun toString(): String = "${width}x$height"
}

/** One camera configuration the phone offers ARCore, as plain data. */
@Serializable
data class CameraMode(
    @SerialName("camera_id") val cameraId: String,
    val facing: String,
    @SerialName("cpu_image") val cpuImage: Size,
    val texture: Size,
    @SerialName("fps_min") val fpsMin: Int,
    @SerialName("fps_max") val fpsMax: Int,
    @SerialName("depth_sensor") val depthSensor: String,
    @SerialName("stereo_camera") val stereoCamera: String,
) {
    val backFacing: Boolean get() = facing == BACK

    fun streams(fps: Int): Boolean = fps in fpsMin..fpsMax

    companion object {
        const val BACK = "BACK"
    }
}

/**
 * The index of the mode the session uses: back camera, streaming at the
 * target rate, with the largest (or smallest) CPU image; ties go to the
 * larger camera texture. Null when no mode fits.
 */
fun chooseMode(
    modes: List<CameraMode>,
    cfg: ArConfig,
): Int? {
    val sign = if (cfg.preferLargestCpuImage) 1 else -1
    return modes.indices
        .filter { modes[it].backFacing && modes[it].streams(cfg.targetFps) }
        .maxWithOrNull(compareBy({ sign * modes[it].cpuImage.pixels }, { modes[it].texture.pixels }))
}
