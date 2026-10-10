package org.beliefnav.contracts.config

import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import java.security.MessageDigest

/** JSON settings for configs: every field written, unknown fields rejected. */
val ConfigJson: Json =
    Json {
        encodeDefaults = true
        ignoreUnknownKeys = false
        prettyPrint = true
    }

/**
 * The stable config hash, byte for byte the same as
 * `beliefnav_core.config.base.canonical_hash` in Python.
 *
 * Canonical text: objects with keys sorted, lists in order, floats as `f`
 * plus the 16 hex digits of their IEEE 754 bits, integers in decimal,
 * `true`/`false`/`null`, ASCII strings in JSON quotes. The hash is the
 * SHA-256 of that text in lowercase hex.
 */
object ConfigHash {
    fun <T> of(
        serializer: KSerializer<T>,
        value: T,
    ): String = sha256(canonicalText(ConfigJson.encodeToJsonElement(serializer, value)))

    fun canonicalText(element: JsonElement): String = StringBuilder().also { write(element, it) }.toString()

    fun sha256(text: String): String =
        MessageDigest
            .getInstance("SHA-256")
            .digest(text.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }

    private fun write(
        e: JsonElement,
        out: StringBuilder,
    ) {
        when (e) {
            is JsonObject -> {
                out.append('{')
                e.keys.sorted().forEachIndexed { i, key ->
                    if (i > 0) out.append(',')
                    writeString(key, out)
                    out.append(':')
                    write(e.getValue(key), out)
                }
                out.append('}')
            }

            is JsonArray -> {
                out.append('[')
                e.forEachIndexed { i, item ->
                    if (i > 0) out.append(',')
                    write(item, out)
                }
                out.append(']')
            }

            JsonNull -> {
                out.append("null")
            }

            is JsonPrimitive -> {
                writePrimitive(e, out)
            }
        }
    }

    private fun writePrimitive(
        p: JsonPrimitive,
        out: StringBuilder,
    ) {
        val content = p.content
        when {
            p.isString -> {
                writeString(content, out)
            }

            content == "true" || content == "false" -> {
                out.append(content)
            }

            // Kotlin writes every Double with a '.' or an exponent; integers have neither.
            content.any { it == '.' || it == 'e' || it == 'E' } -> {
                val bits = java.lang.Double.doubleToRawLongBits(content.toDouble())
                out.append('f').append(
                    java.lang.Long
                        .toHexString(bits)
                        .padStart(HEX_DIGITS, '0'),
                )
            }

            else -> {
                out.append(content.toLong())
            }
        }
    }

    private fun writeString(
        s: String,
        out: StringBuilder,
    ) {
        out.append('"')
        for (ch in s) {
            require(ch.code < ASCII_LIMIT) { "config strings must be ASCII: $s" }
            when {
                ch == '"' -> out.append("\\\"")
                ch == '\\' -> out.append("\\\\")
                ch == '\n' -> out.append("\\n")
                ch == '\r' -> out.append("\\r")
                ch == '\t' -> out.append("\\t")
                ch == '\b' -> out.append("\\b")
                ch == '\u000C' -> out.append("\\f")
                ch.code < FIRST_PRINTABLE -> out.append("\\u%04x".format(ch.code))
                else -> out.append(ch)
            }
        }
        out.append('"')
    }

    private const val HEX_DIGITS = 16
    private const val ASCII_LIMIT = 128
    private const val FIRST_PRINTABLE = 0x20
}
