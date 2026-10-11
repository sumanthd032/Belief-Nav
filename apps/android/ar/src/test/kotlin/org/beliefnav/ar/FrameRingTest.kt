package org.beliefnav.ar

import org.beliefnav.frames.Se3
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test

class FrameRingTest {
    private val k = Intrinsics(500.0, 500.0, 320.0, 240.0, 640, 480)

    private fun rec(t: Long) = FrameRecord(t, Se3.IDENTITY, true, k, k)

    @Test
    fun findsAFrameByItsOwnTimestampUntilItLeaves() {
        val ring = FrameRing(capacity = 3)
        for (t in 1L..3L) ring.push(rec(t * 100))
        assertEquals(200L, ring.at(200)?.tNs)
        ring.push(rec(400))
        // 100 has left the ring; the newest three remain.
        assertNull(ring.at(100))
        assertEquals(200L, ring.at(200)?.tNs)
        assertEquals(400L, ring.latest()?.tNs)
        assertNull(ring.at(250))
    }

    @Test
    fun aRepeatedFrameIsKeptOnce() {
        val ring = FrameRing(capacity = 4)
        ring.push(rec(100))
        ring.push(rec(100))
        ring.push(rec(200))
        assertEquals(2, ring.size())
    }
}
