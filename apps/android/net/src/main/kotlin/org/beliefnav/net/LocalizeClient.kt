package org.beliefnav.net

import kotlinx.serialization.json.Json
import okhttp3.HttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.BuildingInfo
import org.beliefnav.contracts.api.HealthResponse
import org.beliefnav.contracts.api.LocalizeMeta
import org.beliefnav.contracts.api.LocalizeResponse
import org.beliefnav.contracts.api.LocationCode
import org.beliefnav.contracts.api.MapVersionConflict
import org.beliefnav.contracts.config.QueryConfig
import java.io.IOException
import java.security.MessageDigest
import kotlin.math.pow

/** What one localization request came to (docs/06 §2.2, §9). */
sealed interface LocalizeOutcome {
    data class Answer(
        val response: LocalizeResponse,
        val rttMs: Double,
    ) : LocalizeOutcome

    /** HTTP 409: download the current bundle before asking again. */
    data class MapChanged(
        val currentMapVersion: String,
    ) : LocalizeOutcome

    /** HTTP 410: a newer routine request of this device replaced this one (D-0152). */
    data object Superseded : LocalizeOutcome

    /** No answer after the retries (offline, timeouts, HTTP 503): degraded mode. */
    data class Unavailable(
        val status: Int?,
        val error: String,
    ) : LocalizeOutcome

    /** Any other refusal (401 key, 404 version, 413 size, 422 request): a bug or a revoked key. */
    data class Rejected(
        val status: Int,
        val detail: String,
    ) : LocalizeOutcome
}

/**
 * Blocking client for `POST /v1/localize` and the map bundle; call it from a
 * worker thread. Timeouts and HTTP 503 are retried [QueryConfig.retries]
 * times with exponential backoff from [QueryConfig.backoffS]; other answers
 * are final. Server answers are decoded leniently, so fields a newer server
 * adds do not break an installed app.
 */
class LocalizeClient(
    private val baseUrl: HttpUrl,
    private val apiKey: String,
    private val http: OkHttpClient,
    private val cfg: QueryConfig = QueryConfig(),
    private val sleep: (Long) -> Unit = Thread::sleep,
    private val clockNs: () -> Long = System::nanoTime,
) {
    fun localize(
        meta: LocalizeMeta,
        jpeg: ByteArray,
    ): LocalizeOutcome {
        val body =
            MultipartBody
                .Builder()
                .setType(MultipartBody.FORM)
                .addFormDataPart("meta", ContractJson.encodeToString(LocalizeMeta.serializer(), meta))
                .addFormDataPart("image", "frame.jpg", jpeg.toRequestBody(JPEG))
                .build()
        val request = authorized(baseUrl.resolve("v1/localize")!!).post(body).build()
        var last: LocalizeOutcome.Unavailable? = null
        for (attempt in 0..cfg.retries) {
            if (attempt > 0) sleep((cfg.backoffS * 2.0.pow(attempt - 1) * 1000).toLong())
            val t0 = clockNs()
            try {
                http.newCall(request).execute().use { r ->
                    val rtt = (clockNs() - t0) / 1e6
                    when (r.code) {
                        200 -> {
                            return LocalizeOutcome.Answer(Lenient.decodeFromString(LocalizeResponse.serializer(), r.body.string()), rtt)
                        }

                        409 -> {
                            return LocalizeOutcome.MapChanged(
                                Lenient.decodeFromString(MapVersionConflict.serializer(), r.body.string()).currentMapVersion,
                            )
                        }

                        410 -> {
                            return LocalizeOutcome.Superseded
                        }

                        503 -> {
                            last = LocalizeOutcome.Unavailable(503, detail(r))
                        }

                        else -> {
                            return LocalizeOutcome.Rejected(r.code, detail(r))
                        }
                    }
                }
            } catch (e: IOException) {
                last = LocalizeOutcome.Unavailable(null, e.javaClass.simpleName + (e.message?.let { ": $it" } ?: ""))
            }
        }
        return last!!
    }

    /** The building a location code points to (`GET /v1/codes/{code}`, D-0185), or null for an unknown or retired code. */
    fun code(code: String): LocationCode? =
        http
            .newCall(
                authorized(
                    baseUrl
                        .newBuilder()
                        .addPathSegments("v1/codes")
                        .addPathSegment(code)
                        .build(),
                ).build(),
            ).execute()
            .use { r ->
                when (r.code) {
                    200 -> Lenient.decodeFromString(LocationCode.serializer(), r.body.string())
                    404 -> null
                    else -> throw IOException("HTTP ${r.code}: ${detail(r)}")
                }
            }

    /** The server's state (`GET /healthz`): loaded maps and, once the need service is up, its model (D-0225). */
    fun health(): HealthResponse =
        http.newCall(Request.Builder().url(baseUrl.resolve("healthz")!!).build()).execute().use { r ->
            if (r.code != 200) throw IOException("HTTP ${r.code}: ${detail(r)}")
            Lenient.decodeFromString(HealthResponse.serializer(), r.body.string())
        }

    /** The current map of a building (`GET /v1/buildings/{id}`). */
    fun building(buildingId: String): BuildingInfo =
        http.newCall(authorized(baseUrl.resolve("v1/buildings/$buildingId")!!).build()).execute().use { r ->
            if (r.code != 200) throw IOException("HTTP ${r.code}: ${detail(r)}")
            Lenient.decodeFromString(BuildingInfo.serializer(), r.body.string())
        }

    /** The bundle of [info], checked against its size and SHA-256. */
    fun bundle(info: BuildingInfo): ByteArray =
        http.newCall(authorized(baseUrl.resolve("v1/buildings/${info.buildingId}/bundle")!!).build()).execute().use { r ->
            if (r.code != 200) throw IOException("HTTP ${r.code}: ${detail(r)}")
            val bytes = r.body.bytes()
            val sha = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
            if (bytes.size.toLong() != info.bundleBytes || sha != info.bundleSha256) {
                throw IOException("bundle ${info.mapVersion} does not match its size and hash")
            }
            bytes
        }

    private fun authorized(url: HttpUrl): Request.Builder = Request.Builder().url(url).header("X-API-Key", apiKey)

    private fun detail(r: Response): String = r.body.string().take(MAX_DETAIL)

    private companion object {
        val JPEG = "image/jpeg".toMediaType()
        const val MAX_DETAIL = 300
    }
}

/** Server answers decoded so that fields a newer server adds do not break an installed app. */
internal val Lenient = Json(from = ContractJson) { ignoreUnknownKeys = true }
