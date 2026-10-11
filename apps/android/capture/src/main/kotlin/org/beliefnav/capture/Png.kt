package org.beliefnav.capture

import java.io.ByteArrayOutputStream
import java.io.DataOutputStream
import java.util.zip.CRC32
import java.util.zip.DeflaterOutputStream

/**
 * A minimal PNG encoder for grayscale images: 16-bit for depth in
 * millimetres and 8-bit for confidence (docs/08 3). Android's Bitmap cannot
 * write 16-bit grayscale. Scanlines use filter type 0 (none).
 */
object Png {
    fun gray16(
        width: Int,
        height: Int,
        mm: ShortArray,
    ): ByteArray {
        require(mm.size == width * height) { "expected ${width * height} samples" }
        return encode(width, height, BITS_16) { y, row ->
            for (x in 0 until width) {
                val v = mm[y * width + x].toInt()
                // PNG samples are big-endian.
                row[2 * x] = (v shr BYTE_BITS).toByte()
                row[2 * x + 1] = v.toByte()
            }
        }
    }

    fun gray8(
        width: Int,
        height: Int,
        values: ByteArray,
    ): ByteArray {
        require(values.size == width * height) { "expected ${width * height} samples" }
        return encode(width, height, BITS_8) { y, row -> System.arraycopy(values, y * width, row, 0, width) }
    }

    private fun encode(
        width: Int,
        height: Int,
        bits: Int,
        fill: (Int, ByteArray) -> Unit,
    ): ByteArray {
        val rowBytes = width * bits / BYTE_BITS
        val raw = ByteArrayOutputStream(height * (rowBytes + 1))
        DeflaterOutputStream(raw).use { z ->
            val row = ByteArray(rowBytes)
            for (y in 0 until height) {
                z.write(FILTER_NONE)
                fill(y, row)
                z.write(row)
            }
        }
        val out = ByteArrayOutputStream()
        val data = DataOutputStream(out)
        data.write(SIGNATURE)
        val ihdr = ByteArrayOutputStream()
        DataOutputStream(ihdr).apply {
            writeInt(width)
            writeInt(height)
            writeByte(bits)
            writeByte(COLOR_GRAY)
            writeByte(0)
            writeByte(0)
            writeByte(0)
        }
        chunk(data, "IHDR", ihdr.toByteArray())
        chunk(data, "IDAT", raw.toByteArray())
        chunk(data, "IEND", ByteArray(0))
        return out.toByteArray()
    }

    private fun chunk(
        out: DataOutputStream,
        type: String,
        body: ByteArray,
    ) {
        val t = type.toByteArray(Charsets.US_ASCII)
        out.writeInt(body.size)
        out.write(t)
        out.write(body)
        val crc = CRC32()
        crc.update(t)
        crc.update(body)
        out.writeInt(crc.value.toInt())
    }

    private const val BITS_8 = 8
    private const val BITS_16 = 16
    private const val BYTE_BITS = 8
    private const val COLOR_GRAY = 0
    private const val FILTER_NONE = 0
    private val SIGNATURE = byteArrayOf(0x89.toByte(), 'P'.code.toByte(), 'N'.code.toByte(), 'G'.code.toByte(), 0x0D, 0x0A, 0x1A, 0x0A)
}
