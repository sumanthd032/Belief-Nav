package org.beliefnav.ar

import com.google.ar.core.Frame
import com.google.ar.core.exceptions.NotYetAvailableException
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.util.concurrent.Executor
import kotlin.math.max

/** Median, 95th percentile and maximum of a set of measurements. */
@Serializable
data class Spread(
    val n: Int,
    val p50: Double,
    val p95: Double,
    val max: Double,
) {
    companion object {
        fun of(values: List<Double>): Spread {
            if (values.isEmpty()) return Spread(0, 0.0, 0.0, 0.0)
            val s = values.sorted()

            fun q(p: Double) = s[(kotlin.math.ceil(p * s.size).toInt() - 1).coerceIn(0, s.size - 1)]
            return Spread(s.size, q(MEDIAN), q(SLOW_END), s.last())
        }

        private const val MEDIAN = 0.5
        private const val SLOW_END = 0.95
    }
}

/** Camera frame intervals during one phase of the test. */
@Serializable
data class PhaseFrames(
    val frames: Int,
    @SerialName("interval_ms") val intervalMs: Spread,
    /** Intervals longer than the drop factor times the nominal one. */
    val drops: Int,
)

@Serializable
data class RoutineResult(
    val source: Size,
    val output: Size,
    @SerialName("copy_ms") val copyMs: Spread,
    @SerialName("convert_ms") val convertMs: Spread,
    @SerialName("encode_ms") val encodeMs: Spread,
    /** Convert plus encode on the worker: the T2 routine encode time. */
    @SerialName("total_ms") val totalMs: Spread,
    @SerialName("jpeg_kb") val jpegKb: Spread,
    /** Images whose frame timestamp found its frame record in the ring buffer. */
    val paired: Int,
    /** CPU image timestamp minus ARCore frame timestamp: the two time bases differ (T4). */
    @SerialName("image_minus_frame_ms") val imageMinusFrameMs: Spread,
)

@Serializable
data class ReadbackResult(
    val source: Size,
    val output: Size,
    /** GL thread: draw and start the read (frame N), then map and copy (frame N + 1). */
    @SerialName("read_ms") val readMs: Spread,
    @SerialName("map_ms") val mapMs: Spread,
    @SerialName("gl_total_ms") val glTotalMs: Spread,
    @SerialName("encode_ms") val encodeMs: Spread,
    @SerialName("jpeg_kb") val jpegKb: Spread,
    val paired: Int,
)

@Serializable
data class T2Pass(
    @SerialName("routine_encode") val routineEncode: Boolean,
    @SerialName("readback_time") val readbackTime: Boolean,
    @SerialName("readback_no_extra_drops") val readbackNoExtraDrops: Boolean,
    @SerialName("texture_intrinsics_logged") val textureIntrinsicsLogged: Boolean,
    @SerialName("readback_orientation") val readbackOrientation: Boolean,
)

/** Result of test T2 (docs/17 section 6): both capture paths on this phone. */
@Serializable
data class T2Report(
    val schema: String = SCHEMA,
    @SerialName("created_utc") val createdUtc: String,
    val device: DeviceInfo,
    val arcore: ArcoreInfo,
    val mode: CameraMode?,
    val baseline: PhaseFrames,
    @SerialName("routine_frames") val routineFrames: PhaseFrames,
    @SerialName("readback_frames") val readbackFrames: PhaseFrames,
    val routine: RoutineResult,
    val readback: ReadbackResult,
    val orientation: Orientation?,
    val intrinsics: IntrinsicsPair?,
    @SerialName("routine_intrinsics") val routineIntrinsics: Intrinsics?,
    @SerialName("high_res_intrinsics") val highResIntrinsics: Intrinsics?,
    val thermal: Thermal,
    val pass: T2Pass,
    val config: CaptureConfig,
) {
    fun toJson(): String = json.encodeToString(serializer(), this)

    companion object {
        const val SCHEMA = "beliefnav.t2/1"
        private val json =
            Json {
                prettyPrint = true
                encodeDefaults = true
            }
    }
}

/**
 * Test T2 of docs/17: frame intervals with no capture, then routine captures
 * (CPU image to VGA JPEG), then readbacks (camera texture to high-resolution
 * JPEG), then one frame captured both ways to check that the readback has
 * the CPU image's orientation. Driven by [onFrame] on the GL thread;
 * encoding runs on [worker]. No image is kept.
 */
