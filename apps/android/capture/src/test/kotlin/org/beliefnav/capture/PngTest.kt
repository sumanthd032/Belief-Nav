package org.beliefnav.capture

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test
import java.awt.image.BufferedImage
import javax.imageio.ImageIO

class PngTest {
    @Test
    fun sixteenBitDepthReadsBackExactly() {
        val w = 5
        val h = 3
        // Millimetres up to 65 m, including values above 32767 (unsigned).
        val mm = ShortArray(w * h) { i -> (i * 4_321).toShort() }
        val img = ImageIO.read(Png.gray16(w, h, mm).inputStream())
        assertEquals(BufferedImage.TYPE_USHORT_GRAY, img.type)
        for (i in mm.indices) assertEquals(mm[i].toInt() and 0xFFFF, img.raster.getSample(i % w, i / w, 0))
    }

    @Test
    fun eightBitConfidenceReadsBackExactly() {
        val w = 4
        val h = 2
        val v = ByteArray(w * h) { i -> (i * 37).toByte() }
        val img = ImageIO.read(Png.gray8(w, h, v).inputStream())
        assertEquals(BufferedImage.TYPE_BYTE_GRAY, img.type)
        for (i in v.indices) assertEquals(v[i].toInt() and 0xFF, img.raster.getSample(i % w, i / w, 0))
    }
}
