package com.asha.voicecopilot.audio

import java.io.File
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.ByteOrder

object WavHeaderWriter {

    fun buildHeader(
        pcmByteLength: Int,
        sampleRateHz: Int = AudioConfig.SAMPLE_RATE_HZ,
        channels: Int = AudioConfig.CHANNEL_COUNT,
        bitsPerSample: Int = AudioConfig.BITS_PER_SAMPLE
    ): ByteArray {
        require(pcmByteLength >= 0) { "pcmByteLength must be non-negative" }
        require(sampleRateHz > 0) { "sampleRateHz must be positive" }
        require(channels > 0) { "channels must be positive" }
        require(bitsPerSample == 16) { "Only 16-bit PCM is supported" }

        val blockAlign = (channels * bitsPerSample) / 8
        val byteRate = sampleRateHz * blockAlign
        val riffChunkSize = 36 + pcmByteLength

        val buffer = ByteBuffer.allocate(AudioConfig.WAV_HEADER_BYTES).order(ByteOrder.LITTLE_ENDIAN)
        // RIFF chunk descriptor
        buffer.put('R'.code.toByte())
        buffer.put('I'.code.toByte())
        buffer.put('F'.code.toByte())
        buffer.put('F'.code.toByte())
        buffer.putInt(riffChunkSize)
        buffer.put('W'.code.toByte())
        buffer.put('A'.code.toByte())
        buffer.put('V'.code.toByte())
        buffer.put('E'.code.toByte())

        // fmt sub-chunk
        buffer.put('f'.code.toByte())
        buffer.put('m'.code.toByte())
        buffer.put('t'.code.toByte())
        buffer.put(' '.code.toByte())
        buffer.putInt(16) // Subchunk1Size for PCM
        buffer.putShort(1.toShort()) // AudioFormat = 1 (PCM / LINEAR16)
        buffer.putShort(channels.toShort())
        buffer.putInt(sampleRateHz)
        buffer.putInt(byteRate)
        buffer.putShort(blockAlign.toShort())
        buffer.putShort(bitsPerSample.toShort())

        // data sub-chunk
        buffer.put('d'.code.toByte())
        buffer.put('a'.code.toByte())
        buffer.put('t'.code.toByte())
        buffer.put('a'.code.toByte())
        buffer.putInt(pcmByteLength)

        return buffer.array()
    }

    fun wrapPcmAsWav(pcmBytes: ByteArray): ByteArray {
        require(pcmBytes.size % 2 == 0) {
            "16-bit PCM byte array must have an even length (got ${pcmBytes.size})"
        }
        val totalSize = pcmBytes.size + AudioConfig.WAV_HEADER_BYTES
        require(totalSize <= AudioConfig.MAX_UPLOAD_BYTES) {
            "WAV payload ($totalSize bytes) exceeds MAX_UPLOAD_BYTES (${AudioConfig.MAX_UPLOAD_BYTES})"
        }
        val header = buildHeader(pcmBytes.size)
        return header + pcmBytes
    }

    fun writeHeaderToFile(file: File, pcmByteLength: Int) {
        val totalSize = pcmByteLength + AudioConfig.WAV_HEADER_BYTES
        require(totalSize <= AudioConfig.MAX_UPLOAD_BYTES) {
            "WAV file ($totalSize bytes) exceeds MAX_UPLOAD_BYTES (${AudioConfig.MAX_UPLOAD_BYTES})"
        }
        val header = buildHeader(pcmByteLength)
        RandomAccessFile(file, "rw").use { raf ->
            raf.seek(0L)
            raf.write(header)
        }
    }
}
