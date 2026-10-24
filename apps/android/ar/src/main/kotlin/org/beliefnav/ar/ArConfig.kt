package org.beliefnav.ar

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/** Settings of the AR session and its measurements (docs/06 6, D-0066). */
@Serializable
data class ArConfig(
    /** Camera frame rate the session asks for. */
    @SerialName("target_fps") val targetFps: Int = 30,
    /** Routine queries use the largest CPU image the phone streams at the target rate (docs/06 6.2). */
    @SerialName("prefer_largest_cpu_image") val preferLargestCpuImage: Boolean = true,
    /** Autofocus helps reading door plates (test T3); ARCore's default is fixed focus. */
    @SerialName("auto_focus") val autoFocus: Boolean = true,
    /** Depth costs heat, so it stays off unless a mode needs it (docs/06 6.4). */
    val depth: Boolean = false,
    /** How often the pose display refreshes. */
    @SerialName("hud_period_ms") val hudPeriodMs: Long = 100,
    /** Camera frames in the statistics window of the report (30 s at 30 fps). */
    @SerialName("stats_window") val statsWindow: Int = 900,
    /** Forecast horizon of the thermal headroom reading. */
    @SerialName("thermal_forecast_s") val thermalForecastS: Int = 10,
    val capture: CaptureConfig = CaptureConfig(),
    val route: RouteStyle = RouteStyle(),
)
