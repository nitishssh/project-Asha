package com.asha.voicecopilot.voice

import com.asha.voicecopilot.audio.WavHeaderWriter
import com.asha.voicecopilot.network.BackendClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.util.concurrent.Executor
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

class VoiceCaptureNetworkTest {
    @get:Rule
    val server = MockWebServer()

    @get:Rule
    val temporaryFolder = TemporaryFolder()

    private val uiTasks = LinkedBlockingQueue<Runnable>()
    private val initialFields = mapOf("weight" to "2.9", "feeding_difficulty" to "absent")
    private val controller = VoiceCaptureController(
        initialFields,
        BackendClient.shared,
        Executor { uiTasks.add(it) }
    )
    private val updates = mutableListOf<VoiceCaptureUiState>()
    private val extracted = mutableListOf<Pair<String, String>>()

    @Test
    fun `shared client has 5 second connect and 15 second read timeouts`() {
        assertEquals(5_000, BackendClient.shared.connectTimeoutMillis)
        assertEquals(15_000, BackendClient.shared.readTimeoutMillis)
    }

    @Test
    fun `a prompt response uploads WAV and publishes the spoken transcript`() {
        server.enqueue(transcript("weight 2.9 kg"))
        submitRecording()

        assertTrue(controller.uiState.isTranscribing)
        assertEquals(1, updates.size)
        completeOnUiThread()

        val request = checkNotNull(server.takeRequest(2, TimeUnit.SECONDS))
        assertEquals("POST", request.method)
        assertEquals("/api/v1/voice/capture", request.path)
        assertTrue(request.getHeader("Content-Type").orEmpty().startsWith("multipart/form-data;"))
        val body = request.body.readUtf8()
        assertTrue(body.contains("name=\"input_mode\""))
        assertTrue(body.contains("\r\n\r\nvoice\r\n"))
        assertTrue(body.contains("name=\"audio_file\"; filename=\"observation.wav\""))
        assertTrue(body.contains("Content-Type: audio/wav"))
        assertTrue(body.contains("RIFF"))
        assertEquals(listOf("weight 2.9 kg" to "spoken"), extracted)
        assertEquals("weight 2.9 kg", controller.uiState.lastUtterance)
        assertEquals(CaptureInputMode.VOICE_PTT, controller.uiState.mode)
        assertFalse(controller.uiState.isTranscribing)
        assertEquals(initialFields, controller.uiState.preservedVisitFields)
    }

    @Test
    fun `a 20 second backend response times out around 15 seconds and preserves the draft`() {
        server.enqueue(transcript("late response").setHeadersDelay(20, TimeUnit.SECONDS))

        val startedAt = System.nanoTime()
        submitRecording()
        completeOnUiThread(23)
        val elapsedMillis = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - startedAt)

        assertTrue("Timeout was recorded after ${elapsedMillis}ms", elapsedMillis in 14_000..19_999)
        assertTimedOutWithDraftIntact()
        controller.submitTypedFallback("feeding difficulty absent") { utterance, source ->
            extracted.add(utterance to source)
        }
        assertEquals(listOf("feeding difficulty absent" to "typed"), extracted)
    }

    @Test
    fun `a backend gateway timeout switches to typed fallback`() {
        server.enqueue(MockResponse().setResponseCode(504).setBody("""{"detail":{"error":"asr_timeout"}}"""))

        submitRecording()
        completeOnUiThread()

        assertTimedOutWithDraftIntact()
    }

    @Test
    fun `a simulation response is not passed to extraction as speech`() {
        server.enqueue(MockResponse().setBody("""
            {"utterance":"placeholder","source":"spoken","transcriber":"simulation"}
        """.trimIndent()))

        submitRecording()
        completeOnUiThread()

        assertEquals(CaptureInputMode.TYPED_FALLBACK, controller.uiState.mode)
        assertFalse(controller.uiState.isTranscribing)
        assertEquals(initialFields, controller.uiState.preservedVisitFields)
        assertNull(controller.uiState.lastUtterance)
        assertTrue(extracted.isEmpty())
    }

    @Test
    fun `cancellation discards even a response already queued for the UI`() {
        server.enqueue(transcript("old observation"))
        val wav = submitRecording()
        val queued = checkNotNull(uiTasks.poll(5, TimeUnit.SECONDS))

        controller.cancelTranscription()
        server.enqueue(transcript("new observation"))
        controller.submitRecording(server.url("/"), wav, { updates.add(it) }) { utterance, source ->
            extracted.add(utterance to source)
        }
        queued.run()

        assertTrue(controller.uiState.isTranscribing)
        assertTrue(extracted.isEmpty())
        assertEquals(2, updates.size)

        completeOnUiThread()
        assertEquals(listOf("new observation" to "spoken"), extracted)
        assertEquals(initialFields, controller.uiState.preservedVisitFields)
    }

    private fun submitRecording() = temporaryFolder.newFile("observation.wav").also { wav ->
        wav.writeBytes(WavHeaderWriter.wrapPcmAsWav(ByteArray(3_200)))
        controller.submitRecording(server.url("/"), wav, { updates.add(it) }) { utterance, source ->
            extracted.add(utterance to source)
        }
    }

    private fun transcript(text: String) = MockResponse()
        .setHeader("Content-Type", "application/json")
        .setBody("""{"utterance":"$text","source":"spoken","transcriber":"google"}""")

    private fun completeOnUiThread(waitSeconds: Long = 5) =
        checkNotNull(uiTasks.poll(waitSeconds, TimeUnit.SECONDS)) { "Transcription did not complete" }.run()

    private fun assertTimedOutWithDraftIntact() {
        assertEquals(CaptureInputMode.TYPED_FALLBACK, controller.uiState.mode)
        assertFalse(controller.uiState.isTranscribing)
        assertEquals(initialFields, controller.uiState.preservedVisitFields)
        assertTrue(controller.uiState.fallbackBannerMessage.orEmpty().contains("timed out"))
        assertTrue(extracted.isEmpty())
    }
}
