package org.beliefnav.ar

import android.os.SystemClock
import com.google.ar.core.Frame
import com.google.ar.core.exceptions.NotYetAvailableException
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import org.beliefnav.contracts.capture.DeviceSample
import java.util.concurrent.Executor
import kotlin.math.max

/** Settings and pass limits of test T1 (docs/17 section 6) and the T10 limits measured with it. */
@Serializable
data class SoakConfig(
    @SerialName("duration_s") val durationS: Double = 1800.0,
    /** Guidance-like load: routine query images, readbacks and OCR (docs/06 6.2). */
    @SerialName("routine_period_ms") val routinePeriodMs: Long = 1_500,
    @SerialName("readback_period_ms") val readbackPeriodMs: Long = 6_000,
    @SerialName("ocr_period_ms") val ocrPeriodMs: Long = 1_000,
    @SerialName("sample_period_s") val samplePeriodS: Double = 10.0,
    @SerialName("min_fps") val minFps: Double = 28.0,
    @SerialName("max_loss_s") val maxLossS: Double = 2.0,
    /** PowerManager.THERMAL_STATUS_MODERATE. */
    @SerialName("max_thermal_status") val maxThermalStatus: Int = 2,
    @SerialName("max_pss_mb") val maxPssMb: Double = 1536.0,
    @SerialName("max_jank_share") val maxJankShare: Double = 0.01,
)

/** One window of the soak. */
@Serializable
data class SoakSample(
    @SerialName("t_s") val tS: Double,
    @SerialName("fps_median") val fpsMedian: Double,
    val frames: Int,
    @SerialName("tracking_share") val trackingShare: Double,
    val device: DeviceSample,
)

/** Main-thread frames, measured by the app (test T10). */
@Serializable
data class MainThreadFrames(
    val frames: Int,
    /** Frames whose interval exceeded twice the median interval of the run. */
    val janky: Int,
    @SerialName("jank_share") val jankShare: Double,
)

@Serializable
data class T1Pass(
    val fps: Boolean,
    @SerialName("tracking_losses") val trackingLosses: Boolean,
    val thermal: Boolean,
    val memory: Boolean,
    val jank: Boolean?,
)

/** Result of test T1 (with the T10 memory and jank measures). */
@Serializable
data class T1Report(
    val schema: String = SCHEMA,
    @SerialName("created_utc") val createdUtc: String,
    val device: DeviceInfo,
    val arcore: ArcoreInfo,
    val mode: CameraMode?,
    @SerialName("duration_s") val durationS: Double,
    @SerialName("fps_median") val fpsMedian: Double,
    @SerialName("fps_worst_window") val fpsWorstWindow: Double,
    @SerialName("longest_loss_s") val longestLossS: Double,
    @SerialName("max_thermal_status") val maxThermalStatus: Int,
    /** Seconds into the soak when each thermal status was first reached. */
    @SerialName("first_thermal_s") val firstThermalS: Map<Int, Double>,
    @SerialName("battery_used_pct") val batteryUsedPct: Int,
    @SerialName("charging_at_any_time") val chargingAtAnyTime: Boolean,
    @SerialName("max_pss_mb") val maxPssMb: Double,
    @SerialName("main_thread") val mainThread: MainThreadFrames? = null,
    val ocr: Int,
    val routine: Int,
    val readbacks: Int,
    val samples: List<SoakSample>,
    val pass: T1Pass,
    val config: SoakConfig,
    @SerialName("capture_config") val captureConfig: CaptureConfig,
) {
    fun toJson(): String = json.encodeToString(serializer(), this)

    /** Adds the app's main-thread measures and their pass flag. */
    fun withMainThread(m: MainThreadFrames): T1Report = copy(mainThread = m, pass = pass.copy(jank = m.jankShare <= config.maxJankShare))

    companion object {
        const val SCHEMA = "beliefnav.t1/1"
        private val json =
            Json {
                prettyPrint = true
                encodeDefaults = true
            }
    }
}

/**
 * Test T1: for [SoakConfig.durationS] the AR session runs a guidance-like
 * load (routine query JPEGs, high-resolution readbacks, OCR on the routine
 * image) and records frame rate, tracking, heat, battery and memory every
 * [SoakConfig.samplePeriodS]. The route ribbon is not drawn yet (Step 10).
 */
