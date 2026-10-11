package org.beliefnav.frames.clock

import org.beliefnav.contracts.config.ArcoreClock
import org.beliefnav.contracts.config.ClockConfig
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import kotlin.math.abs
import kotlin.math.roundToLong
import kotlin.random.Random

/**
 * Simulated phone clocks over a hidden true time (ns since the session began).
 *
 * Monotonic time stops while the device sleeps; boot time keeps running and
 * also drifts against monotonic time by [driftPpm]. ARCore frame times are
 * monotonic time plus [arcoreOffsetNs].
 */
private class SyntheticClocks(
    val driftPpm: Double = 0.0,
    val sleeps: List<LongRange> = emptyList(),
    val arcoreOffsetNs: Long = 0,
    val bootStartNs: Long = 3_600_000_000_000,
    val monoStartNs: Long = 1_800_000_000_000,
) {
    private fun asleepBefore(t: Long): Long = sleeps.sumOf { s -> (minOf(t, s.last) - s.first).coerceAtLeast(0) }

    fun boot(t: Long): Long = bootStartNs + t + (t * driftPpm * 1e-6).roundToLong()

    fun mono(t: Long): Long = monoStartNs + t - asleepBefore(t)

    fun arcore(t: Long): Long = mono(t) + arcoreOffsetNs

    fun isAsleep(t: Long): Boolean = sleeps.any { t in it }

    /** A pair read at [t]; the nanoTime call lands up to [jitterNs] later. */
    fun pair(
        t: Long,
        rnd: Random,
        jitterNs: Long,
    ) = ClockPair(boot(t), mono(t + if (jitterNs > 0) rnd.nextLong(0, jitterNs) else 0))
}

class ClockMapTest {
    private val rnd = Random(7)
    private val minute = 60_000_000_000L

    // The pair-based mapping, for phones whose ARCore uses the monotonic clock.
    private val config = ClockConfig(arcoreClock = ArcoreClock.MONOTONIC)

    private fun mapFor(
        clocks: SyntheticClocks,
        minutes: Int,
        jitterNs: Long = 0,
        cfg: ClockConfig = config,
    ): ClockMap =
        ClockMap(cfg).apply {
            for (k in 0..minutes) add(clocks.pair(k * minute, rnd, jitterNs))
        }

    @Test
    fun `constant offset converts exactly`() {
        val clocks = SyntheticClocks()
        val map = mapFor(clocks, minutes = 5)
        repeat(200) {
            val t = rnd.nextLong(0, 5 * minute)
            val got = map.toArcore(clocks.boot(t))
            assertEquals(ClockQuality.INTERPOLATED, got.quality)
            assertEquals(clocks.arcore(t), got.arcoreNs)
        }
    }

    @Test
    fun `drift between the clocks is followed`() {
        // 5 ppm moves the offset by 0.3 ms per minute: below the step threshold,
        // but a constant offset would be off by up to 0.3 ms within a minute.
        val clocks = SyntheticClocks(driftPpm = 5.0)
        val jitter = 20_000L
        val map = mapFor(clocks, minutes = 30, jitterNs = jitter)
        var worstNaive = 0L
        repeat(2000) {
            val t = rnd.nextLong(0, 30 * minute)
            val got = map.toArcore(clocks.boot(t))
            assertEquals(ClockQuality.INTERPOLATED, got.quality)
            assertTrue(abs(got.arcoreNs - clocks.arcore(t)) <= 2 * jitter, "error ${got.arcoreNs - clocks.arcore(t)} ns")
            val k = t / minute
            val naive = clocks.boot(t) - (clocks.boot(k * minute) - clocks.mono(k * minute))
            worstNaive = maxOf(worstNaive, abs(naive - clocks.arcore(t)))
        }
        assertTrue(worstNaive > 200_000L, "the drift should matter: naive worst error $worstNaive ns")
    }

