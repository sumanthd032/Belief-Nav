package org.beliefnav.ar

import kotlinx.serialization.Serializable
import kotlin.math.ceil
import kotlin.math.sqrt

/**
 * A copy of a YUV_420_888 image's planes, taken on the GL thread so the
 * ARCore image closes at once (docs/06 6.1). Strides are kept as given.
 * [tNs] is the ARCore frame timestamp the image was acquired from: the CPU
 * image's own timestamp uses another time base (T2 on the A56), so pairing
 * with a pose always goes through [tNs].
 */
class YuvPlanes(
    val width: Int,
    val height: Int,
    val tNs: Long,
    val imageTsNs: Long,
    val y: ByteArray,
    val yRowStride: Int,
    val u: ByteArray,
    val v: ByteArray,
    val uvRowStride: Int,
    val uvPixelStride: Int,
)

/** An NV21 image: the Y plane, then interleaved V and U at half resolution. */
class Nv21(
    val width: Int,
    val height: Int,
    val bytes: ByteArray,
)

/** Integer downscale factor that brings [longSide] to at most [target]. */
fun scaleFactor(
    longSide: Int,
    target: Int,
): Int = ceil(longSide.toDouble() / target).toInt().coerceAtLeast(1)

/**
 * NV21 at 1/[k] of the size, each output sample the mean of a k x k block
 * (luma and chroma alike), so the image does not alias. Output sides are
 * rounded down to even numbers, as NV21 needs.
 */
fun YuvPlanes.toNv21(k: Int): Nv21 {
    val ow = (width / k) and 1.inv()
    val oh = (height / k) and 1.inv()
    val out = ByteArray(ow * oh * 3 / 2)
    val area = k * k
    // Rows are read in memory order and summed per output column, which is
    // several times faster on the phone than walking each k x k block.
    val acc = IntArray(ow)
    for (oy in 0 until oh) {
        acc.fill(0)
        for (dy in 0 until k) {
            var i = (oy * k + dy) * yRowStride
            for (ox in 0 until ow) {
                var sum = 0
                for (dx in 0 until k) sum += y[i++].toInt() and BYTE
                acc[ox] += sum
            }
        }
        val base = oy * ow
        for (ox in 0 until ow) out[base + ox] = (acc[ox] / area).toByte()
    }
    val cw = ow / 2
    val accU = IntArray(cw)
    val accV = IntArray(cw)
    var o = ow * oh
    for (cy in 0 until oh / 2) {
        accU.fill(0)
        accV.fill(0)
        for (dy in 0 until k) {
            var i = (cy * k + dy) * uvRowStride
            for (cx in 0 until cw) {
                var su = 0
                var sv = 0
                for (dx in 0 until k) {
                    su += u[i].toInt() and BYTE
                    sv += v[i].toInt() and BYTE
                    i += uvPixelStride
                }
                accU[cx] += su
                accV[cx] += sv
            }
        }
        for (cx in 0 until cw) {
            out[o++] = (accV[cx] / area).toByte()
            out[o++] = (accU[cx] / area).toByte()
        }
    }
    return Nv21(ow, oh, out)
}

/** Mean luma over a [tw] x [th] grid of blocks of the Y plane. */
fun YuvPlanes.lumaThumb(
    tw: Int,
    th: Int,
): DoubleArray = thumb(width, height, tw, th) { x, yy -> (y[yy * yRowStride + x].toInt() and BYTE).toDouble() }

/** Mean luma over a [tw] x [th] grid of blocks of an RGBA image whose first row is the image top. */
fun rgbaLumaThumb(
    rgba: ByteArray,
    width: Int,
    height: Int,
    tw: Int,
    th: Int,
): DoubleArray =
    thumb(width, height, tw, th) { x, y ->
        val i = (y * width + x) * RGBA
        LUMA_R * (rgba[i].toInt() and BYTE) + LUMA_G * (rgba[i + 1].toInt() and BYTE) + LUMA_B * (rgba[i + 2].toInt() and BYTE)
    }

private inline fun thumb(
    width: Int,
    height: Int,
    tw: Int,
    th: Int,
    value: (Int, Int) -> Double,
): DoubleArray {
    val bw = width / tw
    val bh = height / th
    val out = DoubleArray(tw * th)
    for (ty in 0 until th) {
        for (tx in 0 until tw) {
            var s = 0.0
            for (y in ty * bh until (ty + 1) * bh) {
                for (x in tx * bw until (tx + 1) * bw) s += value(x, y)
            }
            out[ty * tw + tx] = s / (bw * bh)
        }
    }
    return out
}

/** How the second thumbnail must be flipped to match the first, and how well it then matches. */
@Serializable
data class Orientation(
    val flip: String,
    val correlation: Double,
)

/** Tries no flip, a left-right flip, an up-down flip and both; returns the best by correlation. */
fun bestOrientation(
    a: DoubleArray,
    b: DoubleArray,
    tw: Int,
    th: Int,
): Orientation =
    listOf("none" to (false to false), "x" to (true to false), "y" to (false to true), "xy" to (true to true))
        .map { (name, f) ->
            val flipped = DoubleArray(b.size) { i -> b[index(i % tw, i / tw, tw, th, f.first, f.second)] }
            Orientation(name, correlation(a, flipped))
        }.maxBy { it.correlation }

private fun index(
    x: Int,
    y: Int,
    tw: Int,
    th: Int,
    fx: Boolean,
    fy: Boolean,
): Int = (if (fy) th - 1 - y else y) * tw + (if (fx) tw - 1 - x else x)

/** Pearson correlation; 0 when either side is constant. */
fun correlation(
    a: DoubleArray,
    b: DoubleArray,
): Double {
    val ma = a.average()
    val mb = b.average()
    var sab = 0.0
    var saa = 0.0
    var sbb = 0.0
    for (i in a.indices) {
        val da = a[i] - ma
        val db = b[i] - mb
        sab += da * db
        saa += da * da
        sbb += db * db
    }
    return if (saa == 0.0 || sbb == 0.0) 0.0 else sab / sqrt(saa * sbb)
}

private const val BYTE = 0xFF
private const val RGBA = 4

// Rec. 601 luma weights, the ones JPEG uses.
private const val LUMA_R = 0.299
private const val LUMA_G = 0.587
private const val LUMA_B = 0.114
