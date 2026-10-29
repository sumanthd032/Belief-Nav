package org.beliefnav.capture

import android.content.Context
import android.media.Image
import android.os.SystemClock
import com.google.ar.core.Frame
import com.google.ar.core.exceptions.NotYetAvailableException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.beliefnav.ar.ArSession
import org.beliefnav.ar.ArcoreInfo
import org.beliefnav.ar.DeviceInfo
import org.beliefnav.ar.DeviceMonitor
import org.beliefnav.ar.FrameRecord
import org.beliefnav.ar.Jpeg
import org.beliefnav.ar.YuvPlanes
import org.beliefnav.ar.copyPlanes
import org.beliefnav.ar.toNv21
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.Intrinsics
import org.beliefnav.contracts.api.QuestionTemplate
import org.beliefnav.contracts.capture.Annotation
import org.beliefnav.contracts.capture.AnnotationKind
import org.beliefnav.contracts.capture.CaptureCamera
import org.beliefnav.contracts.capture.CaptureDevice
import org.beliefnav.contracts.capture.CaptureFrame
import org.beliefnav.contracts.capture.CapturePath
import org.beliefnav.contracts.capture.CaptureSession
import org.beliefnav.contracts.capture.CaptureSummary
import org.beliefnav.contracts.capture.ClockSample
import org.beliefnav.contracts.capture.SessionKind
import org.beliefnav.contracts.capture.Size
import org.beliefnav.contracts.capture.TrackingState
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.UUID
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import org.beliefnav.ar.Intrinsics as ArIntrinsics

/** What the operator chose before starting. */
data class SessionPlan(
    val kind: SessionKind,
    val building: String,
    val startFloor: Int,
    val operator: String?,
    val appVersion: String,
)

/** Live counters for the capture screen. */
data class CaptureStatus(
    /** Before the first tracked frame nothing is written yet. */
    val waiting: Boolean = true,
    val elapsedS: Double = 0.0,
    val frames: Int = 0,
    val images: Int = 0,
    val wifiScans: Int = 0,
    val floor: Int = 0,
    val tracking: String = "STOPPED",
)

/**
 * Records one capture session (docs/08 3) from an ARCore session: every
 * frame's pose and intrinsics, CPU-image JPEGs (JPEG path) or an MP4 with a
 * pose track (recording path), depth, IMU, Wi-Fi, clock pairs and operator
 * taps. Frame work runs on the GL thread through [ArSession.frameListener];
 * encoding and image files run on one worker. Images are kept only in the
 * session folder, which capture mode exists to make (PRIVACY.md).
 */
