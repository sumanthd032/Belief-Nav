package org.beliefnav.frames.clock

import org.beliefnav.contracts.config.ArcoreClock
import org.beliefnav.contracts.config.ClockConfig
import kotlin.math.abs
import kotlin.math.roundToLong

/**
 * One logged clock pair: `SystemClock.elapsedRealtimeNanos()` ([bootNs],
 * CLOCK_BOOTTIME, the base of `SensorEvent.timestamp`) and `System.nanoTime()`
 * ([monoNs], CLOCK_MONOTONIC), read back to back. ARCore frame times use one
 * of the two, which differs by phone (ClockConfig.arcoreClock).
 */
data class ClockPair(
    val bootNs: Long,
    val monoNs: Long,
) {
    /** Boot time minus monotonic time. It grows by the length of every deep sleep. */
    val offsetNs: Long get() = bootNs - monoNs
}

enum class ClockQuality {
    /** ARCore uses the boot clock itself (ClockConfig.arcoreClock BOOTTIME): nothing to map. */
    SAME_CLOCK,

    /** Between two pairs with no step in between. */
    INTERPOLATED,

    /** Before the first or after the last pair, within the allowed range. */
    EXTRAPOLATED,

    /** Between two pairs whose offsets differ by a step: the device slept in between. */
    AMBIGUOUS,

    /** Too far before the first or after the last pair. */
    OUT_OF_RANGE,
    ;

    /** Whether a converted time of this quality may be paired with ARCore data. */
    val usable: Boolean get() = this == SAME_CLOCK || this == INTERPOLATED || this == EXTRAPOLATED
}

data class ConvertedTime(
    val arcoreNs: Long,
    val quality: ClockQuality,
)

/**
 * Converts sensor timestamps (boot time) into the ARCore time base from logged
 * clock pairs (docs/17 H1, docs/06 §6.3).
 *
 * The offset between the two clocks is interpolated linearly between pairs, so
 * slow drift is followed. A step larger than [ClockConfig.jumpThresholdNs]
 * between two pairs means the device slept; times in that interval cannot be
 * placed and are marked [ClockQuality.AMBIGUOUS]. Pairs must be added in
 * increasing time order.
 */
class ClockMap(
    private val config: ClockConfig = ClockConfig(),
) {
    private val pairs = ArrayList<ClockPair>()

    val size: Int get() = pairs.size

    fun add(pair: ClockPair) {
        val last = pairs.lastOrNull()
        if (last != null) {
            require(pair.bootNs > last.bootNs && pair.monoNs > last.monoNs) {
                "clock pairs must increase in both clocks: $last then $pair"
            }
        }
        pairs.add(pair)
    }

    fun addAll(newPairs: Iterable<ClockPair>) = newPairs.forEach(::add)

    /**
     * Converts a boot-time timestamp into the ARCore base. When ARCore uses
     * the boot clock (T4 on the A56, D-0071) only the measured offset is added
     * and no pairs are needed.
     */
    fun toArcore(bootNs: Long): ConvertedTime {
        if (config.arcoreClock == ArcoreClock.BOOTTIME) return ConvertedTime(bootNs + config.arcoreOffsetNs, ClockQuality.SAME_CLOCK)
        check(pairs.isNotEmpty()) { "no clock pairs logged yet" }
        val (offset, quality) = offsetAt(bootNs)
        return ConvertedTime(bootNs - offset + config.arcoreOffsetNs, quality)
    }

    /** The converted time, or null if its quality is not usable. */
    fun toArcoreOrNull(bootNs: Long): Long? = toArcore(bootNs).takeIf { it.quality.usable }?.arcoreNs

    private fun isStep(
        a: ClockPair,
        b: ClockPair,
    ): Boolean = abs(b.offsetNs - a.offsetNs) > config.jumpThresholdNs

    private fun interpolate(
        a: ClockPair,
        b: ClockPair,
        bootNs: Long,
    ): Long {
        val frac = (bootNs - a.bootNs).toDouble() / (b.bootNs - a.bootNs).toDouble()
        return a.offsetNs + (frac * (b.offsetNs - a.offsetNs)).roundToLong()
    }

    private fun offsetAt(bootNs: Long): Pair<Long, ClockQuality> {
        val first = pairs.first()
        val last = pairs.last()
        if (bootNs < first.bootNs) {
            return extrapolate(bootNs, first, first.bootNs - bootNs, pairs.getOrNull(1)?.let { first to it })
        }
        if (bootNs > last.bootNs) {
            val before = pairs.getOrNull(pairs.size - 2)
            return extrapolate(bootNs, last, bootNs - last.bootNs, before?.let { it to last })
        }
        // Last pair whose boot time is at or before bootNs.
        var lo = 0
        var hi = pairs.size - 1
        while (lo < hi) {
            val mid = (lo + hi + 1) / 2
            if (pairs[mid].bootNs <= bootNs) lo = mid else hi = mid - 1
        }
        val a = pairs[lo]
        if (a.bootNs == bootNs || lo == pairs.size - 1) return a.offsetNs to ClockQuality.INTERPOLATED
        val b = pairs[lo + 1]
        if (isStep(a, b)) {
            val nearest = if (bootNs - a.bootNs <= b.bootNs - bootNs) a else b
            return nearest.offsetNs to ClockQuality.AMBIGUOUS
        }
        return interpolate(a, b, bootNs) to ClockQuality.INTERPOLATED
    }

    /**
     * Extrapolates from [anchor] along the neighbouring segment when it has no
     * step (following drift), otherwise with a constant offset.
     */
    private fun extrapolate(
        bootNs: Long,
        anchor: ClockPair,
        distanceNs: Long,
        segment: Pair<ClockPair, ClockPair>?,
    ): Pair<Long, ClockQuality> {
        val offset =
            if (segment != null && !isStep(segment.first, segment.second)) {
                interpolate(segment.first, segment.second, bootNs)
            } else {
                anchor.offsetNs
            }
        val quality = if (distanceNs <= config.maxExtrapolationNs) ClockQuality.EXTRAPOLATED else ClockQuality.OUT_OF_RANGE
        return offset to quality
    }
}
