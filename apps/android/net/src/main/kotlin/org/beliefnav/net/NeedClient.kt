package org.beliefnav.net

import okhttp3.HttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.FeedbackRequest
import org.beliefnav.contracts.api.MapVersionConflict
import org.beliefnav.contracts.api.NeedRequest
import org.beliefnav.contracts.api.NeedResponse
import org.beliefnav.contracts.api.VerifyMeta
import org.beliefnav.contracts.api.VerifyResponse
import org.beliefnav.contracts.config.QueryConfig
import java.io.IOException
import kotlin.math.pow

/** What a need, arrival-check or feedback request came to (docs/06 §2.5, §2.6, §2.6b, §9). */
sealed interface ServiceOutcome<out T> {
    data class Answer<T>(
        val response: T,
        val rttMs: Double,
    ) : ServiceOutcome<T>

    /** HTTP 409: the phone's map is not the server's current one. */
    data class MapChanged(
        val currentMapVersion: String,
    ) : ServiceOutcome<Nothing>

    /** No answer after the retries (offline, timeouts, HTTP 503). */
    data class Unavailable(
        val status: Int?,
        val error: String,
    ) : ServiceOutcome<Nothing>

    /** Any other refusal (401 key, 413 size, 422 request). */
    data class Rejected(
        val status: Int,
        val detail: String,
    ) : ServiceOutcome<Nothing>
}

/**
 * Blocking client for `POST /v1/need`, `POST /v1/verify` and `POST /v1/feedback`; call it from a
 * worker thread, with an [http] client whose timeouts suit the model's work
 * ([QueryConfig.needTimeoutS], [QueryConfig.verifyTimeoutS]). HTTP 503 (the
 * server is loading) is retried [QueryConfig.retries] times with exponential
 * backoff; a network failure or timeout is final at once, because a person
 * waits on the answer and off campus no retry reaches the server (D-0213).
 * Other answers are final too. The app wraps need and arrival-check calls in
 * [retryOnWifiLoss], which tries once more after the Wi-Fi drops (D-0225).
 */
class NeedClient(
    private val baseUrl: HttpUrl,
    private val apiKey: String,
    private val http: OkHttpClient,
    private val cfg: QueryConfig = QueryConfig(),
    private val sleep: (Long) -> Unit = Thread::sleep,
    private val clockNs: () -> Long = System::nanoTime,
) {
    fun need(req: NeedRequest): ServiceOutcome<NeedResponse> {
        val body = ContractJson.encodeToString(NeedRequest.serializer(), req).toRequestBody(JSON)
        return call(post("v1/need").post(body).build()) { Lenient.decodeFromString(NeedResponse.serializer(), it) }
    }

    fun verify(
        meta: VerifyMeta,
        jpeg: ByteArray,
    ): ServiceOutcome<VerifyResponse> {
        val body =
            MultipartBody
                .Builder()
                .setType(MultipartBody.FORM)
                .addFormDataPart("meta", ContractJson.encodeToString(VerifyMeta.serializer(), meta))
                .addFormDataPart("image", "frame.jpg", jpeg.toRequestBody(JPEG))
                .build()
        return call(post("v1/verify").post(body).build()) { Lenient.decodeFromString(VerifyResponse.serializer(), it) }
    }

    /** An arrival answer or a survey (S14.8, D-0221); the server answers 204 with no body. */
    fun feedback(req: FeedbackRequest): ServiceOutcome<Unit> {
        val body = ContractJson.encodeToString(FeedbackRequest.serializer(), req).toRequestBody(JSON)
        return call(post("v1/feedback").post(body).build()) { }
    }

    private fun post(path: String): Request.Builder = Request.Builder().url(baseUrl.resolve(path)!!).header("X-API-Key", apiKey)

    private fun <T> call(
        request: Request,
        decode: (String) -> T,
    ): ServiceOutcome<T> {
        var last: ServiceOutcome.Unavailable? = null
        for (attempt in 0..cfg.retries) {
            if (attempt > 0) sleep((cfg.backoffS * 2.0.pow(attempt - 1) * MS_PER_S).toLong())
            val t0 = clockNs()
            try {
                http.newCall(request).execute().use { r ->
                    val rtt = (clockNs() - t0) / NS_PER_MS
                    when (r.code) {
                        200, 204 -> {
                            return ServiceOutcome.Answer(decode(r.body.string()), rtt)
                        }

                        409 -> {
                            val conflict = Lenient.decodeFromString(MapVersionConflict.serializer(), r.body.string())
                            return ServiceOutcome.MapChanged(conflict.currentMapVersion)
                        }

                        503 -> {
                            last = ServiceOutcome.Unavailable(503, r.body.string().take(MAX_DETAIL))
                        }

                        else -> {
                            return ServiceOutcome.Rejected(r.code, r.body.string().take(MAX_DETAIL))
                        }
                    }
                }
            } catch (e: IOException) {
                return ServiceOutcome.Unavailable(null, e.javaClass.simpleName + (e.message?.let { ": $it" } ?: ""))
            }
        }
        return last!!
    }

    private companion object {
        val JSON = "application/json".toMediaType()
        val JPEG = "image/jpeg".toMediaType()
        const val MAX_DETAIL = 300
        const val MS_PER_S = 1000.0
        const val NS_PER_MS = 1e6
    }
}
