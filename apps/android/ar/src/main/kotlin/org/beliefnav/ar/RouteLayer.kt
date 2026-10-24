package org.beliefnav.ar

import android.opengl.GLES30
import android.opengl.Matrix
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import java.nio.FloatBuffer

/**
 * Draws a [RouteScene] over the camera image (docs/06 §6.4, D-0182): the
 * ribbon or the chevrons as one strip whose shader adds the edge, the arrows
 * every [RouteStyle.arrowSpacingM] and the distance fade, then the turn arrow
 * on its outline. The real world gives no depth, so the layer blends without
 * a depth test. GL thread only; meshes are rebuilt when the scene changes.
 */
internal class RouteLayer(
    private val style: RouteStyle,
) {
    private var program = 0
    private var aPosition = 0
    private var aPath = 0
    private var uMvp = 0
    private var uModel = 0
    private var uCamera = 0
    private var uFill = 0
    private var uEdge = 0
    private var uOpacity = 0
    private var uMode = 0
    private var uSpacing = 0
    private var uHalfWidth = 0
    private var uFade = 0
    private var uBands = 0

    private var built: RouteScene? = null
    private var strip: FloatBuffer? = null
    private var stripVertices = 0
    private var outline: FloatBuffer? = null
    private var arrow: FloatBuffer? = null
    private var arrowVertices = 0

    private val model = FloatArray(MAT4)
    private val viewModel = FloatArray(MAT4)
    private val mvp = FloatArray(MAT4)

    fun create() {
        program = linkProgram(VERTEX_SHADER, FRAGMENT_SHADER)
        aPosition = GLES30.glGetAttribLocation(program, "a_Position")
        aPath = GLES30.glGetAttribLocation(program, "a_Path")
        uMvp = GLES30.glGetUniformLocation(program, "u_Mvp")
        uModel = GLES30.glGetUniformLocation(program, "u_Model")
        uCamera = GLES30.glGetUniformLocation(program, "u_Camera")
        uFill = GLES30.glGetUniformLocation(program, "u_Fill")
        uEdge = GLES30.glGetUniformLocation(program, "u_Edge")
        uOpacity = GLES30.glGetUniformLocation(program, "u_Opacity")
        uMode = GLES30.glGetUniformLocation(program, "u_Mode")
        uSpacing = GLES30.glGetUniformLocation(program, "u_Spacing")
        uHalfWidth = GLES30.glGetUniformLocation(program, "u_HalfWidth")
        uFade = GLES30.glGetUniformLocation(program, "u_Fade")
        uBands = GLES30.glGetUniformLocation(program, "u_Bands")
        built = null
    }

    /** [view] and [projection] are ARCore's column-major matrices; [cameraA] the camera position in A. */
    fun draw(
        scene: RouteScene,
        view: FloatArray,
        projection: FloatArray,
        cameraA: Vec3,
    ) {
        if (scene !== built) build(scene)
        columnMajor(scene.arFromScene, model)
        Matrix.multiplyMM(viewModel, 0, view, 0, model, 0)
        Matrix.multiplyMM(mvp, 0, projection, 0, viewModel, 0)

        GLES30.glDisable(GLES30.GL_DEPTH_TEST)
        GLES30.glDepthMask(false)
        GLES30.glEnable(GLES30.GL_BLEND)
        GLES30.glBlendFunc(GLES30.GL_SRC_ALPHA, GLES30.GL_ONE_MINUS_SRC_ALPHA)
        GLES30.glUseProgram(program)
        GLES30.glUniformMatrix4fv(uMvp, 1, false, mvp, 0)
        GLES30.glUniformMatrix4fv(uModel, 1, false, model, 0)
        GLES30.glUniform3f(uCamera, cameraA.x.toFloat(), cameraA.y.toFloat(), cameraA.z.toFloat())
        GLES30.glUniform1f(uOpacity, scene.opacity.toFloat())
        GLES30.glUniform1f(uSpacing, style.arrowSpacingM.toFloat())
        GLES30.glUniform1f(uHalfWidth, (scene.widthM / 2).toFloat())
        GLES30.glUniform2f(uFade, style.fadeStartM.toFloat(), style.fadeEndM.toFloat())
        GLES30.glUniform2f(uBands, style.arrowShare.toFloat(), (1.0 - style.edgeShare).toFloat())
        color(uFill, scene.fill)
        color(uEdge, scene.edge)
        GLES30.glEnableVertexAttribArray(aPosition)
        GLES30.glEnableVertexAttribArray(aPath)

        strip?.let {
            GLES30.glUniform1i(uMode, if (scene.kind == PathKind.RIBBON) MODE_RIBBON else MODE_CHEVRONS)
            submit(it, GLES30.GL_TRIANGLE_STRIP, stripVertices)
        }
        // The outline in the edge colour, then the arrow in the fill colour on top of it.
        outline?.let {
            GLES30.glUniform1i(uMode, MODE_SOLID)
            color(uFill, scene.edge)
            submit(it, GLES30.GL_TRIANGLES, arrowVertices)
            color(uFill, scene.fill)
        }
        arrow?.let { submit(it, GLES30.GL_TRIANGLES, arrowVertices) }

        GLES30.glDisableVertexAttribArray(aPosition)
        GLES30.glDisableVertexAttribArray(aPath)
        GLES30.glDisable(GLES30.GL_BLEND)
        GLES30.glDepthMask(true)
        GLES30.glEnable(GLES30.GL_DEPTH_TEST)
    }

    private fun build(scene: RouteScene) {
        val ribbon = RouteMesh.ribbon(scene.path, scene.widthM)
        strip = if (ribbon.isEmpty()) null else floats(ribbon)
        stripVertices = ribbon.size / RouteMesh.FLOATS_PER_VERTEX
        val t = scene.turn
        if (t == null) {
            outline = null
            arrow = null
            arrowVertices = 0
        } else {
            val fill = RouteMesh.arrow(t)
            outline = floats(RouteMesh.arrow(t, OUTLINE_SCALE))
            arrow = floats(fill)
            arrowVertices = fill.size / RouteMesh.FLOATS_PER_VERTEX
        }
        built = scene
    }

    private fun submit(
        b: FloatBuffer,
        mode: Int,
        vertices: Int,
    ) {
        val stride = RouteMesh.FLOATS_PER_VERTEX * Float.SIZE_BYTES
        b.position(0)
        GLES30.glVertexAttribPointer(aPosition, POSITION_FLOATS, GLES30.GL_FLOAT, false, stride, b)
        b.position(POSITION_FLOATS)
        GLES30.glVertexAttribPointer(aPath, PATH_FLOATS, GLES30.GL_FLOAT, false, stride, b)
        b.position(0)
        GLES30.glDrawArrays(mode, 0, vertices)
    }

    private fun color(
        location: Int,
        argb: Int,
    ) {
        GLES30.glUniform4f(
            location,
            (argb shr RED and BYTE) / CHANNEL,
            (argb shr GREEN and BYTE) / CHANNEL,
            (argb and BYTE) / CHANNEL,
            (argb ushr ALPHA and BYTE) / CHANNEL,
        )
    }

    private companion object {
        const val MAT4 = 16
        const val POSITION_FLOATS = 3
        const val PATH_FLOATS = 2
        const val MODE_RIBBON = 0
        const val MODE_CHEVRONS = 1
        const val MODE_SOLID = 2
        const val OUTLINE_SCALE = 1.15
        const val ALPHA = 24
        const val RED = 16
        const val GREEN = 8
        const val BYTE = 0xFF
        const val CHANNEL = 255f

        const val VERTEX_SHADER = """#version 300 es
uniform mat4 u_Mvp;
uniform mat4 u_Model;
uniform vec3 u_Camera;
in vec3 a_Position;
in vec2 a_Path;
out float v_Along;
out float v_Across;
out float v_Dist;
void main() {
    vec4 world = u_Model * vec4(a_Position, 1.0);
    v_Dist = length(world.xz - u_Camera.xz);
    v_Along = a_Path.x;
    v_Across = a_Path.y;
    gl_Position = u_Mvp * vec4(a_Position, 1.0);
}
"""

        // Arrows are chevrons whose tip leads on the centre line: points on
        // one chevron share along + |across| * half width.
        const val FRAGMENT_SHADER = """#version 300 es
precision mediump float;
uniform vec4 u_Fill;
uniform vec4 u_Edge;
uniform float u_Opacity;
uniform int u_Mode;
uniform float u_Spacing;
uniform float u_HalfWidth;
uniform vec2 u_Fade;
// x: the arrow stripe's share of a period; y: where the edge starts across the half width.
uniform vec2 u_Bands;
in float v_Along;
in float v_Across;
in float v_Dist;
out vec4 o_Color;
void main() {
    if (u_Mode == 2) {
        o_Color = vec4(u_Fill.rgb, u_Fill.a * u_Opacity);
        return;
    }
    float side = abs(v_Across);
    float phase = fract((v_Along + side * u_HalfWidth) / u_Spacing);
    float chevron = step(phase, u_Bands.x);
    vec4 c;
    if (u_Mode == 0) {
        c = mix(u_Fill, u_Edge, max(step(u_Bands.y, side), chevron));
    } else {
        if (chevron < 0.5) discard;
        c = u_Edge;
    }
    float fade = 1.0 - smoothstep(u_Fade.x, u_Fade.y, v_Dist);
    o_Color = vec4(c.rgb, c.a * u_Opacity * fade);
}
"""
    }
}

/** [t] as a column-major 4x4 matrix for GL. */
internal fun columnMajor(
    t: Se3,
    out: FloatArray,
) {
    val r = t.rotation
    for (col in 0..2) {
        for (row in 0..2) out[col * 4 + row] = r[row, col].toFloat()
        out[col * 4 + 3] = 0f
    }
    out[12] = t.translation.x.toFloat()
    out[13] = t.translation.y.toFloat()
    out[14] = t.translation.z.toFloat()
    out[15] = 1f
}
