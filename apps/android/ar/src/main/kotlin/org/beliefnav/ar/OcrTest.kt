package org.beliefnav.ar

import com.google.ar.core.Frame
import com.google.ar.core.exceptions.NotYetAvailableException
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.util.concurrent.Executor
import kotlin.math.max

/** Settings of test T3 (docs/17 section 6). */
@Serializable
data class OcrTestConfig(
    /** Readings per path at one distance. */
    val attempts: Int = 10,
    /** Frames between two readings. */
    @SerialName("spacing_frames") val spacingFrames: Int = 6,
    /** Read rate a path needs at a distance to count as reading there. */
    @SerialName("min_read_rate") val minReadRate: Double = 0.8,
)

/** One reading of one path. */
@Serializable
data class OcrAttempt(
    @SerialName("distance_m") val distanceM: Double,
    /** VGA (routine query image) or HIGH (readback at the high-resolution query size). */
    val path: String,
    val found: Boolean,
    val ms: Double,
    /** What was read, joined and cut short; text from the building, no image. */
    val text: String,
)

@Serializable
data class OcrCell(
    @SerialName("distance_m") val distanceM: Double,
    val path: String,
    val attempts: Int,
    val reads: Int,
    @SerialName("read_rate") val readRate: Double,
    @SerialName("ms_p50") val msP50: Double,
)

/** Result of test T3: read rate against distance for both image paths. */
@Serializable
data class T3Report(
    val schema: String = SCHEMA,
    @SerialName("created_utc") val createdUtc: String,
    val device: DeviceInfo,
    val target: String,
    val cells: List<OcrCell>,
    /** Farthest distance each path reads at the minimum read rate. */
    @SerialName("reach_m") val reachM: Map<String, Double>,
    val attempts: List<OcrAttempt>,
    val config: OcrTestConfig,
    @SerialName("capture_config") val captureConfig: CaptureConfig,
) {
    fun toJson(): String = json.encodeToString(serializer(), this)

    companion object {
        const val SCHEMA = "beliefnav.t3/1"
        const val VGA = "VGA"
        const val HIGH = "HIGH"
        private val json =
            Json {
                prettyPrint = true
                encodeDefaults = true
            }

        fun cells(attempts: List<OcrAttempt>): List<OcrCell> =
            attempts
                .groupBy { it.distanceM to it.path }
                .map { (k, v) ->
                    val ms = v.map { it.ms }.sorted()
                    OcrCell(k.first, k.second, v.size, v.count { it.found }, v.count { it.found }.toDouble() / v.size, ms[ms.size / 2])
                }.sortedWith(compareBy({ it.path }, { it.distanceM }))

        fun reach(
            cells: List<OcrCell>,
            minRate: Double,
        ): Map<String, Double> =
            cells
                .filter { it.readRate >= minRate }
                .groupBy { it.path }
                .mapValues { (_, v) -> v.maxOf { it.distanceM } }
    }
}

/**
 * Test T3: when asked, reads [OcrTestConfig.attempts] frames at the stated
 * distance through both paths, the routine VGA image and the readback at
 * the high-resolution query size, and checks each for the target text.
 * Readings run on the worker; no image is kept.
 */
class OcrTest(
    private val cfg: OcrTestConfig,
    private val capture: CaptureConfig,
    private val worker: Executor,
    private val reader: TextReader,
    private val rotationDeg: () -> Int,
    private val onAttempt: (OcrAttempt) -> Unit,
) : FrameTest {
    @Volatile
    private var target = ""

    @Volatile
    private var distanceM = 0.0

    @Volatile
    private var left = 0

    @Volatile
    private var closed = false
    private var frames = 0

    // The readback started with a VGA reading is collected a frame later;
    // these say which distance and target it belongs to.
    @Volatile
    private var pendingDistance = 0.0

    @Volatile
    private var pendingTarget = ""

    override val done: Boolean get() = closed

    override val status: String get() = if (left > 0) "T3 at $distanceM m, $left left" else "T3 ready"

    /** Starts readings at [distance] metres; ignored while a series is running. */
    fun measure(
        distance: Double,
        text: String,
    ) {
        if (left > 0) return
        target = text
        distanceM = distance
        left = cfg.attempts
    }

    fun close() {
        closed = true
    }

    override fun onFrame(
        frame: Frame,
        readback: TextureReadback,
        record: FrameRecord,
    ) {
        readback.collect()?.let { r -> readHigh(r) }
        frames++
        if (left <= 0 || frames % cfg.spacingFrames != 0) return
        val planes =
            try {
                frame.acquireCameraImage().use { it.copyPlanes(frame.timestamp) }
            } catch (_: NotYetAvailableException) {
                return
            }
        if (!readback.capture(frame)) return
        left--
        val d = distanceM
        val t = target
        val rot = rotationDeg()
        worker.execute {
            val nv = planes.toNv21(scaleFactor(max(planes.width, planes.height), capture.routineLongSide))
            val read = reader.read(nv, rot)
            onAttempt(OcrAttempt(d, T3Report.VGA, textFound(read.lines, t), read.ms, read.lines.joinToString(" | ").take(TEXT_CHARS)))
        }
        pendingDistance = d
        pendingTarget = t
    }

    private fun readHigh(r: TextureReadback.Result) {
        val d = pendingDistance
        val t = pendingTarget
        val rot = rotationDeg()
        worker.execute {
            val (img, _) = scaledBitmap(r.rgba, r.width, r.height, capture.highResLongSide)
            val read = reader.read(img, rot)
            img.recycle()
            onAttempt(OcrAttempt(d, T3Report.HIGH, textFound(read.lines, t), read.ms, read.lines.joinToString(" | ").take(TEXT_CHARS)))
        }
    }

    private companion object {
        const val TEXT_CHARS = 80
    }
}
