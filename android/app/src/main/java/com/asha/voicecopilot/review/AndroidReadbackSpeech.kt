package com.asha.voicecopilot.review

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import java.util.Locale

internal class AndroidReadbackSpeech(
    context: Context,
    private val onProgress: (String) -> Unit,
    private val onComplete: (String) -> Unit,
    private val onFailure: (String) -> Unit
) : ReadbackSpeech, AutoCloseable {
    private val main = Handler(Looper.getMainLooper())
    private var initialized = false
    private var available = false
    private var closed = false
    private var queued: Pair<String, String>? = null
    private val engine = TextToSpeech(context.applicationContext) { result ->
        main.post { initialize(result) }
    }

    private fun initialize(result: Int) {
        if (closed) return
        initialized = true
        val malayalam = Locale.forLanguageTag("ml-IN")
        available = result == TextToSpeech.SUCCESS &&
            engine.isLanguageAvailable(malayalam) >= TextToSpeech.LANG_AVAILABLE &&
            engine.setLanguage(malayalam) >= TextToSpeech.LANG_AVAILABLE &&
            engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(utteranceId: String) {
                    main.post { if (!closed) onProgress(utteranceId) }
                }

                override fun onRangeStart(utteranceId: String, start: Int, end: Int, frame: Int) {
                    main.post { if (!closed) onProgress(utteranceId) }
                }

                override fun onDone(utteranceId: String) {
                    main.post { if (!closed) onComplete(utteranceId) }
                }

                @Deprecated("Required by UtteranceProgressListener")
                override fun onError(utteranceId: String) {
                    main.post { if (!closed) onFailure(utteranceId) }
                }
            }) == TextToSpeech.SUCCESS
        val pending = queued
        queued = null
        pending?.let { (id, text) -> speak(id, text) }
    }

    override fun speak(id: String, text: String) {
        if (closed) return
        if (!initialized) {
            queued = id to text
            return
        }
        if (!available || engine.speak(text, TextToSpeech.QUEUE_FLUSH, null, id) != TextToSpeech.SUCCESS) {
            onFailure(id)
        }
    }

    override fun stop() {
        queued = null
        if (available) engine.stop()
    }

    override fun close() {
        if (closed) return
        stop()
        closed = true
        engine.shutdown()
    }
}
