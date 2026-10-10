package org.beliefnav.contracts.schema

import kotlinx.serialization.KSerializer
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.Contracts
import org.beliefnav.contracts.SCHEMA_VERSION
import org.beliefnav.contracts.api.VerifyResponse
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.EventLog
import org.beliefnav.contracts.eventlog.EventLogException
import org.beliefnav.contracts.eventlog.SessionStart
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.DynamicTest
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.TestFactory
import java.io.File

/**
 * Python writes example payloads (fixtures/payloads); Kotlin must read each
 * one and write it back as the same JSON. Together with the Python tests this
 * checks Python to JSON to Kotlin and back.
 */
class ContractRoundTripTest {
    private val root = File(System.getProperty("beliefnav.fixtures"), "payloads")
    private val index = Json.parseToJsonElement(File(root, "index.json").readText()).jsonObject
    private val entries =
        index.getValue("payloads").jsonArray.map { it.jsonObject }.map {
            Triple(
                it.getValue("file").jsonPrimitive.content,
                it.getValue("family").jsonPrimitive.content,
                it.getValue("model").jsonPrimitive.content,
            )
        }

    @Test
    fun `versions and model lists agree`() {
        assertEquals(SCHEMA_VERSION, index.getValue("schema_version").jsonPrimitive.content)
        assertEquals(Contracts.SERIALIZERS.keys, entries.map { (_, family, model) -> family to model }.toSet())
    }

    @TestFactory
    fun `payloads round-trip`(): List<DynamicTest> =
        entries.filter { it.first.endsWith(".json") }.map { (file, family, model) ->
            DynamicTest.dynamicTest(file) {
                val serializer = Contracts.SERIALIZERS.getValue(family to model)
                val expected = Json.parseToJsonElement(File(root, file).readText())
                assertJsonEquals(expected, roundTrip(serializer, expected), file)
            }
        }

    @Suppress("UNCHECKED_CAST")
    private fun roundTrip(
        serializer: KSerializer<*>,
        element: JsonElement,
    ): JsonElement {
        val s = serializer as KSerializer<Any>
        return ContractJson.encodeToJsonElement(s, ContractJson.decodeFromJsonElement(s, element))
    }

    @Test
    fun `event log round-trips line by line`() {
        val text = File(root, "eventlog/session.jsonl").readText()
        text.lines().filter { it.isNotBlank() }.forEach { line ->
            val back = Json.parseToJsonElement(EventLog.formatLine(EventLog.parseLine(line)))
            assertJsonEquals(Json.parseToJsonElement(line), back, line.take(40))
        }
        val events = EventLog.parse(text)
        assertEquals(EVENT_TYPES, events.map { it::class }.toSet().size, "one of each event type")
        assertEquals(events, EventLog.parse(EventLog.format(events)))
    }

    @Test
    fun `event log order rules`() {
        val events = EventLog.parse(File(root, "eventlog/session.jsonl").readText())
        assertThrows(EventLogException::class.java) { EventLog.check(events.drop(1)) }
        val start = events.first() as SessionStart
        val late = start.copy(tNs = start.tNs - 1)
        assertThrows(EventLogException::class.java) { EventLog.check(listOf<Event>(start, late)) }
    }

    @Test
    fun `unknown fields are rejected`() {
        val json = """{"request_id": "x", "p_yes": 0.9, "answer": "YES", "evidence": "", "confidence": 1.0}"""
        assertThrows(SerializationException::class.java) { ContractJson.decodeFromString(VerifyResponse.serializer(), json) }
    }

    companion object {
        const val EVENT_TYPES = 15

        /** Equal JSON trees; numbers compare by value, so 1e-05 equals 1.0E-5. */
        fun assertJsonEquals(
            expected: JsonElement,
            actual: JsonElement,
            where: String,
        ) {
            when (expected) {
                is JsonObject -> {
                    val a = actual as? JsonObject ?: throw AssertionError("$where: expected an object")
                    assertEquals(expected.keys, a.keys, "$where: keys")
                    expected.forEach { (k, v) -> assertJsonEquals(v, a.getValue(k), "$where/$k") }
                }

                is JsonArray -> {
                    val a = actual as? JsonArray ?: throw AssertionError("$where: expected an array")
                    assertEquals(expected.size, a.size, "$where: length")
                    expected.indices.forEach { i -> assertJsonEquals(expected[i], a[i], "$where[$i]") }
                }

                JsonNull -> {
                    assertEquals(JsonNull, actual, where)
                }

                is JsonPrimitive -> {
                    val a = actual as? JsonPrimitive ?: throw AssertionError("$where: expected a primitive")
                    assertEquals(expected.isString, a.isString, "$where: string or not")
                    val numeric = !expected.isString && expected.content.toDoubleOrNull() != null
                    if (numeric) {
                        assertEquals(expected.content.toDouble(), a.content.toDouble(), 0.0, where)
                    } else {
                        assertEquals(expected.content, a.content, where)
                    }
                }
            }
        }
    }
}
