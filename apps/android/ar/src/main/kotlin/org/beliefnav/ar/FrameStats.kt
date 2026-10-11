package org.beliefnav.ar

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlin.math.ceil

/** Statistics of the camera loop over the last window of frames. */
@Serializable
data class Measured(
    val frames: Int,
    @SerialName("fps_median") val fpsMedian: Double,
    /** Frame rate at the 95th percentile of the frame interval: the slow end. */
    @SerialName("fps_p5") val fpsP5: Double,
    /** Includes waiting for the next camera frame: update() blocks in ARCore's default mode. */
    @SerialName("update_ms_p50") val updateMsP50: Double,
    @SerialName("update_ms_p95") val updateMsP95: Double,
    /**
     * System.nanoTime() at the end of session.update() minus the frame
     * timestamp; a small positive value means ARCore uses that clock (docs/06 6.3).
     */
    @SerialName("arcore_lag_ms_p50") val arcoreLagMsP50: Double,
    @SerialName("arcore_lag_ms_p95") val arcoreLagMsP95: Double,
    /** The same against SystemClock.elapsedRealtimeNanos(), the sensor clock. */
    @SerialName("boot_lag_ms_p50") val bootLagMsP50: Double,
    @SerialName("boot_lag_ms_p95") val bootLagMsP95: Double,
    @SerialName("tracking_share") val trackingShare: Double,
)

/**
 * Rolling statistics of the GL loop: camera frame intervals, the duration of
 * session.update(), how far the ARCore timestamp lags System.nanoTime(), and
 * the share of frames with tracking. Written on the GL thread, read anywhere.
 */
class FrameStats(
    private val window: Int,
) {
    private val intervals = LongRing(window)
    private val updates = LongRing(window)
    private val lags = LongRing(window)
    private val bootLags = LongRing(window)
    private val tracked = LongRing(window)
    private var lastFrameNs = 0L

    /** Adds one camera frame; a repeated timestamp (no new camera image) is ignored. */
    @Synchronized
    fun add(
        frameNs: Long,
        updateNs: Long,
        nowNs: Long,
        bootNs: Long,
        tracking: Boolean,
    ) {
        if (frameNs == lastFrameNs) return
        if (lastFrameNs != 0L) intervals.add(frameNs - lastFrameNs)
        lastFrameNs = frameNs
        updates.add(updateNs)
        lags.add(nowNs - frameNs)
        bootLags.add(bootNs - frameNs)
        tracked.add(if (tracking) 1 else 0)
    }

    @Synchronized
    fun frames(): Int = updates.size

    /** Median frame rate only: cheap enough for the pose display. */
    @Synchronized
    fun fpsMedian(): Double = rate(percentile(intervals.sorted(), MEDIAN))

    @Synchronized
    fun snapshot(): Measured {
        val iv = intervals.sorted()
        val up = updates.sorted()
        val lag = lags.sorted()
        val bootLag = bootLags.sorted()
        return Measured(
            frames = up.size,
            fpsMedian = rate(percentile(iv, MEDIAN)),
            fpsP5 = rate(percentile(iv, SLOW_END)),
            updateMsP50 = ms(percentile(up, MEDIAN)),
            updateMsP95 = ms(percentile(up, SLOW_END)),
            arcoreLagMsP50 = ms(percentile(lag, MEDIAN)),
            arcoreLagMsP95 = ms(percentile(lag, SLOW_END)),
            bootLagMsP50 = ms(percentile(bootLag, MEDIAN)),
            bootLagMsP95 = ms(percentile(bootLag, SLOW_END)),
            trackingShare = if (tracked.size == 0) 0.0 else tracked.sorted().sum().toDouble() / tracked.size,
        )
    }

    private companion object {
        const val MEDIAN = 0.5
        const val SLOW_END = 0.95
        const val NS_PER_S = 1e9
        const val NS_PER_MS = 1e6

        fun rate(intervalNs: Long?): Double = if (intervalNs == null || intervalNs <= 0) 0.0 else NS_PER_S / intervalNs

        fun ms(ns: Long?): Double = (ns ?: 0L) / NS_PER_MS
    }
}

/** Nearest-rank percentile of sorted values, or null when there are none. */
fun percentile(
    sorted: LongArray,
    q: Double,
): Long? = if (sorted.isEmpty()) null else sorted[(ceil(q * sorted.size).toInt() - 1).coerceIn(0, sorted.size - 1)]

/** A fixed-size ring of the most recent values. */
internal class LongRing(
    private val capacity: Int,
) {
    private val values = LongArray(capacity)
    private var next = 0
    var size = 0
        private set

    fun add(v: Long) {
        values[next] = v
        next = (next + 1) % capacity
        if (size < capacity) size++
    }

    fun sorted(): LongArray = values.copyOf(size).also { it.sort() }
}
