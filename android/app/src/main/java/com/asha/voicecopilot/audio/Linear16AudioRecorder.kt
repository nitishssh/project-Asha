package com.asha.voicecopilot.audio

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.atomic.AtomicBoolean

private const val AUDIO_SOURCE_MIC = 1 // Standard Android MIC source constant

sealed class RecordingResult {
    data class Success(
        val wavFile: File,
        val durationMs: Long,
        val byteSize: Int
    ) : RecordingResult()

    data class Error(
        val code: String,
        val message: String
    ) : RecordingResult()
}

/**
 * Push-to-talk LINEAR16 WAV recorder backed by Android's AudioRecord API.
 * Produces 16000 Hz, 1-channel, 16-bit PCM with a 44-byte RIFF/WAVE header.
 */
class Linear16AudioRecorder(private val outputDir: File) {

    private val isRecording = AtomicBoolean(false)
    private val isCancelled = AtomicBoolean(false)
    private var workerThread: Thread? = null
    private var activeFile: File? = null
    private var lastResult: RecordingResult? = null

    @SuppressLint("MissingPermission")
    fun startRecording(): Boolean {
        if (!isRecording.compareAndSet(false, true)) {
            return false
        }
        isCancelled.set(false)
        lastResult = null

        val minBuf = AudioRecord.getMinBufferSize(
            AudioConfig.SAMPLE_RATE_HZ,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT
        )
        if (minBuf == AudioRecord.ERROR || minBuf == AudioRecord.ERROR_BAD_VALUE) {
            isRecording.set(false)
            lastResult = RecordingResult.Error("audio_init_failed", "Invalid AudioRecord buffer size.")
            return false
        }

        val bufferSize = maxOf(minBuf * 2, 4096)
        val outFile = File(outputDir, "ptt_${System.currentTimeMillis()}.wav")
        activeFile = outFile

        workerThread = Thread({
            var audioRecord: AudioRecord? = null
            var totalPcmBytes = 0
            try {
                audioRecord = AudioRecord(
                    AUDIO_SOURCE_MIC,
                    AudioConfig.SAMPLE_RATE_HZ,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT,
                    bufferSize
                )
                if (audioRecord.state != AudioRecord.STATE_INITIALIZED) {
                    outFile.delete()
                    lastResult = RecordingResult.Error(
                        "audio_init_failed",
                        "AudioRecord failed to initialize."
                    )
                    return@Thread
                }

                FileOutputStream(outFile).use { fos ->
                    // Reserve 44-byte WAV header; populated after capture completes.
                    fos.write(ByteArray(AudioConfig.WAV_HEADER_BYTES))
                    val chunk = ByteArray(bufferSize)
                    audioRecord.startRecording()

                    while (isRecording.get() && !isCancelled.get()) {
                        val remaining = AudioConfig.MAX_PCM_BYTES - totalPcmBytes
                        if (remaining <= 0) {
                            isRecording.set(false)
                            break
                        }
                        val toRead = minOf(chunk.size, remaining)
                        val bytesRead = audioRecord.read(chunk, 0, toRead, AudioRecord.READ_BLOCKING)
                        if (bytesRead > 0) {
                            fos.write(chunk, 0, bytesRead)
                            totalPcmBytes += bytesRead
                        } else if (bytesRead < 0) {
                            throw IllegalStateException("AudioRecord.read error code: $bytesRead")
                        }
                    }
                }

                if (isCancelled.get() || totalPcmBytes == 0) {
                    outFile.delete()
                    lastResult = RecordingResult.Error(
                        if (isCancelled.get()) "recording_cancelled" else "empty_recording",
                        if (isCancelled.get()) "Recording cancelled; audio discarded." else "No audio captured."
                    )
                    return@Thread
                }

                // Ensure even byte count for 16-bit PCM
                if (totalPcmBytes % 2 != 0) {
                    totalPcmBytes -= 1
                }
                WavHeaderWriter.writeHeaderToFile(outFile, totalPcmBytes)
                val durationMs = (totalPcmBytes.toLong() * 1000L) / AudioConfig.BYTE_RATE
                lastResult = RecordingResult.Success(
                    wavFile = outFile,
                    durationMs = durationMs,
                    byteSize = totalPcmBytes + AudioConfig.WAV_HEADER_BYTES
                )
            } catch (e: Exception) {
                outFile.delete()
                lastResult = RecordingResult.Error(
                    "recording_failed",
                    e.message ?: "Unexpected AudioRecord failure."
                )
            } finally {
                isRecording.set(false)
                try {
                    if (audioRecord?.recordingState == AudioRecord.RECORDSTATE_RECORDING) {
                        audioRecord.stop()
                    }
                } catch (_: Exception) {
                    // Ignore stop errors during cleanup
                }
                audioRecord?.release()
            }
        }, "asha-linear16-recorder")

        workerThread?.start()
        return true
    }

    fun stopRecording(): RecordingResult {
        isRecording.set(false)
        workerThread?.join(2_000)
        return lastResult ?: RecordingResult.Error("recording_failed", "No recording result available.")
    }

    fun cancelRecording() {
        isCancelled.set(true)
        isRecording.set(false)
        workerThread?.join(2_000)
        activeFile?.delete()
        activeFile = null
    }
}
