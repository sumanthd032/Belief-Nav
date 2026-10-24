package org.beliefnav.replay

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import org.beliefnav.contracts.config.BeliefConfig
import org.beliefnav.contracts.config.MixtureConfig
import org.beliefnav.contracts.config.PhoneConfigs
import org.beliefnav.contracts.eventlog.BeliefUpdate
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.EventLog
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.decision.EngineConfigs
import org.beliefnav.decision.EngineSession
import org.beliefnav.map.BundleLoader
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNotEquals
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.BufferedReader
import java.io.File
import java.io.StringReader
import java.io.StringWriter
import kotlin.math.abs
import kotlin.math.max

/**
 * Replay regression (docs/06 §10): the committed simulated logs in
 * fixtures/eventlogs must replay to the committed traces. Regenerate a trace
 * after an intended engine change with
 * `replay --bundle fixtures/buildings/pj_sim_worst --log X.jsonl --out X.trace.jsonl`.
 */
class ReplayTest {
    private val fixtures = File(System.getProperty("beliefnav.fixtures"))
    private val map = BundleLoader.load(File(fixtures, "buildings/pj_sim_worst"))
    private val logs =
        File(fixtures, "eventlogs")
            .listFiles { f ->
                f.name.endsWith(".jsonl") && !f.name.endsWith(".trace.jsonl")
            }!!
            .sorted()

    private fun replay(log: File): String =
        EngineSession(map).replay(EventLog.parse(log.readText())).joinToString("") { EventLog.formatLine(it) + "\n" }

    @Test
    fun `committed logs replay to the committed traces`() {
        assertTrue(logs.size >= 2)
        for (log in logs) {
            val expected = File(log.path.removeSuffix(".jsonl") + ".trace.jsonl").readLines().filter { it.isNotBlank() }
            val actual = replay(log).lines().filter { it.isNotBlank() }
            assertEquals(expected.size, actual.size, "${log.name}: trace length")
            expected.zip(actual).forEachIndexed { i, (e, a) ->
                assertJsonClose(Json.parseToJsonElement(e), Json.parseToJsonElement(a), "${log.name} line ${i + 1}")
            }
        }
    }

    @Test
    fun `replay is deterministic and traces describe their configs`() {
        val log = logs.first()
        val a = replay(log)
        assertEquals(a, replay(log))
        val events = EventLog.parse(a)
        val start = events.first() as SessionStart
        assertEquals(PhoneConfigs.BELIEF.hash(), start.configHashes["belief"])
        assertTrue(start.configs!!.containsKey("decision"))
        assertTrue(events.any { it is BeliefUpdate } && events.any { it is DecisionEvent })
    }

    @Test
    fun `interactive mode answers every line and matches batch mode`() {
        val log = logs.first()
        val input = log.readText()
        val out = StringWriter()
        serve(EngineSession(map), BufferedReader(StringReader(input)), out)
        val responses = out.toString().lines().filter { it.isNotBlank() }
        assertEquals(input.lines().count { it.isNotBlank() }, responses.size)
        val interactive =
            responses
                .flatMap {
                    Json
                        .parseToJsonElement(it)
                        .jsonObject
                        .getValue("out")
                        .jsonArray
                }.map { it.toString() }
        val batch = replay(log).lines().filter { it.isNotBlank() }.map { Json.parseToJsonElement(it).toString() }
        assertEquals(batch, interactive)
    }

    @Test
    fun `query_due follows the phone's schedule`() {
        fun due(
            tS: Double,
            tracking: Boolean = true,
        ) = """{"type":"query_due","t_ns":${(tS * 1e9).toLong()},"walked_m":0.0,"in_flight":0,""" +
            """"tracking":$tracking,"angular_speed_deg_s":0.0,"pitch_deg":0.0}"""
        val input = listOf(due(0.0), due(0.5), due(1.0), due(1.6), due(3.2, tracking = false), due(3.3)).joinToString("\n")
        val out = StringWriter()
        serve(EngineSession(map), BufferedReader(StringReader(input)), out)
        val answers =
            out.toString().lines().filter { it.isNotBlank() }.map {
                Json
                    .parseToJsonElement(it)
                    .jsonObject
                    .getValue("due")
                    .let { d -> if (d is JsonNull) null else d.toString().trim('"') }
            }
        // The first query is cold; 0.5 s is inside the minimum gap; 1.0 s is
        // before the routine period; then every period while not committed,
        // and cold again once tracking comes back after a loss (docs/17 T7).
        assertEquals(listOf("COLD", null, null, "NORMAL", null, "COLD"), answers)
    }

    @Test
    fun `configs parse, change the hash and reject unknown components`() {
        val custom = EngineConfigs(belief = BeliefConfig(mixture = MixtureConfig(maxHypotheses = 3)))
        val text = """{"belief": ${PhoneConfigs.BELIEF.toJson(custom.belief)}}"""
        val parsed = EngineConfigs.parse(text)
        assertEquals(3, parsed.belief.mixture.maxHypotheses)
        assertNotEquals(EngineConfigs().hashes()["belief"], parsed.hashes()["belief"])
        assertThrows(IllegalArgumentException::class.java) { EngineConfigs.parse("""{"beleif": {}}""") }
    }

    @Test
    fun `command line options`() {
        val o = parseOptions(arrayOf("--bundle", "b", "--log", "l", "--step-free", "--no-prompts", "--destination", "F5-D-CR501"))
        assertTrue(o.stepFree && !o.prompts)
        assertEquals("F5-D-CR501", o.destination)
        assertThrows(IllegalArgumentException::class.java) { parseOptions(arrayOf("--bundle", "b")) }
        assertThrows(IllegalArgumentException::class.java) { parseOptions(arrayOf("--bundle", "b", "--log", "l", "--interactive")) }
    }

    private fun assertJsonClose(
        expected: JsonElement,
        actual: JsonElement,
        where: String,
    ) {
        when (expected) {
            is JsonObject -> {
                val a = actual as JsonObject
                assertEquals(expected.keys, a.keys, "$where: keys")
                expected.forEach { (k, v) -> assertJsonClose(v, a.getValue(k), "$where/$k") }
            }

            is JsonArray -> {
                val a = actual as JsonArray
                assertEquals(expected.size, a.size, "$where: length")
                expected.indices.forEach { assertJsonClose(expected[it], a[it], "$where[$it]") }
            }

            JsonNull -> {
                assertEquals(JsonNull, actual, where)
            }

            is JsonPrimitive -> {
                val a = actual as JsonPrimitive
                val x = expected.content.toDoubleOrNull()
                val y = a.content.toDoubleOrNull()
                if (!expected.isString && x != null && y != null) {
                    assertTrue(abs(x - y) <= TOLERANCE * max(1.0, abs(x)), "$where: $y, expected $x")
                } else {
                    assertEquals(expected.content, a.content, where)
                }
            }
        }
    }

    private companion object {
        // Relative tolerance: maths on another JDK may differ in the last bits.
        const val TOLERANCE = 1e-6
    }
}
