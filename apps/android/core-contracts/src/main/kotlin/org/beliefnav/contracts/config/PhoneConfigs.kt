package org.beliefnav.contracts.config

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Phone-side component configs. Each mirrors the class of the same name in
// beliefnav_core.config.components (defaults, field names, units); a test
// checks both against fixtures/config/defaults.json. Field names carry their
// unit. Every threshold of a component lives here and nowhere else.

/** Sensor to ARCore time conversion (docs/17 H1, docs/06 §6.3). */
@Serializable
data class ClockConfig(
    @SerialName("pair_period_s") val pairPeriodS: Double = 60.0,
    /** An offset step between two pairs above this means the device slept. */
    @SerialName("jump_threshold_ns") val jumpThresholdNs: Long = 1_000_000,
    @SerialName("max_extrapolation_ns") val maxExtrapolationNs: Long = 120_000_000_000,
    /** nanoTime to ARCore frame time; measured by device test T4. */
    @SerialName("arcore_offset_ns") val arcoreOffsetNs: Long = 0,
    @SerialName("max_residual_ms") val maxResidualMs: Double = 5.0,
)

/** Gravity-aware 4-DoF alignment filter (docs/07 §2). */
@Serializable
data class FilterConfig(
    @SerialName("sigma_h_m_per_sqrt_m") val sigmaHMPerSqrtM: Double = 0.05,
    @SerialName("sigma_v_m_per_sqrt_m") val sigmaVMPerSqrtM: Double = 0.02,
    @SerialName("sigma_yaw_deg_per_sqrt_m") val sigmaYawDegPerSqrtM: Double = 0.4,
    @SerialName("tracking_reset_q_scale") val trackingResetQScale: Double = 100.0,
    @SerialName("tracking_reset_yaw_deg") val trackingResetYawDeg: Double = 10.0,
    @SerialName("reanchor_distance_m") val reanchorDistanceM: Double = 50.0,
    @SerialName("anchor_spacing_m") val anchorSpacingM: Double = 15.0,
    @SerialName("gravity_gate_deg") val gravityGateDeg: Double = 4.0,
    @SerialName("mahalanobis_gate_prob") val mahalanobisGateProb: Double = 0.999,
)

/** Multi-hypothesis belief (docs/07 §3.1 to §3.3). */
@Serializable
data class MixtureConfig(
    @SerialName("max_hypotheses") val maxHypotheses: Int = 6,
    @SerialName("spawn_min_p_correct") val spawnMinPCorrect: Double = 0.5,
    @SerialName("spawn_weight") val spawnWeight: Double = 0.2,
    @SerialName("prune_weight") val pruneWeight: Double = 0.01,
    @SerialName("merge_distance_m") val mergeDistanceM: Double = 1.0,
    @SerialName("merge_yaw_deg") val mergeYawDeg: Double = 5.0,
)

/** Scene-text evidence (docs/07 §3.4a). */
@Serializable
data class TextEvidenceConfig(
    @SerialName("min_similarity") val minSimilarity: Double = 0.8,
    @SerialName("max_facing_deg") val maxFacingDeg: Double = 70.0,
    @SerialName("min_char_px") val minCharPx: Double = 16.0,
)

/** Wi-Fi evidence (docs/07 §3.4b). */
@Serializable
data class WifiEvidenceConfig(
    @SerialName("missing_rssi_dbm") val missingRssiDbm: Double = -100.0,
)

/** Stairs, lift and continuity evidence (docs/07 §3.4c, docs/06 §6.3). */
@Serializable
data class MotionConfig(
    @SerialName("stairs_min_dy_m") val stairsMinDyM: Double = 2.2,
    @SerialName("stairs_window_s") val stairsWindowS: Double = 60.0,
    @SerialName("lift_tracking_loss_s") val liftTrackingLossS: Double = 3.0,
    @SerialName("lift_accel_m_s2") val liftAccelMS2: Double = 0.3,
    @SerialName("lift_min_duration_s") val liftMinDurationS: Double = 4.0,
    @SerialName("lift_max_duration_s") val liftMaxDurationS: Double = 30.0,
    @SerialName("offmap_tolerance_m") val offmapToleranceM: Double = 1.5,
)

