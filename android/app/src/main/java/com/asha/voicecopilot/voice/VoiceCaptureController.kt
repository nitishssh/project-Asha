package com.asha.voicecopilot.voice

import android.os.Handler
import android.os.Looper
import com.asha.voicecopilot.audio.AudioConfig
import com.asha.voicecopilot.network.BackendClient
import okhttp3.Call
import okhttp3.Callback
import okhttp3.HttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.Response
import org.json.JSONException
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.SocketTimeoutException
import java.util.concurrent.Executor

/** Own one controller per visit and cancel pending transcription when leaving the visit. */
class VoiceCaptureController internal constructor(
    initialFields: Map<String, String>,
    private val backendCalls: Call.Factory,
    private val uiExecutor: Executor
) {
    constructor(initialFields: Map<String, String> = emptyMap()) : this(
        initialFields,
        BackendClient.shared,
        Executor { Handler(Looper.getMainLooper()).post(it) }
    )

    private var pendingTranscription: Call? = null
    companion object {
        const val WER_THRESHOLD = 0.15
    }

    var uiState: VoiceCaptureUiState = VoiceCaptureUiState(
        preservedVisitFields = initialFields.toMap()
    )
        private set

    fun evaluateAsrGate(
        wer: Double,
        demoForceTypedFallback: Boolean = false
    ): AsrGateDecision {
        val decision = if (demoForceTypedFallback) {
            AsrGateDecision(
                wer = wer,
                threshold = WER_THRESHOLD,
                mode = CaptureInputMode.TYPED_FALLBACK,
                reason = "Demo typed-fallback flag enabled without code changes."
            )
        } else if (wer > WER_THRESHOLD) {
            AsrGateDecision(
                wer = wer,
                threshold = WER_THRESHOLD,
                mode = CaptureInputMode.TYPED_FALLBACK,
                reason = "ASR WER ($wer) exceeds 15% threshold ($WER_THRESHOLD)."
            )
        } else {
            AsrGateDecision(
                wer = wer,
                threshold = WER_THRESHOLD,
                mode = CaptureInputMode.VOICE_PTT,
                reason = "ASR WER ($wer) is within 15% threshold."
            )
        }

        if (decision.mode == CaptureInputMode.TYPED_FALLBACK) cancelTranscription()
        uiState = uiState.copy(
            mode = decision.mode,
            fallbackBannerMessage = if (decision.mode == CaptureInputMode.TYPED_FALLBACK) decision.reason else null
        )
        return decision
    }

    /**
     * Requests RECORD_AUDIO only when the ASHA explicitly taps Push-to-Talk, never on launch.
     */
    fun requestPushToTalkStart(hasRecordAudioPermission: Boolean): PushToTalkPermissionRequest {
        cancelTranscription()
        if (!hasRecordAudioPermission) {
            uiState = uiState.copy(
                hasRequestedRecordAudioPermission = true,
                isRecording = false
            )
            return PushToTalkPermissionRequest(
                shouldRequestPermission = true,
                rationale = AudioConfig.RECORD_AUDIO_RATIONALE
            )
        }
        uiState = uiState.copy(
            mode = CaptureInputMode.VOICE_PTT,
            isRecording = true
        )
        return PushToTalkPermissionRequest(shouldRequestPermission = false)
    }

    fun updateInProgressField(fieldName: String, value: String) {
        val next = uiState.preservedVisitFields.toMutableMap()
        next[fieldName] = value
        uiState = uiState.copy(preservedVisitFields = next)
    }

    /**
     * CAP6:asr-timeout:recovery — switches to typed fallback while preserving 100% of visit fields.
     */
    fun onAsrTimeout(): VoiceCaptureUiState {
        cancelTranscription()
        uiState = uiState.copy(
            mode = CaptureInputMode.TYPED_FALLBACK,
            isRecording = false,
            fallbackBannerMessage = "Speech recognition timed out. Type the observation to continue."
        )
        return uiState
    }

    /**
     * Uploads the recorded WAV to the capture endpoint. Invoke on the main thread.
     * Cancel the transcription when the screen leaves this visit.
     */
    fun submitRecording(
        backendBaseUrl: HttpUrl,
        wavFile: File,
        onStateChanged: (VoiceCaptureUiState) -> Unit,
        onReadyForExtraction: (utterance: String, source: String) -> Unit
    ) {
        cancelTranscription()
        val endpoint = backendBaseUrl.newBuilder()
            .addPathSegments("api/v1/voice/capture")
            .build()
        val body = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("input_mode", "voice")
            .addFormDataPart("audio_file", wavFile.name, wavFile.asRequestBody("audio/wav".toMediaType()))
            .build()
        val request = Request.Builder().url(endpoint).post(body).build()
        val call = backendCalls.newCall(request)
        pendingTranscription = call
        uiState = uiState.copy(isRecording = false, isTranscribing = true, fallbackBannerMessage = null)
        onStateChanged(uiState)

        call.enqueue(object : Callback {
            private fun finish(completion: () -> Unit) {
                uiExecutor.execute {
                    if (pendingTranscription !== call || call.isCanceled()) return@execute
                    pendingTranscription = null
                    uiState = uiState.copy(isTranscribing = false)
                    completion()
                    onStateChanged(uiState)
                }
            }

            override fun onFailure(call: Call, e: IOException) {
                finish { recover(e is SocketTimeoutException) }
            }

            override fun onResponse(call: Call, response: Response) {
                try {
                    val transcript = response.use {
                        if (!it.isSuccessful) {
                            finish { recover(it.code == 504) }
                            return
                        }
                        val payload = JSONObject(it.body?.string().orEmpty())
                        if (payload.optString("source") != "spoken" ||
                            payload.optString("transcriber") == "simulation"
                        ) {
                            null
                        } else {
                            (payload.opt("utterance") as? String)?.trim()?.takeIf(String::isNotEmpty)
                        }
                    }
                    if (transcript == null) {
                        finish { recover(false) }
                        return
                    }
                    finish {
                        uiState = uiState.copy(
                            mode = CaptureInputMode.VOICE_PTT,
                            lastUtterance = transcript,
                            inputSource = "spoken",
                            fallbackBannerMessage = null
                        )
                        onReadyForExtraction(transcript, "spoken")
                    }
                } catch (e: IOException) {
                    finish { recover(e is SocketTimeoutException) }
                } catch (_: JSONException) {
                    finish { recover(false) }
                }
            }
        })
    }

    fun cancelTranscription() {
        val pending = pendingTranscription ?: return
        pendingTranscription = null
        pending.cancel()
        uiState = uiState.copy(isTranscribing = false)
    }

    private fun recover(timedOut: Boolean) {
        if (timedOut) {
            onAsrTimeout()
            return
        }
        uiState = uiState.copy(
            mode = CaptureInputMode.TYPED_FALLBACK,
            fallbackBannerMessage = "Speech recognition is unavailable. Type the observation to continue."
        )
    }

    fun submitTypedFallback(
        utterance: String,
        onReadyForExtraction: (utterance: String, source: String) -> Unit
    ) {
        val cleaned = utterance.trim()
        require(cleaned.isNotEmpty()) { "Typed utterance must not be blank." }
        cancelTranscription()
        uiState = uiState.copy(
            mode = CaptureInputMode.TYPED_FALLBACK,
            lastUtterance = cleaned,
            inputSource = "typed"
        )
        onReadyForExtraction(cleaned, "typed")
    }
}
