package com.asha.voicecopilot.persona

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class DemoPersonaNavigatorTest {

    @Test
    fun `rural ASHA reaches VOICE_CAPTURE in at most 2 taps from DEMO_ENTRY`() {
        val navigator = DemoPersonaNavigator()
        val afterTap1 = navigator.selectPersona("demo_rural_1")
        assertEquals(AppScreen.DAY_PLAN, afterTap1.currentScreen)
        assertEquals(1, afterTap1.tapCountFromAppOpen)
        assertTrue(afterTap1.activePersona!!.isDemo)

        val afterTap2 = navigator.openVoiceCaptureForCurrentPatient()
        assertEquals(AppScreen.VOICE_CAPTURE, afterTap2.currentScreen)
        assertTrue(afterTap2.tapCountFromAppOpen <= DemoPersonaNavigator.MAX_TAPS_TO_VOICE_CAPTURE)
        assertEquals(2, afterTap2.tapCountFromAppOpen)
    }

    @Test
    fun `urban ASHA reaches VOICE_CAPTURE in at most 2 taps from DEMO_ENTRY`() {
        val navigator = DemoPersonaNavigator()
        navigator.selectPersona("demo_urban_1")
        val afterTap2 = navigator.openVoiceCaptureForCurrentPatient()
        assertEquals(AppScreen.VOICE_CAPTURE, afterTap2.currentScreen)
        assertEquals("U002", afterTap2.activePatientRef)
        assertTrue(afterTap2.tapCountFromAppOpen <= DemoPersonaNavigator.MAX_TAPS_TO_VOICE_CAPTURE)
    }

    @Test
    fun `unknown persona throws IllegalArgumentException`() {
        val navigator = DemoPersonaNavigator()
        assertThrows(IllegalArgumentException::class.java) {
            navigator.selectPersona("unknown_persona")
        }
    }
}
