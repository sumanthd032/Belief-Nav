package org.beliefnav.ar

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class OcrReportTest {
    private fun a(
        d: Double,
        path: String,
        found: Boolean,
    ) = OcrAttempt(d, path, found, 50.0, "")

    @Test
    fun readRatesPerDistanceAndTheReachOfEachPath() {
        val attempts =
            List(10) { a(1.0, T3Report.VGA, true) } +
                List(10) { a(3.0, T3Report.VGA, it < 3) } +
                List(10) { a(3.0, T3Report.HIGH, it < 9) } +
                List(10) { a(4.0, T3Report.HIGH, it < 5) }
        val cells = T3Report.cells(attempts)
        assertEquals(0.3, cells.first { it.path == T3Report.VGA && it.distanceM == 3.0 }.readRate, 1e-12)
        assertEquals(mapOf(T3Report.VGA to 1.0, T3Report.HIGH to 3.0), T3Report.reach(cells, minRate = 0.8))
    }
}
