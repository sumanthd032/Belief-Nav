package org.beliefnav.frames.clock

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * Settings of the sensor-to-ARCore clock conversion (docs/17 H1, docs/06 §6.3).
 *
 * Defaults mirror `beliefnav_core.config.ClockConfig`; a test checks that both
 * match `fixtures/config/defaults.json`.
 */
@Serializable
data class ClockConfig(
    /** How often the app logs an (elapsedRealtimeNanos, nanoTime) pair. */
    @SerialName("pair_period_s") val pairPeriodS: Double = 60.0,
    /**
     * A change of offset between two consecutive pairs larger than this is a
     * step (the device slept), not drift. Times between those pairs are ambiguous.
     */
    @SerialName("jump_threshold_ns") val jumpThresholdNs: Long = 1_000_000,
    /** How far before the first or after the last pair a time may be extrapolated. */
    @SerialName("max_extrapolation_ns") val maxExtrapolationNs: Long = 120_000_000_000,
    /**
     * Constant from nanoTime to the ARCore frame time base. ARCore documents the
     * base only as "likely System.nanoTime()", so it starts at 0 and is
     * measured by the gyro versus ARCore cross-correlation (device test T4).
     */
    @SerialName("arcore_offset_ns") val arcoreOffsetNs: Long = 0,
    /** Target for the residual camera-IMU offset after conversion (T4). */
    @SerialName("max_residual_ms") val maxResidualMs: Double = 5.0,
)
