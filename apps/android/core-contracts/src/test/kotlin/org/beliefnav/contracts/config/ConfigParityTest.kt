package org.beliefnav.contracts.config

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNotEquals
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.DynamicTest
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.TestFactory
import java.io.File

/** Kotlin config mirrors against fixtures/config/defaults.json (written by Python). */
class ConfigParityTest {
    private val doc: JsonObject =
        Json
            .parseToJsonElement(File(System.getProperty("beliefnav.fixtures"), "config/defaults.json").readText())
            .jsonObject

    private val components = doc.getValue("components").jsonObject
    private val hashes = doc.getValue("hashes").jsonObject

    @Test
    fun `the same phone components exist on both sides`() {
        val python =
            doc
                .getValue("phone_components")
                .jsonArray
                .map { it.jsonPrimitive.content }
                .toSet()
        assertEquals(python, PhoneConfigs.ALL.map { it.name }.toSet())
    }

    @TestFactory
    fun `defaults, fields and hashes match Python`(): List<DynamicTest> =
        PhoneConfigs.ALL.map { component ->
            DynamicTest.dynamicTest(component.name) { checkComponent(component) }
        }

    private fun <T : Any> checkComponent(component: ConfigComponent<T>) {
        val python = components.getValue(component.name)
        // Decoding is strict: a field Python has and Kotlin lacks fails here.
        assertEquals(component.defaults, component.decode(python), "default values differ")
        // A field Kotlin has and Python lacks shows up as a different key set.
        assertEquals(keyPaths(python), keyPaths(component.encode()), "field names differ")
        assertEquals(hashes.getValue(component.name).jsonPrimitive.content, component.hash(), "hash differs")
    }

    private fun keyPaths(
        e: JsonElement,
        prefix: String = "",
    ): Set<String> =
        if (e is JsonObject) {
            e.entries.flatMap { (k, v) -> keyPaths(v, "$prefix/$k") + "$prefix/$k" }.toSet()
        } else {
            emptySet()
        }

    @Test
    fun `canonical text matches the Python format`() {
        val e = Json.parseToJsonElement("""{"b": 1, "a": [0.5, true, null, "x"], "c": {"z": -2.0}}""")
        assertEquals("""{"a":[f3fe0000000000000,true,null,"x"],"b":1,"c":{"z":fc000000000000000}}""", ConfigHash.canonicalText(e))
    }

    @Test
    fun `hash changes with a value and json round-trips`() {
        val changed = BeliefConfig(mixture = MixtureConfig(pruneWeight = 0.02))
        assertNotEquals(PhoneConfigs.BELIEF.hash(), PhoneConfigs.BELIEF.hash(changed))
        assertEquals(changed, PhoneConfigs.BELIEF.fromJson(PhoneConfigs.BELIEF.toJson(changed)))
    }

    @Test
    fun `unknown fields are rejected`() {
        assertThrows(Exception::class.java) { PhoneConfigs.DECISION.fromJson("""{"rate_hz": 2.0, "rate_hertz": 3.0}""") }
    }
}
