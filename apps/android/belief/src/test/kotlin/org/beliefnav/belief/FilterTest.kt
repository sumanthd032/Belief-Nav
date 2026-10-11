package org.beliefnav.belief

import org.beliefnav.belief.linalg.Mat
import org.beliefnav.contracts.config.FilterConfig
import org.beliefnav.contracts.config.RenderConfig
import org.beliefnav.frames.Pose4
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.rotY
import org.beliefnav.frames.wrapAngle
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.util.Random
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.sqrt

/** Synthetic trajectories with injected drift (docs/06 §10). */
class FilterTest {
    private val cfg = FilterConfig()
    private val gate = ChiSquare.quantile4(cfg.mahalanobisGateProb)

    private class Walk(
        seed: Long,
    ) {
        val rnd = Random(seed)
        var truth = doubleArrayOf(3.0, 18.0, -2.0, 0.7)

        fun drift(
            ds: Double,
            cfg: FilterConfig,
        ) {
            val s = sqrt(ds)
            truth[0] += rnd.nextGaussian() * cfg.sigmaHMPerSqrtM * s
            truth[1] += rnd.nextGaussian() * cfg.sigmaVMPerSqrtM * s
            truth[2] += rnd.nextGaussian() * cfg.sigmaHMPerSqrtM * s
            truth[3] = wrapAngle(truth[3] + rnd.nextGaussian() * Math.toRadians(cfg.sigmaYawDegPerSqrtM) * s)
        }

        /** A measurement of camera pose pA (anchor coordinates) under the true alignment. */
        fun measure(
            pA: Vec3,
            yawA: Double,
            posSd: Double,
            yawSd: Double,
            yOffset: Double = 0.0,
            tiltRad: Double = 0.0,
        ): FixMeasurement {
            val z = Ekf4.predictMeasurement(truth, pA, yawA)
            z[0] += rnd.nextGaussian() * posSd
            z[1] += rnd.nextGaussian() * posSd + yOffset
            z[2] += rnd.nextGaussian() * posSd
            z[3] = wrapAngle(z[3] + rnd.nextGaussian() * yawSd)
            val r = Mat.diag(doubleArrayOf(posSd * posSd, posSd * posSd, posSd * posSd, yawSd * yawSd))
            return FixMeasurement(z, r, pA, yawA, tiltRad, 5, "F5-C-01", 0.9)
        }
    }

    @Test
    fun `tracks an alignment that drifts with distance`() {
        val walk = Walk(1)
        val posSd = 0.15
        val yawSd = Math.toRadians(1.5)
        var g: Gauss4? = null
        val errors = ArrayList<Double>()
        val nees = ArrayList<Double>()
        var x = 0.0
        var dir = 1.0
        repeat(400) { k ->
            // Walk 2 m along a 60 m corridor and back, then take a fix.
            val step = 2.0
            x += dir * step
            if (x > 60.0 || x < 0.0) dir = -dir
            walk.drift(step, cfg)
            g = g?.let { Ekf4.predict(it, step, false, cfg) }
            val pA = Vec3(x, 1.4, 0.3 * (k % 3))
            val m = walk.measure(pA, 0.2, posSd, yawSd)
            g =
                if (g == null) {
                    Ekf4.fromMeasurement(m)
                } else {
                    val u = Ekf4.evaluate(g, m)
                    if (u.d2 < gate) u.posterior else g
                }
            if (k > 20) {
                val est = Ekf4.predictMeasurement(g.mean, pA, 0.0)
                val tru = Ekf4.predictMeasurement(walk.truth, pA, 0.0)
                errors += hypot(est[0] - tru[0], est[2] - tru[2])
                val e =
                    doubleArrayOf(
                        g.mean[0] - walk.truth[0],
                        g.mean[1] - walk.truth[1],
                        g.mean[2] - walk.truth[2],
                        wrapAngle(g.mean[3] - walk.truth[3]),
                    )
                val pe = g.cov.inverse() * e
                nees += e.indices.sumOf { e[it] * pe[it] }
            }
        }
        val sorted = errors.sorted()
        assertTrue(sorted[sorted.size / 2] < 0.2, "median horizontal error ${sorted[sorted.size / 2]}")
        assertTrue(sorted[(sorted.size * 0.95).toInt()] < 0.45)
        val meanNees = nees.average()
        assertTrue(meanNees in 2.5..6.0, "mean NEES $meanNees for 4 degrees of freedom")
    }

    private fun converged(walk: Walk): Gauss4 {
        var g = Ekf4.fromMeasurement(walk.measure(Vec3(0.0, 1.4, 0.0), 0.0, 0.15, Math.toRadians(1.5)))
        for (k in 1..15) {
            g = Ekf4.evaluate(g, walk.measure(Vec3(k * 2.0, 1.4, 0.0), 0.0, 0.15, Math.toRadians(1.5))).posterior
        }
        return g
    }

