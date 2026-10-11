package org.beliefnav.ar

import android.graphics.Bitmap
import android.graphics.ImageFormat
import android.graphics.Rect
import android.graphics.YuvImage
import android.media.Image
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import kotlin.math.max
import kotlin.math.roundToInt

/** JPEG encoding for both capture paths; runs on the frame worker, never the GL thread. */
object Jpeg {
    fun fromNv21(
        n: Nv21,
        quality: Int,
    ): ByteArray {
        val out = ByteArrayOutputStream()
        YuvImage(n.bytes, ImageFormat.NV21, n.width, n.height, null).compressToJpeg(Rect(0, 0, n.width, n.height), quality, out)
        return out.toByteArray()
    }

    /** An RGBA readback scaled so its long side is at most [longSide]; returns the JPEG and the scale used. */
    fun fromRgba(
        rgba: ByteArray,
        width: Int,
        height: Int,
        longSide: Int,
        quality: Int,
    ): Pair<ByteArray, Double> {
        val full = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        full.copyPixelsFromBuffer(ByteBuffer.wrap(rgba))
        val s = minOf(1.0, longSide.toDouble() / max(width, height))
        val scaled = if (s < 1.0) Bitmap.createScaledBitmap(full, (width * s).roundToInt(), (height * s).roundToInt(), true) else full
        val out = ByteArrayOutputStream()
        scaled.compress(Bitmap.CompressFormat.JPEG, quality, out)
        if (scaled !== full) scaled.recycle()
        full.recycle()
        return out.toByteArray() to s
    }
}

/**
 * Copies the planes of an ARCore CPU image (YUV_420_888) acquired from the
 * frame with timestamp [frameNs]; the caller closes the image right after.
 */
fun Image.copyPlanes(frameNs: Long): YuvPlanes {
    val (yp, up, vp) = planes
    return YuvPlanes(
        width,
        height,
        frameNs,
        timestamp,
        yp.buffer.copy(),
        yp.rowStride,
        up.buffer.copy(),
        vp.buffer.copy(),
        up.rowStride,
        up.pixelStride,
    )
}

private fun ByteBuffer.copy(): ByteArray = duplicate().let { b -> ByteArray(b.remaining()).also { b.get(it) } }
