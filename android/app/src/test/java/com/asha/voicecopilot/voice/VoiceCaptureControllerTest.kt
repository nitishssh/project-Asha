package com.asha.voicecopilot.voice

import com.asha.voicecopilot.audio.AudioConfig
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VoiceCaptureControllerTest {

    @Test
    fun `evaluateAsrGate selects VOICE_PTT when WER is at or below 0_15`() {
        val controller = VoiceCaptureController()
        val decision = controller.evaluateAsrGate(wer = 0.12)
        assertEquals(CaptureInputMode.VOICE_PTT, decision.mode)
    }

    @Test
    fun `evaluateAsrGate selects TYPED_FALLBACK when WER exceeds 0_15 or demo flag is set`() {
        val controller = VoiceCaptureController()
        val highWer = controller.evaluateAsrGate(wer = 0.18)
        assertEquals(CaptureInputMode.TYPED_FALLBACK, highWer.mode)

        val forced = controller.evaluateAsrGate(wer = 0.05, demoForceTypedFallback = true)
        assertEquals(CaptureInputMode.TYPED_FALLBACK, forced.mode)
    }

    @Test
    fun `RECORD_AUDIO is requested on demand at PTT start with PRD rationale`() {
        val controller = VoiceCaptureController()
        assertFalse(controller.uiState.hasRequestedRecordAudioPermission)

        val req = controller.requestPushToTalkStart(hasRecordAudioPermission = false)
        assertTrue(req.shouldRequestPermission)
        assertEquals(AudioConfig.RECORD_AUDIO_RATIONALE, req.rationale)
        assertTrue(controller.uiState.hasRequestedRecordAudioPermission)
        assertFalse(controller.uiState.isRecording)
    }

    @Test
    fun `onAsrTimeout switches to TYPED_FALLBACK and preserves in-progress visit fields`() {
        val controller = VoiceCaptureController(
            initialFields = mapOf("weight" to "2.9", "feeding_difficulty" to "absent")
        )
        val afterTimeout = controller.onAsrTimeout()

        assertEquals(CaptureInputMode.TYPED_FALLBACK, afterTimeout.mode)
        assertEquals("2.9", afterTimeout.preservedVisitFields["weight"])
        assertEquals("absent", afterTimeout.preservedVisitFields["feeding_difficulty"])

        var capturedUtterance = ""
        var capturedSource = ""
        controller.submitTypedFallback("temperature 36.8 C") { u, s ->
            capturedUtterance = u
            capturedSource = s
        }
        assertEquals("temperature 36.8 C", capturedUtterance)
        assertEquals("typed", capturedSource)
    }
}