    @Test
    fun `times after the last pair are extrapolated along the drift`() {
        val clocks = SyntheticClocks(driftPpm = 5.0)
        val map = mapFor(clocks, minutes = 10)
        repeat(200) {
            val t = 10 * minute + rnd.nextLong(1, minute)
            val got = map.toArcore(clocks.boot(t))
            assertEquals(ClockQuality.EXTRAPOLATED, got.quality)
            assertTrue(abs(got.arcoreNs - clocks.arcore(t)) <= 1_000L)
        }
        val far = map.toArcore(clocks.boot(10 * minute + 3 * minute))
        assertEquals(ClockQuality.OUT_OF_RANGE, far.quality)
        assertNull(map.toArcoreOrNull(clocks.boot(10 * minute + 3 * minute)))
    }

    @Test
    fun `times before the first pair are extrapolated backwards`() {
        val clocks = SyntheticClocks()
        val map = ClockMap(config).apply { addAll(listOf(clocks.pair(minute, rnd, 0), clocks.pair(2 * minute, rnd, 0))) }
        val got = map.toArcore(clocks.boot(minute / 2))
        assertEquals(ClockQuality.EXTRAPOLATED, got.quality)
        assertEquals(clocks.arcore(minute / 2), got.arcoreNs)
    }

    @Test
    fun `a deep sleep makes only its own interval ambiguous`() {
        // The device sleeps for 30 s in minute 3.
        val sleep = (3 * minute + 10_000_000_000L)..(3 * minute + 40_000_000_000L)
        val clocks = SyntheticClocks(sleeps = listOf(sleep))
        val map = mapFor(clocks, minutes = 6)
        repeat(500) {
            val t = rnd.nextLong(0, 6 * minute)
            if (clocks.isAsleep(t)) return@repeat
            val got = map.toArcore(clocks.boot(t))
            if (t in 3 * minute until 4 * minute) {
                assertEquals(ClockQuality.AMBIGUOUS, got.quality)
                assertNull(map.toArcoreOrNull(clocks.boot(t)))
            } else {
                assertEquals(ClockQuality.INTERPOLATED, got.quality)
                assertEquals(clocks.arcore(t), got.arcoreNs)
            }
        }
    }

    @Test
    fun `the ARCore offset is applied`() {
        val offset = 2_500_000L
        val clocks = SyntheticClocks(arcoreOffsetNs = offset)
        val map = mapFor(clocks, minutes = 2, cfg = ClockConfig(arcoreClock = ArcoreClock.MONOTONIC, arcoreOffsetNs = offset))
        val t = 90_000_000_000L
        assertEquals(clocks.arcore(t), map.toArcore(clocks.boot(t)).arcoreNs)
    }

    @Test
    fun `residual stays below the T4 target with realistic read jitter`() {
        val clocks = SyntheticClocks(driftPpm = 1.0)
        val map = mapFor(clocks, minutes = 20, jitterNs = 200_000L)
        val limitNs = (config.maxResidualMs * 1e6).roundToLong()
        repeat(1000) {
            val t = rnd.nextLong(0, 21 * minute)
            val got = map.toArcore(clocks.boot(t))
            assertTrue(got.quality.usable)
            assertTrue(abs(got.arcoreNs - clocks.arcore(t)) < limitNs)
        }
    }

    @Test
    fun `pairs must increase`() {
        val map = ClockMap(config)
        map.add(ClockPair(10, 5))
        assertThrows(IllegalArgumentException::class.java) { map.add(ClockPair(10, 6)) }
        assertThrows(IllegalArgumentException::class.java) { map.add(ClockPair(11, 5)) }
        assertThrows(IllegalStateException::class.java) { ClockMap(config).toArcore(0) }
    }

    @Test
    fun onTheBootClockTimesPassThroughWithTheOffset() {
        val map = ClockMap(ClockConfig(arcoreClock = ArcoreClock.BOOTTIME, arcoreOffsetNs = 170_000))
        // No pairs are needed, and a sleep in between changes nothing.
        val t = map.toArcore(376_183_089_000_000_000)
        assertEquals(376_183_089_000_170_000, t.arcoreNs)
        assertEquals(ClockQuality.SAME_CLOCK, t.quality)
        assertTrue(t.quality.usable)
    }

    @Test
    fun theDefaultIsTheBootClockMeasuredOnTheA56() {
        assertEquals(ArcoreClock.BOOTTIME, ClockConfig().arcoreClock)
    }
}
