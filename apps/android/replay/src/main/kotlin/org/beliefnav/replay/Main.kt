package org.beliefnav.replay

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.EventLog
import org.beliefnav.decision.EngineConfigs
import org.beliefnav.decision.EngineSession
import org.beliefnav.map.BundleLoader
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
and answers each with one line {"out": [events]} for closed-loop simulation."""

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

/** Serves the interactive protocol: one event in, one `{"out": [...]}` line back. */
fun serve(
    session: EngineSession,
    input: BufferedReader,
    output: Writer,
) {
    while (true) {
        val line = input.readLine() ?: break
        if (line.isBlank()) continue
        val events = session.feed(EventLog.parseLine(line))
        val array = JsonArray(events.map { ContractJson.encodeToJsonElement(Event.serializer(), it) })
        output.write(ContractJson.encodeToString(JsonObject.serializer(), JsonObject(mapOf("out" to array))))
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
