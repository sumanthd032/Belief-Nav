package org.beliefnav.belief

import kotlin.math.exp
import kotlin.math.ln

/** Chi-square quantiles for the two degrees of freedom the engine needs (closed forms). */
object ChiSquare {
    /** Quantile for 2 degrees of freedom: CDF(x) = 1 - exp(-x / 2). */
    fun quantile2(p: Double): Double = -2.0 * ln(1.0 - p)

    /** Quantile for 4 degrees of freedom: CDF(x) = 1 - exp(-x / 2)(1 + x / 2), by bisection. */
    fun quantile4(p: Double): Double {
        require(p in 0.0..<1.0) { "p must be in [0, 1)" }
        var lo = 0.0
        var hi = 1.0
        while (cdf4(hi) < p) hi *= 2.0
        repeat(ITERATIONS) {
            val mid = 0.5 * (lo + hi)
            if (cdf4(mid) < p) lo = mid else hi = mid
        }
        return 0.5 * (lo + hi)
    }

    fun cdf4(x: Double): Double = 1.0 - exp(-x / 2.0) * (1.0 + x / 2.0)

    private const val ITERATIONS = 100
}
