package com.asha.voicecopilot.network

import com.asha.voicecopilot.voice.VoiceNetworkTimeouts
import okhttp3.OkHttpClient
import java.util.concurrent.TimeUnit

internal object BackendClient {
    val shared: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(VoiceNetworkTimeouts.CONNECT_TIMEOUT_SECONDS, TimeUnit.SECONDS)
        .readTimeout(VoiceNetworkTimeouts.READ_TIMEOUT_SECONDS, TimeUnit.SECONDS)
        .build()
}
