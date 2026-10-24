package org.beliefnav.contracts.belief

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Pose and belief models (docs/06 §2.1), mirroring beliefnav_core.schemas.belief.

/** 4-DoF T_{M<-A}: translation in metres and yaw in radians. */
@Serializable
data class Pose4Msg(
    val tx: Double,
    val ty: Double,
    val tz: Double,
    val yaw: Double,
)

@Serializable
data class Gaussian4(
    val mean: Pose4Msg,
    /** 4x4 covariance, row by row. */
    val cov: List<Double>,
)

@Serializable
enum class HypothesisSource { SERVER, LIFT_REINIT, USER_TAP }

@Serializable
enum class IntegrityFlag { OK, AMBIGUOUS, DEGRADED, LOST }

@Serializable
data class Hypothesis(
    val id: Int,
    val comp: Gaussian4,
    val weight: Double,
    val floor: Int,
    @SerialName("place_node") val placeNode: String,
    @SerialName("born_ts") val bornTs: Long,
    @SerialName("last_support_ts") val lastSupportTs: Long,
    val source: HypothesisSource,
)

@Serializable
data class BeliefSummary(
    val hypotheses: List<Hypothesis>,
    @SerialName("entropy_bits") val entropyBits: Double,
    val committed: Boolean,
    @SerialName("committed_id") val committedId: Int? = null,
    @SerialName("integrity_flag") val integrityFlag: IntegrityFlag,
    /**
     * Protection level (docs/09 §3.6): semi-major axis of the camera's 95%
     * horizontal error ellipse under the committed hypothesis, else the
     * heaviest one; the quantity the commit rule tests. Null without a pose.
     */
    @SerialName("horizontal_error_m") val horizontalErrorM: Double? = null,
)
