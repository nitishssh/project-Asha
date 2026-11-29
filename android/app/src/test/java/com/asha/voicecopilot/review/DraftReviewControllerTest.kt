package com.asha.voicecopilot.review

import com.asha.voicecopilot.forms.ChecklistFieldSpec
import com.asha.voicecopilot.forms.FieldType
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant

class DraftReviewControllerTest {

    private val specs = listOf(
        ChecklistFieldSpec("weight", "Newborn Weight", FieldType.NUMBER, "kg", required = true, allowNotAssessed = false, critical = true),
        ChecklistFieldSpec("feeding_difficulty", "Feeding Difficulty", FieldType.ENUM, "", required = true, allowNotAssessed = true, critical = false)
    )

    @Test
    fun `buildDraft populates Not captured for missing fields and preserves utterance`() {
        val draft = DraftReviewController.buildDraft(
            patientRef = "A001",
            programme = "ssbsk",
            utteranceExcerpt = "Kunjinte bharam 2.8 kg",
            extractedObservations = listOf(
                ExtractedObservationInput("weight", "2.8", "kg", "spoken", needsConfirmation = true)
            ),
            expectedFields = specs
        )

        assertEquals("Kunjinte bharam 2.8 kg", draft.utteranceExcerpt)
        val missing = draft.fields.first { it.field == "feeding_difficulty" }
        assertEquals(FieldCaptureStatus.NOT_CAPTURED, missing.status)
        assertEquals("Not captured", missing.displayValue)
        assertEquals(ReviewStatus.NEEDS_REVIEW, draft.reviewStatus)
    }

    @Test
    fun `editField records provenance and confirmField transitions to READY_TO_SUBMIT`() {
        val initial = DraftReviewController.buildDraft(
            patientRef = "A001",
            programme = "ssbsk",
            utteranceExcerpt = "Kunjinte bharam 2.8 kg",
            extractedObservations = listOf(
                ExtractedObservationInput("weight", "2.8", "kg", "spoken", needsConfirmation = true)
            ),
            expectedFields = specs
        )
        val t1 = Instant.parse("2026-11-30T10:00:00Z")
        val editedWeight = DraftReviewController.editField(initial, "weight", "2.9", "demo_rural_1", t1)
        val weightItem = editedWeight.fields.first { it.field == "weight" }
        assertEquals(FieldCaptureStatus.EDITED, weightItem.status)
        assertEquals("2.8", weightItem.originalValue)
        assertEquals(1, editedWeight.editHistory.size)

        val filledFeeding = DraftReviewController.editField(editedWeight, "feeding_difficulty", "absent", "demo_rural_1", t1)
        val confirmed = DraftReviewController.confirmField(filledFeeding, "weight", "demo_rural_1", t1)
        val confirmedWeight = confirmed.fields.first { it.field == "weight" }
        assertNotNull(confirmedWeight.confirmedAtUtc)
        assertEquals("demo_rural_1", confirmedWeight.confirmedBy)
        assertEquals(ReviewStatus.READY_TO_SUBMIT, confirmed.reviewStatus)
        assertTrue(confirmed.missingRequiredFields.isEmpty())
    }
}
