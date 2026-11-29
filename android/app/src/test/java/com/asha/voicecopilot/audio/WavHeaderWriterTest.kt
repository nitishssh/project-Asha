package com.asha.voicecopilot.audio

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import java.nio.ByteBuffer
import java.nio.ByteOrder

class WavHeaderWriterTest {

    @Test
    fun `buildHeader produces exact 44-byte little-endian LINEAR16 16kHz mono header`() {
        val pcmLength = 32_000 // 1 second
        val header = WavHeaderWriter.buildHeader(pcmLength)

        assertEquals(44, header.size)
        assertArrayEquals("RIFF".toByteArray(Charsets.US_ASCII), header.copyOfRange(0, 4))
        assertArrayEquals("WAVE".toByteArray(Charsets.US_ASCII), header.copyOfRange(8, 12))
        assertArrayEquals("fmt ".toByteArray(Charsets.US_ASCII), header.copyOfRange(12, 16))
        assertArrayEquals("data".toByteArray(Charsets.US_ASCII), header.copyOfRange(36, 40))

        val bb = ByteBuffer.wrap(header).order(ByteOrder.LITTLE_ENDIAN)
        assertEquals(36 + pcmLength, bb.getInt(4))     // ChunkSize
        assertEquals(16, bb.getInt(16))                 // Subchunk1Size (PCM)
        assertEquals(1.toShort(), bb.getShort(20))      // AudioFormat (1 = PCM)
        assertEquals(1.toShort(), bb.getShort(22))      // NumChannels (1 = mono)
        assertEquals(16_000, bb.getInt(24))             // SampleRate
        assertEquals(32_000, bb.getInt(28))             // ByteRate
        assertEquals(2.toShort(), bb.getShort(32))      // BlockAlign
        assertEquals(16.toShort(), bb.getShort(34))     // BitsPerSample
        assertEquals(pcmLength, bb.getInt(40))          // Subchunk2Size
    }

    @Test
    fun `wrapPcmAsWav rejects oversized PCM payloads exceeding MAX_UPLOAD_BYTES`() {
        val oversized = ByteArray(AudioConfig.MAX_UPLOAD_BYTES - 40) // +44 header > 2,000,000
        assertThrows(IllegalArgumentException::class.java) {
            WavHeaderWriter.wrapPcmAsWav(oversized)
        }
    }

    @Test
    fun `wrapPcmAsWav rejects odd-length PCM buffers`() {
        val oddPcm = ByteArray(101)
        assertThrows(IllegalArgumentException::class.java) {
            WavHeaderWriter.wrapPcmAsWav(oddPcm)
        }
    }
}
