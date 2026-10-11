package org.beliefnav.ar

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class SpreadTest {
    @Test
    fun medianSlowEndAndMaximumByNearestRank() {
        val s = Spread.of((1..20).map { it.toDouble() })
        assertEquals(20, s.n)
        assertEquals(10.0, s.p50)
        assertEquals(19.0, s.p95)
        assertEquals(20.0, s.max)
    }

    @Test
    fun emptyIsAllZero() {
        assertEquals(Spread(0, 0.0, 0.0, 0.0), Spread.of(emptyList()))
    }
}