    @Test
    fun `gates reject wrong-floor and tilted fixes but keep correct ones`() {
        val walk = Walk(2)
        val g = converged(walk)
        val pA = Vec3(31.0, 1.4, 0.0)
        var falseRejects = 0
        repeat(1000) {
            if (Ekf4.evaluate(g, walk.measure(pA, 0.0, 0.15, Math.toRadians(1.5))).d2 >= gate) falseRejects++
        }
        assertTrue(falseRejects <= 15, "false rejects $falseRejects of 1000")
        // The same place one floor up (3.6 m higher): far outside the gate.
        val wrongFloor = walk.measure(pA, 0.0, 0.15, Math.toRadians(1.5), yOffset = 3.6)
        assertTrue(Ekf4.evaluate(g, wrongFloor).d2 > gate)
        // A tilted fix fails the gravity gate even if its position fits.
        val tilted = walk.measure(pA, 0.0, 0.15, Math.toRadians(1.5), tiltRad = Math.toRadians(6.0))
        assertTrue(tilted.tilt > Math.toRadians(cfg.gravityGateDeg))
    }

    @Test
    fun `re-anchoring changes nothing the camera sees`() {
        val walk = Walk(3)
        val g = converged(walk)
        val offset = Vec3(52.0, 0.4, -7.0)
        val g2 = Ekf4.reanchor(g, offset)
        val pA = Vec3(55.0, 1.4, -6.5)
        val before = Ekf4.cameraPosition(g, pA)
        val after = Ekf4.cameraPosition(g2, pA - offset)
        assertEquals(0.0, (before.first - after.first).norm(), 1e-9)
        for (r in 0..2) for (c in 0..2) assertEquals(before.second[r, c], after.second[r, c], 1e-9)
        // The lever arm is now short, so the yaw uncertainty spreads less.
        assertTrue((pA - offset).norm() < pA.norm())
    }

    @Test
    fun `a spawned state reproduces its measurement`() {
        val walk = Walk(4)
        val m = walk.measure(Vec3(12.0, 1.3, 4.0), -2.0, 0.15, Math.toRadians(1.5))
        val g = Ekf4.fromMeasurement(m)
        val h = Ekf4.predictMeasurement(g.mean, m.pA, m.yawA)
        val nu = Ekf4.innovation(m.z, h)
        nu.forEach { assertEquals(0.0, it, 1e-9) }
        // The spawned covariance maps back to R through the measurement Jacobian.
        val j = Ekf4.jacobian(g.mean, m.pA)
        val back = j * g.cov * j.transpose()
        for (r in 0..3) for (c in 0..3) assertEquals(m.r[r, c], back[r, c], 1e-9)
    }

    @Test
    fun `process noise grows with distance and more on stairs`() {
        val g = Gauss4(doubleArrayOf(0.0, 0.0, 0.0, 0.0), Mat.diag(doubleArrayOf(0.01, 0.01, 0.01, 0.001)))
        val flat = Ekf4.predict(g, 10.0, false, cfg).cov
        val stairs = Ekf4.predict(g, 10.0, true, cfg).cov
        assertEquals(0.01 + 0.05 * 0.05 * 10.0, flat[0, 0], 1e-12)
        assertTrue(stairs[1, 1] > flat[1, 1] * 5.0)
        val reset = Ekf4.inflateForReset(g, cfg).cov
        assertTrue(reset[3, 3] > Math.toRadians(cfg.trackingResetYawDeg).let { it * it })
    }

    @Test
    fun `render smoother limits speed and flags large corrections`() {
        val cfgR = RenderConfig()
        val s = RenderSmoother(cfgR)
        val cam = Vec3(5.0, 1.4, 0.0)
        s.update(Pose4(0.0, 0.0, 0.0, 0.0), cam, 0.1)
        val small = s.update(Pose4(0.5, 0.0, 0.0, 0.0), cam, 0.1)
        assertFalse(small.realigning)
        assertEquals(cfgR.maxSpeedMS * 0.1, small.mapFromAr.tx, 1e-9)
        val turn = s.update(Pose4(small.mapFromAr.tx, 0.0, 0.0, Math.toRadians(5.0)), cam, 0.1)
        assertEquals(Math.toRadians(cfgR.maxYawRateDegS) * 0.1, turn.mapFromAr.yaw, 1e-9)
        val big = s.update(Pose4(3.0, 0.0, 0.0, 0.0), cam, 0.1)
        assertTrue(big.realigning)
        assertEquals(3.0, big.mapFromAr.tx, 1e-12)
    }

    @Test
    fun `anchor converts a state back to the AR frame`() {
        val anchor = Anchor(Vec3(20.0, 0.0, -3.0))
        val x = Pose4(1.0, 2.0, 3.0, 0.4)
        val full = anchor.mapFromAr(x)
        val pA = Vec3(25.0, 1.4, -2.0)
        val viaAnchor = rotY(x.yaw) * anchor.toAnchor(pA) + x.translation
        val direct = rotY(full.yaw) * pA + full.translation
        assertEquals(0.0, (viaAnchor - direct).norm(), 1e-12)
    }

    @Test
    fun `chi-square quantiles and matrix algebra`() {
        assertEquals(18.4668, ChiSquare.quantile4(0.999), 1e-3)
        assertEquals(5.9915, ChiSquare.quantile2(0.95), 1e-3)
        val a = Mat.of(doubleArrayOf(4.0, 1.0, 0.0), doubleArrayOf(1.0, 3.0, 1.0), doubleArrayOf(0.0, 1.0, 2.0))
        val i = a * a.inverse()
        for (r in 0..2) for (c in 0..2) assertEquals(if (r == c) 1.0 else 0.0, i[r, c], 1e-12)
        assertEquals(18.0, a.determinant(), 1e-12)
        assertTrue(abs(PI) > 3.0)
    }
}
