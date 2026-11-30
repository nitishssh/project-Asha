package com.asha.voicecopilot.audio

object AudioConfig {
    const val SAMPLE_RATE_HZ = 16_000
    const val CHANNEL_COUNT = 1
    const val BITS_PER_SAMPLE = 16
    const val BYTE_RATE = 32_000 // 16000 * 1 * 2
    const val WAV_HEADER_BYTES = 44
    const val MAX_DURATION_SECONDS = 60
    const val MAX_UPLOAD_BYTES = 2_000_000
    const val MAX_PCM_BYTES = 1_920_000 // 60s * 32,000 bytes/sec
    const val RECORD_AUDIO_RATIONALE =
        "Voice recording is used only during push-to-talk. Audio is not stored or transmitted without your review."
}
