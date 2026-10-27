package org.beliefnav.net

import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.Base64
import java.util.concurrent.TimeUnit
import javax.net.SocketFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

/**
 * Where the BeliefNav server is and which public key it must present. The
 * server certificate is self-signed (D-0088), so the system trust store is
 * not used: a chain is accepted only when its leaf's public key matches a pin.
 */
data class ServerEndpoint(
    val baseUrl: HttpUrl,
    /** `sha256/<base64>` of the leaf's SubjectPublicKeyInfo, as `tools/server-health.sh` prints it. */
    val spkiPins: Set<String>,
    /** Opens the sockets; the app routes the campus server over Wi-Fi with a [WifiSocketFactory] (D-0225). */
    val sockets: SocketFactory = SocketFactory.getDefault(),
    /** The quick tunnel to fall back to off the campus Wi-Fi (D-0227); null keeps every call on this address. */
    val routes: ServerRoutes? = null,
) {
    companion object {
        /** The college server on the campus Wi-Fi (D-0081) and its key (D-0088). */
        val CAMPUS =
            ServerEndpoint(
                "https://10.127.10.230:8443/".toHttpUrl(),
                setOf("sha256/biLf1SgH2N1Vd4ZfZ2lWrDMo3DTy5sDz7oP8DmwVwHM="),
            )
    }
}

/** Trusts exactly the pinned public keys; validity dates are still checked. */
class PinnedTrustManager(
    private val pins: Set<String>,
) : X509TrustManager {
    override fun checkServerTrusted(
        chain: Array<out X509Certificate>,
        authType: String,
    ) {
        val leaf = chain.firstOrNull() ?: throw CertificateException("no certificate")
        leaf.checkValidity()
        if (spkiPin(leaf) !in pins) throw CertificateException("server key ${spkiPin(leaf)} is not pinned")
    }

    override fun checkClientTrusted(
        chain: Array<out X509Certificate>,
        authType: String,
    ): Unit = throw CertificateException("no client certificates")

    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()

    companion object {
        fun spkiPin(cert: X509Certificate): String =
            "sha256/" + Base64.getEncoder().encodeToString(MessageDigest.getInstance("SHA-256").digest(cert.publicKey.encoded))
    }
}

/**
 * An OkHttp client that talks only to [endpoint]'s pinned key. The hostname
 * check stays on: the certificate names the campus address and 127.0.0.1.
 * [connectTimeoutS] can be shorter than [timeoutS]: a model's answer may take
 * long once connected, but off campus the connection never comes. With
 * [ServerEndpoint.routes], a call the campus address cannot take goes to the
 * quick tunnel with the same timeouts (D-0227).
 */
fun pinnedClient(
    endpoint: ServerEndpoint,
    timeoutS: Double,
    connectTimeoutS: Double = timeoutS,
): OkHttpClient {
    val trust = PinnedTrustManager(endpoint.spkiPins)
    val tls = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), null) }
    val ms = (timeoutS * 1000).toLong()
    val builder =
        OkHttpClient
            .Builder()
            .socketFactory(endpoint.sockets)
            .sslSocketFactory(tls.socketFactory, trust)
            .connectTimeout((connectTimeoutS * 1000).toLong(), TimeUnit.MILLISECONDS)
            .readTimeout(ms, TimeUnit.MILLISECONDS)
            .writeTimeout(ms, TimeUnit.MILLISECONDS)
            .callTimeout(ms * 2, TimeUnit.MILLISECONDS)
    endpoint.routes?.let { routes ->
        builder.addInterceptor(TunnelFallback(routes, routes.tunnelClient(timeoutS, connectTimeoutS)))
        builder.addNetworkInterceptor(MarkOpened)
    }
    return builder.build()
}
