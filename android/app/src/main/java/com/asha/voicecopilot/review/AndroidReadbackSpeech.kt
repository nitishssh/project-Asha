package com.asha.voicecopilot.review

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import java.util.Locale

internal fun checkMalayalamSpeech(
    initResult: Int,
    checkLanguage: () -> Int,
    selectLanguage: () -> Int,
    registerListener: () -> Int
): SpeechAvailability {
    if (initResult != TextToSpeech.SUCCESS) return SpeechAvailability.ENGINE_UNAVAILABLE
    val supported = languageAvailability(checkLanguage())
    if (supported != SpeechAvailability.READY) return supported
    val selected = languageAvailability(selectLanguage())
    if (selected != SpeechAvailability.READY) return selected
    return if (registerListener() == TextToSpeech.SUCCESS) SpeechAvailability.READY
    else SpeechAvailability.ENGINE_UNAVAILABLE
}

private fun languageAvailability(result: Int): SpeechAvailability = when (result) {
    TextToSpeech.LANG_MISSING_DATA -> SpeechAvailability.MISSING_LANGUAGE_DATA
    TextToSpeech.LANG_NOT_SUPPORTED -> SpeechAvailability.LANGUAGE_UNSUPPORTED
    TextToSpeech.LANG_AVAILABLE, TextToSpeech.LANG_COUNTRY_AVAILABLE,
    TextToSpeech.LANG_COUNTRY_VAR_AVAILABLE -> SpeechAvailability.READY
    else -> SpeechAvailability.ENGINE_UNAVAILABLE
}

internal class AndroidReadbackSpeech(
    context: Context,
    private val onAvailability: (SpeechAvailability) -> Unit,
    private val onProgress: (String) -> Unit,
    private val onComplete: (String) -> Unit,
    private val onFailure: (String) -> Unit
) : ReadbackSpeech, AutoCloseable {
    private val main = Handler(Looper.getMainLooper())
    private var availability = SpeechAvailability.CHECKING
    private var closed = false
    private var queued: Pair<String, String>? = null
    private val engine = TextToSpeech(context.applicationContext) { result ->
        main.post { initialize(result) }
    }

    private val listener = object : UtteranceProgressListener() {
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
    }

    private fun initialize(result: Int) {
        if (closed) return
        val malayalam = Locale.forLanguageTag("ml-IN")
        availability = checkMalayalamSpeech(
            initResult = result,
            checkLanguage = { engine.isLanguageAvailable(malayalam) },
            selectLanguage = { engine.setLanguage(malayalam) },
            registerListener = { engine.setOnUtteranceProgressListener(listener) }
        )
        onAvailability(availability)
        val pending = queued
        queued = null
        pending?.let { (id, text) -> speak(id, text) }
    }

    override fun speak(id: String, text: String) {
        if (closed) return
        if (availability == SpeechAvailability.CHECKING) {
            queued = id to text
            return
        }
        if (availability != SpeechAvailability.READY || engine.speak(text, TextToSpeech.QUEUE_FLUSH, null, id) != TextToSpeech.SUCCESS) {
            onFailure(id)
        }
    }

    override fun stop() {
        queued = null
        if (availability == SpeechAvailability.READY) engine.stop()
    }

    override fun close() {
        if (closed) return
        stop()
        closed = true
        engine.shutdown()
    }
}
