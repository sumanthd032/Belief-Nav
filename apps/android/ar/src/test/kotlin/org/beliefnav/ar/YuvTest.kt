package org.beliefnav.ar

import org.junit.jupiter.api.Assertions.assertArrayEquals
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class YuvTest {
    /** A 12 x 6 image with padded rows and interleaved chroma (pixel stride 2), as many phones deliver. */
    private fun planes(): YuvPlanes {
        val w = 12
        val h = 6
        val yStride = 16
        val uvStride = 16
        val y = ByteArray(yStride * h) { i -> if (i % yStride < w) (i % yStride * 10 + i / yStride).toByte() else 0 }
        val u = ByteArray(uvStride * h / 2)
        val v = ByteArray(uvStride * h / 2)
        for (cy in 0 until h / 2) {
            for (cx in 0 until w / 2) {
                u[cy * uvStride + cx * 2] = (100 + cx).toByte()
                v[cy * uvStride + cx * 2] = (50 + cy).toByte()
            }
        }
        return YuvPlanes(w, h, 1, 1, y, yStride, u, v, uvStride, 2)
    }

    @Test
    fun scaleOneCopiesThePlanesIntoNv21() {
        val n = planes().toNv21(1)
        assertEquals(12, n.width)
        assertEquals(6, n.height)
        assertEquals(12 * 6 * 3 / 2, n.bytes.size)
        // Row 2, column 3 of the luma plane.
        assertEquals(32, n.bytes[2 * 12 + 3].toInt())
        // First chroma pair is V then U.
        assertEquals(50, n.bytes[72].toInt())
        assertEquals(100, n.bytes[73].toInt())
    }

    @Test
    fun scaleThreeAveragesBlocks() {
        val n = planes().toNv21(3)
        assertEquals(4, n.width)
        assertEquals(2, n.height)
        // Block of columns 0 to 2, rows 0 to 2: values 10 x + y, mean 10 + 1.
        assertEquals(11, n.bytes[0].toInt())
        // Chroma block of chroma columns 0 to 2: U mean 101, V mean 51.
        assertEquals(51, n.bytes[8].toInt())
        assertEquals(101, n.bytes[9].toInt())
    }

    @Test
    fun scaleFactorReachesTheTarget() {
        assertEquals(3, scaleFactor(1920, 640))
        assertEquals(2, scaleFactor(1280, 640))
        assertEquals(1, scaleFactor(640, 640))
        assertEquals(2, scaleFactor(1920, 1600))
    }

    @Test
    fun intrinsicsFollowTheDownscale() {
        val k = Intrinsics(1500.0, 1500.0, 959.5, 539.5, 1920, 1080).scaled(1.0 / 3, 640, 360)
        assertEquals(500.0, k.fx, 1e-12)
        // The image centre stays the image centre.
        assertEquals(319.5, k.cx, 1e-12)
        assertEquals(179.5, k.cy, 1e-12)
    }

    @Test
    fun orientationCheckFindsTheFlip() {
        val tw = 4
        val th = 3
        val a = DoubleArray(tw * th) { i -> (i * 7 % 11).toDouble() }
        val flippedY = DoubleArray(tw * th) { i -> a[(th - 1 - i / tw) * tw + i % tw] }
        val o = bestOrientation(a, flippedY, tw, th)
        assertEquals("y", o.flip)
        assertEquals(1.0, o.correlation, 1e-12)
        assertEquals("none", bestOrientation(a, a, tw, th).flip)
    }

    @Test
    fun rgbaThumbReadsRowsFromTheTop() {
        // 2 x 2 RGBA: top row white, bottom row black.
        val rgba = ByteArray(16)
        for (i in 0 until 8) rgba[i] = 0xFF.toByte()
        val t = rgbaLumaThumb(rgba, 2, 2, 1, 2)
        assertArrayEquals(doubleArrayOf(255.0, 0.0), t, 1e-9)
    }
}
