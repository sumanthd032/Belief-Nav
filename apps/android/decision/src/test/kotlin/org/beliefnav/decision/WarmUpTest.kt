package org.beliefnav.decision

import org.beliefnav.map.BundleLoader
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File

class WarmUpTest {
    @Test
    fun `the warm-up session runs the engine through answers, poses and a read`() {
        val map = BundleLoader.load(File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst"))
        assertTrue(warmUpEngine(map) > 0)
    }
}
