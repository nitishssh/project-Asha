package com.asha.voicecopilot.review

import android.speech.tts.TextToSpeech
import org.junit.Assert.assertEquals
import org.junit.Test

class AndroidReadbackSpeechTest {
    @Test
    fun engineInitializationFailureSkipsLanguageChecks() {
        assertEquals(
            SpeechAvailability.ENGINE_UNAVAILABLE,
            checkMalayalamSpeech(
                initResult = TextToSpeech.ERROR,
                checkLanguage = { error("Engine initialization failed") },
                selectLanguage = { error("Engine initialization failed") },
                registerListener = { error("Engine initialization failed") }
            )
        )
    }

    @Test
    fun missingLanguageDataSkipsLanguageSelection() {
        assertEquals(
            SpeechAvailability.MISSING_LANGUAGE_DATA,
            checkMalayalamSpeech(
                initResult = TextToSpeech.SUCCESS,
                checkLanguage = { TextToSpeech.LANG_MISSING_DATA },
                selectLanguage = { error("Malayalam data is absent") },
                registerListener = { error("Malayalam data is absent") }
            )
        )
    }

    @Test
    fun languageSelectionCanRejectTheLocaleAfterProbe() {
        assertEquals(
            SpeechAvailability.LANGUAGE_UNSUPPORTED,
            checkMalayalamSpeech(
                initResult = TextToSpeech.SUCCESS,
                checkLanguage = { TextToSpeech.LANG_COUNTRY_AVAILABLE },
                selectLanguage = { TextToSpeech.LANG_NOT_SUPPORTED },
                registerListener = { error("The selected locale is unsupported") }
            )
        )
    }

    @Test
    fun supportedLocaleIsReadyOnlyWhenListenerRegistrationSucceeds() {
        for ((result, availability) in listOf(
            TextToSpeech.SUCCESS to SpeechAvailability.READY,
            TextToSpeech.ERROR to SpeechAvailability.ENGINE_UNAVAILABLE
        )) {
            assertEquals(
                availability,
                checkMalayalamSpeech(
                    initResult = TextToSpeech.SUCCESS,
                    checkLanguage = { TextToSpeech.LANG_AVAILABLE },
                    selectLanguage = { TextToSpeech.LANG_COUNTRY_AVAILABLE },
                    registerListener = { result }
                )
            )
        }
    }
}