class CaptureRecorder(
    private val context: Context,
    private val ar: ArSession,
    private val settings: CaptureSettings,
    private val plan: SessionPlan,
    root: File,
) {
    val sessionId: String = sessionIdNow()
    val writer = SessionWriter(File(root, "session_$sessionId"))
    private val summary = SummaryBuilder(settings, plan.startFloor)
    private val worker = Executors.newSingleThreadExecutor { Thread(it, "beliefnav-capture") }
    private val queued = AtomicInteger(0)
    private val imu = ImuLogger(context, settings.imuRateHz) { c, t, x, y, z -> onImu(c, t, x, y, z) }
    private val wifi = WifiLogger(context, settings) { scan -> onWifi(scan) }
    private val pending = ConcurrentLinkedQueue<Annotation>()
    private val trackId = UUID.fromString(TRACK_ID)
    private var started = Instant.now()
    private var frameIndex = 0L
    private var lastClockMs = 0L
    private var lastDeviceMs = 0L
    private val device = DeviceMonitor(context, settings.thermalForecastS)
    private var lastNs = 0L

    @Volatile
    private var floor = plan.startFloor

    @Volatile
    private var running = false

    // Armed at start; recording begins on the first tracked frame, because
    // frames before ARCore initialises have no usable pose.
    @Volatile
    private var armed = false

    // False when another user of the AR session (live guidance) passes the frames in.
    private var listens = true

    private val state = MutableStateFlow(CaptureStatus(floor = floor))
    val status: StateFlow<CaptureStatus> = state.asStateFlow()

    val wifiThrottled: Boolean get() = wifi.throttled

    private fun session(ended: Instant?): CaptureSession {
        val d = DeviceInfo.of(context)
        val mode = ar.selectedMode
        return CaptureSession(
            sessionId = sessionId,
            kind = plan.kind,
            building = plan.building,
            startFloor = plan.startFloor,
            device = CaptureDevice(d.manufacturer, d.model, d.androidRelease, d.sdkInt, d.buildId, d.soc),
            arcoreSdk = ArcoreInfo.of(context).sdkVersion,
            arcoreApk = ArcoreInfo.of(context).apkVersion,
            appVersion = plan.appVersion,
            camera =
                CaptureCamera(
                    Size(mode?.cpuImage?.width ?: 1, mode?.cpuImage?.height ?: 1),
                    Size(mode?.texture?.width ?: 1, mode?.texture?.height ?: 1),
                    mode?.fpsMin ?: settings.nominalFps,
                    mode?.fpsMax ?: settings.nominalFps,
                ),
            path = settings.path,
            imageEveryFrames = settings.imageEveryFrames,
            jpegQuality = settings.jpegQuality,
            depth = settings.depth,
            depthEveryFrames = settings.depthEveryFrames,
            imuRateHz = settings.imuRateHz,
            clockPeriodS = settings.clockPeriodS,
            devicePeriodS = settings.devicePeriodS,
            startedAt = started.toString(),
            endedAt = ended?.toString(),
            operator = plan.operator,
        )
    }

    /**
     * Arms the recorder; the streams start with the first tracked frame. The
     * AR session must be resumed. With [listen] false the caller already owns
     * [ArSession.frameListener] and passes every frame to [frame].
     */
    fun start(listen: Boolean = true) {
        armed = true
        listens = listen
        if (listen) ar.frameListener = ::onFrame
    }

    /** GL thread: one frame, for a caller that started the recorder without listening. */
    fun frame(
        frame: Frame,
        record: FrameRecord,
    ) = onFrame(frame, record)

    /** GL thread, first tracked frame. */
    private fun begin() {
        started = Instant.now()
        writer.session(session(null))
        clock(null)
        imu.start()
        wifi.start()
        if (settings.path == CapturePath.RECORDING) ar.startRecording(File(writer.dir, RECORDING), trackId, TRACK_MIME)
        running = true
    }

    /**
     * An operator tap; it is stamped with the next frame and that frame's
     * image is kept. A VERIFY tap labels that frame with the [place], the
     * [question] and its true [answer] (S12.5, D-0202).
     */
    fun annotate(
        kind: AnnotationKind,
        floor: Int? = null,
        note: String? = null,
        place: String? = null,
        question: QuestionTemplate? = null,
        answer: Boolean? = null,
    ) {
        if (kind == AnnotationKind.FLOOR && floor != null) this.floor = floor
        pending.add(Annotation(0, kind, floor, note?.takeIf { it.isNotBlank() }, place = place, question = question, answer = answer))
    }

    /** Stops every stream, waits for the encoder, and writes the summary. */
    fun stop(): CaptureSummary {
        val began = running
        running = false
        armed = false
        if (listens) ar.frameListener = null
        if (began) {
            if (settings.path == CapturePath.RECORDING) runCatching { ar.stopRecording() }
            imu.stop()
            wifi.stop()
        } else {
            writer.session(session(null))
        }
        worker.shutdown()
        worker.awaitTermination(DRAIN_S, TimeUnit.SECONDS)
        clock(lastNs.takeIf { it != 0L })
        writer.close()
        writer.session(session(Instant.now()))
        val s = summary.build(sessionId, writer.bytes())
        writer.summary(s)
        return s
    }

    private fun onImu(
        c: Char,
        t: Long,
        x: Float,
        y: Float,
        z: Float,
    ) {
        if (!running) return
        writer.imu(c, t, x, y, z)
        summary.imu(c, t)
    }

    private fun onWifi(scan: org.beliefnav.contracts.capture.WifiScan) {
        if (!running) return
        writer.wifi(scan)
        summary.wifi()
    }

    private fun clock(arcoreNs: Long?) {
        val boot = SystemClock.elapsedRealtimeNanos()
        val mono = System.nanoTime()
        writer.clock(ClockSample(boot, mono, arcoreNs))
        summary.clock()
    }

    /** GL thread, once per new camera frame. */
    private fun onFrame(
        frame: Frame,
        r: FrameRecord,
    ) {
        if (!running) {
            if (!armed || !r.tracking) return
            // Starting the streams (the MP4 encoder above all) blocks this
            // frame, so recording starts with the next one.
            begin()
            lastNs = r.tNs
            return
        }
        val workStart = System.nanoTime()
        if (r.tNs == lastNs) return
        lastNs = r.tNs
        val pose = r.arFromCamGl.toRowMajor().toList()
        val marked = pending.poll()
        marked?.let {
            writer.annotation(it.copy(tNs = r.tNs, arFromCamGl = if (r.tracking) pose else null))
            summary.annotation(it.floor)
        }
        val image =
            if (settings.path == CapturePath.JPEG && (frameIndex % settings.imageEveryFrames == 0L || marked != null)) {
                saveImage(frame, r.tNs)
            } else {
                null
            }
        // Half a period after the images, so no frame copies both on the GL thread.
        val depthPhase = settings.depthEveryFrames / 2
        val depth = if (settings.depth && frameIndex % settings.depthEveryFrames == depthPhase.toLong()) saveDepth(frame, r.tNs) else null
        val f =
            CaptureFrame(
                tNs = r.tNs,
                arFromCamGl = pose,
                tracking = if (r.tracking) TrackingState.TRACKING else TrackingState.PAUSED,
                failure = if (r.tracking) null else r.failure,
                imageIntrinsics = r.image.toContract(),
                textureIntrinsics = r.texture.toContract(),
                image = image,
                depth = depth?.first,
                depthTNs = depth?.second,
            )
        // One JSON encoding serves the log and the recording's data track.
        val line = ContractJson.encodeToString(CaptureFrame.serializer(), f)
        writer.frameLine(line)
        if (settings.path == CapturePath.RECORDING) runCatching { frame.recordTrackData(trackId, ByteBuffer.wrap(line.toByteArray())) }
        summary.frame(r.tNs, r.tracking)
        val nowMs = SystemClock.elapsedRealtime()
        if (nowMs - lastClockMs >= settings.clockPeriodS * MS_PER_S) {
            lastClockMs = nowMs
            clock(r.tNs)
        }
        if (nowMs - lastDeviceMs >= settings.devicePeriodS * MS_PER_S) {
            lastDeviceMs = nowMs
            submit {
                val d = device.sample()
                writer.device(d)
                summary.thermal(d.thermalStatus)
            }
        }
        frameIndex++
        summary.glWork(System.nanoTime() - workStart)
        if (frameIndex % STATUS_EVERY_FRAMES == 0L) {
            state.value =
                CaptureStatus(
                    waiting = false,
                    elapsedS = (Instant.now().toEpochMilli() - started.toEpochMilli()) / MS_PER_S,
                    frames = summary.frames(),
                    images = summary.images(),
                    wifiScans = summary.wifiScans(),
                    floor = floor,
                    tracking = if (r.tracking) TrackingState.TRACKING.name else r.failure,
                )
        }
    }

    /** Copies the CPU image and queues its JPEG; returns the file name, or null when skipped. */
    private fun saveImage(
        frame: Frame,
        tNs: Long,
    ): String? {
        if (queued.get() >= settings.maxQueuedImages) {
            summary.skippedImage()
            return null
        }
        val planes: YuvPlanes =
            try {
                frame.acquireCameraImage().use { it.copyPlanes(tNs) }
            } catch (_: NotYetAvailableException) {
                return null
            }
        val name = "$tNs.jpg"
        queued.incrementAndGet()
        submit {
            writer.image(name, Jpeg.fromNv21(planes.toNv21(1), settings.jpegQuality))
            summary.image()
            queued.decrementAndGet()
        }
        return name
    }

    /**
     * Smoothed depth (mm), raw depth and raw confidence as PNGs, named by the
     * frame that read them; returns the file stem and the depth image's own
     * time, which can be older than the frame (CONTRIBUTING.md rule 2).
     */
    private fun saveDepth(
        frame: Frame,
        tNs: Long,
    ): Pair<String, Long>? {
        val smooth = acquire { frame.acquireDepthImage16Bits() }?.use { it.shorts() } ?: return null
        val raw = acquire { frame.acquireRawDepthImage16Bits() }?.use { it.shorts() }
        val conf = acquire { frame.acquireRawDepthConfidenceImage() }?.use { it.bytes8() }
        submit {
            writer.depth("$tNs.png", Png.gray16(smooth.width, smooth.height, smooth.values))
            raw?.let { writer.depth("${tNs}_raw.png", Png.gray16(it.width, it.height, it.values)) }
            conf?.let { writer.depth("${tNs}_conf.png", Png.gray8(it.width, it.height, it.values)) }
            summary.depth()
        }
        return tNs.toString() to smooth.timestampNs
    }

    /** Runs on the worker; dropped if the session stopped in between. */
    private fun submit(block: () -> Unit) {
        try {
            worker.execute(block)
        } catch (_: RejectedExecutionException) {
            queued.set(0)
        }
    }

    private inline fun acquire(get: () -> Image): Image? =
        try {
            get()
        } catch (_: NotYetAvailableException) {
            null
        }

    private class Shorts(
        val width: Int,
        val height: Int,
        val values: ShortArray,
        val timestampNs: Long,
    )

    private class Bytes8(
        val width: Int,
        val height: Int,
        val values: ByteArray,
    )

    private fun Image.shorts(): Shorts {
        val p = planes[0]
        val buf = p.buffer.duplicate().order(ByteOrder.nativeOrder())
        val out = ShortArray(width * height)
        for (y in 0 until height) {
            for (x in 0 until width) out[y * width + x] = buf.getShort(y * p.rowStride + x * p.pixelStride)
        }
        return Shorts(width, height, out, timestamp)
    }

    private fun Image.bytes8(): Bytes8 {
        val p = planes[0]
        val buf = p.buffer.duplicate()
        val out = ByteArray(width * height)
        for (y in 0 until height) {
            for (x in 0 until width) out[y * width + x] = buf.get(y * p.rowStride + x * p.pixelStride)
        }
        return Bytes8(width, height, out)
    }

    private fun ArIntrinsics.toContract() = Intrinsics(fx, fy, cx, cy, width, height)

    companion object {
        const val RECORDING = "recording.mp4"

        /** The custom data track of a recording: one CaptureFrame JSON per frame. */
        const val TRACK_ID = "6b2f3c1e-8d4a-4f6b-9a1c-2e7d5f3b9c40"
        const val TRACK_MIME = "application/x-beliefnav-capture-frame+json"
        private const val DRAIN_S = 30L
        private const val MS_PER_S = 1000.0
        private const val STATUS_EVERY_FRAMES = 10L

        fun sessionIdNow(): String =
            DateTimeFormatter.ofPattern("yyyyMMdd'T'HHmmss'Z'").withZone(ZoneOffset.UTC).format(Instant.now()) +
                "-" + android.os.Build.MODEL
    }
}
