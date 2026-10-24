package org.beliefnav.app

import org.beliefnav.app.live.parseLocationCode
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test

class LocationCodeTest {
    @Test
    fun `codes read the same typed, spaced, dashed or from a poster link`() {
        assertEquals("PJBMSC", parseLocationCode("PJBMSC"))
        assertEquals("PJBMSC", parseLocationCode(" pj-bmsc "))
        assertEquals("PJBMSC", parseLocationCode("PJ BMSC"))
        assertEquals("PJBMSC", parseLocationCode("beliefnav://code/PJBMSC"))
        assertEquals("PJBMSC", parseLocationCode("BELIEFNAV://CODE/pjbmsc"))
        assertNull(parseLocationCode("abc"))
        assertNull(parseLocationCode("https://example.com/PJBMSC"))
        assertNull(parseLocationCode("TOOLONGCODE1234"))
    }
}
