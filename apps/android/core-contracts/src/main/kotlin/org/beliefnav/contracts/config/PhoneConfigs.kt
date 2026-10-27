package org.beliefnav.contracts.config

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Phone-side component configs. Each mirrors the class of the same name in
// beliefnav_core.config.components (defaults, field names, units); a test
// checks both against fixtures/config/defaults.json. Field names carry their
// unit. Every threshold of a component lives here and nowhere else.

/** The clock ARCore frame times use (Frame.getTimestamp()). */
@Serializable
enum class ArcoreClock { BOOTTIME, MONOTONIC }

/** Sensor to ARCore time conversion (docs/17 H1, docs/06 §6.3). */
@Serializable
data class ClockConfig(
    @SerialName("pair_period_s") val pairPeriodS: Double = 60.0,
    /** On the Galaxy A56 ARCore frame times use the boot clock: test T4 (E-04-03, D-0071). */
    @SerialName("arcore_clock") val arcoreClock: ArcoreClock = ArcoreClock.BOOTTIME,
    /** An offset step between two pairs above this means the device slept. */
    @SerialName("jump_threshold_ns") val jumpThresholdNs: Long = 1_000_000,
    @SerialName("max_extrapolation_ns") val maxExtrapolationNs: Long = 120_000_000_000,
    /** Added to converted times; T4 measured a residual of 0.17 ms on the A56. */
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
    /** Calibrated inflation of the server's pose covariance (§2.2, §9: NEES). */
    @SerialName("fix_cov_inflation") val fixCovInflation: Double = 1.0,
    /** Vertical process noise grows on stairs (§2.3; value tuned in simulation). */
    @SerialName("stairs_sigma_v_scale") val stairsSigmaVScale: Double = 5.0,
    /** Largest gap between a frame time and the AR pose it is paired with. */
    @SerialName("pose_match_tolerance_ms") val poseMatchToleranceMs: Double = 100.0,
)

/** Multi-hypothesis belief (docs/07 §3.1 to §3.3). */
@Serializable
data class MixtureConfig(
    @SerialName("max_hypotheses") val maxHypotheses: Int = 6,
    @SerialName("spawn_min_p_correct") val spawnMinPCorrect: Double = 0.5,
    @SerialName("spawn_weight") val spawnWeight: Double = 0.2,
    @SerialName("prune_weight") val pruneWeight: Double = 0.01,
    /** The best component on each floor is kept at no less than this weight instead of being pruned. */
    @SerialName("floor_alternative_min_weight") val floorAlternativeMinWeight: Double = 0.001,
    @SerialName("merge_distance_m") val mergeDistanceM: Double = 1.0,
    @SerialName("merge_yaw_deg") val mergeYawDeg: Double = 5.0,
    /** With no belief yet, every returned fix at or above this spawns (§2.4). */
    @SerialName("init_min_p_correct") val initMinPCorrect: Double = 0.05,
    /** p_D where no view signature is known (§3.3). */
    @SerialName("default_p_detect") val defaultPDetect: Double = 0.5,
    /** Likelihood of a fix that is neither a hypothesis' own fix nor one of its floor aliases (§3.3). */
    @SerialName("unexplained_fix_likelihood") val unexplainedFixLikelihood: Double = 0.01,
    /** p_D from the view's localizability; off, the constant default (the -p_D ablation). */
    @SerialName("use_negative_evidence") val useNegativeEvidence: Boolean = true,
    /** Share of wrong fixes that are the same view on another floor (aliasing-aware clutter). */
    @SerialName("alias_confuser_share") val aliasConfuserShare: Double = 0.8,
    /** A confuser lands near, not exactly at, the floor-shifted pose: its spread widens the alias density. */
    @SerialName("alias_pos_sd_m") val aliasPosSdM: Double = 1.0,
    @SerialName("alias_height_sd_m") val aliasHeightSdM: Double = 0.3,
    @SerialName("alias_yaw_sd_deg") val aliasYawSdDeg: Double = 5.0,
    /** Look-alike views: cosine at least this, on another floor or beyond the exclusion distance (§3.3). */
    @SerialName("lookalike_min_similarity") val lookalikeMinSimilarity: Double = 0.85,
    @SerialName("max_lookalikes") val maxLookalikes: Int = 5,
    @SerialName("lookalike_exclusion_m") val lookalikeExclusionM: Double = 10.0,
    /** Base rate of correct fixes in the p_correct calibrator's training data: logistic-v1, 863 / 1157 (D-0156). */
    @SerialName("fix_prior_correct") val fixPriorCorrect: Double = 0.746,
    /**
     * Stacked look-alikes (D-0178): an answer whole storeys away from a
     * hypothesis counts as its look-alike, and a hypothesis that changes the
     * floor is weighed against the answers of the tracking stretch. Off for
     * the ablation.
     */
    @SerialName("floor_history") val floorHistory: Boolean = true,
    /** Answers older than this leave the floor history (ARCore height drifts over long stretches). */
    @SerialName("floor_history_s") val floorHistoryS: Double = 300.0,
)

