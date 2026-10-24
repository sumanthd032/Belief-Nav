package org.beliefnav.ar

import android.content.Context
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.net.Uri
import com.google.ar.core.CameraConfig
import com.google.ar.core.CameraConfigFilter
import com.google.ar.core.Config
import com.google.ar.core.Frame
import com.google.ar.core.RecordingConfig
import com.google.ar.core.RecordingStatus
import com.google.ar.core.Session
import com.google.ar.core.Track
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.io.File
import java.util.EnumSet
import java.util.UUID
import java.util.concurrent.Executors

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
    private val ring = FrameRing((cfg.capture.ringSeconds * cfg.targetFps).toInt())

    // Encoding and other heavy work, off the GL thread (docs/06 6).
    private val worker = Executors.newSingleThreadExecutor { Thread(it, "beliefnav-frame-worker") }
    private val hudState = MutableStateFlow(HudState.START)
    val hud: StateFlow<HudState> = hudState.asStateFlow()
    private val labelState = MutableStateFlow<ScreenLabel?>(null)

    /** Where the AR turn label sits on the view, for a text overlay; null when hidden. */
    val label: StateFlow<ScreenLabel?> = labelState.asStateFlow()

    /** The AR route the renderer draws (D-0182); null draws only the camera. Set from any thread. */
    @Volatile
    var route: RouteScene? = null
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

    /** Called on the GL thread for every new camera frame, with its ring record. */
    @Volatile
    var frameListener: ((Frame, FrameRecord) -> Unit)? = null

    /** The renderer for a GLSurfaceView; [rotation] gives the display rotation (Surface.ROTATION_*). */
    fun renderer(rotation: () -> Int): ArRenderer =
        ArRenderer(
            session,
            cfg,
            stats,
            ring,
            selectedMode?.texture,
            rotation,
            { f, r -> frameListener?.invoke(f, r) },
            { route },
            { labelState.value = it },
        ) { hudState.value = it }.also { renderer = it }

    /**
     * Starts an ARCore MP4 recording into [file] with one custom data track
     * (docs/08 §3, test T9); [Frame.recordTrackData] fills it frame by frame.
     */
    fun startRecording(
        file: File,
        trackId: UUID,
        mimeType: String,
    ) {
        val track = Track(session).setId(trackId).setMimeType(mimeType)
        val rc =
            RecordingConfig(session)
                .setMp4DatasetUri(Uri.fromFile(file))
                .setAutoStopOnPause(true)
                .addTrack(track)
        session.startRecording(rc)
    }

    fun stopRecording() = session.stopRecording()

    val recording: Boolean get() = session.recordingStatus == RecordingStatus.OK

    /** Starts test T2; [onReport] runs on the frame worker. False when a test is already running. */
    fun startCaptureTest(
        createdUtc: () -> String,
        onReport: (T2Report) -> Unit,
    ): Boolean = startTest(CaptureTest(cfg.capture, cfg.targetFps, worker, ring) { onReport(t2Report(createdUtc(), it)) })

    /** Runs [test] on the GL thread; false when another test is running. */
    fun startTest(test: FrameTest): Boolean {
        val r = renderer ?: return false
        if (r.test != null) return false
        r.test = test
        return true
    }

    /** Starts test T1 for [soak]; [onReport] runs on the frame worker. Null when a test is running. */
    fun startSoak(
        soak: SoakConfig,
        reader: TextReader?,
        createdUtc: () -> String,
        onReport: (T1Report) -> Unit,
    ): SoakTest? {
        val monitor = DeviceMonitor(context, cfg.thermalForecastS)
        val test =
            SoakTest(soak, cfg.capture, worker, reader, monitor, ::imageRotationDeg) { samples, totals ->
                onReport(
                    t1Report(
                        createdUtc(),
                        DeviceInfo.of(context),
                        ArcoreInfo.of(context),
                        selectedMode,
                        samples,
                        totals,
                        soak,
                        cfg.capture,
                    ),
                )
            }
        return test.takeIf { startTest(it) }
    }

    /** The frame worker, for tests that encode or read images. */
    val frameWorker: java.util.concurrent.Executor get() = worker

    /** Degrees that turn this frame's unrotated camera image upright. */
    fun imageRotationDeg(): Int = imageRotation(sensorOrientation, renderer?.displayDeg ?: 0)

    private val sensorOrientation: Int =
        runCatching {
            context
                .getSystemService(CameraManager::class.java)
                .getCameraCharacteristics(checkNotNull(selectedMode).cameraId)
                .get(CameraCharacteristics.SENSOR_ORIENTATION)
        }.getOrNull() ?: DEFAULT_SENSOR_ORIENTATION

    /** Frame statistics of the last [ArConfig.statsWindow] frames. */
    fun measured(): Measured = stats.snapshot()

    fun resume() = session.resume()

    fun pause() = session.pause()

    fun close() {
        session.close()
        worker.shutdown()
    }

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

    private fun t2Report(
        createdUtc: String,
        c: CaptureTest.Collected,
    ): T2Report {
        val cc = cfg.capture
        val empty = PhaseFrames(0, Spread.of(emptyList()), 0)
        val baseline = c.phases[CaptureTest.Phase.BASELINE] ?: empty
        val routineFrames = c.phases[CaptureTest.Phase.ROUTINE] ?: empty
        val readFrames = c.phases[CaptureTest.Phase.READBACK] ?: empty
        val routineTotal = c.convertMs.zip(c.encodeMs) { a, b -> a + b }
        val glTotal = c.readMs.zip(c.mapMs) { a, b -> a + b }
        val k = renderer?.intrinsics
        val routineK = k?.image?.let { i -> c.routineOutput?.let { o -> i.scaled(o.width.toDouble() / i.width, o.width, o.height) } }
        val highResK = k?.texture?.let { i -> c.readOutput?.let { o -> i.scaled(c.readScale, o.width, o.height) } }

        fun share(p: PhaseFrames) = if (p.frames == 0) 0.0 else p.drops.toDouble() / p.frames
        val routine =
            RoutineResult(
                c.routineSource ?: Size(0, 0),
                c.routineOutput ?: Size(0, 0),
                Spread.of(c.copyMs),
                Spread.of(c.convertMs),
                Spread.of(c.encodeMs),
                Spread.of(routineTotal),
                Spread.of(c.jpegKb),
                c.routinePaired,
                Spread.of(c.imageMinusFrameMs),
            )
        val readback =
            ReadbackResult(
                c.readSource ?: Size(0, 0),
                c.readOutput ?: Size(0, 0),
                Spread.of(c.readMs),
                Spread.of(c.mapMs),
                Spread.of(glTotal),
                Spread.of(c.readEncodeMs),
                Spread.of(c.readJpegKb),
                c.readPaired,
            )
        val pass =
            T2Pass(
                routineEncode = routine.totalMs.n > 0 && routine.totalMs.p95 <= cc.t2RoutineMaxMs,
                readbackTime = readback.glTotalMs.n > 0 && readback.glTotalMs.p95 <= cc.t2ReadbackMaxMs,
                readbackNoExtraDrops = share(readFrames) <= share(baseline) + cc.t2ExtraDropShare,
                textureIntrinsicsLogged = k != null,
                readbackOrientation =
                    c.orientation?.let { it.flip == NO_FLIP && it.correlation >= cc.t2MinOrientationCorrelation } ?: false,
            )
        return T2Report(
            createdUtc = createdUtc,
            device = DeviceInfo.of(context),
            arcore = ArcoreInfo.of(context),
            mode = selectedMode,
            baseline = baseline,
            routineFrames = routineFrames,
            readbackFrames = readFrames,
            routine = routine,
            readback = readback,
            orientation = c.orientation,
            intrinsics = k,
            routineIntrinsics = routineK,
            highResIntrinsics = highResK,
            thermal = Thermal.of(context, cfg),
            pass = pass,
            config = cc,
        )
    }

    private companion object {
        const val NO_FLIP = "none"

        // The usual back-camera mounting, when the camera service does not say.
        const val DEFAULT_SENSOR_ORIENTATION = 90
    }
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
