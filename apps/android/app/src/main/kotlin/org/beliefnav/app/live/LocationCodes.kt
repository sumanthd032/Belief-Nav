package org.beliefnav.app.live

/** The link a building's QR poster holds (D-0185): `beliefnav://code/CODE`. */
const val CODE_LINK_PREFIX = "beliefnav://code/"

private val CODE = Regex("^[A-Z0-9]{4,12}$")

/**
 * The location code in [text], typed or scanned: upper case without spaces or
 * dashes, as the server stores it, from a plain code or a poster link; null
 * when the text holds no valid code.
 */
fun parseLocationCode(text: String): String? {
    val t = text.trim()
    val raw = if (t.startsWith(CODE_LINK_PREFIX, ignoreCase = true)) t.substring(CODE_LINK_PREFIX.length) else t
    val code = raw.replace(Regex("[\\s-]"), "").uppercase()
    return code.takeIf { CODE.matches(it) }
}