/** Scene-text evidence (docs/07 §3.4a). */
@Serializable
data class TextEvidenceConfig(
    @SerialName("min_similarity") val minSimilarity: Double = 0.8,
    @SerialName("max_facing_deg") val maxFacingDeg: Double = 70.0,
    @SerialName("min_char_px") val minCharPx: Double = 16.0,
    @SerialName("camera_half_fov_deg") val cameraHalfFovDeg: Double = 30.0,
    /** Routine frames are VGA: legibility ranges shrink by the focal ratio. */
    @SerialName("routine_range_scale") val routineRangeScale: Double = 0.333333,
    /**
     * Misread-robust plates (S11.9, D-0191): a read whose plates rule out a
     * floor counts only once this many reads of the same plates came within
     * the window, and then once; 1 applies every read.
     */
    @SerialName("confirm_reads") val confirmReads: Int = 2,
    @SerialName("confirm_window_s") val confirmWindowS: Double = 10.0,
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
    /** After a stairs episode a component must be near a staircase. */
    @SerialName("stairs_node_radius_m") val stairsNodeRadiusM: Double = 5.0,
    @SerialName("stairs_mismatch_factor") val stairsMismatchFactor: Double = 0.1,
    @SerialName("lift_reinit_pos_sd_m") val liftReinitPosSdM: Double = 1.5,
    @SerialName("lift_reinit_yaw_sd_deg") val liftReinitYawSdDeg: Double = 30.0,
    /** Height spread of a post-lift hypothesis: far below the floor spacing. */
    @SerialName("lift_reinit_height_sd_m") val liftReinitHeightSdM: Double = 0.3,
    @SerialName("lift_dy_sd_m") val liftDySdM: Double = 2.0,
    /** The ridden shaft is the lift door within this distance of the camera before the ride (D-0076); else every door. */
    @SerialName("lift_door_radius_m") val liftDoorRadiusM: Double = 10.0,
    /**
     * Floor-change detection on the phone (S11.3): an episode starts when the
     * tracked height changes faster than the start rate over one second, and
     * ends after a level hold below the end rate.
     */
    @SerialName("episode_start_rate_m_s") val episodeStartRateMS: Double = 0.15,
    @SerialName("episode_end_rate_m_s") val episodeEndRateMS: Double = 0.08,
    @SerialName("level_hold_s") val levelHoldS: Double = 2.0,
    /** An episode short of a storey stays open across a level pause this long: the landing between two flights (E-11-01). */
    @SerialName("landing_max_s") val landingMaxS: Double = 8.0,
    /** A peak 1 s vertical speed at least this is a lift ride: lifts reach 1.2 m/s, stairs 0.25 to 0.35 (E-11-01). */
    @SerialName("lift_min_rate_m_s") val liftMinRateMS: Double = 0.7,
    /**
     * A tracking break shorter than this keeps ARCore's world: stairwell
     * landings lose tracking for 1 to 2.5 s with the height continuous
     * (E-11-01). Longer breaks (pocket, lift) end the stretch.
     */
    @SerialName("short_loss_s") val shortLossS: Double = 3.0,
    /** Typical camera height above the floor when leaving a lift. */
    @SerialName("lift_eye_height_m") val liftEyeHeightM: Double = 1.4,
    /** Vertical over horizontal motion above this counts as stairs for process noise. */
    @SerialName("stairs_min_slope") val stairsMinSlope: Double = 0.3,
    /** Map matching: Gaussian penalty beyond the tolerance, at most once per period. */
    @SerialName("map_sigma_m") val mapSigmaM: Double = 1.0,
    @SerialName("map_check_period_s") val mapCheckPeriodS: Double = 1.0,
)

/** Commitment and integrity (docs/07 §3.5). */
@Serializable
data class CommitConfig(
    /** Replaced by the Learn-then-Test certified value once sessions exist. */
    @SerialName("min_weight") val minWeight: Double = 0.97,
    @SerialName("max_ellipse_m") val maxEllipseM: Double = 1.5,
    @SerialName("ellipse_prob") val ellipseProb: Double = 0.95,
    /** Integrity flags: no supporting fix for this long. */
    @SerialName("degraded_after_s") val degradedAfterS: Double = 20.0,
    @SerialName("lost_after_s") val lostAfterS: Double = 60.0,
)

