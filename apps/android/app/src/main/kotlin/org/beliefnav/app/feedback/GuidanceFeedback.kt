package org.beliefnav.app.feedback

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.speech.tts.TextToSpeech
import android.view.accessibility.AccessibilityManager
import java.util.Locale

/**
 * Speech, earcons and haptics for guidance (UX.md sections 9 and 10). Speech
 * uses the phone's text-to-speech engine; when TalkBack runs, it reads the
 * live announcements instead, so the app does not speak twice.
 */
class GuidanceFeedback(
    context: Context,
    private val cfg: FeedbackConfig = FeedbackConfig(),
) : TextToSpeech.OnInitListener {
    private val tts = TextToSpeech(context.applicationContext, this)
    private var ready = false
    private val vibrator: Vibrator? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            context.getSystemService(VibratorManager::class.java)?.defaultVibrator
        } else {
            // API 30, the minimum: VibratorManager does not exist yet.
            @Suppress("DEPRECATION")
            context.getSystemService(Vibrator::class.java)
        }
    private val accessibility = context.getSystemService(AccessibilityManager::class.java)
    private val sounds = HashMap<Cue, ShortArray>()

    override fun onInit(status: Int) {
        ready = status == TextToSpeech.SUCCESS
        if (ready) tts.language = Locale.getDefault()
    }

    val talkBackOn: Boolean get() = accessibility?.isTouchExplorationEnabled == true

    fun speak(
        text: String,
        rate: Float,
    ) {
        if (!ready || talkBackOn) return
        tts.setSpeechRate(rate)
        tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, text.hashCode().toString())
    }

    fun cue(
        c: Cue,
        sound: Boolean,
        haptics: Boolean,
    ) {
        if (sound) play(sounds.getOrPut(c) { synthesize(earcon(c, cfg), cfg) })
        if (haptics) hapticPattern(c, cfg)?.let { vibrator?.vibrate(VibrationEffect.createWaveform(it, -1)) }
    }

    private fun play(samples: ShortArray) {
        val attrs =
            AudioAttributes
                .Builder()
                .setUsage(AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()
        val format =
            AudioFormat
                .Builder()
                .setSampleRate(cfg.sampleRate)
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                .build()
        val track =
            AudioTrack
                .Builder()
                .setAudioAttributes(attrs)
                .setAudioFormat(format)
                .setTransferMode(AudioTrack.MODE_STATIC)
                .setBufferSizeInBytes(samples.size * 2)
                .build()
        track.write(samples, 0, samples.size)
        track.setNotificationMarkerPosition(samples.size)
        track.setPlaybackPositionUpdateListener(
            object : AudioTrack.OnPlaybackPositionUpdateListener {
                override fun onMarkerReached(t: AudioTrack) = t.release()

                override fun onPeriodicNotification(t: AudioTrack) = Unit
            },
        )
        track.play()
    }

    fun release() {
        tts.stop()
        tts.shutdown()
    }
}
