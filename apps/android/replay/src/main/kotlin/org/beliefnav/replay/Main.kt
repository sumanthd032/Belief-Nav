package org.beliefnav.replay

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.double
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.eventlog.DecisionEvent
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.EventLog
import org.beliefnav.decision.EngineConfigs
import org.beliefnav.decision.EngineSession
import org.beliefnav.map.BundleLoader
import org.beliefnav.net.FrameCheck
import org.beliefnav.net.QueryScheduler
import java.io.BufferedReader
import java.io.File
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.io.Writer
import kotlin.system.exitProcess

private const val USAGE = """usage: replay --bundle DIR (--log FILE [--out FILE] | --interactive)
              [--config FILE] [--destination NODE] [--step-free] [--no-prompts]

Batch mode replays an event log and writes the trace (JSON lines) to --out or
standard output. Interactive mode reads one event per line from standard input
and answers each with one line {"out": [events]} for closed-loop simulation.
Two control lines drive the phone's query schedule: {"type": "query_due",
"t_ns", "walked_m", "in_flight", "tracking", "angular_speed_deg_s",
"pitch_deg"} answers {"out": [], "due": PRIORITY or null} and records a send
when due."""

data class Options(
    val bundle: File,
    val log: File?,
    val out: File?,
    val interactive: Boolean,
    val config: File?,
    val destination: String?,
    val stepFree: Boolean,
    val prompts: Boolean,
)

fun parseOptions(args: Array<String>): Options {
    var bundle: File? = null
    var log: File? = null
    var out: File? = null
    var interactive = false
    var config: File? = null
    var destination: String? = null
    var stepFree = false
    var prompts = true
    var i = 0

    fun value(): String = args.getOrNull(++i) ?: throw IllegalArgumentException("missing value after ${args[i - 1]}")
    while (i < args.size) {
        when (args[i]) {
            "--bundle" -> bundle = File(value())
            "--log" -> log = File(value())
            "--out" -> out = File(value())
            "--interactive" -> interactive = true
            "--config" -> config = File(value())
            "--destination" -> destination = value()
            "--step-free" -> stepFree = true
            "--no-prompts" -> prompts = false
            else -> throw IllegalArgumentException("unknown option ${args[i]}")
        }
        i++
    }
    require(bundle != null) { "--bundle is required" }
    require(interactive != (log != null)) { "give exactly one of --log and --interactive" }
    return Options(bundle, log, out, interactive, config, destination, stepFree, prompts)
}

/**
 * Serves the interactive protocol: one event in, one `{"out": [...]}` line
 * back. The query schedule is the phone's [QueryScheduler], told whether the
 * belief is committed by the latest decision, as the app's query loop is.
 */
fun serve(
    session: EngineSession,
    input: BufferedReader,
    output: Writer,
    scheduler: QueryScheduler = QueryScheduler(),
) {
    var committed = false
    while (true) {
        val line = input.readLine() ?: break
        if (line.isBlank()) continue
        val reply =
            if (line.contains("\"query_due\"")) {
                val o = ContractJson.parseToJsonElement(line).jsonObject
                val num = { k: String -> o.getValue(k).jsonPrimitive }
                val t = num("t_ns").long
                val walked = num("walked_m").double
                val check = FrameCheck(num("tracking").boolean, num("angular_speed_deg_s").double, num("pitch_deg").double)
                val due = scheduler.due(t, committed, walked, num("in_flight").int, check)
                if (due != null) scheduler.sent(t, walked)
                mapOf("out" to JsonArray(emptyList()), "due" to (due?.let { JsonPrimitive(it.name) } ?: JsonNull))
            } else {
                val events = session.feed(EventLog.parseLine(line))
                events.filterIsInstance<DecisionEvent>().lastOrNull()?.let { committed = it.committedFloor != null }
                mapOf("out" to JsonArray(events.map { ContractJson.encodeToJsonElement(Event.serializer(), it) }))
            }
        output.write(ContractJson.encodeToString(JsonObject.serializer(), JsonObject(reply)))
        output.write("\n")
        output.flush()
    }
}

fun main(args: Array<String>) {
    val opts =
        try {
            parseOptions(args)
        } catch (e: IllegalArgumentException) {
            System.err.println(e.message)
            System.err.println(USAGE)
            exitProcess(2)
        }
    val map = BundleLoader.load(opts.bundle)
    val configs = opts.config?.let { EngineConfigs.parse(it.readText()) } ?: EngineConfigs()
    val session = EngineSession(map, configs, opts.stepFree, opts.prompts, opts.destination)
    if (opts.interactive) {
        serve(session, BufferedReader(InputStreamReader(System.`in`)), OutputStreamWriter(System.out).buffered())
        return
    }
    val trace = session.replay(EventLog.parse(opts.log!!.readText()))
    val text = trace.joinToString("") { EventLog.formatLine(it) + "\n" }
    if (opts.out != null) opts.out.writeText(text) else print(text)
}