/** Log-linear fusion weights per cue and floor temperature (§3.4d). A weight of 0 switches a cue off. */
@Serializable
data class FusionConfig(
    @SerialName("beta_visual") val betaVisual: Double = 1.0,
    @SerialName("beta_text") val betaText: Double = 1.0,
    @SerialName("beta_wifi") val betaWifi: Double = 1.0,
    @SerialName("beta_motion") val betaMotion: Double = 1.0,
    @SerialName("beta_map") val betaMap: Double = 1.0,
    @SerialName("beta_answer") val betaAnswer: Double = 1.0,
    @SerialName("floor_temperature") val floorTemperature: Double = 1.0,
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
    val fusion: FusionConfig = FusionConfig(),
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
    /** An aligned camera leaves alignment only past this, so jitter at the edge does not tick twice (§4.5). */
    @SerialName("align_release_deg") val alignReleaseDeg: Double = 20.0,
    /** A prompt not carried out (aligned or skipped) within this closes; the next waits `prompt_cooldown_s`. */
    @SerialName("prompt_timeout_s") val promptTimeoutS: Double = 10.0,
    /** Longest "Hold still" while the prompt's query and text frames are taken. */
    @SerialName("capture_max_s") val captureMaxS: Double = 2.0,
    /** Observation model kappa = softmax(-beta d), d = |g_j - g_k|^2 + gamma |T_j xor T_k| (§4.3). */
    @SerialName("kappa_beta") val kappaBeta: Double = 5.0,
    @SerialName("kappa_gamma") val kappaGamma: Double = 1.0,
    /** Wheelchair users turn more slowly when a prompt needs a large turn. */
    @SerialName("wheelchair_rotation_speed_deg_s") val wheelchairRotationSpeedDegS: Double = 30.0,
    /** Spacing of predicted views along a robust prefix (§7.1). */
    @SerialName("prefix_sample_m") val prefixSampleM: Double = 2.0,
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
    /** Line-graph A* weights in metres (§7.2); reliability is off by default and ablated. */
    @SerialName("turn_weight_m") val turnWeightM: Double = 3.0,
    @SerialName("floor_change_weight_m") val floorChangeWeightM: Double = 10.0,
    @SerialName("reliability_weight_m") val reliabilityWeightM: Double = 0.0,
    /** Consecutive segments bending less than this read as one straight step. */
    @SerialName("prefix_merge_turn_deg") val prefixMergeTurnDeg: Double = 20.0,
    @SerialName("lift_wait_s") val liftWaitS: Double = 30.0,
    @SerialName("lift_s_per_floor") val liftSPerFloor: Double = 5.0,
    @SerialName("walk_speed_m_s") val walkSpeedMS: Double = 1.2,
    @SerialName("offroute_cross_track_m") val offrouteCrossTrackM: Double = 3.0,
    @SerialName("offroute_duration_s") val offrouteDurationS: Double = 3.0,
    @SerialName("offroute_backtrack_m") val offrouteBacktrackM: Double = 5.0,
    /** Hysteresis: back on route only after this long this close. */
    @SerialName("onroute_cross_track_m") val onrouteCrossTrackM: Double = 1.5,
    @SerialName("onroute_duration_s") val onrouteDurationS: Double = 2.0,
    @SerialName("name_min_similarity") val nameMinSimilarity: Double = 0.6,
)

/** Which camera prompts the decision layer shows (docs/09 §3.4): the information-gain action, a random action at the same moments, or none. */
@Serializable
enum class PromptPolicy { INFO_GAIN, RANDOM, NONE }

/** Dual-belief decision layer (docs/07 §8). */
@Serializable
data class DecisionConfig(
    @SerialName("rate_hz") val rateHz: Double = 2.0,
    @SerialName("disambiguate_entropy_bits") val disambiguateEntropyBits: Double = 0.5,
    @SerialName("verify_distance_m") val verifyDistanceM: Double = 6.0,
    /** theta_IG: a prompt must be worth this many bits per second of effort. */
    @SerialName("min_ig_per_s") val minIgPerS: Double = 0.05,
    /** Arrival: within this distance of the destination while committed. */
    @SerialName("arrival_distance_m") val arrivalDistanceM: Double = 2.0,
    /** No new prompt for this long after the last one was carried out, skipped or timed out. */
    @SerialName("prompt_cooldown_s") val promptCooldownS: Double = 4.0,
    /** Routine query interval while not committed: a prompt must beat the information walking on gives (D-0075). */
    @SerialName("routine_query_period_s") val routineQueryPeriodS: Double = 1.5,
    /** Consecutive failed requests that mean the server is unreachable. */
    @SerialName("degraded_after_failures") val degradedAfterFailures: Int = 3,
    /**
     * The floor question after a lift (docs/07 §3.4c): asked after a ride, or
     * when tracking comes back after a loss of at least `floor_question_loss_s`
     * with the camera near a lift door within `floor_question_lift_recent_s`
     * before; open at most `floor_question_s`.
     */
    @SerialName("floor_question_s") val floorQuestionS: Double = 30.0,
    /** A question stays at least this long before a settled floor closes it, so it can be read and answered. */
    @SerialName("floor_question_min_s") val floorQuestionMinS: Double = 10.0,
    @SerialName("floor_question_loss_s") val floorQuestionLossS: Double = 8.0,
    @SerialName("floor_question_lift_recent_s") val floorQuestionLiftRecentS: Double = 20.0,
    /** The prompt pilot's condition (S11.8, docs/18); random draws are seeded with this and the session id. */
    @SerialName("prompt_policy") val promptPolicy: PromptPolicy = PromptPolicy.INFO_GAIN,
    @SerialName("random_prompt_seed") val randomPromptSeed: Int = 11,
)

