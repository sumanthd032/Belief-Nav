package org.beliefnav.ar

import android.opengl.GLES30
import com.google.ar.core.Coordinates2d
import com.google.ar.core.Frame
import java.nio.ByteBuffer

/**
 * High-resolution capture from the camera texture (docs/06 6.2): the OES
 * texture is drawn into an RGBA framebuffer, read into a pixel buffer
 * without waiting for the GPU, and mapped one frame later, so the GL thread
 * never stalls. The framebuffer holds the image in CPU-image orientation
 * with its top row first in memory, matching the texture intrinsics.
 * GL thread only.
 */
class TextureReadback(
    private val buffers: Int,
) {
    class Result(
        val tNs: Long,
        val width: Int,
        val height: Int,
        val rgba: ByteArray,
        /** GL-thread time to draw and start the read, then to map and copy. */
        val readNs: Long,
        val mapNs: Long,
    )

    private class Pending(
        val tNs: Long,
        val buffer: Int,
        val readNs: Long,
    )

    private val oes = OesProgram()
    private var fbo = 0
    private var colorTexture = 0
    private val pbos = IntArray(buffers)
    private var next = 0
    private val pending = ArrayDeque<Pending>()
    var width = 0
        private set
    var height = 0
        private set

    // glReadPixels returns the row at NDC y = -1 first, so that edge carries image row 0.
    private val quad = floats(floatArrayOf(-1f, -1f, 1f, -1f, -1f, 1f, 1f, 1f))
    private val imageCorners = floats(floatArrayOf(0f, 0f, 1f, 0f, 0f, 1f, 1f, 1f))
    private val texCoords = floats(FloatArray(QUAD_FLOATS))
    private var mapped = false

    val created: Boolean get() = fbo != 0

    /** Allocates the framebuffer and pixel buffers for a [w] x [h] camera texture. */
    fun create(
        cameraTexture: Int,
        w: Int,
        h: Int,
    ) {
        width = w
        height = h
        oes.createFor(cameraTexture)
        val ids = IntArray(1)
        GLES30.glGenTextures(1, ids, 0)
        colorTexture = ids[0]
        GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, colorTexture)
        GLES30.glTexImage2D(GLES30.GL_TEXTURE_2D, 0, GLES30.GL_RGBA8, w, h, 0, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, null)
        GLES30.glGenFramebuffers(1, ids, 0)
        fbo = ids[0]
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, fbo)
        GLES30.glFramebufferTexture2D(GLES30.GL_FRAMEBUFFER, GLES30.GL_COLOR_ATTACHMENT0, GLES30.GL_TEXTURE_2D, colorTexture, 0)
        val status = GLES30.glCheckFramebufferStatus(GLES30.GL_FRAMEBUFFER)
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0)
        check(status == GLES30.GL_FRAMEBUFFER_COMPLETE) { "readback framebuffer incomplete: $status" }
        GLES30.glGenBuffers(buffers, pbos, 0)
        for (pbo in pbos) {
            GLES30.glBindBuffer(GLES30.GL_PIXEL_PACK_BUFFER, pbo)
            GLES30.glBufferData(GLES30.GL_PIXEL_PACK_BUFFER, w * h * RGBA, null, GLES30.GL_STREAM_READ)
        }
        GLES30.glBindBuffer(GLES30.GL_PIXEL_PACK_BUFFER, 0)
    }

    /** Starts reading this frame's camera image; false when every pixel buffer is still busy. */
    fun capture(frame: Frame): Boolean {
        if (pending.size >= buffers || frame.timestamp == 0L) return false
        if (!mapped) {
            frame.transformCoordinates2d(Coordinates2d.IMAGE_NORMALIZED, imageCorners, Coordinates2d.TEXTURE_NORMALIZED, texCoords)
            mapped = true
        }
        val start = System.nanoTime()
        val viewport = IntArray(VIEWPORT)
        GLES30.glGetIntegerv(GLES30.GL_VIEWPORT, viewport, 0)
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, fbo)
        GLES30.glViewport(0, 0, width, height)
        oes.draw(quad, texCoords)
        val pbo = pbos[next]
        next = (next + 1) % buffers
        GLES30.glBindBuffer(GLES30.GL_PIXEL_PACK_BUFFER, pbo)
        GLES30.glReadPixels(0, 0, width, height, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, 0)
        GLES30.glBindBuffer(GLES30.GL_PIXEL_PACK_BUFFER, 0)
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0)
        GLES30.glViewport(viewport[0], viewport[1], viewport[2], viewport[3])
        pending.addLast(Pending(frame.timestamp, pbo, System.nanoTime() - start))
        return true
    }

    /** Copies out the oldest read; call it before [capture] in each frame, so the read is a frame old. */
    fun collect(): Result? {
        val p = pending.removeFirstOrNull() ?: return null
        val start = System.nanoTime()
        val size = width * height * RGBA
        GLES30.glBindBuffer(GLES30.GL_PIXEL_PACK_BUFFER, p.buffer)
        val mappedBuffer = GLES30.glMapBufferRange(GLES30.GL_PIXEL_PACK_BUFFER, 0, size, GLES30.GL_MAP_READ_BIT) as ByteBuffer
        val out = ByteArray(size)
        mappedBuffer.get(out)
        GLES30.glUnmapBuffer(GLES30.GL_PIXEL_PACK_BUFFER)
        GLES30.glBindBuffer(GLES30.GL_PIXEL_PACK_BUFFER, 0)
        return Result(p.tNs, width, height, out, p.readNs, System.nanoTime() - start)
    }

    val busy: Int get() = pending.size

    private companion object {
        const val RGBA = 4
        const val VIEWPORT = 4
    }
}
