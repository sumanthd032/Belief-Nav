package org.beliefnav.belief

import org.beliefnav.belief.linalg.Mat
import org.beliefnav.contracts.api.LocalizeHypothesis
import org.beliefnav.contracts.config.FilterConfig
import org.beliefnav.frames.Pose4
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.glFromCv
import org.beliefnav.frames.rotY
import org.beliefnav.frames.tilt
import org.beliefnav.frames.wrapAngle
import org.beliefnav.frames.yawOf
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.ln
import kotlin.math.sin

/**
 * A 4-DoF Gaussian over the alignment T_{M<-anchor} with state
 * (tx, ty, tz, yaw) (docs/07 §2). Immutable.
 */
class Gauss4(
    val mean: DoubleArray,
    val cov: Mat,
) {
    init {
        require(mean.size == 4 && cov.rows == 4 && cov.cols == 4) { "Gauss4 is 4-dimensional" }
    }

    val pose: Pose4 get() = Pose4(mean[0], mean[1], mean[2], mean[3])
}

/**
 * The anchor of the AR session: a point in the ARCore frame A. Alignment
 * states are expressed relative to it so that the yaw lever arm stays short
 * (docs/07 §2.2, docs/06 §6.3). Its axes are those of A.
 */
data class Anchor(
    val origin: Vec3,
) {
    fun toAnchor(pA: Vec3): Vec3 = pA - origin

    /** T_{M<-A} from a state T_{M<-anchor}. */
    fun mapFromAr(x: Pose4): Pose4 {
        val t = Vec3(x.tx, x.ty, x.tz) - rotY(x.yaw) * origin
        return Pose4(t.x, t.y, t.z, x.yaw)
    }
}

/**
 * A server fix turned into a filter measurement: the camera position and yaw
 * in M (z), its covariance, and the paired ARCore camera position and yaw in
 * anchor coordinates.
 */
class FixMeasurement(
    val z: DoubleArray,
    val r: Mat,
    val pA: Vec3,
    val yawA: Double,
    /** Tilt of the measured T_{M<-A}: near zero for a correct fix (docs/07 §2.4). */
    val tilt: Double,
    val floor: Int,
    val placeNode: String,
    val pCorrect: Double,
) {
    companion object {
        /**
         * Builds a measurement from hypothesis [h] and the ARCore pose
         * [arFromCamGl] of the frame that was sent. `cov6` is the covariance
         * of (x, y, z, rx, ry, rz); yaw takes the rotation about M's y axis.
         */
        fun from(
            h: LocalizeHypothesis,
            arFromCamGl: Se3,
            anchor: Anchor,
            cfg: FilterConfig,
        ): FixMeasurement {
            val mapFromCamGl = glFromCv(Se3.fromRowMajor(h.mapFromCamCv.toDoubleArray()))
            val pM = mapFromCamGl.translation
            val z = doubleArrayOf(pM.x, pM.y, pM.z, yawOf(mapFromCamGl.rotation))
            val c = h.cov6
            val idx = intArrayOf(0, 1, 2, YAW_INDEX_IN_COV6)
            val r =
                Mat(4, 4, DoubleArray(16) { c[idx[it / 4] * COV6_SIZE + idx[it % 4]] }).symmetrized() *
                    cfg.fixCovInflation
            val measured = mapFromCamGl * arFromCamGl.inverse()
            return FixMeasurement(
                z = z,
                r = r,
                pA = anchor.toAnchor(arFromCamGl.translation),
                yawA = yawOf(arFromCamGl.rotation),
                tilt = tilt(measured.rotation),
                floor = h.floor,
                placeNode = h.placeNode,
                pCorrect = h.pCorrect,
            )
        }

        private const val COV6_SIZE = 6
        private const val YAW_INDEX_IN_COV6 = 4
    }
}

/** The gravity-aware 4-DoF EKF of docs/07 §2. */
object Ekf4 {
    class Update(
        val posterior: Gauss4,
        val innovation: DoubleArray,
        val s: Mat,
        /** Squared Mahalanobis distance of the innovation. */
        val d2: Double,
        /** log N(innovation; 0, S). */
        val logLikelihood: Double,
    )

    /** dR_y/dyaw applied to [p]. */
    private fun dRotY(
        yaw: Double,
        p: Vec3,
    ): Vec3 {
        val c = cos(yaw)
        val s = sin(yaw)
        return Vec3(-s * p.x + c * p.z, 0.0, -c * p.x - s * p.z)
    }

    /** Process model x_k = x_{k-1} + w, w ~ N(0, Q(d)) with d metres walked (§2.3). */
    fun predict(
        g: Gauss4,
        distanceM: Double,
        stairs: Boolean,
        cfg: FilterConfig,
    ): Gauss4 {
        if (distanceM <= 0.0) return g
        val sv = cfg.sigmaVMPerSqrtM * (if (stairs) cfg.stairsSigmaVScale else 1.0)
        val sy = Math.toRadians(cfg.sigmaYawDegPerSqrtM)
        val q =
            Mat.diag(
                doubleArrayOf(
                    cfg.sigmaHMPerSqrtM * cfg.sigmaHMPerSqrtM * distanceM,
                    sv * sv * distanceM,
                    cfg.sigmaHMPerSqrtM * cfg.sigmaHMPerSqrtM * distanceM,
                    sy * sy * distanceM,
                ),
            )
        return Gauss4(g.mean, g.cov + q)
    }