class CaptureTest(
    private val cfg: CaptureConfig,
    private val targetFps: Int,
    private val worker: Executor,
    private val ring: FrameRing,
    private val finish: (Collected) -> Unit,
) : FrameTest {
    enum class Phase { BASELINE, ROUTINE, READBACK, PAIRED, DRAIN, DONE }

    /** Everything measured, handed to [finish] once, on the worker. */
    class Collected(
        val phases: Map<Phase, PhaseFrames>,
        val routineSource: Size?,
        val routineOutput: Size?,
        val copyMs: List<Double>,
        val convertMs: List<Double>,
        val encodeMs: List<Double>,
        val jpegKb: List<Double>,
        val routinePaired: Int,
        val imageMinusFrameMs: List<Double>,
        val readSource: Size?,
        val readOutput: Size?,
        val readScale: Double,
        val readMs: List<Double>,
        val mapMs: List<Double>,
        val readEncodeMs: List<Double>,
        val readJpegKb: List<Double>,
        val readPaired: Int,
        val orientation: Orientation?,
    )

    @Volatile
    var phase = Phase.BASELINE
        private set

    @Volatile
    var progress = 0
        private set

    private var lastNs = 0L
    private var framesInPhase = 0
    private var issued = 0
    private val intervals = mutableMapOf<Phase, MutableList<Double>>()

    // Written on the worker, read when finishing (also on the worker).
    private val lock = Any()
    private var outstanding = 0
    private var routineSource: Size? = null
    private var routineOutput: Size? = null
    private val copyMs = mutableListOf<Double>()
    private val convertMs = mutableListOf<Double>()
    private val encodeMs = mutableListOf<Double>()
    private val jpegKb = mutableListOf<Double>()
    private var routinePaired = 0
    private val imageMinusFrameMs = mutableListOf<Double>()
    private var readSource: Size? = null
    private var readOutput: Size? = null
    private var readScale = 1.0
    private val readMs = mutableListOf<Double>()
    private val mapMs = mutableListOf<Double>()
    private val readEncodeMs = mutableListOf<Double>()
    private val readJpegKb = mutableListOf<Double>()
    private var readPaired = 0
    private var pairedPlanes: YuvPlanes? = null
    private var orientation: Orientation? = null

    override val done: Boolean get() = phase == Phase.DONE

    override val status: String get() = "T2 ${phase.name} $progress/${cfg.t2Captures}"

    /** One GL-thread step; [readback] must already be created for the camera texture. */
    override fun onFrame(
        frame: Frame,
        readback: TextureReadback,
        record: FrameRecord,
    ) {
        if (phase == Phase.DONE) return
        readback.collect()?.let { onReadback(it) }
        val t = frame.timestamp
        if (t == 0L || t == lastNs) return
        if (lastNs != 0L) intervals.getOrPut(phase) { mutableListOf() }.add((t - lastNs) / NS_PER_MS)
        lastNs = t
        framesInPhase++
        when (phase) {
            Phase.BASELINE -> {
                if (framesInPhase >= cfg.t2BaselineFrames) next(Phase.ROUTINE)
            }

            Phase.ROUTINE -> {
                if (issued < cfg.t2Captures && framesInPhase % cfg.t2SpacingFrames == 0) routine(frame)
                if (issued >= cfg.t2Captures && idle()) next(Phase.READBACK)
            }

            Phase.READBACK -> {
                if (issued < cfg.t2Captures && framesInPhase % cfg.t2SpacingFrames == 0 && readback.capture(frame)) countIssued()
                if (issued >= cfg.t2Captures && readback.busy == 0 && idle()) next(Phase.PAIRED)
            }

            Phase.PAIRED -> {
                if (issued == 0 && pairedPlanes == null) {
                    val planes = acquire(frame) ?: return
                    if (readback.capture(frame)) {
                        pairedPlanes = planes
                        issued = 1
                    }
                }
                if (issued == 1 && readback.busy == 0 && idle()) next(Phase.DRAIN)
            }

            Phase.DRAIN -> {
                if (idle()) {
                    phase = Phase.DONE
                    worker.execute { finish(collected()) }
                }
            }

            Phase.DONE -> {}
        }
        progress = issued
    }

    private fun next(p: Phase) {
        phase = p
        framesInPhase = 0
        issued = 0
    }

    private fun countIssued() {
        issued++
        synchronized(lock) { outstanding++ }
    }

    private fun idle() = synchronized(lock) { outstanding == 0 }

    private fun acquire(frame: Frame): YuvPlanes? =
        try {
            frame.acquireCameraImage().use { it.copyPlanes(frame.timestamp) }
        } catch (_: NotYetAvailableException) {
            null
        }

    private fun routine(frame: Frame) {
        val start = System.nanoTime()
        val planes = acquire(frame) ?: return
        val copy = (System.nanoTime() - start) / NS_PER_MS
        val paired = ring.at(planes.tNs) != null
        countIssued()
        worker.execute {
            val k = scaleFactor(max(planes.width, planes.height), cfg.routineLongSide)
            val t0 = System.nanoTime()
            val nv = planes.toNv21(k)
            val t1 = System.nanoTime()
            val jpeg = Jpeg.fromNv21(nv, cfg.routineJpegQuality)
            val t2 = System.nanoTime()
            synchronized(lock) {
                routineSource = Size(planes.width, planes.height)
                routineOutput = Size(nv.width, nv.height)
                copyMs.add(copy)
                convertMs.add((t1 - t0) / NS_PER_MS)
                encodeMs.add((t2 - t1) / NS_PER_MS)
                jpegKb.add(jpeg.size / BYTES_PER_KB)
                if (paired) routinePaired++
                imageMinusFrameMs.add((planes.imageTsNs - planes.tNs) / NS_PER_MS)
                outstanding--
            }
        }
    }

    private fun onReadback(r: TextureReadback.Result) {
        val paired = ring.at(r.tNs) != null
        val planes = pairedPlanes?.takeIf { phase == Phase.PAIRED && it.tNs == r.tNs }
        if (planes != null) synchronized(lock) { outstanding++ }
        worker.execute {
            if (planes != null) {
                val a = planes.lumaThumb(cfg.t2ThumbWidth, cfg.t2ThumbHeight)
                val b = rgbaLumaThumb(r.rgba, r.width, r.height, cfg.t2ThumbWidth, cfg.t2ThumbHeight)
                synchronized(lock) {
                    orientation = bestOrientation(a, b, cfg.t2ThumbWidth, cfg.t2ThumbHeight)
                    outstanding--
                }
                return@execute
            }
            val t0 = System.nanoTime()
            val (jpeg, s) = Jpeg.fromRgba(r.rgba, r.width, r.height, cfg.highResLongSide, cfg.highResJpegQuality)
            val t1 = System.nanoTime()
            synchronized(lock) {
                readSource = Size(r.width, r.height)
                readOutput = Size((r.width * s).toInt(), (r.height * s).toInt())
                readScale = s
                readMs.add(r.readNs / NS_PER_MS)
                mapMs.add(r.mapNs / NS_PER_MS)
                readEncodeMs.add((t1 - t0) / NS_PER_MS)
                readJpegKb.add(jpeg.size / BYTES_PER_KB)
                if (paired) readPaired++
                outstanding--
            }
        }
    }

    private fun collected(): Collected =
        synchronized(lock) {
            val nominal = NS_PER_S / NS_PER_MS / targetFps
            val phases =
                intervals.mapValues { (_, v) ->
                    PhaseFrames(v.size + 1, Spread.of(v), v.count { it > cfg.t2DropFactor * nominal })
                }
            Collected(
                phases,
                routineSource,
                routineOutput,
                copyMs.toList(),
                convertMs.toList(),
                encodeMs.toList(),
                jpegKb.toList(),
                routinePaired,
                imageMinusFrameMs.toList(),
                readSource,
                readOutput,
                readScale,
                readMs.toList(),
                mapMs.toList(),
                readEncodeMs.toList(),
                readJpegKb.toList(),
                readPaired,
                orientation,
            )
        }

    private companion object {
        const val NS_PER_MS = 1e6
        const val NS_PER_S = 1e9
        const val BYTES_PER_KB = 1024.0
    }
}
