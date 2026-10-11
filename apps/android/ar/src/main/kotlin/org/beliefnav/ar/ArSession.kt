package org.beliefnav.ar

import android.content.Context
import com.google.ar.core.CameraConfig
import com.google.ar.core.CameraConfigFilter
import com.google.ar.core.Config
import com.google.ar.core.Session
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.EnumSet

/**
 * One ARCore session on the back camera: lists every camera mode, picks one
 * by [chooseMode], sets focus and depth, and owns the renderer and frame
 * statistics. Create, resume, pause and close it on the main thread.
 *
 * The constructor throws ARCore's Unavailable exceptions when ARCore cannot
 * run on this phone or is not installed.
 */
class ArSession(
    private val context: Context,
    val cfg: ArConfig = ArConfig(),
) {
    private val session = Session(context)
    private val configs: List<CameraConfig>
    val modes: List<CameraMode>
    val selected: Int?
    private val stats = FrameStats(cfg.statsWindow)
    private val hudState = MutableStateFlow(HudState.START)
    val hud: StateFlow<HudState> = hudState.asStateFlow()
    private var renderer: ArRenderer? = null

    init {
        val filter =
            CameraConfigFilter(session)
                .setFacingDirection(CameraConfig.FacingDirection.BACK)
                .setTargetFps(EnumSet.allOf(CameraConfig.TargetFps::class.java))
                .setDepthSensorUsage(EnumSet.allOf(CameraConfig.DepthSensorUsage::class.java))
                .setStereoCameraUsage(EnumSet.allOf(CameraConfig.StereoCameraUsage::class.java))
        configs = session.getSupportedCameraConfigs(filter)
        modes = configs.map { it.toMode() }
        selected = chooseMode(modes, cfg)
        selected?.let { session.cameraConfig = configs[it] }
        val depthOk = session.isDepthModeSupported(Config.DepthMode.AUTOMATIC)
        session.configure(
            Config(session).apply {
                focusMode = if (cfg.autoFocus) Config.FocusMode.AUTO else Config.FocusMode.FIXED
                depthMode = if (cfg.depth && depthOk) Config.DepthMode.AUTOMATIC else Config.DepthMode.DISABLED
            },
        )
    }

    val selectedMode: CameraMode? get() = selected?.let { modes[it] }

    /** The renderer for a GLSurfaceView; [rotation] gives the display rotation (Surface.ROTATION_*). */
    fun renderer(rotation: () -> Int): ArRenderer = ArRenderer(session, cfg, stats, rotation) { hudState.value = it }.also { renderer = it }

    fun resume() = session.resume()

    fun pause() = session.pause()

    fun close() = session.close()

    fun report(createdUtc: String): CapabilityReport =
        CapabilityReport(
            createdUtc = createdUtc,
            device = DeviceInfo.of(context),
            arcore = ArcoreInfo.of(context),
            depthAutomatic = session.isDepthModeSupported(Config.DepthMode.AUTOMATIC),
            depthRaw = session.isDepthModeSupported(Config.DepthMode.RAW_DEPTH_ONLY),
            imageStabilization = session.isImageStabilizationModeSupported(Config.ImageStabilizationMode.EIS),
            cameraModes = modes,
            selectedMode = selected,
            intrinsics = renderer?.intrinsics,
            measured = stats.snapshot(),
            thermal = Thermal.of(context, cfg),
            config = cfg,
        )
}

internal fun CameraConfig.toMode(): CameraMode =
    CameraMode(
        cameraId = cameraId,
        facing = facingDirection.name,
        cpuImage = Size(imageSize.width, imageSize.height),
        texture = Size(textureSize.width, textureSize.height),
        fpsMin = fpsRange.lower,
        fpsMax = fpsRange.upper,
        depthSensor = depthSensorUsage.name,
        stereoCamera = stereoCameraUsage.name,
    )
