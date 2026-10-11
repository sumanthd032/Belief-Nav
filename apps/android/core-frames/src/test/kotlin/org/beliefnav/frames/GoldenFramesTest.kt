package org.beliefnav.frames

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.double
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.DynamicTest
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.TestFactory
import java.io.File
import kotlin.math.PI
import kotlin.math.abs

/** Runs every case of fixtures/frames (written by beliefnav_core.frames.golden). */
class GoldenFramesTest {
    private val dir = File(System.getProperty("beliefnav.fixtures"), "frames")

    private fun documents(): List<JsonObject> =
        dir
            .listFiles { f -> f.extension == "json" }
            .orEmpty()
            .sortedBy { it.name }
            .map { Json.parseToJsonElement(it.readText()).jsonObject }

    @Test
    fun `every fixture operation is implemented`() {
        val ops = documents().map { it.str("op") }.toSet()
        assertEquals(OPERATIONS, ops)
    }

    @TestFactory
    fun `golden cases`(): List<DynamicTest> =
        documents().flatMap { doc ->
            assertEquals("beliefnav-golden-frames", doc.str("format"))
            assertEquals(1, doc.getValue("version").jsonPrimitive.int)
            val op = doc.str("op")
            val tol = doc.num("tolerance")
            doc.getValue("cases").jsonArray.map { element ->
                val case = element.jsonObject
                DynamicTest.dynamicTest("$op: ${case.str("name")}") {
                    check(op, case.getValue("input").jsonObject, case.getValue("expected").jsonObject, tol)
                }
            }
        }

    private fun check(
        op: String,
        input: JsonObject,
        expected: JsonObject,
        tol: Double,
    ) {
        when (op) {
            "wrap_angle" -> {
                val got = wrapAngle(input.num("a"))
                assertTrue(got >= -PI && got < PI, "wrapped angle $got out of range")
                assertAngle(expected.num("a"), got, tol)
            }

            "rot_y" -> {
                assertMat3(expected.mat3("r"), rotY(input.num("angle")), tol)
            }

            "quat_to_rot" -> {
                assertMat3(expected.mat3("r"), rotationFromQuaternion(input.quat("q")), tol)
            }

            "rot_to_quat" -> {
                val got = quaternionFromRotation(input.mat3("r"))
                val want = expected.quat("q")
                assertTrue(got.w >= 0.0)
                assertTrue(quatClose(want, got, tol) || quatClose(-want, got, tol), "quaternion $got, expected $want")
            }

            "se3_inverse" -> {
                assertSe3(expected.se3("t"), input.se3("t").inverse(), tol)
            }

            "compose" -> {
                assertSe3(expected.se3("t"), compose(input.se3("a"), input.se3("b")), tol)
            }

            "transform_point" -> {
                assertVec3(expected.vec3("p"), input.se3("t").transformPoint(input.vec3("p")), tol)
            }

            "gl_from_cv" -> {
                assertSe3(expected.se3("t"), glFromCv(input.se3("t")), tol)
                assertSe3(input.se3("t"), cvFromGl(expected.se3("t")), tol)
            }

            "alignment_from_fix" -> {
                val got = alignmentFromFix(input.se3("t_ccv_m"), input.se3("t_a_cgl"))
                assertSe3(expected.se3("t_m_a"), got, tol)
            }

            "yaw_of" -> {
                val r = input.mat3("r")
                assertAngle(expected.num("yaw"), yawOf(r), tol)
                assertEquals(expected.num("conditioning"), yawConditioning(r), tol)
            }

            "view_heading" -> {
                assertAngle(expected.num("heading"), viewHeading(input.mat3("r")), tol)
            }

            "view_pitch" -> {
                assertEquals(expected.num("pitch"), viewPitch(input.mat3("r")), tol)
            }

            "heading_bin" -> {
                assertEquals(
                    expected.getValue("bin").jsonPrimitive.int,
                    headingBin(input.num("heading"), input.getValue("bins").jsonPrimitive.int),
                )
            }

            "tilt" -> {
                assertEquals(expected.num("tilt"), tilt(input.mat3("r")), tol)
            }

            "pose4_from_matrix" -> {
                val x = expected.list("x")
                val got = Pose4.fromSe3(input.se3("t"))
                assertVec3(Vec3(x[0], x[1], x[2]), got.translation, tol)
                assertAngle(x[3], got.yaw, tol)
            }

            "pose4_to_matrix" -> {
                val x = input.list("x")
                assertSe3(expected.se3("t"), Pose4(x[0], x[1], x[2], x[3]).toSe3(), tol)
            }

            "camera_position_yaw" -> {
                val got = cameraPositionYaw(input.se3("t"))
                assertVec3(expected.vec3("p"), got.position, tol)
                assertAngle(expected.num("yaw"), got.yaw, tol)
            }

            "gravity_in_camera" -> {
                assertVec3(expected.vec3("g"), gravityInCamera(input.se3("t")), tol)
            }

            else -> {
                throw AssertionError("unknown op $op")
            }
        }
    }

    companion object {
        val OPERATIONS =
            setOf(
                "wrap_angle",
                "rot_y",
                "quat_to_rot",
                "rot_to_quat",
                "se3_inverse",
                "compose",
                "transform_point",
                "gl_from_cv",
                "alignment_from_fix",
                "yaw_of",
                "tilt",
                "view_heading",
                "heading_bin",
                "pose4_from_matrix",
                "pose4_to_matrix",
                "camera_position_yaw",
                "gravity_in_camera",
                "view_pitch",
            )

        private fun JsonObject.str(key: String): String = getValue(key).jsonPrimitive.content

        private fun JsonObject.num(key: String): Double = getValue(key).jsonPrimitive.double

        private fun JsonElement.doubles(): List<Double> = jsonArray.map { it.jsonPrimitive.double }

        private fun JsonObject.list(key: String): List<Double> = getValue(key).doubles()

        private fun JsonObject.rows(key: String): List<List<Double>> = getValue(key).jsonArray.map { it.doubles() }

        private fun JsonObject.vec3(key: String) = Vec3.of(list(key))

        private fun JsonObject.mat3(key: String) = Mat3.fromRows(rows(key))

        private fun JsonObject.se3(key: String) = Se3.fromRows(rows(key))

        private fun JsonObject.quat(key: String): Quaternion {
            val q = list(key)
            return Quaternion(q[0], q[1], q[2], q[3])
        }

        fun assertAngle(
            expected: Double,
            actual: Double,
            tol: Double,
        ) {
            assertTrue(abs(wrapAngle(expected - actual)) <= tol, "angle $actual, expected $expected")
        }

        fun assertVec3(
            expected: Vec3,
            actual: Vec3,
            tol: Double,
        ) {
            for (i in 0..2) assertEquals(expected[i], actual[i], tol, "component $i of $actual, expected $expected")
        }

        fun assertMat3(
            expected: Mat3,
            actual: Mat3,
            tol: Double,
        ) {
            for (r in 0..2) {
                for (c in 0..2) {
                    assertEquals(expected[r, c], actual[r, c], tol, "entry ($r, $c) of $actual, expected $expected")
                }
            }
        }

        fun assertSe3(
            expected: Se3,
            actual: Se3,
            tol: Double,
        ) {
            assertMat3(expected.rotation, actual.rotation, tol)
            assertVec3(expected.translation, actual.translation, tol)
        }

        private fun quatClose(
            a: Quaternion,
            b: Quaternion,
            tol: Double,
        ): Boolean = abs(a.x - b.x) <= tol && abs(a.y - b.y) <= tol && abs(a.z - b.z) <= tol && abs(a.w - b.w) <= tol
    }
}
