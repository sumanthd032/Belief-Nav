"""One config object per component, with defaults from the specs.

Every threshold of a component lives in its config and nowhere else
(CONTRIBUTING.md rule 3). Field names carry their unit (``_m``, ``_s``, ``_ms``,
``_ns``, ``_deg``, ``_hz``, ``_bits``). Comments cite the spec that sets the
default. Later steps add fields as they implement the algorithms.

The phone-side configs (``PHONE_COMPONENTS``) are mirrored in Kotlin in
``core-contracts`` (``org.beliefnav.contracts.config``); a test on each side
checks them against ``fixtures/config/defaults.json``.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from beliefnav_core.config.base import Config


class ScoreFeature(StrEnum):
    """The model feature of the need score calibrator (D-0092)."""

    LOGODDS = "logodds"
    CLIPPED_PROBABILITY = "clipped_probability"


class PromptPolicy(StrEnum):
    """Which camera prompts the decision layer shows (docs/09 §3.4)."""

    INFO_GAIN = "INFO_GAIN"
    RANDOM = "RANDOM"
    NONE = "NONE"


class ArcoreClock(StrEnum):
    """The clock ARCore frame times use (``Frame.getTimestamp()``)."""

    BOOTTIME = "BOOTTIME"
    MONOTONIC = "MONOTONIC"


class ClockConfig(Config):
    """Sensor to ARCore time conversion (docs/17 H1, docs/06 §6.3)."""

    pair_period_s: float = 60.0
    # On the Galaxy A56 ARCore frame times use the boot clock, the clock of
    # SensorEvent.timestamp: test T4 (E-04-03, D-0071).
    arcore_clock: ArcoreClock = ArcoreClock.BOOTTIME
    # Offset step between two pairs above this means the device slept.
    jump_threshold_ns: int = 1_000_000
    max_extrapolation_ns: int = 120_000_000_000
    # Added to converted times; T4 measured a residual of 0.17 ms on the A56.
    arcore_offset_ns: int = 0
    max_residual_ms: float = 5.0


class FilterConfig(Config):
    """Gravity-aware 4-DoF alignment filter (docs/07 §2)."""

    # Process noise per square root of metres walked (§2.3).
    sigma_h_m_per_sqrt_m: float = 0.05
    sigma_v_m_per_sqrt_m: float = 0.02
    sigma_yaw_deg_per_sqrt_m: float = 0.4
    # Inflation after an ARCore tracking-state change (§2.3).
    tracking_reset_q_scale: float = 100.0
    tracking_reset_yaw_deg: float = 10.0
    # Re-express A near a recent anchor beyond this lever arm (§2.2).
    reanchor_distance_m: float = 50.0
    # A new ARCore anchor every 10 to 20 m walked (docs/06 §6.3).
    anchor_spacing_m: float = 15.0
    # Gates (§2.4).
    gravity_gate_deg: float = 4.0
    mahalanobis_gate_prob: float = 0.999
    # Calibrated inflation of the server's pose covariance (§2.2, §9: NEES).
    fix_cov_inflation: float = 1.0
    # Vertical process noise grows on stairs (§2.3; value tuned in simulation).
    stairs_sigma_v_scale: float = 5.0
    # Largest gap between a frame time and the AR pose it is paired with.
    pose_match_tolerance_ms: float = 100.0


class MixtureConfig(Config):
    """Multi-hypothesis belief (docs/07 §3.1 to §3.3)."""

    max_hypotheses: int = 6
    spawn_min_p_correct: float = 0.5
    spawn_weight: float = 0.2
    prune_weight: float = 0.01
    # The best component on each floor is kept at no less than this weight
    # instead of being pruned, so the alternative floor never disappears and a
    # confuser updates it rather than spawning it afresh.
    floor_alternative_min_weight: float = 0.001
    merge_distance_m: float = 1.0
    merge_yaw_deg: float = 5.0
    # With no belief yet, every returned fix at or above this spawns (§2.4).
    init_min_p_correct: float = 0.05
    # p_D where no view signature is known (§3.3).
    default_p_detect: float = 0.5
    # Likelihood of a fix that is neither this hypothesis' own fix nor one of
    # its floor aliases (§3.3), relative to explained fixes.
    unexplained_fix_likelihood: float = 0.01
    # Negative evidence uses the view's localizability as p_D; off, p_D is
    # the constant default (the -p_D ablation of docs/09 §3.3).
    use_negative_evidence: bool = True
    # Share of wrong fixes that are the same view on another floor (structured,
    # aliasing-aware clutter) rather than uniform outliers.
    alias_confuser_share: float = 0.8
    # A confuser comes from another floor's keyframes: it lands near, not
    # exactly at, the floor-shifted pose. Its spread widens the alias density.
    alias_pos_sd_m: float = 1.0
    alias_height_sd_m: float = 0.3
    alias_yaw_sd_deg: float = 5.0
    # Look-alike views (docs/07 §3.3): views whose descriptors have at least
    # this cosine similarity, on another floor or farther than the exclusion
    # distance on the same floor. Each fix spawns twins at the best few.
    lookalike_min_similarity: float = 0.85
    max_lookalikes: int = 5
    lookalike_exclusion_m: float = 10.0
    # Base rate of correct fixes in the p_correct calibrator's training data,
    # used to turn p_correct into a likelihood ratio: positives / n of the
    # logistic-v1 fit of bmsce_pj_v3-ccfe7001, 863 / 1157 (E-09-05, D-0156).
    fix_prior_correct: float = 0.746
    # Stacked look-alikes (D-0178): an answer whole storeys away from a
    # hypothesis counts as its look-alike, and a hypothesis that changes the
    # floor is weighed against the answers of the tracking stretch. Off for
    # the ablation.
    floor_history: bool = True
    # Answers older than this leave the floor history (ARCore height drifts).
    floor_history_s: float = 300.0


class TextEvidenceConfig(Config):
    """Scene-text evidence (docs/07 §3.4a)."""

    min_similarity: float = 0.8
    max_facing_deg: float = 70.0
    # ML Kit needs characters of at least this height.
    min_char_px: float = 16.0
    camera_half_fov_deg: float = 30.0
    # Routine frames are VGA: legibility ranges shrink by the focal ratio
    # (about 500 px against 1500 px at 1080p).
    routine_range_scale: float = 0.333333
    # Misread-robust plates (S11.9, D-0191): a read whose plates rule out a
    # floor counts only once this many reads of the same plates came within the
    # window, and then once; 1 applies every read.
    confirm_reads: int = 2
    confirm_window_s: float = 10.0


class WifiEvidenceConfig(Config):
    """Wi-Fi evidence (docs/07 §3.4b)."""

    missing_rssi_dbm: float = -100.0


class MotionConfig(Config):
    """Stairs, lift and continuity evidence (docs/07 §3.4c, docs/06 §6.3)."""

    stairs_min_dy_m: float = 2.2
    stairs_window_s: float = 60.0
    lift_tracking_loss_s: float = 3.0
    lift_accel_m_s2: float = 0.3
    lift_min_duration_s: float = 4.0
    lift_max_duration_s: float = 30.0
    offmap_tolerance_m: float = 1.5
    # After a stairs episode a component must be near a staircase.
    stairs_node_radius_m: float = 5.0
    stairs_mismatch_factor: float = 0.1
    # Re-initialisation at the lift doors after a ride (§3.4c).
    lift_reinit_pos_sd_m: float = 1.5
    lift_reinit_yaw_sd_deg: float = 30.0
    # Height spread of a post-lift hypothesis: far below the floor spacing.
    lift_reinit_height_sd_m: float = 0.3
    lift_dy_sd_m: float = 2.0
    # The ridden shaft is the lift door within this distance of the camera
    # before the ride (D-0076); else every door.
    lift_door_radius_m: float = 10.0
    # Floor-change detection on the phone (S11.3): an episode starts when the
    # tracked height changes faster than the start rate over one second, and
    # ends after a level hold below the end rate.
    episode_start_rate_m_s: float = 0.15
    episode_end_rate_m_s: float = 0.08
    level_hold_s: float = 2.0
    # An episode short of a storey stays open across a level pause this long:
    # the landing between two flights (E-11-01).
    landing_max_s: float = 8.0
    # A peak 1 s vertical speed at least this is a lift ride: lifts reach
    # 1.2 m/s, stairs 0.25 to 0.35 (E-11-01).
    lift_min_rate_m_s: float = 0.7
    # A tracking break shorter than this keeps ARCore's world: stairwell
    # landings lose tracking for 1 to 2.5 s with the height continuous
    # (E-11-01). Longer breaks (pocket, lift) end the stretch.
    short_loss_s: float = 3.0
    # Typical camera height above the floor when leaving a lift.
    lift_eye_height_m: float = 1.4
    # Vertical over horizontal motion above this counts as stairs for process noise.
    stairs_min_slope: float = 0.3
    # Map matching: Gaussian penalty beyond the tolerance, at most once per period.
    map_sigma_m: float = 1.0
    map_check_period_s: float = 1.0


class CommitConfig(Config):
    """Commitment and integrity (docs/07 §3.5)."""

    # Replaced by the Learn-then-Test certified value once sessions exist.
    min_weight: float = 0.97
    max_ellipse_m: float = 1.5
    ellipse_prob: float = 0.95
    # Integrity flags: no supporting fix for this long.
    degraded_after_s: float = 20.0
    lost_after_s: float = 60.0


class FusionConfig(Config):
    """Log-linear fusion weights per cue and floor temperature (§3.4d).

    A weight of 0 switches a cue off, which is how ablations are run.
    """

    beta_visual: float = 1.0
    beta_text: float = 1.0
    beta_wifi: float = 1.0
    beta_motion: float = 1.0
    beta_map: float = 1.0
    beta_answer: float = 1.0
    floor_temperature: float = 1.0


class BeliefConfig(Config):
    """Phone-side localization belief (module ``belief``)."""

    filter: FilterConfig = Field(default_factory=FilterConfig)
    mixture: MixtureConfig = Field(default_factory=MixtureConfig)
    text: TextEvidenceConfig = Field(default_factory=TextEvidenceConfig)
    wifi: WifiEvidenceConfig = Field(default_factory=WifiEvidenceConfig)
    motion: MotionConfig = Field(default_factory=MotionConfig)
    commit: CommitConfig = Field(default_factory=CommitConfig)
    fusion: FusionConfig = Field(default_factory=FusionConfig)


class ActiveConfig(Config):
    """Active disambiguation prompts (docs/07 §4)."""

    heading_bins: int = 8
    yaw_actions_deg: tuple[float, ...] = (
        0.0,
        45.0,
        -45.0,
        90.0,
        -90.0,
        135.0,
        -135.0,
        180.0,
    )
    rotation_speed_deg_s: float = 60.0
    walk_speed_m_s: float = 1.0
    base_cost_s: float = 1.0
    min_info_gain_bits: float = 0.1
    align_tolerance_deg: float = 15.0
    align_hold_ms: float = 300.0
    # An aligned camera leaves alignment only past this, so jitter at the edge
    # does not tick twice (§4.5).
    align_release_deg: float = 20.0
    # A prompt not carried out (aligned or skipped) within this closes; the next
    # waits prompt_cooldown_s.
    prompt_timeout_s: float = 10.0
    # Longest "Hold still" while the prompt's query and text frames are taken.
    capture_max_s: float = 2.0
    # Observation model kappa = softmax(-beta d) with
    # d = |g_j - g_k|^2 + gamma |T_j xor T_k| (§4.3); fitted on pilot sessions later.
    kappa_beta: float = 5.0
    kappa_gamma: float = 1.0
    # Wheelchair users turn more slowly when a prompt needs a large turn.
    wheelchair_rotation_speed_deg_s: float = 30.0
    # Spacing of predicted views along a robust prefix (§7.1).
    prefix_sample_m: float = 2.0


class RoutingConfig(Config):
    """Routing, common-prefix guidance and off-route detection (docs/07 §7)."""

    # Common prefix (§7.1).
    prefix_min_weight: float = 0.1
    prefix_turn_tolerance_deg: float = 30.0
    prefix_distance_tolerance_frac: float = 0.25
    prefix_distance_tolerance_m: float = 3.0
    prefix_min_length_m: float = 4.0
    route_tie_frac: float = 0.10
    # Turn costs in units of a 90 degree turn (§7.2).
    turn_cost_straight: float = 0.0
    turn_cost_quarter: float = 1.0
    turn_cost_uturn: float = 1.5
    reliable_max_detour_frac: float = 0.10
    # Line-graph A* weights, in metres (§7.2). A 90 degree turn costs
    # turn_weight_m; reliability is off by default and ablated.
    turn_weight_m: float = 3.0
    floor_change_weight_m: float = 10.0
    reliability_weight_m: float = 0.0
    # Consecutive segments bending less than this read as one straight step.
    prefix_merge_turn_deg: float = 20.0
    # Lift edges cost wait plus travel, as metres at walking speed (docs/08 §7).
    lift_wait_s: float = 30.0
    lift_s_per_floor: float = 5.0
    walk_speed_m_s: float = 1.2
    # Off-route (§7.3).
    offroute_cross_track_m: float = 3.0
    offroute_duration_s: float = 3.0
    offroute_backtrack_m: float = 5.0
    # Hysteresis: back on route only after this long this close.
    onroute_cross_track_m: float = 1.5
    onroute_duration_s: float = 2.0
    # Named-destination search.
    name_min_similarity: float = 0.6


class DecisionConfig(Config):
    """Dual-belief decision layer (docs/07 §8)."""

    rate_hz: float = 2.0
    disambiguate_entropy_bits: float = 0.5
    verify_distance_m: float = 6.0
    # theta_IG: a prompt must be worth this many bits per second of effort.
    min_ig_per_s: float = 0.05
    # Arrival: within this distance of the destination while committed.
    arrival_distance_m: float = 2.0
    # No new prompt for this long after the last one was carried out, skipped or
    # timed out.
    prompt_cooldown_s: float = 4.0
    # Routine localization query interval while not committed (docs/06 §6.2);
    # a prompt must gather information faster than routine queries do while
    # walking on. The phone's scheduler and the simulator use it (D-0075).
    routine_query_period_s: float = 1.5
    # Consecutive failed requests that mean the server is unreachable.
    degraded_after_failures: int = 3
    # The floor question after a lift (docs/07 §3.4c): asked after a ride, or
    # when tracking comes back after a loss of at least floor_question_loss_s with
    # the camera near a lift door within floor_question_lift_recent_s before;
    # open at most floor_question_s.
    floor_question_s: float = 30.0
    # A question stays at least this long before a settled floor closes it, so
    # it can be read and answered.
    floor_question_min_s: float = 10.0
    floor_question_loss_s: float = 8.0
    floor_question_lift_recent_s: float = 20.0
    # The prompt pilot's condition (S11.8, docs/18); random draws are seeded with
    # this and the session id.
    prompt_policy: PromptPolicy = PromptPolicy.INFO_GAIN
    random_prompt_seed: int = 11


class QueryConfig(Config):
    """When the phone asks the server for a fix, and how it talks to it
    (docs/06 §6.2 and §9, S10.1). The interval while not committed is
    ``DecisionConfig.routine_query_period_s``."""

    min_gap_s: float = 1.0
    max_in_flight: int = 1
    # While committed: a routine refresh after this walk or this time.
    committed_refresh_m: float = 6.0
    committed_refresh_s: float = 8.0
    # Frame quality gate before sending.
    max_angular_speed_deg_s: float = 60.0
    max_abs_pitch_deg: float = 35.0
    # Client: timeout, retries with backoff, and the offline queue (one query,
    # the newest; its ARCore pose stays usable while tracking continues).
    timeout_s: float = 2.0
    retries: int = 3
    backoff_s: float = 0.5
    queued_max_age_s: float = 10.0
    # A need answer runs the model over many places, so it may take longer than
    # a fix (S12.6); an arrival check reads one frame with the model (S12.5).
    # Connecting still uses timeout_s: off campus the connection never comes.
    need_timeout_s: float = 20.0
    verify_timeout_s: float = 10.0
    # After the Wi-Fi drops under a need or arrival-check request (D-0225): a
    # network failure within wifi_retry_max_elapsed_s is retried once, after
    # wifi_retry_settle_s and once Wi-Fi is back within wifi_return_wait_s. A
    # slower failure is the model's long wait and stays final (D-0213).
    wifi_retry_max_elapsed_s: float = 10.0
    wifi_retry_settle_s: float = 1.0
    wifi_return_wait_s: float = 8.0
    # The internet route through the quick tunnel (D-0227): while it carries
    # the calls and the phone has a Wi-Fi, the campus path is checked again
    # this often; while the campus path carries them, the tunnel's address is
    # read from /healthz again this often (it changes when the tunnel restarts).
    tunnel_recheck_s: float = 15.0
    tunnel_refresh_s: float = 300.0


class NeedFlowConfig(Config):
    """How the phone asks for a need (S12.6, D-0204): the belief it sends as
    the start, and how old that belief may be."""

    # A belief from guidance at most this old starts a need search; an older
    # one is not sent (the position is then not known yet).
    belief_max_age_s: float = 120.0
    # Places of the belief below this weight are left out; at most
    # belief_max_places are sent.
    belief_min_weight: float = 0.05
    belief_max_places: int = 8
    # While need search shows as offline, the server's health is checked this
    # often, at most this many times (D-0225).
    offline_probe_s: float = 10.0
    offline_probe_count: int = 30


class RenderConfig(Config):
    """Rate-limited AR alignment for drawing (docs/07 §2.5)."""

    max_speed_m_s: float = 0.25
    max_yaw_rate_deg_s: float = 8.0
    realign_jump_m: float = 1.5
    realign_jump_deg: float = 20.0


class ValidatorConfig(Config):
    """The capture-session validator (docs/08 §3, S7.0)."""

    # The phone's own rule (CaptureSettings): an interval this many times the
    # nominal frame interval (from the session's camera mode) is a dropped frame.
    drop_factor: float = 1.5
    # Warn above these shares of dropped frames and of time not tracking.
    max_drop_share: float = 0.01
    max_untracked_share: float = 0.05
    # A tracking loss longer than this is listed as a gap in coverage.
    long_loss_s: float = 2.0
    # Sharpness: variance of the Laplacian of the image, scaled to this width
    # first so images of different sizes compare.
    blur_width_px: int = 640
    blur_bins: int = 30
    # A recording is sampled at this rate for the sharpness histogram.
    recording_sample_hz: float = 2.0
    # Every frame needs a floor label: the start floor, or a FLOOR tap.
    min_floor_label_share: float = 1.0
    # Depth older than its frame by more than this is flagged (D-0074).
    max_depth_lag_ms: float = 200.0


class KeyframeConfig(Config):
    """Keyframe selection for mapping (docs/08 §4.1, S7.2)."""

    min_move_m: float = 0.30
    min_rotation_deg: float = 10.0
    # Keep only images sharper than this percentile of their session.
    sharpness_percentile: float = 20.0
    sharpness_width_px: int = 640
    # A gap without a sharp frame breaks the chain of matches (E-06-02): once
    # the camera has moved, turned or waited this much since the last
    # keyframe, the sharpest blurred frame of the gap is kept instead.
    gap_max_move_m: float = 1.0
    gap_max_rotation_deg: float = 25.0
    gap_max_s: float = 2.0
    # A tracking loss at least this long starts a new segment: ARCore may
    # come back in a slightly different frame, so each segment is aligned
    # on its own instead of bending the model at the gap.
    segment_min_loss_s: float = 0.5


class FeatureConfig(Config):
    """Map features (docs/08 §4.2, S7.3): ALIKED local features on images
    turned upright by gravity, and MegaLoc global descriptors."""

    local_max_keypoints: int = 2048
    # Longest image side for local features; keypoints are scaled back.
    local_resize_max: int = 1024
    upright: bool = True
    megaloc_hub: str = "gmberton/MegaLoc:5fe0dd697c4a70ba3e23607f6716ab3c606b16db"
    megaloc_size: int = 322
    batch: int = 16


class PairConfig(Config):
    """Gated pair selection (docs/08 §4.3, S7.3)."""

    sequential_window: int = 8
    prior_max_distance_m: float = 6.0
    prior_max_view_angle_deg: float = 60.0
    prior_max_height_m: float = 1.5
    retrieval_top_k: int = 15
    # Same-session retrieval pairs farther apart than this by ARCore are dropped.
    retrieval_max_prior_distance_m: float = 30.0
    # Each keyframe's best matches among the other sessions that the floor
    # gate allows: plain top-k is filled by a session's own neighbours, and
    # sessions are joined only through cross-session pairs (E-07-05).
    cross_session_top_k: int = 10


class VideoKeyframeConfig(Config):
    """Keyframes from a plain video without AR poses (S7.4, D-0098): the
    sharpest frame of each window, so a walk at about 1.2 m/s gives one
    keyframe every 0.4 m or so."""

    keyframes_per_s: float = 3.0
    sharpness_width_px: int = 640
    # The floor the whole video was recorded on; the operator gives it.
    floor: int | None = None
    # First guess of the focal length as a multiple of the longer image side;
    # the bundle adjustment refines it, since the phone's intrinsics are unknown.
    focal_guess: float = 0.8


class MatchConfig(Config):
    """Local matching and the VIO-consistency gate (docs/08 §4.4, S7.4)."""

    matcher: str = "aliked+lightglue"
    # Off only for plain baselines (S6.4), which use no ARCore information.
    vio_gate: bool = True
    # Same-session loop closures (prior and retrieval pairs) must agree with
    # the ARCore relative pose within 3 sigma; sigma grows with the path
    # walked between the two frames, like the position priors.
    vio_gate_sigmas: float = 3.0
    vio_rotation_sigma_deg: float = 1.0
    vio_rotation_sigma_deg_per_m: float = 0.1
    # The direction of travel is compared only above this ARCore baseline,
    # because a short baseline makes the estimated direction noisy.
    vio_direction_min_baseline_m: float = 0.5
    vio_direction_sigma_deg: float = 10.0
    vio_min_inliers: int = 30
    # A matches file, relative to $BELIEFNAV_DATA, made from the same
    # keyframes and features; its pairs are reused, not matched again.
    seed_matches: str | None = None
    ransac_max_error_px: float = 2.0


class ReconstructionConfig(Config):
    """Reconstruction, alignment to ARCore and the prior bundle adjustment
    (docs/08 §4.4 and §4.5, S7.4)."""

    # "incremental", "global" (GLOMAP), or "arcore": no pose search; points
    # are triangulated from the ARCore poses of one session, then the prior
    # bundle adjustment moves the poses (D-0107).
    mapper: str = "incremental"
    # "arcore" only: triangulate again after each prior bundle adjustment,
    # so tracks split by drift can merge.
    retriangulation_rounds: int = 1
    min_model_size: int = 10
    min_num_matches: int = 15
    # Joining ARCore frames (S7.4b): a link between two frames needs this many
    # 3D-3D pairs within the error of its 4-DoF fit (a turn about +y and a
    # shift).
    join_min_inliers: int = 30
    join_max_error_m: float = 0.25
    join_ransac_iterations: int = 2000
    # Links that disagree with the rest around a cycle by more than this are
    # dropped, weakest first, until every cycle agrees (D-0120).
    join_max_cycle_yaw_deg: float = 2.0
    join_max_cycle_shift_m: float = 0.5
    # Wi-Fi check of a link (D-0120): the moved frame's scans must land
    # within this of where the reference frame heard similar Wi-Fi (the mean
    # of its k nearest scans in signal space, same floor), as a median over
    # at least min_samples scans. Look-alike staircase lobbies are tens of
    # metres apart; right fits land within about 3 m (E-06-01).
    join_wifi_max_m: float = 8.0
    join_wifi_k: int = 3
    # Placing one S1 scan from the others misses by 2.5 m (floor 5) and 3.3 m
    # (floor 6) at the median but 14 m at the 90th percentile on floor 6, so
    # the median of fewer than this many scans cannot reject a link (E-07-05).
    join_wifi_min_samples: int = 5
    join_wifi_max_dt_s: float = 3.0
    wifi_missing_rssi_dbm: float = -100.0
    # Floors of one layout (D-0101, D-0124): place each upper floor by
    # overlaying its walked corridors on the reference floor's, choosing
    # among the overlay candidates by how many stair bridges then start
    # where the reference floor's Wi-Fi heard them.
    join_layout_shared: bool = False
    layout_sample_m: float = 1.0
    layout_rot_step_deg: float = 5.0
    layout_shift_step_m: float = 6.0
    layout_shift_range_m: float = 30.0
    layout_icp_iterations: int = 30
    layout_icp_max_pair_m: float = 4.0
    layout_share_m: float = 1.5
    layout_min_share: float = 0.6
    layout_candidates: int = 3
    layout_distinct_m: float = 6.0
    layout_min_frame_keyframes: int = 300
    # Floors are flat (D-0124): in the prior bundle adjustment every floor
    # keyframe (bridges excluded) is held at its floor's camera height,
    # the reference floor's plus the stair bridges' median climb.
    floor_plane_prior: bool = False
    floor_plane_sigma_m: float = 0.15
    # ARCore frames (sessions or segments, ``Keyframe.frame``) left out of
    # the map because their track is broken (D-0126).
    exclude_frames: tuple[str, ...] = ()
    # Position prior sigma: a floor plus a share of the path walked since the
    # session start (docs/08 §4.4; retuned from A56 drift in S6.4).
    prior_sigma_m: float = 0.05
    prior_sigma_per_m: float = 0.015
    prior_bundle_adjustment: bool = True
    # RANSAC inlier threshold for the Sim(3) fit of SfM centres to ARCore.
    align_max_error_m: float = 0.5
    align_min_inlier_ratio: float = 0.5
    align_ransac_iterations: int = 1000
    align_seed: int = 0
    align_min_images: int = 5
    # A nearly straight walk leaves the roll about the walking line free in
    # a fit to centres alone; below this ratio of the second to the first
    # spread of the centres, the rotation comes from the camera orientations.
    align_min_spread_ratio: float = 0.05
    # docs/08 §4.5: mean tilt of the session alignments.
    max_alignment_tilt_deg: float = 1.0
    refine_intrinsics_known: bool = False


class QAConfig(Config):
    """Map QA, gate G3 (docs/08 §4.6, S7.5). The building facts at the end
    are set per building in the run config (D-0113)."""

    min_registration_rate: float = 0.95
    max_reprojection_px: float = 1.5
    # All keyframes of a floor (bridges excluded) within this of the floor's
    # median camera height.
    floor_height_tolerance_m: float = 0.5
    min_floor_height_share: float = 1.0
    max_contaminated_points: int = 0
    max_gravity_err_deg: float = 1.0
    # Joined frames: a link outside the tree may disagree with it by this
    # much; more marks a wrong link on the cycle.
    max_cycle_yaw_deg: float = 2.0
    max_cycle_shift_m: float = 0.5
    # Scale between floors of one layout: a 2D similarity (ICP) of each
    # floor's walked path onto the first floor's; its scale must be within
    # this of 1.
    max_floor_scale_error: float = 0.01
    icp_sample_m: float = 1.0
    icp_iterations: int = 30
    icp_max_pair_m: float = 3.0
    # Building facts, when known: floor-to-floor height and the floor's
    # extent along its two corridor axes, with a relative tolerance for
    # extents read off a plan.
    floor_height_m: float | None = None
    max_floor_height_error_m: float = 0.15
    floor_extent_m: list[float] | None = None
    max_extent_error: float = 0.05


class FrameConfig(Config):
    """The building's map frame M (docs/08 §4.5, D-0117): origin on the floor
    at the lift-door taps that follow a named POI tap, +x towards the other
    lift-door taps of that session. Without ``origin_poi_note`` the model
    keeps the ARCore frame of its largest session (D-0098)."""

    origin_poi_note: str | None = None
    # Lift-door taps up to this long after the POI tap mark the origin lobby.
    origin_window_s: float = 60.0
    # Other lift-door taps farther than this from the origin set +x.
    min_axis_m: float = 10.0
    # Camera height above the walking surface while scanning (docs/08 §2).
    camera_height_m: float = 1.35


class TextAnchorConfig(Config):
    """Scene-text anchors from the mapping keyframes (docs/08 §5, S7.6)."""

    every_nth_keyframe: int = 2
    # The plate reader: "doctr" (text detection and recognition) or "vlm"
    # (the server's vision-language model through vLLM, D-0138), which reads
    # plates that docTR misses at an angle or in motion blur.
    reader: str = "doctr"
    vlm_url: str = "http://127.0.0.1:8001/v1/chat/completions"
    vlm_model: str = "need-model"
    vlm_prompt_version: str = "plates-v1"
    vlm_prompt: str = (
        "Read every sign on a door or wall that names a room, a person or a "
        "department: door plates, name plates, room number boards, toilet signs. "
        "Ignore posters, notices, screens and exit signs. Copy the text exactly as "
        "written, one entry per sign, keeping each person's title and designation "
        "with their name. Answer only with JSON: "
        '[{"text": "...", "bbox_2d": [x1, y1, x2, y2]}] with coordinates from 0 '
        "to 1000. Answer [] if there is no such sign or it is not legible."
    )
    vlm_every_nth_keyframe: int = 1
    vlm_concurrency: int = 8
    vlm_max_tokens: int = 400
    vlm_timeout_s: float = 120.0
    vlm_jpeg_quality: int = 90
    # A reading seen in fewer views is dropped (guards against a misread or an
    # invented reading in one frame).
    vlm_min_views: int = 2
    min_conf: float = 0.85
    min_box_px: float = 12.0
    min_chars: int = 2
    batch: int = 8
    det_arch: str = "fast_base"
    reco_arch: str = "crnn_vgg16_bn"
    # Lifting: the median of the model's 3D points inside the box, if this
    # many; otherwise the box centre is triangulated from the rays of views
    # of the same text whose cameras are this close together.
    min_points: int = 5
    triangulate_max_camera_m: float = 3.0
    max_ray_residual_m: float = 0.5
    cluster_eps_m: float = 1.0
    legibility_percentile: float = 90.0
    # An anchor whose nearest reader is farther than this, or whose letters
    # come out taller than this, is a lifting failure (a plate is read from
    # a few metres; v1 had one at 116 m with 5.3 m letters), not a sign.
    max_reader_distance_m: float = 30.0
    max_char_height_m: float = 1.0
    # Name plates (cabins, offices, labs): readings of one plate are grouped
    # within this distance. A reading names the room when it starts with a
    # title, or names a kind of room; plain names count when a designation
    # was read on the same plate.
    nameplate_cluster_m: float = 1.2
    nameplate_titles: tuple[str, ...] = (
        "DR",
        "PROF",
        "SMT",
        "SRI",
        "SHRI",
        "MR",
        "MRS",
        "MS",
    )
    nameplate_designations: tuple[str, ...] = (
        "PROFESSOR", "ASSISTANT", "ASSOCIATE", "FACULTY", "HEAD", "HOD", "LECTURER",
    )  # fmt: skip
    nameplate_room_words: tuple[str, ...] = (
        "OFFICE", "LAB", "HALL", "TUTORIAL", "RESTROOM", "REST ROOM", "TOILET",
        "CLUB", "LIBRARY", "CABIN",
    )  # fmt: skip
    # Words that are never a person's name, and of which a plain reading
    # may be only a fragment ("RING" of "ENGINEERING").
    nameplate_not_names: tuple[str, ...] = (
        "INFORMATION", "ENGINEERING", "SCIENCE", "DEPARTMENT", "ROOM", "ROOMS",
        "CLASS", "FLOOR", "OFFICE", "HOURS", "PROFESSOR",
    )  # fmt: skip
    nameplate_max_names: int = 3
    # Classification (docs/08 §5 step 5).
    room_code_pattern: str = r"[A-Z]{1,6}\d{3}[A-Z]?$"
    generic_words: tuple[str, ...] = (
        "EXIT", "EMERGENCY", "PUSH", "PULL", "FIRE", "EXTINGUISHER", "DANGER",
        "NOSMOKING", "CAUTION", "TOILET", "GENTS", "LADIES", "LIFT", "UP",
        "DOWN", "IN", "OUT", "STAIRS", "STAIRCASE", "CCTV", "HYDRANT",
    )  # fmt: skip


class NavGraphConfig(Config):
    """Navigation graph extraction (docs/08 §7, S7.7)."""

    cell_m: float = 0.10
    # Cells within this of a walked path are walkable.
    path_dilation_m: float = 0.45
    # Keyframes whose camera is this far from the floor's median camera
    # height (on the stairs) are not part of the floor's paths.
    max_height_offset_m: float = 0.5
    # Consecutive keyframes farther apart than this are not joined by a path
    # (a tracking jump or the end of a walk).
    max_path_gap_m: float = 3.0
    closing_m: float = 0.3
    min_hole_m2: float = 1.0
    # Skeleton branches ending in a free end shorter than this are noise.
    min_spur_m: float = 1.5
    simplify_m: float = 0.3
    max_node_spacing_m: float = 5.0
    # Taps and room plates join the nearest corridor edge within this.
    attach_max_m: float = 4.0
    # A tapped place (lift, stairs, notice board) is put on the surface the
    # camera faced at the tap, not where the operator stood: the nearest
    # 3D points within this cone around the camera's forward axis, between
    # these heights above the floor and within this distance.
    tap_target_cone_deg: float = 8.0
    tap_target_min_points: int = 5
    tap_target_max_m: float = 6.0
    tap_target_min_m: float = 0.4
    tap_target_height_m: tuple[float, float] = (0.3, 2.5)
    tap_target_percentile: float = 20.0
    # A piece of graph cut off from the rest (a stair landing walked only
    # by a bridge) joins it by its closest node pair when this close.
    join_gap_m: float = 3.0
    # Narrower corridors are flagged inaccessible for step-free routing.
    min_accessible_width_m: float = 0.9
    # Before localizability exists (S7.10), every edge gets this L_mean.
    default_localizability: float = 0.5
    # Lift doors on consecutive floors this close horizontally are one shaft
    # and get a lift edge (docs/08 §7).
    lift_stack_radius_m: float = 4.0
    # Lift doors join only floors this many apart, or a multiple of it: 2
    # where one lift serves the odd floors and its neighbour the even ones,
    # as in the PJ block (D-0101), so its lobbies give no 5 to 6 ride.
    lift_floor_step: int = 1


class PublishConfig(Config):
    """A finished mapping run published as a map version (docs/08 §9, S7.8).
    The client calibration holds priors until Step 9 fits them on the
    building (docs/07 §9)."""

    calibrator_version: str = "prior-v0"
    # Stray 3D points (bad matches, things seen through windows) shown in
    # Map Studio's 3D view are dropped: farther than this sideways from every
    # camera, or seen in at most min_track images with a reprojection error
    # above max_error_px.
    points_max_camera_m: float = 8.0
    points_min_track: int = 2
    points_max_error_px: float = 2.0
    ocr_eps_read: float = 0.05
    ocr_eps_mis: float = 0.01
    floor_answer_reliability: float = 0.95
    # Checkpoints the map's features were made with (versions.md).
    models: dict[str, str] = Field(
        default_factory=lambda: {
            "aliked-n16": (
                "5be8704840ed662d9d8c561bf7279c222092674e7eb05fd0feab94899e9d82f2"
            ),
            "aliked_lightglue": (
                "d975e965b105311a6143194852297dff4f02aea5cc2e10cecfed966ca0e22503"
            ),
            "megaloc": (
                "d4f9f2bcb60018f91eb6a8e061ed054fd55654e10c2569cf13841ea986ffb4f8"
            ),
        }
    )


class LocalizabilityConfig(Config):
    """View signatures and localizability v0 (docs/08 §8, S7.10)."""

    # The view of (node, bin): the nearest keyframe within this distance and
    # angle of the bin's heading.
    view_max_m: float = 1.5
    view_max_deg: float = 30.0
    min_track_length: int = 3
    descriptor_dim: int = 64
    alias_distance_m: float = 10.0
    half_fov_deg: float = 30.0
    max_facing_deg: float = 70.0
    # Held-out queries: judged localizer results (an aliasing run, e.g.
    # E-06-04) relative to $BELIEFNAV_DATA, and the session whose ARCore
    # frame their truth is in. A query counts at the nearest node within
    # query_node_m.
    results: str | None = None
    truth_session: str | None = None
    query_node_m: float = 2.0
    logistic_l2: float = 1.0
    reliability_bins: int = 5
    # Each bin is shrunk towards the overall success rate with this many
    # pseudo-trials; the logistic fallback for bins without trials needs at
    # least min_trials_logistic trials, otherwise those bins get the rate
    # (E-07-10: 154 trials, about 92% success).
    prior_strength: float = 2.0
    min_trials_logistic: int = 300


class PoiProposalConfig(Config):
    """POI proposals v0 (S7.11, early S12.1; docs/08 §6): an open-vocabulary
    detector on the keyframes, lifted and clustered like the text anchors.
    Proposals stay out of the graph and the bundle until a person approves
    them (S8.5)."""

    model_id: str = "google/owlv2-base-patch16-ensemble"
    model_revision: str = "cfd3195ba4ea9592eec887ded089f4c08eff231d"
    vocabulary: tuple[str, ...] = (
        "fire extinguisher", "fire alarm", "exit sign", "first-aid box",
        "notice board", "portrait board of scientists", "drinking water tap",
        "water cooler", "dustbin", "bench", "CCTV camera",
    )  # fmt: skip
    every_nth_keyframe: int = 2
    batch: int = 8
    # Raw detector score, not a calibrated probability: proposals are
    # reviewed by a person, never used as evidence.
    min_score: float = 0.2
    min_box_px: float = 16.0
    min_points: int = 5
    triangulate_max_camera_m: float = 3.0
    max_ray_residual_m: float = 0.5
    cluster_eps_m: float = 1.0
    min_views: int = 2
    # The detector takes any wall plate for these classes; a proposal this
    # close to a text anchor that does not read EXIT is a plate, not a sign.
    plate_lookalikes: tuple[str, ...] = ("exit sign",)
    plate_radius_m: float = 0.6
    # Recall against the operator's POI taps: a tap whose note contains a
    # key counts as found by a proposal of a listed class within recall_m.
    recall_m: float = 3.0
    tap_classes: dict[str, tuple[str, ...]] = Field(
        default_factory=lambda: {
            "notice board": ("notice board",),
            "drinking water": ("drinking water tap", "water cooler"),
            "fire extinguisher": ("fire extinguisher",),
            "sitting area": ("bench",),
        }
    )


class LocalizationConfig(Config):
    """Server localization pipeline (docs/06 §3.2 to §3.4)."""

    retrieval_top_k: int = 30
    # 4 places x 2 keyframes: the best recall at under 150 ms (E-09-02).
    max_clusters: int = 4
    keyframes_per_cluster: int = 2
    reprojection_px_at_640: float = 4.0
    ransac_max_iterations: int = 1000
    gravity_gate_deg: float = 4.0
    max_hypotheses: int = 5
    min_p_correct: float = 0.05
    min_inliers: int = 15
    low_texture_inliers: int = 30
    low_texture_keyframes: int = 3
    # An empty answer is LOW_TEXTURE when the query has fewer keypoints than
    # this, else NO_OVERLAP.
    low_texture_keypoints: int = 200
    # The RoMa v2 fallback (S9.7) when no candidate reaches
    # low_texture_inliers: off until it earns its cost (about 0.6 s per
    # keyframe on the server). "snap" lifts a match to the nearest keyframe
    # keypoint with a 3D point, "depth" through the keyframe's ARCore depth.
    fallback_enabled: bool = False
    fallback_method: str = "snap"
    fallback_samples: int = 2000
    fallback_snap_px: float = 3.0
    fallback_depth_min_conf: int = 64
    # Two hypotheses on one floor closer than this are one pose.
    merge_distance_m: float = 1.0
    merge_angle_deg: float = 10.0
    # Points far from every camera or weakly supported are not matched
    # (beliefnav_core.points, D-0142).
    filter_stray_points: bool = True
    # Keyframes whose local features stay in memory.
    local_feature_cache: int = 4096
    # Read every keyframe's local features into memory at load (about 0.9 GB
    # for the PJ block as float16): opening the HDF5 file per read doubled
    # the matching time until the cache was warm (E-09-02).
    preload_local_features: bool = True
    # LightGlue compiled with CUDA graphs for these padded lengths. Off: a new
    # photo brings new keypoint counts and the compiled graphs do not help
    # (E-09-02); all pairs of a request go through one batched call instead.
    compile_matcher: bool = False
    matcher_static_lengths: tuple[int, ...] = (512, 1024, 1536, 2048)
    # Until the calibrator is fitted (S9.5): p_correct rises with the inlier
    # count, a logistic with this midpoint and width. Not a calibrated value.
    prior_inliers_mid: float = 50.0
    prior_inliers_width: float = 15.0
    # L2 penalty of the fitted p_correct logistic (standardised features).
    # The near-unpenalised fit saturated near 1 and was overconfident on the
    # walk it did not see; 0.02 keeps every held-out bin calibrated (E-09-05).
    p_correct_l2: float = 0.02
    # Without fitted calibrators p_correct would be the uncalibrated inlier
    # prior (rule 6): the server refuses such a version with HTTP 503 unless
    # this is false, and /healthz reports it DEGRADED either way (D-0155).
    require_calibrators: bool = True


class AliasingConfig(Config):
    """The S6.4 wrong-floor experiment (docs/10 P1.4, gate G2): held-out
    queries of one floor localized by a plain localizer against the maps of
    two look-alike floors. Localization thresholds come from
    ``LocalizationConfig``."""

    # One query per this distance walked (the keyframe rule, no turn rule).
    query_spacing_m: float = 2.0
    # The routine query size the phone sends (docs/06 §6.2, T2).
    query_width_px: int = 640
    query_jpeg_quality: int = 90
    # A wrong fix counts as confident when its inlier count reaches this
    # quantile of the inlier counts of right-floor fixes: it looks as sure as
    # a typical right answer.
    confident_quantile: float = 0.5
    # Block bootstrap over consecutive queries, which are not independent.
    bootstrap_block: int = 10
    bootstrap_samples: int = 2000
    seed: int = 0
    # ARCore drift of the held-out sessions against their right-floor fixes,
    # over stretches of these lengths (path walked), each within the
    # tolerance as a fraction of the length.
    drift_lengths_m: tuple[float, ...] = (25.0, 50.0, 100.0)
    drift_length_tolerance: float = 0.1
    # Right place on the right floor: the fix lies within place_tolerance_m of
    # the ARCore position carried into the map by a heading and offset fitted
    # to the right-floor fixes within place_window_m of path around it (the
    # window keeps ARCore drift small). Needs place_min_support fixes.
    place_window_m: float = 30.0
    place_tolerance_m: float = 2.0
    place_min_support: int = 5
    place_ransac_iterations: int = 200


class FormativeConfig(Config):
    """Analysis of the formative study (docs/15, S6.6)."""

    # Q2 answers that count as newcomers in the comparisons.
    newcomer_q2: tuple[str, ...] = (
        "Never before today",
        "Less than 1 month",
        "1 to 6 months",
    )
    # docs/15: two coders on 25% of the phrasings for Cohen's kappa.
    double_code_fraction: float = 0.25
    min_phrasings: int = 300
    confidence: float = 0.95
    seed: int = 0


class NeedConfig(Config):
    """Need grounding, conformal sets and search (docs/07 §5 and §6)."""

    # 60 of the PJ map's 198 cards: at 40, faculty asked for by subject
    # ranked just past the cut (D-0222).
    recall_top_n: int = 60
    # The model feature of the score calibrator (D-0092): the backend's
    # log-odds, unclipped; or the Step 3 feature, P(Yes) clipped to
    # [1e-6, 1 - 1e-6], kept to reproduce Step 3.
    score_feature: ScoreFeature = ScoreFeature.LOGODDS
    # Keep the fused calibrator for a group of pairs only where it beats the
    # log-odds-only one on held-out training needs (D-0092); off reproduces
    # Step 3.
    calibrator_selection: bool = True
    calibrator_holdout_share: float = 0.3
    calibrator_selection_seed: int = 11
    # Pairs found by name below this count share the pooled log-odds model.
    min_named_pairs: int = 200
    alpha: float = 0.1
    # PAC (training-conditional) confidence (§5.3).
    delta: float = 0.1
    min_calibration_per_class: int = 300
    need_classes: tuple[str, ...] = (
        "basic",
        "academic_admin",
        "medical_urgent",
        "comfort",
    )
    lambda_grid: tuple[float, ...] = (0.0, 0.25, 0.5, 0.75, 1.0)
    max_set_size: int = 6
    # End-to-end outcome risk target for Learn-then-Test (§6.4).
    alpha_out: float = 0.15
    max_expansions: int = 8
    # Mandatory recall of named places (docs/06 §4 step 3): names of at least
    # this many letters and digits, matched exactly or with this similarity.
    named_min_chars: int = 3
    named_min_similarity: float = 0.85
    # d_ref of the cost-aware score family (§5.3b).
    distance_ref_m: float = 50.0
    # a_c for places whose knowledge has no availability prior (§5.4).
    default_availability_prior: float = 0.95
    # A verification outcome decays toward the prior with this half-life,
    # fitted on verification data (fit_half_life).
    verification_half_life_h: float = 2.0
    # C_fail: walking to the help desk plus this penalty (§6.1).
    fallback_penalty_m: float = 200.0
    # Larger sets are cut to the most probable members before the DP (§6.2).
    dp_max_candidates: int = 12
    # Below this posterior a verified target is failed and the DP re-solved (§6.3).
    replan_threshold: float = 0.2
    verify_radius_m: float = 6.0
    # Verifier accept threshold tau_v on calibrated p_yes (§6.4).
    verifier_accept: float = 0.5
    clarify_max_options: int = 4
    # The effort of answering one clarifying question, in metres of walking;
    # counted when lambda is selected (§5.3b).
    clarify_cost_m: float = 10.0


class ApiConfig(Config):
    """The HTTP API (docs/06 §2.5, §2.6) and its privacy limits (PRIVACY.md)."""

    # Largest accepted /v1/verify request. docs/06 §8 budgets at most 300 KB
    # for a high-resolution frame. Uploads up to this size are kept in memory,
    # so a query image never reaches the disk (CONTRIBUTING.md rule 7).
    max_upload_bytes: int = 2_097_152


class TunnelConfig(Config):
    """The Cloudflare quick tunnel that carries the phones' calls off the
    campus Wi-Fi (D-0226, D-0227)."""

    # cloudflared's metrics server, fixed by --metrics in bn-quicktunnel; it
    # answers /quicktunnel with {"hostname": "<name>.trycloudflare.com"}.
    metrics_url: str = "http://127.0.0.1:20241/quicktunnel"
    timeout_s: float = 0.5
    # /healthz reuses the address read last for this long.
    cache_s: float = 30.0
    host_suffix: str = ".trycloudflare.com"
    # A request that came through the tunnel carries Cloudflare's headers and
    # reaches the API from the server's campus address, the tunnel's origin
    # (D-0226). Map Studio is refused for it (team, D-0227).
    via_headers: tuple[str, ...] = ("cf-ray", "cf-connecting-ip")
    via_hosts: tuple[str, ...] = ("10.127.10.230",)


class FeedbackConfig(Config):
    """Visitor feedback and map change flags (S14.8, D-0221, PRIVACY.md)."""

    # Records older than this many days are deleted (team, D-0221).
    retention_days: int = 90
    # Longest suggestion a survey may carry, in characters.
    suggestion_max_chars: int = 280
    # A place is flagged for an edit when, within the retention window, at
    # least this many "Does not work" answers make at least this share of
    # its arrival answers.
    place_min_failures: int = 3
    place_failure_share: float = 0.5
    # An area (the navigation node a localization query is placed at) is
    # flagged for a re-scan when at least this many queries came from it and
    # at least this share of them found no position.
    area_min_queries: int = 30
    area_failure_share: float = 0.5


class StudioConfig(Config):
    """Map Studio sign-in protection (D-0163). Studio is reachable from the
    campus Wi-Fi, so failed sign-ins are limited and the roles that edit or
    publish sign in only on the server itself (Chrome Remote Desktop)."""

    # At this many failed sign-ins within the window, for one user name or one
    # client address, further tries are refused (HTTP 429) for the lockout.
    login_max_failures: int = 5
    login_window_s: float = 900.0
    login_lockout_s: float = 900.0
    # Roles that may sign in and work only from these client addresses.
    local_only_roles: tuple[str, ...] = ("admin", "mapmaker")
    local_hosts: tuple[str, ...] = ("127.0.0.1", "::1")
    # A place proposal this close to a place of its floor that already carries
    # its class is merged as a duplicate when proposals reach a draft (S12.2).
    proposal_same_place_m: float = 1.5
    # Two points of interest of one kind this close on one floor are one place
    # entered twice (a scan tap and an accepted proposal); merged on request
    # (team, 2026-10-25). Lifts and stairs are separate doors, never merged.
    duplicate_place_m: float = 1.5
    duplicate_never: tuple[str, ...] = ("lift", "stair")  # kind keys (kind_key)


class RegistrationConfig(Config):
    """AR registration checkpoints (S10.7, P4.5, NFR-ACC-02, D-0166)."""

    tag_family: str = "tag36h11"
    # Edge of the black square. The sheets of 2026-10-24 were printed with
    # fit to page (93.75%) and measure 15.0 cm (D-0179); the same sheets serve
    # the final visit, so new prints of ``sheets`` match them at 100%.
    tag_size_m: float = 0.150
    # One tag per checkpoint, each placed by a floor 5 door plate: the sheet's
    # side edge on the door frame, its top edge under the plate.
    checkpoints: tuple[tuple[int, str], ...] = (
        (0, "ta_f5_ISEUGLAB501_0"),
        (1, "ta_f5_S511_0"),
        (2, "ta_f5_S520_0"),
        (3, "ta_f5_ISEUGCR501_0"),
        (4, "ta_f5_ISEUGCR506_2"),
    )
    print_dpi: int = 300
    # Survey of the tag poses in M (``apriltags survey``): views with a tag
    # side of at least survey_min_side_px whose corners reproject within
    # survey_max_reproj_px; each session carried into M by a heading and
    # offset fitted to its own top answers (p_correct at least
    # survey_min_p_correct, right floor), RANSAC within survey_align_tol_m.
    survey_min_side_px: float = 60.0
    survey_max_reproj_px: float = 1.0
    survey_min_p_correct: float = 0.5
    survey_align_tol_m: float = 1.0
    survey_align_iterations: int = 500
    survey_align_min_support: int = 4
    seed: int = 0
    # Registration (``registration``, docs/09 §3.1): a view counts while the
    # newest decision is at most this old and carries the drawn alignment
    # (committed); views are filtered as in the survey.
    registration_max_decision_age_s: float = 1.0
    # NFR-ACC-02.
    target_median_m: float = 0.35
    target_p90_m: float = 0.8


# Mirrored in Kotlin (core-contracts).
PHONE_COMPONENTS: dict[str, type[Config]] = {
    "clock": ClockConfig,
    "belief": BeliefConfig,
    "active": ActiveConfig,
    "routing": RoutingConfig,
    "decision": DecisionConfig,
    "render": RenderConfig,
    "query": QueryConfig,
    "need_flow": NeedFlowConfig,
}

SERVER_COMPONENTS: dict[str, type[Config]] = {
    "validator": ValidatorConfig,
    "keyframes": KeyframeConfig,
    "features": FeatureConfig,
    "pairs": PairConfig,
    "video_keyframes": VideoKeyframeConfig,
    "matches": MatchConfig,
    "reconstruction": ReconstructionConfig,
    "qa": QAConfig,
    "frame": FrameConfig,
    "text_anchors": TextAnchorConfig,
    "nav_graph": NavGraphConfig,
    "publish": PublishConfig,
    "studio": StudioConfig,
    "registration": RegistrationConfig,
    "localizability": LocalizabilityConfig,
    "pois": PoiProposalConfig,
    "localization": LocalizationConfig,
    "aliasing": AliasingConfig,
    "formative": FormativeConfig,
    "need": NeedConfig,
    "api": ApiConfig,
    "tunnel": TunnelConfig,
    "feedback": FeedbackConfig,
}

COMPONENTS: dict[str, type[Config]] = {**PHONE_COMPONENTS, **SERVER_COMPONENTS}
