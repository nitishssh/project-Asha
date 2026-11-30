package com.asha.voicecopilot.voice

import com.asha.voicecopilot.audio.AudioConfig

class VoiceCaptureController(
    initialFields: Map<String, String> = emptyMap()
) {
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
        uiState = uiState.copy(
            mode = CaptureInputMode.TYPED_FALLBACK,
            isRecording = false,
            fallbackBannerMessage = "ASR timed out after ${VoiceNetworkTimeouts.READ_TIMEOUT_SECONDS}s — switched to typed input fallback; visit fields preserved."
        )
        return uiState
    }

    fun submitTypedFallback(
        utterance: String,
        onReadyForExtraction: (utterance: String, source: String) -> Unit
    ) {
        val cleaned = utterance.trim()
        require(cleaned.isNotEmpty()) { "Typed utterance must not be blank." }
        uiState = uiState.copy(
            mode = CaptureInputMode.TYPED_FALLBACK,
            lastUtterance = cleaned,
            inputSource = "typed"
        )
        onReadyForExtraction(cleaned, "typed")
    }
}
