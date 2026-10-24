package org.beliefnav.ar

import android.graphics.Bitmap
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import java.io.Closeable

/** One line read: its text, ML Kit's confidence, and its box (left, top, right, bottom) in upright image pixels. */
data class ReadLine(
    val text: String,
    val confidence: Double,
    val box: List<Double>,
)

/** The lines read in one image and how long reading took. */
data class TextRead(
    val read: List<ReadLine>,
    val ms: Double,
) {
    val lines: List<String> get() = read.map { it.text }
}

/**
 * On-device text recognition with ML Kit's bundled Latin model (docs/06
 * 6.1: OCR runs on the frame worker). [rotationDeg] turns the unrotated
 * camera image upright (docs/06 6.1: images stay in sensor orientation).
 * Blocking: call on a worker thread, never the GL thread.
 */
class TextReader : Closeable {
    private val recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)

    fun read(
        nv21: Nv21,
        rotationDeg: Int,
    ): TextRead = run(InputImage.fromByteArray(nv21.bytes, nv21.width, nv21.height, rotationDeg, InputImage.IMAGE_FORMAT_NV21))

    fun read(
        bitmap: Bitmap,
        rotationDeg: Int,
    ): TextRead = run(InputImage.fromBitmap(bitmap, rotationDeg))

    private fun run(image: InputImage): TextRead {
        val start = System.nanoTime()
        val text = Tasks.await(recognizer.process(image))
        val lines =
            text.textBlocks.flatMap { b ->
                b.lines.map { l ->
                    val r = l.boundingBox
                    val box = r?.let { listOf(it.left, it.top, it.right, it.bottom).map(Int::toDouble) } ?: emptyList()
                    ReadLine(l.text, l.confidence.toDouble(), box)
                }
            }
        return TextRead(lines, (System.nanoTime() - start) / NS_PER_MS)
    }

    override fun close() = recognizer.close()

    private companion object {
        const val NS_PER_MS = 1e6
    }
}

/** Letters and digits only, upper case: "Lab 1" and "LAB-1" both read as LAB1. */
fun normalizedText(s: String): String = s.uppercase().filter { it.isLetterOrDigit() }

/** Whether [target] appears among the [lines] read, ignoring case, spaces and punctuation. */
fun textFound(
    lines: List<String>,
    target: String,
): Boolean {
    val t = normalizedText(target)
    return t.isNotEmpty() && lines.any { normalizedText(it).contains(t) }
}

/** Degrees that turn an unrotated back-camera image upright on a display turned by [displayDeg]. */
fun imageRotation(
    sensorOrientationDeg: Int,
    displayDeg: Int,
): Int = (sensorOrientationDeg - displayDeg + FULL_TURN) % FULL_TURN

private const val FULL_TURN = 360
