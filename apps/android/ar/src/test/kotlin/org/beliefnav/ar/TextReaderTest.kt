package org.beliefnav.ar

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class TextReaderTest {
    @Test
    fun aTargetIsFoundWhateverItsSpacingAndCase() {
        assertTrue(textFound(listOf("Dept. of ISE", "Lab-1"), "LAB 1"))
        assertTrue(textFound(listOf("Room 503 Seminar"), "503"))
        assertFalse(textFound(listOf("Room 403"), "503"))
        assertFalse(textFound(listOf("anything"), "  "))
    }

    @Test
    fun portraitBackCameraNeedsAQuarterTurn() {
        assertEquals(90, imageRotation(90, 0))
        assertEquals(0, imageRotation(90, 90))
        assertEquals(180, imageRotation(90, 270))
    }
}
