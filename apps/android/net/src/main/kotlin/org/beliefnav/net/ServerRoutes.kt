package org.beliefnav.net

import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import org.beliefnav.contracts.api.HealthResponse
import org.beliefnav.contracts.config.QueryConfig
import java.io.IOException
import java.util.concurrent.Executor
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/** Which way the server calls go now (D-0227). */
enum class Route { CAMPUS, TUNNEL }

/**
 * The phone's two ways to the server (D-0227). The first is the campus address over the Wi-Fi (D-0225).
 * The second is the Cloudflare quick tunnel over whatever network Android chooses, for when the phone has
 * no Wi-Fi or the campus address does not open a connection. Calls stay on the tunnel once there, and the
 * campus path is checked again in the background: at every Wi-Fi change and every
 * [QueryConfig.tunnelRecheckS] while the phone has a Wi-Fi. The tunnel's address changes whenever it
 * restarts, so each check on the campus path reads it from `/healthz`, also every
 * [QueryConfig.tunnelRefreshS] while the campus path carries the calls; a new address goes to [onLearned]
 * for the app to keep. Clients built by [pinnedClient] for [endpoint] follow these routes.
 */
class ServerRoutes(
    private val campus: ServerEndpoint,
    private val wifi: WifiRoute,
    private val cfg: QueryConfig = QueryConfig(),
    private val onLearned: (String) -> Unit = {},
    /** The tunnel's TLS is Cloudflare's, so the system trust store checks it, not the campus pin. */
    private val tunnelHttp: OkHttpClient = OkHttpClient(),
    private val background: Executor = Executors.newSingleThreadExecutor { Thread(it, "server-routes").apply { isDaemon = true } },
    private val clockNs: () -> Long = System::nanoTime,
    private val health: () -> HealthResponse = {
        LocalizeClient(campus.baseUrl, "", pinnedClient(campus, cfg.timeoutS), cfg).health()
    },
) {
    /** The campus endpoint whose clients fall back to the tunnel. */
    val endpoint: ServerEndpoint get() = campus.copy(routes = this)

    @Volatile private var tunnel: HttpUrl? = null
    private val lock = Any()
    private var campusDownAtNs: Long? = null
    private var lastWifi: Any? = null
    private var lastCheckNs: Long? = null
    private var lastLearnNs: Long? = null
    private val checking = AtomicBoolean(false)

    /** The tunnel's address, or null while none is known. */
    val tunnelUrl: String? get() = tunnel?.toString()

    fun hasTunnel(): Boolean = tunnel != null

    /** Sets the address kept by the app or pasted in Developer settings; false for anything but a quick tunnel. */
    fun setTunnel(url: String?): Boolean {
        if (url == null) {
            tunnel = null
            return true
        }
        tunnel = tunnelUrlOrNull(url) ?: return false
        return true
    }

    /** The route the next call takes, without starting a check. */
    fun route(): Route =
        synchronized(lock) {
            if (tunnel != null && (wifi.sockets() == null || campusDownAtNs != null)) Route.TUNNEL else Route.CAMPUS
        }

    /** Checks the campus path and reads the tunnel's address; the app calls it once at start. */
    fun start() = check()

    internal fun tunnelBase(): HttpUrl? = tunnel

    /** Whether this call should go to the tunnel; starts a background check when one is due. */
    internal fun preferTunnel(): Boolean {
        val now = clockNs()
        val w = wifi.sockets()
        val due: Boolean
        val viaTunnel: Boolean
        synchronized(lock) {
            if (w == null) {
                // Without a Wi-Fi the campus address is out of reach; when one comes back, a check decides.
                lastWifi = null
                if (campusDownAtNs == null) campusDownAtNs = now
                return tunnel != null
            }
            val changed = w !== lastWifi
            lastWifi = w
            val down = campusDownAtNs != null
            // On the tunnel, look for the campus path again; on the campus path, read the tunnel's address again.
            val (since, periodS) = if (down) lastCheckNs to cfg.tunnelRecheckS else lastLearnNs to cfg.tunnelRefreshS
            due = changed || elapsedS(since, now) >= periodS
            viaTunnel = down && tunnel != null
        }
        if (due) check()
        return viaTunnel
    }

    /** The campus connection did not open: later calls take the tunnel until a check finds the campus path. */
    internal fun campusFailed() {
        synchronized(lock) {
            if (campusDownAtNs == null) campusDownAtNs = clockNs()
            lastCheckNs = clockNs()
        }
    }

    internal fun campusAnswered() {
        synchronized(lock) { campusDownAtNs = null }
    }

    /** A client for the tunnel with a campus client's timeouts, sharing one connection pool. */
    internal fun tunnelClient(
        timeoutS: Double,
        connectTimeoutS: Double,
    ): OkHttpClient {
        val ms = (timeoutS * MS_PER_S).toLong()
        return tunnelHttp
            .newBuilder()
            .connectTimeout((connectTimeoutS * MS_PER_S).toLong(), TimeUnit.MILLISECONDS)
            .readTimeout(ms, TimeUnit.MILLISECONDS)
            .writeTimeout(ms, TimeUnit.MILLISECONDS)
            .callTimeout(ms * 2, TimeUnit.MILLISECONDS)
            .build()
    }

    private fun check() {
        if (!checking.compareAndSet(false, true)) return
        synchronized(lock) {
            lastCheckNs = clockNs()
            lastWifi = wifi.sockets()
        }
        background.execute {
            try {
                // Without a Wi-Fi there is no campus path to check.
                if (wifi.sockets() != null) learn(runCatching(health).getOrNull())
            } finally {
                checking.set(false)
            }
        }
    }

    private fun learn(h: HealthResponse?) {
        if (h == null) {
            synchronized(lock) { if (campusDownAtNs == null) campusDownAtNs = clockNs() }
            return
        }
        synchronized(lock) {
            campusDownAtNs = null
            lastLearnNs = clockNs()
        }
        val fresh = h.tunnelUrl?.let(::tunnelUrlOrNull) ?: return
        if (fresh != tunnel) {
            tunnel = fresh
            onLearned(fresh.toString())
        }
    }

    private fun elapsedS(
        sinceNs: Long?,
        nowNs: Long,
    ): Double = if (sinceNs == null) Double.POSITIVE_INFINITY else (nowNs - sinceNs) / NS_PER_S

    companion object {
        /** Quick tunnels are named `<four words>.trycloudflare.com` (`TunnelConfig.host_suffix` on the server). */
        const val TUNNEL_HOST_SUFFIX = ".trycloudflare.com"
        private val LABEL = Regex("^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
        private const val MS_PER_S = 1000.0
        private const val NS_PER_S = 1e9

        /** The address of a quick tunnel (`https://<name>.trycloudflare.com/`), or null for anything else. */
        fun tunnelUrlOrNull(url: String): HttpUrl? {
            val u = url.trim().toHttpUrlOrNull() ?: return null
            val name = u.host.removeSuffix(TUNNEL_HOST_SUFFIX)
            val ok = u.isHttps && name != u.host && LABEL.matches(name) && u.username.isEmpty() && u.password.isEmpty()
            return if (ok) {
                u
                    .newBuilder()
                    .encodedPath("/")
                    .query(null)
                    .fragment(null)
                    .build()
            } else {
                null
            }
        }
    }
}

/**
 * Sends a campus call on to the tunnel when [ServerRoutes] says so, or when its campus connection never
 * opened. A call whose connection opened is never sent again: the server may already have it.
 */
internal class TunnelFallback(
    private val routes: ServerRoutes,
    private val tunnel: OkHttpClient,
) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        val viaTunnel = routes.preferTunnel()
        val base = routes.tunnelBase() ?: return chain.proceed(request)
        if (viaTunnel) return tunnel.newCall(request.onto(base)).execute()
        val opened = Opened()
        return try {
            chain.proceed(request.newBuilder().tag(Opened::class.java, opened).build()).also { routes.campusAnswered() }
        } catch (e: IOException) {
            if (opened.value) throw e
            routes.campusFailed()
            tunnel.newCall(request.onto(base)).execute()
        }
    }

    private fun Request.onto(base: HttpUrl): Request =
        newBuilder()
            .url(
                url
                    .newBuilder()
                    .scheme(base.scheme)
                    .host(base.host)
                    .port(base.port)
                    .build(),
            ).build()
}

/** Set once a campus connection is open, by the network interceptor that runs only then. */
internal class Opened {
    @Volatile var value = false
}

internal object MarkOpened : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        chain.request().tag(Opened::class.java)?.value = true
        return chain.proceed(chain.request())
    }
}
