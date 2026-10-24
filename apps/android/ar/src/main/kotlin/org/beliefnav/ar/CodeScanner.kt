package org.beliefnav.ar

import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import java.io.Closeable

/**
 * QR codes in camera images, with ML Kit's bundled barcode model: the start
 * screen reads a building's poster with it (D-0185). Blocking: call on a
 * worker thread, never the GL thread.
 */
class CodeScanner : Closeable {
    private val scanner =
        BarcodeScanning.getClient(BarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build())

    /** The text of every QR code in [nv21], turned upright by [rotationDeg]. */
    fun scan(
        nv21: Nv21,
        rotationDeg: Int,
    ): List<String> {
        val image = InputImage.fromByteArray(nv21.bytes, nv21.width, nv21.height, rotationDeg, InputImage.IMAGE_FORMAT_NV21)
        return Tasks.await(scanner.process(image)).mapNotNull { it.rawValue }
    }

    override fun close() = scanner.close()
}