class SoakTest(
    private val cfg: SoakConfig,
    private val capture: CaptureConfig,
    private val worker: Executor,
    private val reader: TextReader?,
    private val device: DeviceMonitor,
    private val rotationDeg: () -> Int,
    private val finish: (List<SoakSample>, SoakTotals) -> Unit,
) : FrameTest {
    /** Counts over the whole soak. */
    data class SoakTotals(
        val durationS: Double,
        val longestLossS: Double,
        val ocr: Int,
        val routine: Int,
        val readbacks: Int,
        val fpsAll: List<Double>,
    )

    private val startMs = SystemClock.elapsedRealtime()
    private var lastRoutineMs = 0L
    private var lastReadbackMs = 0L
    private var lastOcrMs = 0L
    private var lastSampleMs = startMs
    private var lastNs = 0L
    private val window = mutableListOf<Double>()
    private val all = mutableListOf<Double>()
    private var windowTracked = 0
    private var windowFrames = 0
    private var lossStartNs = 0L
    private var longestLossNs = 0L
    private var ocr = 0
    private var routine = 0
    private var readbacks = 0
    private val samples = mutableListOf<SoakSample>()

    @Volatile
    private var stopped = false

    @Volatile
    private var finished = false

    override val done: Boolean get() = finished

    override val status: String
        get() = "T1 ${((SystemClock.elapsedRealtime() - startMs) / MS_PER_S).toInt()} of ${cfg.durationS.toInt()} s"

    /** Ends the soak early; the result covers the time so far. */
    fun stop() {
        stopped = true
    }

    override fun onFrame(
        frame: Frame,
        readback: TextureReadback,
        record: FrameRecord,
    ) {
        if (finished) return
        readback.collect()?.let { r ->
            worker.execute { Jpeg.fromRgba(r.rgba, r.width, r.height, capture.highResLongSide, capture.highResJpegQuality) }
        }
        val t = record.tNs
        if (t == lastNs) return
        if (lastNs != 0L) {
            val gap = (t - lastNs) / NS_PER_MS
            window.add(gap)
            all.add(gap)
        }
        lastNs = t
        windowFrames++
        if (record.tracking) {
            windowTracked++
            if (lossStartNs != 0L) longestLossNs = max(longestLossNs, t - lossStartNs)
            lossStartNs = 0L
        } else if (lossStartNs == 0L) {
            lossStartNs = t
        }
        val now = SystemClock.elapsedRealtime()
        if (now - lastRoutineMs >= cfg.routinePeriodMs) {
            lastRoutineMs = now
            routineImage(frame, now)
        }
        if (now - lastReadbackMs >= cfg.readbackPeriodMs && readback.capture(frame)) {
            lastReadbackMs = now
            readbacks++
        }
        if (now - lastSampleMs >= cfg.samplePeriodS * MS_PER_S) {
            lastSampleMs = now
            sample(now)
        }
        if (stopped || now - startMs >= cfg.durationS * MS_PER_S) {
            finished = true
            val totals =
                SoakTotals(
                    (now - startMs) / MS_PER_S,
                    longestLossNs / NS_PER_S,
                    ocr,
                    routine,
                    readbacks,
                    all.map { MS_PER_S / it },
                )
            val out = samples.toList()
            worker.execute { finish(out, totals) }
        }
    }

    private fun routineImage(
        frame: Frame,
        now: Long,
    ) {
        val planes =
            try {
                frame.acquireCameraImage().use { it.copyPlanes(frame.timestamp) }
            } catch (_: NotYetAvailableException) {
                return
            }
        routine++
        val withOcr = reader != null && now - lastOcrMs >= cfg.ocrPeriodMs
        if (withOcr) {
            lastOcrMs = now
            ocr++
        }
        val rot = rotationDeg()
        worker.execute {
            val nv = planes.toNv21(scaleFactor(max(planes.width, planes.height), capture.routineLongSide))
            Jpeg.fromNv21(nv, capture.routineJpegQuality)
            if (withOcr) reader?.read(nv, rot)
        }
    }

    private fun sample(now: Long) {
        val gaps = window.sorted()
        val fps = if (gaps.isEmpty()) 0.0 else MS_PER_S / gaps[gaps.size / 2]
        val frames = windowFrames
        val share = if (frames == 0) 0.0 else windowTracked.toDouble() / frames
        val tS = (now - startMs) / MS_PER_S
        window.clear()
        windowFrames = 0
        windowTracked = 0
        worker.execute {
            val s = SoakSample(tS, fps, frames, share, device.sample())
            synchronized(samples) { samples.add(s) }
        }
    }

    private companion object {
        const val MS_PER_S = 1000.0
        const val NS_PER_MS = 1e6
        const val NS_PER_S = 1e9
    }
}

/** The T1 report from a finished soak. */
fun t1Report(
    createdUtc: String,
    device: DeviceInfo,
    arcore: ArcoreInfo,
    mode: CameraMode?,
    samples: List<SoakSample>,
    totals: SoakTest.SoakTotals,
    cfg: SoakConfig,
    capture: CaptureConfig,
): T1Report {
    val fpsAll = totals.fpsAll.sorted()
    val fpsMedian = if (fpsAll.isEmpty()) 0.0 else fpsAll[fpsAll.size / 2]
    val worst = samples.filter { it.frames > 0 }.minOfOrNull { it.fpsMedian } ?: 0.0
    val maxThermal = samples.maxOfOrNull { it.device.thermalStatus } ?: -1
    val first = mutableMapOf<Int, Double>()
    for (s in samples) first.putIfAbsent(s.device.thermalStatus, s.tS)
    val battery = if (samples.size < 2) 0 else samples.first().device.batteryPct - samples.last().device.batteryPct
    val pss = samples.maxOfOrNull { it.device.appPssMb } ?: 0.0
    return T1Report(
        createdUtc = createdUtc,
        device = device,
        arcore = arcore,
        mode = mode,
        durationS = totals.durationS,
        fpsMedian = fpsMedian,
        fpsWorstWindow = worst,
        longestLossS = totals.longestLossS,
        maxThermalStatus = maxThermal,
        firstThermalS = first.toSortedMap(),
        batteryUsedPct = battery,
        chargingAtAnyTime = samples.any { it.device.charging },
        maxPssMb = pss,
        ocr = totals.ocr,
        routine = totals.routine,
        readbacks = totals.readbacks,
        samples = samples,
        pass =
            T1Pass(
                fps = fpsMedian >= cfg.minFps,
                trackingLosses = totals.longestLossS <= cfg.maxLossS,
                thermal = maxThermal in 0..cfg.maxThermalStatus,
                memory = pss < cfg.maxPssMb,
                jank = null,
            ),
        config = cfg,
        captureConfig = capture,
    )
}
