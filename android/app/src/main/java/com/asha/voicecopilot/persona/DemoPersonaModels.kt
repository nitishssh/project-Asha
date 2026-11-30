package com.asha.voicecopilot.persona

enum class PersonaRole {
    ASHA,
    ANM,
    SUPERVISOR
}

enum class PersonaSetting {
    RURAL,
    URBAN,
    FACILITY,
    CLUSTER
}

enum class AppScreen {
    DEMO_ENTRY,
    DAY_PLAN,
    DAY_SUMMARY,
    VOICE_CAPTURE,
    ANM_INBOX,
    SUPERVISOR_VIEW
}

data class DemoPersona(
    val personaId: String,
    val displayName: String,
    val role: PersonaRole,
    val setting: PersonaSetting,
    val areaLabel: String,
    val primaryPatientRef: String?,
    val isDemo: Boolean = true,
    val demoDisclaimer: String = "DEMO ONLY — Synthetic accounts · No real sign-up or patient access"
)

data class NavigationState(
    val currentScreen: AppScreen = AppScreen.DEMO_ENTRY,
    val activePersona: DemoPersona? = null,
    val activePatientRef: String? = null,
    val tapCountFromAppOpen: Int = 0,
    val simulationOnly: Boolean = true
)