/** When the phone asks the server for a fix and how it talks to it (docs/06 §6.2, §9); the uncommitted interval is DecisionConfig.routineQueryPeriodS. */
@Serializable
data class QueryConfig(
    @SerialName("min_gap_s") val minGapS: Double = 1.0,
    @SerialName("max_in_flight") val maxInFlight: Int = 1,
    /** While committed: a routine refresh after this walk or this time. */
    @SerialName("committed_refresh_m") val committedRefreshM: Double = 6.0,
    @SerialName("committed_refresh_s") val committedRefreshS: Double = 8.0,
    /** Frame quality gate before sending. */
    @SerialName("max_angular_speed_deg_s") val maxAngularSpeedDegS: Double = 60.0,
    @SerialName("max_abs_pitch_deg") val maxAbsPitchDeg: Double = 35.0,
    /** Client: timeout, retries with backoff, and the one-query offline queue. */
    @SerialName("timeout_s") val timeoutS: Double = 2.0,
    val retries: Int = 3,
    @SerialName("backoff_s") val backoffS: Double = 0.5,
    @SerialName("queued_max_age_s") val queuedMaxAgeS: Double = 10.0,
    /** A need answer runs the model over many places, so it may take longer than a fix (S12.6); connecting still uses `timeout_s`. */
    @SerialName("need_timeout_s") val needTimeoutS: Double = 20.0,
    /** An arrival check reads one frame with the model (S12.5). */
    @SerialName("verify_timeout_s") val verifyTimeoutS: Double = 10.0,
    /**
     * After the Wi-Fi drops under a need or arrival-check request (D-0225): a network failure within
     * `wifi_retry_max_elapsed_s` is retried once, after `wifi_retry_settle_s` and once Wi-Fi is back within
     * `wifi_return_wait_s`. A slower failure is the model's long wait and stays final (D-0213).
     */
    @SerialName("wifi_retry_max_elapsed_s") val wifiRetryMaxElapsedS: Double = 10.0,
    @SerialName("wifi_retry_settle_s") val wifiRetrySettleS: Double = 1.0,
    @SerialName("wifi_return_wait_s") val wifiReturnWaitS: Double = 8.0,
    /**
     * The internet route through the quick tunnel (D-0227): while it carries the calls and the phone has a Wi-Fi,
     * the campus path is checked again this often; while the campus path carries them, the tunnel's address is read
     * from `/healthz` again this often (it changes when the tunnel restarts).
     */
    @SerialName("tunnel_recheck_s") val tunnelRecheckS: Double = 15.0,
    @SerialName("tunnel_refresh_s") val tunnelRefreshS: Double = 300.0,
)

/** How the phone asks for a need (S12.6, D-0204): the belief it sends as the start, and how old that belief may be. */
@Serializable
data class NeedFlowConfig(
    /** A belief from guidance at most this old starts a need search; an older one is not sent. */
    @SerialName("belief_max_age_s") val beliefMaxAgeS: Double = 120.0,
    /** Places of the belief below this weight are left out; at most `belief_max_places` are sent. */
    @SerialName("belief_min_weight") val beliefMinWeight: Double = 0.05,
    @SerialName("belief_max_places") val beliefMaxPlaces: Int = 8,
    /** While need search shows as offline, the server's health is checked this often, at most this many times (D-0225). */
    @SerialName("offline_probe_s") val offlineProbeS: Double = 10.0,
    @SerialName("offline_probe_count") val offlineProbeCount: Int = 30,
)

/** Rate-limited AR alignment for drawing (docs/07 §2.5). */
@Serializable
data class RenderConfig(
    @SerialName("max_speed_m_s") val maxSpeedMS: Double = 0.25,
    @SerialName("max_yaw_rate_deg_s") val maxYawRateDegS: Double = 8.0,
    @SerialName("realign_jump_m") val realignJumpM: Double = 1.5,
    @SerialName("realign_jump_deg") val realignJumpDeg: Double = 20.0,
)
