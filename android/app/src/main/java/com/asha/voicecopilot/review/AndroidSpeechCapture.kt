package com.asha.voicecopilot.review

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer

internal class AndroidSpeechCapture(
    context: Context,
    private val onState: (String) -> Unit,
    private val onTranscript: (String) -> Unit,
    private val onError: (String) -> Unit
) : AutoCloseable {
    private val appContext = context.applicationContext
    private var recognizer: SpeechRecognizer? = null

    fun start(languageTag: String = "ml-IN") {
        if (!SpeechRecognizer.isRecognitionAvailable(appContext)) {
            onError("Speech recognition is not available on this device. Use a typed note instead.")
            return
        }

        recognizer?.destroy()
        recognizer = SpeechRecognizer.createSpeechRecognizer(appContext).apply {
            setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) = onState("listening")
                override fun onBeginningOfSpeech() = onState("listening")
                override fun onEndOfSpeech() = onState("processing")

                override fun onResults(results: Bundle?) {
                    val text = results
                        ?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        ?.firstOrNull()
                        .orEmpty()
                    if (text.isBlank()) {
                        onError("I could not hear a note. Try again or use a typed note.")
                    } else {
                        onTranscript(text)
                        onState("transcribed")
                    }
                }

                override fun onError(error: Int) =
                    onError("Speech recognition stopped. Try again or use a typed note.")

                override fun onRmsChanged(rmsdB: Float) = Unit
                override fun onBufferReceived(buffer: ByteArray?) = Unit
                override fun onPartialResults(partialResults: Bundle?) = Unit
                override fun onEvent(eventType: Int, params: Bundle?) = Unit
            })

            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(
                    RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                    RecognizerIntent.LANGUAGE_MODEL_FREE_FORM
                )
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, languageTag)
                putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            }
            startListening(intent)
        }
        onState("starting")
    }

    fun stop() {
        recognizer?.stopListening()
    }

    override fun close() {
        recognizer?.destroy()
        recognizer = null
    }
}
