package org.beliefnav.ar

import android.opengl.GLES11Ext
import android.opengl.GLES30
import com.google.ar.core.Coordinates2d
import com.google.ar.core.Frame
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer

/**
 * Draws the ARCore camera texture (GL_TEXTURE_EXTERNAL_OES) over the whole
 * view. The texture is also the source of the high-resolution readback
 * (docs/06 6.2), so the app owns it (D-0066). Call everything on the GL thread.
 */
class CameraBackground {
    private val oes = OesProgram()
    val textureId: Int get() = oes.textureId
    private val quad = floats(floatArrayOf(-1f, -1f, 1f, -1f, -1f, 1f, 1f, 1f))
    private val texCoords = floats(FloatArray(QUAD_FLOATS))

    fun create() = oes.create()

    fun draw(frame: Frame) {
        if (frame.hasDisplayGeometryChanged()) {
            quad.rewind()
            texCoords.rewind()
            frame.transformCoordinates2d(
                Coordinates2d.OPENGL_NORMALIZED_DEVICE_COORDINATES,
                quad,
                Coordinates2d.TEXTURE_NORMALIZED,
                texCoords,
            )
        }
        // No camera image yet.
        if (frame.timestamp == 0L) return
        oes.draw(quad, texCoords)
    }
}

/**
 * Draws the external camera texture onto a quad: the program, the texture
 * it samples, and the draw call. GL thread only.
 */
internal class OesProgram {
    var textureId = 0
        private set
    private var program = 0
    private var aPosition = 0
    private var aTexCoord = 0
    private var uTexture = 0

    fun create() {
        val ids = IntArray(1)
        GLES30.glGenTextures(1, ids, 0)
        textureId = ids[0]
        GLES30.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, textureId)
        GLES30.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES30.GL_TEXTURE_WRAP_S, GLES30.GL_CLAMP_TO_EDGE)
        GLES30.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES30.GL_TEXTURE_WRAP_T, GLES30.GL_CLAMP_TO_EDGE)
        GLES30.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES30.GL_TEXTURE_MIN_FILTER, GLES30.GL_LINEAR)
        GLES30.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES30.GL_TEXTURE_MAG_FILTER, GLES30.GL_LINEAR)
        linkShaders()
    }

    /** Links the program for a texture made elsewhere (the readback samples the background's texture). */
    fun createFor(texture: Int) {
        textureId = texture
        linkShaders()
    }

    private fun linkShaders() {
        program = linkProgram(VERTEX_SHADER, FRAGMENT_SHADER)
        aPosition = GLES30.glGetAttribLocation(program, "a_Position")
        aTexCoord = GLES30.glGetAttribLocation(program, "a_TexCoord")
        uTexture = GLES30.glGetUniformLocation(program, "u_Texture")
    }

    fun draw(
        quad: FloatBuffer,
        texCoords: FloatBuffer,
    ) {
        quad.rewind()
        texCoords.rewind()
        GLES30.glDisable(GLES30.GL_DEPTH_TEST)
        GLES30.glDepthMask(false)
        GLES30.glUseProgram(program)
        GLES30.glActiveTexture(GLES30.GL_TEXTURE0)
        GLES30.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, textureId)
        GLES30.glUniform1i(uTexture, 0)
        GLES30.glVertexAttribPointer(aPosition, 2, GLES30.GL_FLOAT, false, 0, quad)
        GLES30.glVertexAttribPointer(aTexCoord, 2, GLES30.GL_FLOAT, false, 0, texCoords)
        GLES30.glEnableVertexAttribArray(aPosition)
        GLES30.glEnableVertexAttribArray(aTexCoord)
        GLES30.glDrawArrays(GLES30.GL_TRIANGLE_STRIP, 0, QUAD_VERTICES)
        GLES30.glDisableVertexAttribArray(aPosition)
        GLES30.glDisableVertexAttribArray(aTexCoord)
        GLES30.glDepthMask(true)
        GLES30.glEnable(GLES30.GL_DEPTH_TEST)
    }

    private companion object {
        const val VERTEX_SHADER = """#version 300 es
in vec2 a_Position;
in vec2 a_TexCoord;
out vec2 v_TexCoord;
void main() {
    gl_Position = vec4(a_Position, 0.0, 1.0);
    v_TexCoord = a_TexCoord;
}
"""

        const val FRAGMENT_SHADER = """#version 300 es
#extension GL_OES_EGL_image_external_essl3 : require
precision mediump float;
uniform samplerExternalOES u_Texture;
in vec2 v_TexCoord;
out vec4 o_Color;
void main() {
    o_Color = texture(u_Texture, v_TexCoord);
}
"""
    }
}

internal const val QUAD_VERTICES = 4
internal const val QUAD_FLOATS = 2 * QUAD_VERTICES

internal fun floats(values: FloatArray): FloatBuffer =
    ByteBuffer
        .allocateDirect(values.size * Float.SIZE_BYTES)
        .order(ByteOrder.nativeOrder())
        .asFloatBuffer()
        .put(values)
        .also { it.rewind() }

/** Compiles and links a GLSL program, failing loudly with the driver's log. */
internal fun linkProgram(
    vertex: String,
    fragment: String,
): Int {
    val program = GLES30.glCreateProgram()
    GLES30.glAttachShader(program, compileShader(GLES30.GL_VERTEX_SHADER, vertex))
    GLES30.glAttachShader(program, compileShader(GLES30.GL_FRAGMENT_SHADER, fragment))
    GLES30.glLinkProgram(program)
    val ok = IntArray(1)
    GLES30.glGetProgramiv(program, GLES30.GL_LINK_STATUS, ok, 0)
    check(ok[0] != 0) { "GL link failed: ${GLES30.glGetProgramInfoLog(program)}" }
    return program
}

private fun compileShader(
    type: Int,
    source: String,
): Int {
    val shader = GLES30.glCreateShader(type)
    GLES30.glShaderSource(shader, source)
    GLES30.glCompileShader(shader)
    val ok = IntArray(1)
    GLES30.glGetShaderiv(shader, GLES30.GL_COMPILE_STATUS, ok, 0)
    check(ok[0] != 0) { "GL compile failed: ${GLES30.glGetShaderInfoLog(shader)}" }
    return shader
}
