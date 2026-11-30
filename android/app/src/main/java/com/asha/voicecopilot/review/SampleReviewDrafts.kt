package com.asha.voicecopilot.review

import com.asha.voicecopilot.forms.ProgrammeTemplates

internal fun sampleDraft(programme: String): StructuredDraftState {
    val fields = ProgrammeTemplates.forProgramme(programme).fields
    val observations = mapOf(
        "weight" to "2.8",
        "BP_systolic" to "132",
        "BP_diastolic" to "84",
        "date_of_visit" to "2026-11-30",
        "medicine_name" to "Sample medicine",
        "dose" to "1 tablet"
    )
    return DraftReviewController.buildDraft(
        patientRef = "DEMO-${programme.uppercase()}",
        programme = programme,
        utteranceExcerpt = "",
        extractedObservations = fields.mapNotNull { spec ->
            val value = observations[spec.name] ?: when {
                !spec.required -> null
                spec.allowNotAssessed -> "not_assessed"
                else -> spec.allowedValues?.firstOrNull()
            }
            value?.let { ExtractedObservationInput(spec.name, it) }
        },
        expectedFields = fields
    )
}