/** Commitment and integrity (docs/07 §3.5). */
@Serializable
data class CommitConfig(
    /** Replaced by the Learn-then-Test certified value once sessions exist. */
    @SerialName("min_weight") val minWeight: Double = 0.97,
    @SerialName("max_ellipse_m") val maxEllipseM: Double = 1.5,
    @SerialName("ellipse_prob") val ellipseProb: Double = 0.95,
)

/** Phone-side localization belief (module `belief`). */
@Serializable
data class BeliefConfig(
    val filter: FilterConfig = FilterConfig(),
    val mixture: MixtureConfig = MixtureConfig(),
    val text: TextEvidenceConfig = TextEvidenceConfig(),
    val wifi: WifiEvidenceConfig = WifiEvidenceConfig(),
    val motion: MotionConfig = MotionConfig(),
    val commit: CommitConfig = CommitConfig(),
)

/** Active disambiguation prompts (docs/07 §4). */
@Serializable
data class ActiveConfig(
    @SerialName("heading_bins") val headingBins: Int = 8,
    @SerialName("yaw_actions_deg") val yawActionsDeg: List<Double> =
        listOf(0.0, 45.0, -45.0, 90.0, -90.0, 135.0, -135.0, 180.0),
    @SerialName("rotation_speed_deg_s") val rotationSpeedDegS: Double = 60.0,
    @SerialName("walk_speed_m_s") val walkSpeedMS: Double = 1.0,
    @SerialName("base_cost_s") val baseCostS: Double = 1.0,
    @SerialName("min_info_gain_bits") val minInfoGainBits: Double = 0.1,
    @SerialName("align_tolerance_deg") val alignToleranceDeg: Double = 15.0,
    @SerialName("align_hold_ms") val alignHoldMs: Double = 300.0,
)

/** Routing, common-prefix guidance and off-route detection (docs/07 §7). */
@Serializable
data class RoutingConfig(
    @SerialName("prefix_min_weight") val prefixMinWeight: Double = 0.1,
    @SerialName("prefix_turn_tolerance_deg") val prefixTurnToleranceDeg: Double = 30.0,
    @SerialName("prefix_distance_tolerance_frac") val prefixDistanceToleranceFrac: Double = 0.25,
    @SerialName("prefix_distance_tolerance_m") val prefixDistanceToleranceM: Double = 3.0,
    @SerialName("prefix_min_length_m") val prefixMinLengthM: Double = 4.0,
    @SerialName("route_tie_frac") val routeTieFrac: Double = 0.10,
    @SerialName("turn_cost_straight") val turnCostStraight: Double = 0.0,
    @SerialName("turn_cost_quarter") val turnCostQuarter: Double = 1.0,
    @SerialName("turn_cost_uturn") val turnCostUturn: Double = 1.5,
    @SerialName("reliable_max_detour_frac") val reliableMaxDetourFrac: Double = 0.10,
    @SerialName("lift_wait_s") val liftWaitS: Double = 30.0,
    @SerialName("lift_s_per_floor") val liftSPerFloor: Double = 5.0,
    @SerialName("walk_speed_m_s") val walkSpeedMS: Double = 1.2,
    @SerialName("offroute_cross_track_m") val offrouteCrossTrackM: Double = 3.0,
    @SerialName("offroute_duration_s") val offrouteDurationS: Double = 3.0,
    @SerialName("offroute_backtrack_m") val offrouteBacktrackM: Double = 5.0,
)

/** Dual-belief decision layer (docs/07 §8). */
@Serializable
data class DecisionConfig(
    @SerialName("rate_hz") val rateHz: Double = 2.0,
    @SerialName("disambiguate_entropy_bits") val disambiguateEntropyBits: Double = 0.5,
    @SerialName("verify_distance_m") val verifyDistanceM: Double = 6.0,
)

/** Rate-limited AR alignment for drawing (docs/07 §2.5). */
@Serializable
data class RenderConfig(
    @SerialName("max_speed_m_s") val maxSpeedMS: Double = 0.25,
    @SerialName("max_yaw_rate_deg_s") val maxYawRateDegS: Double = 8.0,
    @SerialName("realign_jump_m") val realignJumpM: Double = 1.5,
    @SerialName("realign_jump_deg") val realignJumpDeg: Double = 20.0,
)