    /** After an ARCore tracking change: covariance times a factor plus extra yaw (§2.3). */
    fun inflateForReset(
        g: Gauss4,
        cfg: FilterConfig,
    ): Gauss4 {
        val yaw = Math.toRadians(cfg.trackingResetYawDeg)
        return Gauss4(g.mean, g.cov * cfg.trackingResetQScale + Mat.diag(doubleArrayOf(0.0, 0.0, 0.0, yaw * yaw)))
    }

    /** h(x) = [R_y(yaw) pA + t ; yaw + yawA] (§2.2). */
    fun predictMeasurement(
        x: DoubleArray,
        pA: Vec3,
        yawA: Double,
    ): DoubleArray {
        val p = rotY(x[3]) * pA
        return doubleArrayOf(p.x + x[0], p.y + x[1], p.z + x[2], wrapAngle(x[3] + yawA))
    }

    fun jacobian(
        x: DoubleArray,
        pA: Vec3,
    ): Mat {
        val d = dRotY(x[3], pA)
        return Mat.of(
            doubleArrayOf(1.0, 0.0, 0.0, d.x),
            doubleArrayOf(0.0, 1.0, 0.0, d.y),
            doubleArrayOf(0.0, 0.0, 1.0, d.z),
            doubleArrayOf(0.0, 0.0, 0.0, 1.0),
        )
    }

    fun innovation(
        z: DoubleArray,
        h: DoubleArray,
    ): DoubleArray = doubleArrayOf(z[0] - h[0], z[1] - h[1], z[2] - h[2], wrapAngle(z[3] - h[3]))

    /** The innovation, its covariance and the likelihood, without updating. */
    fun evaluate(
        g: Gauss4,
        m: FixMeasurement,
    ): Update {
        val h = predictMeasurement(g.mean, m.pA, m.yawA)
        val hJ = jacobian(g.mean, m.pA)
        val s = (hJ * g.cov * hJ.transpose() + m.r).symmetrized()
        val sInv = s.inverse()
        val nu = innovation(m.z, h)
        val sNu = sInv * nu
        val d2 = nu.indices.sumOf { i -> nu[i] * sNu[i] }
        val logLik = -0.5 * (d2 + ln(s.determinant()) + 4.0 * ln(2.0 * PI))
        val k = g.cov * hJ.transpose() * sInv
        val dx = k * nu
        val mean = DoubleArray(4) { g.mean[it] + dx[it] }.also { it[3] = wrapAngle(it[3]) }
        val cov = ((Mat.identity(4) - k * hJ) * g.cov).symmetrized()
        return Update(Gauss4(mean, cov), nu, s, d2, logLik)
    }

    /** The state implied by a single measurement, for spawning a component. */
    fun fromMeasurement(m: FixMeasurement): Gauss4 {
        val yaw = wrapAngle(m.z[3] - m.yawA)
        val p = rotY(yaw) * m.pA
        val mean = doubleArrayOf(m.z[0] - p.x, m.z[1] - p.y, m.z[2] - p.z, yaw)
        // x = g(z): t = pM - R_y(z_yaw - yawA) pA, yaw = z_yaw - yawA.
        val d = dRotY(yaw, m.pA)
        val gJ =
            Mat.of(
                doubleArrayOf(1.0, 0.0, 0.0, -d.x),
                doubleArrayOf(0.0, 1.0, 0.0, -d.y),
                doubleArrayOf(0.0, 0.0, 1.0, -d.z),
                doubleArrayOf(0.0, 0.0, 0.0, 1.0),
            )
        return Gauss4(mean, (gJ * m.r * gJ.transpose()).symmetrized())
    }

    /**
     * Re-expresses a state when the anchor moves by [offset] (old anchor
     * coordinates): t' = t + R_y(yaw) offset; exact for the mean, linearised
     * for the covariance.
     */
    fun reanchor(
        g: Gauss4,
        offset: Vec3,
    ): Gauss4 {
        val x = g.mean
        val p = rotY(x[3]) * offset
        val d = dRotY(x[3], offset)
        val j =
            Mat.of(
                doubleArrayOf(1.0, 0.0, 0.0, d.x),
                doubleArrayOf(0.0, 1.0, 0.0, d.y),
                doubleArrayOf(0.0, 0.0, 1.0, d.z),
                doubleArrayOf(0.0, 0.0, 0.0, 1.0),
            )
        return Gauss4(doubleArrayOf(x[0] + p.x, x[1] + p.y, x[2] + p.z, x[3]), (j * g.cov * j.transpose()).symmetrized())
    }

    /** Camera position in M under state [x] and its 3x3 covariance. */
    fun cameraPosition(
        g: Gauss4,
        pA: Vec3,
    ): Pair<Vec3, Mat> {
        val h = predictMeasurement(g.mean, pA, 0.0)
        val j = jacobian(g.mean, pA)
        val jp = Mat(3, 4, DoubleArray(12) { j[it / 4, it % 4] })
        return Vec3(h[0], h[1], h[2]) to (jp * g.cov * jp.transpose()).symmetrized()
    }
}
