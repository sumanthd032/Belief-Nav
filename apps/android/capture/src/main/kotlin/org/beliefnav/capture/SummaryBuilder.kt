package org.beliefnav.capture

import org.beliefnav.contracts.capture.CaptureSummary
import org.beliefnav.contracts.capture.ImuRates

/**
 * The counts and checks of a capture session (docs/08 3), built as the
 * session runs: frame drops, monotonic timestamps, tracking losses after
 * the first tracked frame, measured IMU rates. Thread-safe.
 */
class SummaryBuilder(
    private val settings: CaptureSettings,
    startFloor: Int,
) {
    private var frames = 0
    private var firstNs = 0L
    private var lastNs = 0L
    private var drops = 0
    private var maxGapNs = 0L
    private var monotonic = true
    private var tracked = 0
    private var everTracked = false
    private var lossStartNs = NOT_LOST
    private var losses = 0
    private var longestLossNs = 0L
    private var images = 0
    private var skipped = 0
    private var depth = 0
    private var wifi = 0
    private var annotations = 0
    private var clocks = 0
    private var maxThermal = -1
    private val glWorkNs = ArrayList<Long>()
    private val floors = linkedSetOf(startFloor)
    private val imu = mutableMapOf<Char, LongArray>()

    @Synchronized
    fun frame(
        tNs: Long,
        tracking: Boolean,
    ) {
        if (frames == 0) {
            firstNs = tNs
        } else {
            val gap = tNs - lastNs
            if (gap <= 0) monotonic = false
            if (gap > settings.dropFactor * NS_PER_S / settings.nominalFps) drops++
            maxGapNs = maxOf(maxGapNs, gap)
        }
        frames++
        lastNs = tNs
        if (tracking) {
            tracked++
            if (lossStartNs != NOT_LOST) {
                longestLossNs = maxOf(longestLossNs, tNs - lossStartNs)
                lossStartNs = NOT_LOST
            }
            everTracked = true
        } else if (everTracked && lossStartNs == NOT_LOST) {
            losses++
            lossStartNs = tNs
        }
    }

    /** One IMU sample of sensor A, G or M; keeps count, first and last time. */
    @Synchronized
    fun imu(
        sensor: Char,
        tBootNs: Long,
    ) {
        val s = imu.getOrPut(sensor) { longArrayOf(0, tBootNs, tBootNs) }
        s[0]++
        s[2] = tBootNs
    }

    @Synchronized fun image() {
        images++
    }

    @Synchronized fun skippedImage() {
        skipped++
    }

    @Synchronized fun depth() {
        depth++
    }

    @Synchronized fun wifi() {
        wifi++
    }

    @Synchronized fun clock() {
        clocks++
    }

    /** Time the recorder spent on one frame on the GL thread. */
    @Synchronized fun glWork(ns: Long) {
        glWorkNs.add(ns)
    }

    @Synchronized fun thermal(status: Int) {
        maxThermal = maxOf(maxThermal, status)
    }

    @Synchronized
    fun annotation(floor: Int?) {
        annotations++
        floor?.let { floors.add(it) }
    }

    @Synchronized fun frames(): Int = frames

    @Synchronized fun images(): Int = images

    @Synchronized fun wifiScans(): Int = wifi

    @Synchronized
    fun build(
        sessionId: String,
        bytes: Long,
    ): CaptureSummary {
        if (lossStartNs != NOT_LOST) longestLossNs = maxOf(longestLossNs, lastNs - lossStartNs)
        return CaptureSummary(
            sessionId = sessionId,
            durationS = if (frames < 2) 0.0 else (lastNs - firstNs) / NS_PER_S,
            frames = frames,
            droppedFrames = drops,
            maxGapMs = maxGapNs / NS_PER_MS,
            monotonic = monotonic,
            trackingShare = if (frames == 0) 0.0 else tracked.toDouble() / frames,
            trackingLosses = losses,
            longestLossS = longestLossNs / NS_PER_S,
            images = images,
            skippedImages = skipped,
            depthFrames = depth,
            imuSamples = imu.values.sumOf { it[0] },
            imuRates = ImuRates(rate('A'), rate('G'), rate('M')),
            wifiScans = wifi,
            annotations = annotations,
            floors = floors.toList(),
            clockSamples = clocks,
            maxThermalStatus = maxThermal,
            glWorkMsP95 = glWorkNs.sorted().let { if (it.isEmpty()) 0.0 else it[((it.size - 1) * P95).toInt()] / NS_PER_MS },
            glWorkMsMax = (glWorkNs.maxOrNull() ?: 0L) / NS_PER_MS,
            bytes = bytes,
        )
    }

    private fun rate(sensor: Char): Double {
        val s = imu[sensor] ?: return 0.0
        val span = s[2] - s[1]
        return if (s[0] < 2 || span <= 0) 0.0 else (s[0] - 1) * NS_PER_S / span
    }

    private companion object {
        const val NOT_LOST = Long.MIN_VALUE
        const val NS_PER_S = 1e9
        const val NS_PER_MS = 1e6
        const val P95 = 0.95
    }
}
