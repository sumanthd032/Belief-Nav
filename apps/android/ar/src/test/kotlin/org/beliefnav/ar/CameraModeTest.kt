package org.beliefnav.ar

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test

class CameraModeTest {
    private fun mode(
        cpu: Size,
        texture: Size,
        fps: IntRange = 30..30,
        facing: String = CameraMode.BACK,
    ) = CameraMode("0", facing, cpu, texture, fps.first, fps.last, "DO_NOT_USE", "DO_NOT_USE")

    private val vga = Size(640, 480)
    private val hd = Size(1280, 720)
    private val fhd = Size(1920, 1080)

    @Test
    fun picksTheLargestCpuImageAtTheTargetRate() {
        val modes =
            listOf(
                mode(vga, fhd),
                mode(hd, fhd),
                // Larger, but only at 60 fps.
                mode(fhd, fhd, fps = 60..60),
                // Larger, but the front camera.
                mode(fhd, fhd, facing = "FRONT"),
            )
        assertEquals(1, chooseMode(modes, ArConfig()))
    }

    @Test
    fun tiesGoToTheLargerTextureEitherWay() {
        val modes = listOf(mode(vga, hd), mode(vga, fhd), mode(hd, fhd))
        assertEquals(1, chooseMode(modes, ArConfig(preferLargestCpuImage = false)))
        assertEquals(2, chooseMode(modes, ArConfig()))
    }

    @Test
    fun noModeFits() {
        assertNull(chooseMode(listOf(mode(vga, fhd, fps = 60..60)), ArConfig()))
        assertNull(chooseMode(emptyList(), ArConfig()))
    }
}
