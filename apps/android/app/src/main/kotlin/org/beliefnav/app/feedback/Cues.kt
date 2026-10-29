package org.beliefnav.app.feedback

import org.beliefnav.app.guidance.GuidanceView
import org.beliefnav.app.guidance.Instruction
import org.beliefnav.contracts.eventlog.GuidanceState
import kotlin.math.PI
import kotlin.math.exp
import kotlin.math.roundToInt
import kotlin.math.sin

/** The sound and haptic vocabulary (UX.md section 10). */
enum class Cue { TURN_SOON, TURN_NOW, ALIGNED, OFF_ROUTE, ARRIVED, RESULT_READY }

/** Every number of the feedback layer (CONTRIBUTING.md rule 3). */
data class FeedbackConfig(
    /** A turn within this distance is "coming" (UX.md 10: about 5 m). */
    val turnSoonM: Int = 5,
    /** Between turns the distance is spoken again after this much walking (glance mode, docs/06 §6.4). */
    val repeatEveryM: Int = 10,
    val sampleRate: Int = 44_100,
    val maxSoundMs: Int = 400,
    val noteMs: Int = 100,
    val gapMs: Int = 30,
    val tickMs: Int = 25,
    val volume: Double = 0.5,
    val softVolume: Double = 0.25,
    val shortPulseMs: Long = 40,
    val pulseGapMs: Long = 80,
    val longPulseMs: Long = 350,
)

/** A sound as notes: (frequency in Hz, length in ms, volume 0 to 1). */
data class Earcon(
    val notes: List<Triple<Double, Int, Double>>,
    val gapMs: Int,
)

/** The earcon of each cue: distinct in pitch and rhythm (UX.md 10). */
fun earcon(
    cue: Cue,
    cfg: FeedbackConfig = FeedbackConfig(),
): Earcon {
    val n = cfg.noteMs
    val v = cfg.volume
    val soft = cfg.softVolume
    val notes =
        when (cue) {
            Cue.TURN_SOON -> listOf(Triple(NOTE_E5, n, v), Triple(NOTE_A5, n, v))
            Cue.TURN_NOW -> listOf(Triple(NOTE_A5, n * 2, v))
            Cue.ALIGNED -> listOf(Triple(NOTE_TICK, cfg.tickMs, soft))
            Cue.OFF_ROUTE -> listOf(Triple(NOTE_A4, n, v), Triple(NOTE_E4, n, v))
            Cue.ARRIVED -> listOf(Triple(NOTE_E5, n, v), Triple(NOTE_A5, n, v), Triple(NOTE_CS6, n, v))
            Cue.RESULT_READY -> listOf(Triple(NOTE_POP, n / 2, soft))
        }
    return Earcon(notes, cfg.gapMs)
}

/** 16-bit mono samples of an earcon: sine notes with a short attack and decay. */
fun synthesize(
    e: Earcon,
    cfg: FeedbackConfig = FeedbackConfig(),
): ShortArray {
    val out = ArrayList<Short>()
    val gap = cfg.sampleRate * e.gapMs / MS_PER_S
    e.notes.forEachIndexed { i, (hz, ms, vol) ->
        val count = cfg.sampleRate * ms / MS_PER_S
        for (k in 0 until count) {
            val t = k.toDouble() / cfg.sampleRate
            val attack = (k.toDouble() / (count * ATTACK_SHARE)).coerceAtMost(1.0)
            val decay = exp(-DECAY_RATE * k / count)
            val s = sin(2 * PI * hz * t) * vol * attack * decay
            out += (s * Short.MAX_VALUE).roundToInt().toShort()
        }
        if (i < e.notes.size - 1) repeat(gap) { out += 0 }
    }
    return out.toShortArray()
}

/** Haptic timings (off, on, off, on, ...) in ms, or null for none (UX.md 10). */
fun hapticPattern(
    cue: Cue,
    cfg: FeedbackConfig = FeedbackConfig(),
): LongArray? {
    val p = cfg.shortPulseMs
    val g = cfg.pulseGapMs
    return when (cue) {
        Cue.TURN_SOON -> longArrayOf(0, p, g, p)
        Cue.TURN_NOW, Cue.ARRIVED -> longArrayOf(0, cfg.longPulseMs)
        Cue.ALIGNED -> longArrayOf(0, p)
        Cue.OFF_ROUTE -> longArrayOf(0, p, g, p, g, p)
        Cue.RESULT_READY -> null
    }
}

/** Cues for a change of guidance: each fires once, when its moment starts. */
fun cuesFor(
    prev: GuidanceView?,
    next: GuidanceView,
    cfg: FeedbackConfig = FeedbackConfig(),
): List<Cue> {
    val out = ArrayList<Cue>()
    val i = next.instruction
    val p = prev?.instruction
    val turnIn = (i as? Instruction.TurnIn)?.inM ?: (i as? Instruction.Vertical)?.inM
    val prevIn = (p as? Instruction.TurnIn)?.inM ?: (p as? Instruction.Vertical)?.inM
    val sameKind = p != null && p::class == i::class
    if (turnIn != null && next.state == GuidanceState.COMMITTED) {
        if (turnIn == 0 && !(sameKind && prevIn == 0)) out += Cue.TURN_NOW
        val soon = turnIn in 1..cfg.turnSoonM
        val wasSoon = sameKind && prevIn != null && prevIn in 0..cfg.turnSoonM
        if (soon && !wasSoon) out += Cue.TURN_SOON
    }
    if (next.state == GuidanceState.ARRIVED && prev?.state != GuidanceState.ARRIVED) out += Cue.ARRIVED
    return out
}

/**
 * Whether [next] is worth saying after [lastSpoken] (glance mode): a new
 * state or kind of instruction, a new direction, the turn coming within
 * [FeedbackConfig.turnSoonM], the turn itself, or [FeedbackConfig.repeatEveryM]
 * walked since the distance was last said. A distance that only shrinks by a
 * metre is not repeated.
 */
fun shouldSpeak(
    lastSpoken: GuidanceView?,
    next: GuidanceView,
    cfg: FeedbackConfig = FeedbackConfig(),
): Boolean {
    if (lastSpoken == null || lastSpoken.state != next.state) return true
    val a = lastSpoken.instruction
    val b = next.instruction
    if (a::class != b::class) return true

    fun moved(
        before: Int,
        now: Int,
    ) = now != before &&
        (now == 0 || (now <= cfg.turnSoonM && before > cfg.turnSoonM) || kotlin.math.abs(before - now) >= cfg.repeatEveryM)
    return when (b) {
        is Instruction.TurnIn -> (a as Instruction.TurnIn).turn != b.turn || moved(a.inM, b.inM)
        is Instruction.Walk -> (a as Instruction.Walk).turn != b.turn || moved(a.distanceM, b.distanceM)
        is Instruction.Vertical -> (a as Instruction.Vertical).let { it.kind != b.kind || it.toFloor != b.toFloor || moved(it.inM, b.inM) }
        is Instruction.ArriveIn -> moved((a as Instruction.ArriveIn).inM, b.inM)
        else -> a != b
    }
}

private const val MS_PER_S = 1000
private const val ATTACK_SHARE = 0.05
private const val DECAY_RATE = 3.0
private const val NOTE_E4 = 329.63
private const val NOTE_A4 = 440.0
private const val NOTE_E5 = 659.25
private const val NOTE_A5 = 880.0
private const val NOTE_CS6 = 1108.73
private const val NOTE_TICK = 2000.0
private const val NOTE_POP = 520.0
