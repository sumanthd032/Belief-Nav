package org.beliefnav.net

import org.beliefnav.contracts.config.QueryConfig
import java.net.InetAddress
import java.net.Socket
import javax.net.SocketFactory

/**
 * The phone's Wi-Fi as the server calls see it (D-0225). The campus server is
 * reachable only over the campus Wi-Fi (D-0081), so its sockets are opened on
 * the Wi-Fi network even when Android has moved the default network to mobile
 * data. The app implements this over ConnectivityManager; tests use a fake.
 */
interface WifiRoute {
    /** Socket factory of the current Wi-Fi network, or null without one. */
    fun sockets(): SocketFactory?

    /** Blocks up to [timeoutMs] until the phone has a Wi-Fi network; false if none came. */
    fun await(timeoutMs: Long): Boolean
}

/** Opens each socket on the [route]'s current Wi-Fi network, or as the system would without one. */
class WifiSocketFactory(
    private val route: WifiRoute,
) : SocketFactory() {
    private fun current(): SocketFactory = route.sockets() ?: getDefault()

    override fun createSocket(): Socket = current().createSocket()

    override fun createSocket(
        host: String,
        port: Int,
    ): Socket = current().createSocket(host, port)

    override fun createSocket(
        host: String,
        port: Int,
        localHost: InetAddress,
        localPort: Int,
    ): Socket = current().createSocket(host, port, localHost, localPort)

    override fun createSocket(
        host: InetAddress,
        port: Int,
    ): Socket = current().createSocket(host, port)

    override fun createSocket(
        address: InetAddress,
        port: Int,
        localAddress: InetAddress,
        localPort: Int,
    ): Socket = current().createSocket(address, port, localAddress, localPort)
}

/**
 * Runs [attempt] once more when the Wi-Fi dropped or changed access point
 * under it (D-0225): the phone was on Wi-Fi, and the attempt failed on the
 * network within [QueryConfig.wifiRetryMaxElapsedS]. The retry waits
 * [QueryConfig.wifiRetrySettleS] for the phone to notice the loss, then up to
 * [QueryConfig.wifiReturnWaitS] for Wi-Fi to come back. Without Wi-Fi at the
 * start (off campus on mobile data), after a slow failure (the model's long
 * wait) and for any HTTP answer, the outcome stays final at once (D-0213).
 * When [canFallBack] (a tunnel address is known, D-0227), the retry does not
 * wait for the Wi-Fi: its call goes to the quick tunnel if the campus path is
 * still gone.
 */
fun <T> retryOnWifiLoss(
    route: WifiRoute,
    cfg: QueryConfig,
    canFallBack: () -> Boolean = { false },
    sleep: (Long) -> Unit = Thread::sleep,
    clockNs: () -> Long = System::nanoTime,
    attempt: () -> ServiceOutcome<T>,
): ServiceOutcome<T> {
    if (route.sockets() == null) return attempt()
    val t0 = clockNs()
    val out = attempt()
    val fast = (clockNs() - t0) / NS_PER_S < cfg.wifiRetryMaxElapsedS
    if (out !is ServiceOutcome.Unavailable || out.status != null || !fast) return out
    sleep((cfg.wifiRetrySettleS * MS_PER_S).toLong())
    if (!canFallBack() && !route.await((cfg.wifiReturnWaitS * MS_PER_S).toLong())) return out
    return attempt()
}

private const val NS_PER_S = 1e9
private const val MS_PER_S = 1000.0
