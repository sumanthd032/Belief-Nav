package org.beliefnav.map

import kotlin.math.max
import kotlin.math.min

/**
 * Text normalisation and similarity for matching OCR reads to map anchors
 * (docs/07 §3.4a): upper case, letters and digits only, and the usual OCR
 * confusions collapsed (O and 0, I and 1).
 */
object TextMatch {
    fun canonical(text: String): String =
        buildString {
            for (ch in text.uppercase()) {
                when {
                    ch == 'O' -> append('0')
                    ch == 'I' -> append('1')
                    ch.isLetterOrDigit() && ch.code < ASCII_LIMIT -> append(ch)
                }
            }
        }

    fun levenshtein(
        a: String,
        b: String,
    ): Int {
        var prev = IntArray(b.length + 1) { it }
        var cur = IntArray(b.length + 1)
        for (i in 1..a.length) {
            cur[0] = i
            for (j in 1..b.length) {
                val cost = if (a[i - 1] == b[j - 1]) 0 else 1
                cur[j] = min(min(cur[j - 1] + 1, prev[j] + 1), prev[j - 1] + cost)
            }
            val t = prev
            prev = cur
            cur = t
        }
        return prev[b.length]
    }

    /** 1 minus the edit distance over the longer length; 1 for equal strings. */
    fun similarity(
        a: String,
        b: String,
    ): Double {
        val n = max(a.length, b.length)
        return if (n == 0) 1.0 else 1.0 - levenshtein(a, b).toDouble() / n
    }

    private const val ASCII_LIMIT = 128
}
