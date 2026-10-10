package org.beliefnav.frames

import org.beliefnav.frames.GoldenFramesTest.Companion.assertAngle
import org.beliefnav.frames.GoldenFramesTest.Companion.assertSe3
import org.beliefnav.frames.GoldenFramesTest.Companion.assertVec3
import org.junit.jupiter.api.Assertions.assertArrayEquals
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import kotlin.math.PI
import kotlin.random.Random

/** Round trips and invariants on seeded random inputs. */
class FramePropertiesTest {
    private val rnd = Random(20261011)
    private val tol = 1e-9

    private fun angle() = rnd.nextDouble(-PI, PI)

    private fun rotation(): Mat3 = rotationFromQuaternion(Quaternion(gauss(), gauss(), gauss(), gauss()))

    // Sum of uniforms: roughly normal, good enough for direction sampling.
    private fun gauss() = (0 until 6).sumOf { rnd.nextDouble(-1.0, 1.0) }

    private fun transform() = Se3(rotation(), Vec3(rnd.nextDouble(-50.0, 50.0), rnd.nextDouble(-5.0, 5.0), rnd.nextDouble(-50.0, 50.0)))

    @Test
    fun `inverse round trip`() {
        repeat(REPEATS) {
            val t = transform()
            assertSe3(Se3.IDENTITY, t * t.inverse(), tol)
            assertSe3(t, t.inverse().inverse(), tol)
        }
    }

    @Test
    fun `quaternion round trip`() {
        repeat(REPEATS) {
            val r = rotation()
            val q = quaternionFromRotation(r)
            assertTrue(q.w >= 0.0)
            GoldenFramesTest.assertMat3(r, rotationFromQuaternion(q), tol)
        }
    }

    @Test
    fun `flip is its own inverse`() {
        assertSe3(Se3.IDENTITY, F4 * F4, 0.0)
        repeat(REPEATS) {
            val t = transform()
            assertSe3(t, cvFromGl(glFromCv(t)), 0.0)
        }
    }

    @Test
    fun `four-dof transforms preserve gravity`() {
        repeat(REPEATS) {
            val x = Pose4(rnd.nextDouble(-50.0, 50.0), rnd.nextDouble(-5.0, 5.0), rnd.nextDouble(-50.0, 50.0), angle())
            val t = x.toSe3()
            assertVec3(GRAVITY_DIR, t.rotation * GRAVITY_DIR, 1e-12)
            assertTrue(tilt(t.rotation) < 1e-12)
            val back = Pose4.fromSe3(t)
            assertVec3(x.translation, back.translation, tol)
            assertAngle(x.yaw, back.yaw, tol)
        }
    }

    @Test
    fun `yaw adds under a left yaw`() {
        repeat(REPEATS) {
            val r = rotation()
            if (yawConditioning(r) < 1e-3) return@repeat
            val a = angle()
            assertAngle(a + yawOf(r), yawOf(rotY(a) * r), tol)
        }
    }

    @Test
    fun `alignment recovers a four-dof truth`() {
        repeat(REPEATS) {
            val mapFromAr = Pose4(rnd.nextDouble(-50.0, 50.0), rnd.nextDouble(-5.0, 5.0), rnd.nextDouble(-50.0, 50.0), angle()).toSe3()
            val arFromCamGl = transform()
            val camCvFromMap = compose(mapFromAr, arFromCamGl, F4).inverse()
            val got = alignmentFromFix(camCvFromMap, arFromCamGl)
            assertSe3(mapFromAr, got, 1e-8)
            assertTrue(tilt(got.rotation) < 1e-7)
        }
    }

    @Test
    fun `wrap angle range`() {
        repeat(REPEATS) {
            val w = wrapAngle(rnd.nextDouble(-1e6, 1e6))
            assertTrue(w >= -PI && w < PI)
        }
        assertEquals(-PI, wrapAngle(PI))
    }

    @Test
    fun `row-major round trip and validation`() {
        val t = Pose4(1.0, 2.0, 3.0, 0.5).toSe3()
        val flat = t.toRowMajor()
        assertEquals(1.0, flat[3])
        assertEquals(2.0, flat[7])
        assertEquals(3.0, flat[11])
        assertArrayEquals(flat, Se3.fromRowMajor(flat).toRowMajor())
        val bad = flat.copyOf().also { it[12] = 0.5 }
        assertThrows(IllegalArgumentException::class.java) { Se3.fromRowMajor(bad) }
    }

    private companion object {
        const val REPEATS = 500
    }
}
