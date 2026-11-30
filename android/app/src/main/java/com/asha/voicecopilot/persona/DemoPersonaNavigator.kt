package com.asha.voicecopilot.persona

class DemoPersonaNavigator {

    companion object {
        const val MAX_TAPS_TO_VOICE_CAPTURE = 2

        val BUILTIN_PERSONAS = listOf(
            DemoPersona(
                personaId = "demo_rural_1",
                displayName = "Lakshmi (Rural ASHA)",
                role = PersonaRole.ASHA,
                setting = PersonaSetting.RURAL,
                areaLabel = "Rural North Block (Synthetic)",
                primaryPatientRef = "A005",
                isDemo = true
            ),
            DemoPersona(
                personaId = "demo_urban_1",
                displayName = "Meera (Urban ASHA)",
                role = PersonaRole.ASHA,
                setting = PersonaSetting.URBAN,
                areaLabel = "Urban Kochi Ward 14 (Synthetic)",
                primaryPatientRef = "U002",
                isDemo = true
            ),
            DemoPersona(
                personaId = "demo_anm_1",
                displayName = "ANM / CHO Inbox",
                role = PersonaRole.ANM,
                setting = PersonaSetting.FACILITY,
                areaLabel = "PHC Handover Queue (Simulation)",
                primaryPatientRef = null,
                isDemo = true
            ),
            DemoPersona(
                personaId = "demo_supervisor_1",
                displayName = "Supervisor View",
                role = PersonaRole.SUPERVISOR,
                setting = PersonaSetting.CLUSTER,
                areaLabel = "Cluster Audit & Gaps (Simulation)",
                primaryPatientRef = null,
                isDemo = true
            )
        )
    }

    var state: NavigationState = NavigationState()
        private set

    fun selectPersona(personaId: String): NavigationState {
        val persona = BUILTIN_PERSONAS.firstOrNull { it.personaId == personaId }
            ?: throw IllegalArgumentException("Unknown demo persona: $personaId")

        val nextScreen = when (persona.role) {
            PersonaRole.ASHA -> AppScreen.DAY_PLAN
            PersonaRole.ANM -> AppScreen.ANM_INBOX
            PersonaRole.SUPERVISOR -> AppScreen.SUPERVISOR_VIEW
        }

        state = NavigationState(
            currentScreen = nextScreen,
            activePersona = persona,
            activePatientRef = persona.primaryPatientRef,
            tapCountFromAppOpen = 1,
            simulationOnly = true
        )
        return state
    }

    fun openVoiceCaptureForCurrentPatient(patientRefOverride: String? = null): NavigationState {
        val persona = state.activePersona
            ?: throw IllegalStateException("No active persona selected.")
        require(persona.role == PersonaRole.ASHA) {
            "Voice capture is only available for ASHA personas."
        }
        val patientRef = patientRefOverride ?: state.activePatientRef
            ?: throw IllegalStateException("No assigned patient selected for voice capture.")

        val nextTaps = state.tapCountFromAppOpen + 1
        require(nextTaps <= MAX_TAPS_TO_VOICE_CAPTURE) {
            "UX constraint violated: took $nextTaps taps (max $MAX_TAPS_TO_VOICE_CAPTURE)."
        }

        state = state.copy(
            currentScreen = AppScreen.VOICE_CAPTURE,
            activePatientRef = patientRef,
            tapCountFromAppOpen = nextTaps
        )
        return state
    }

    fun openDaySummary(): NavigationState {
        val persona = state.activePersona
            ?: throw IllegalStateException("No active persona selected.")
        require(persona.role == PersonaRole.ASHA) {
            "Day summary is only available for ASHA personas."
        }
        state = state.copy(
            currentScreen = AppScreen.DAY_SUMMARY,
            tapCountFromAppOpen = state.tapCountFromAppOpen + 1
        )
        return state
    }

    fun resetToDemoEntry(): NavigationState {
        state = NavigationState()
        return state
    }
}
