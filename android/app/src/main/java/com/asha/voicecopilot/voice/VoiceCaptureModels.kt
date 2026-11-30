package com.asha.voicecopilot.voice

enum class CaptureInputMode {
    VOICE_PTT,
    TYPED_FALLBACK
}

data class AsrGateDecision(
    val wer: Double,
    val threshold: Double = 0.15,
    val mode: CaptureInputMode,
    val reason: String
)

data class PushToTalkPermissionRequest(
    val shouldRequestPermission: Boolean,
    val rationale: String? = null
)

data class VoiceCaptureUiState(
    val mode: CaptureInputMode = CaptureInputMode.VOICE_PTT,
    val isRecording: Boolean = false,
    val hasRequestedRecordAudioPermission: Boolean = false,
    val preservedVisitFields: Map<String, String> = emptyMap(),
    val fallbackBannerMessage: String? = null,
    val lastUtterance: String? = null,
    val inputSource: String = "spoken",
    val isTranscribing: Boolean = false
)

object VoiceNetworkTimeouts {
    const val CONNECT_TIMEOUT_SECONDS = 5L
    const val READ_TIMEOUT_SECONDS = 15L
}
