package org.beliefnav.capture

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Handler
import android.os.HandlerThread

/**
 * Accelerometer (A), gyroscope (G) and magnetometer (M) at [rateHz] on their
 * own thread. Times are SensorEvent.timestamp, on the boot clock.
 */
class ImuLogger(
    context: Context,
    private val rateHz: Int,
    private val sink: (Char, Long, Float, Float, Float) -> Unit,
) {
    private val sensors = context.getSystemService(SensorManager::class.java)
    private val thread = HandlerThread("beliefnav-imu")
    private val codes = mapOf(Sensor.TYPE_ACCELEROMETER to 'A', Sensor.TYPE_GYROSCOPE to 'G', Sensor.TYPE_MAGNETIC_FIELD to 'M')

    private val listener =
        object : SensorEventListener {
            override fun onSensorChanged(e: SensorEvent) {
                val c = codes[e.sensor.type] ?: return
                sink(c, e.timestamp, e.values[0], e.values[1], e.values[2])
            }

            override fun onAccuracyChanged(
                sensor: Sensor,
                accuracy: Int,
            ) {}
        }

    /** Starts the sensors; returns the codes of those the phone has. */
    fun start(): List<Char> {
        thread.start()
        val handler = Handler(thread.looper)
        val periodUs = US_PER_S / rateHz
        return codes.mapNotNull { (type, code) ->
            sensors?.getDefaultSensor(type)?.let { s ->
                sensors.registerListener(listener, s, periodUs, handler)
                code
            }
        }
    }

    fun stop() {
        sensors?.unregisterListener(listener)
        thread.quitSafely()
        thread.join()
    }

    private companion object {
        const val US_PER_S = 1_000_000
    }
}
