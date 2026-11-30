package com.asha.voicecopilot.review

import com.asha.voicecopilot.forms.ChecklistEntry
import com.asha.voicecopilot.forms.ChecklistFieldSpec
import com.asha.voicecopilot.forms.ChecklistValidator
import com.asha.voicecopilot.forms.FieldType
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MeasurementReadbackTest {
    private class Speech : ReadbackSpeech {
        val utterances = mutableListOf<Pair<String, String>>()
        var stops = 0

        override fun speak(id: String, text: String) {
            utterances.add(id to text)
        }

        override fun stop() {
            stops++
        }
    }

    private val speech = Speech()
    private var timeout: String? = null
    private val review = MeasurementReadback(speech, { timeout = it }, {})

    @Test
    fun readsCriticalValuesWithUnitsAndOnlyConfirmsAfterExplicitAction() {
        review.open(draft())
        val (id, text) = speech.utterances.single()

        assertEquals("Weight 2.8 kg. Systolic 132 mmHg. Diastolic 84 mmHg. Visit date 2026-11-30. Medicine Sample medicine. Dose 1 tablet", text)
        assertEquals(id, timeout)
        assertFalse(review.canConfirm)
        review.confirm("worker")
        assertEquals(ReadbackState.PENDING, review.state)

        review.complete(id)
        assertNull(timeout)
        assertTrue(review.canConfirm)
        assertEquals(ReviewStatus.NEEDS_REVIEW, review.draft?.reviewStatus)
        review.confirm("worker")
        assertEquals(ReadbackState.CONFIRMED, review.state)
        assertEquals(ReviewStatus.READY_TO_SUBMIT, review.draft?.reviewStatus)
        assertEquals("worker", review.draft?.fields?.first()?.confirmedBy)
    }

    @Test
    fun silentModeStopsPlaybackAndPersistsAcrossVisits() {
        review.open(draft())
        val id = speech.utterances.single().first
        review.setSilent(true)

        assertEquals(1, speech.stops)
        assertNull(timeout)
        assertEquals(ReadbackState.VISUAL, review.state)
        review.open(draft(patient = "second"))
        review.complete(id)
        review.confirm("worker")

        assertEquals(1, speech.utterances.size)
        assertEquals("second", review.draft?.patientRef)
        assertEquals(ReadbackState.CONFIRMED, review.state)
    }

    @Test
    fun editAndVisitSwitchDiscardStaleAudioCallbacks() {
        review.open(draft())
        val original = speech.utterances.last().first
        review.edit("weight", "3.0", "worker")
        val (edited, text) = speech.utterances.last()

        assertNotEquals(original, edited)
        assertTrue(text.contains("Weight 3.0 kg"))
        review.complete(original)
        review.failed(original)
        review.progress(original)
        assertEquals(edited, timeout)
        assertFalse(review.canConfirm)

        review.open(draft(patient = "second"))
        val second = speech.utterances.last().first
        review.complete(edited)
        assertEquals(second, timeout)
        assertFalse(review.canConfirm)

        review.complete(second)
        assertTrue(review.canConfirm)
    }

    @Test
    fun stalledAudioFallsBackWithoutBypassingRequiredFields() {
        review.open(draft(weight = null))
        val id = speech.utterances.single().first
        review.failed(id)

        assertEquals(ReadbackState.VISUAL, review.state)
        assertEquals(1, speech.stops)
        assertFalse(review.canConfirm)
        review.confirm("worker")
        assertEquals(ReadbackState.VISUAL, review.state)

        review.edit("weight", "2.9", "worker")
        review.pause()
        assertEquals(ReadbackState.VISUAL, review.state)
        assertTrue(review.canConfirm)
        assertEquals(ReviewStatus.NEEDS_REVIEW, review.draft?.reviewStatus)
    }

    @Test
    fun bothSampleVisitsCanBeConfirmedThroughTheVisualPath() {
        review.setSilent(true)
        for (programme in listOf("ssbsk", "ncd")) {
            review.open(sampleDraft(programme))
            assertTrue(review.canConfirm)
            review.confirm("worker")
            val entries = review.draft!!.fields.mapNotNull { field ->
                val value = field.value ?: return@mapNotNull null
                ChecklistEntry(field.field, value, field.unit, confirmed = field.confirmedBy != null)
            }
            assertTrue(ChecklistValidator.validate(programme, entries).validForSubmission)
        }
        assertTrue(speech.utterances.isEmpty())
    }

    @Test
    fun missingMalayalamImmediatelyEnablesVisualReviewAndDisablesReplay() {
        review.open(draft())
        val pendingId = speech.utterances.single().first

        review.updateSpeechAvailability(SpeechAvailability.MISSING_LANGUAGE_DATA)
        assertEquals(ReadbackState.VISUAL, review.state)
        assertEquals(1, speech.stops)
        assertNull(timeout)
        assertTrue(review.canConfirm)
        assertFalse(review.canReplay)
        assertEquals(ReviewStatus.NEEDS_REVIEW, review.draft?.reviewStatus)
        review.replay()
        review.complete(pendingId)
        assertEquals(1, speech.utterances.size)
        assertEquals(ReadbackState.VISUAL, review.state)

        review.open(draft(patient = "second"))
        assertEquals(1, speech.utterances.size)
        review.confirm("worker")
        assertEquals(ReadbackState.CONFIRMED, review.state)
    }

    @Test
    fun readinessAfterTimeoutRequiresReplayAndRespectsSilentMode() {
        review.open(draft())
        assertFalse(review.canReplay)
        review.failed(speech.utterances.single().first)
        review.setSilent(true)
        review.updateSpeechAvailability(SpeechAvailability.READY)
        review.replay()
        assertEquals(1, speech.utterances.size)
        assertFalse(review.canReplay)
        assertTrue(review.canConfirm)

        review.setSilent(false)
        assertEquals(ReadbackState.PENDING, review.state)
        review.complete(speech.utterances.last().first)
        assertTrue(review.canReplay)
    }

    @Test
    fun readinessAfterTimeoutDoesNotAutomaticallyReadSensitiveValues() {
        review.open(draft())
        review.failed(speech.utterances.single().first)
        review.updateSpeechAvailability(SpeechAvailability.READY)

        assertEquals(1, speech.utterances.size)
        assertEquals(ReadbackState.VISUAL, review.state)
        assertTrue(review.canReplay)
        review.replay()
        assertEquals(2, speech.utterances.size)
        assertFalse(review.canConfirm)
    }

    private fun draft(weight: String? = "2.8", patient: String = "first"): StructuredDraftState {
        val values = mapOf(
            "weight" to weight,
            "BP_systolic" to "132",
            "BP_diastolic" to "84",
            "date_of_visit" to "2026-11-30",
            "medicine_name" to "Sample medicine",
            "dose" to "1 tablet",
            "note" to "Private note"
        )
        return DraftReviewController.buildDraft(
            patient, "ssbsk", "",
            values.mapNotNull { (field, value) -> value?.let { ExtractedObservationInput(field, it) } },
            listOf(
                spec("weight", "Weight", "kg"),
                spec("BP_systolic", "Systolic", "mmHg"),
                spec("BP_diastolic", "Diastolic", "mmHg"),
                spec("date_of_visit", "Visit date", "ISO-8601"),
                spec("medicine_name", "Medicine"),
                spec("dose", "Dose"),
                spec("note", "Note")
            )
        )
    }

    private fun spec(name: String, label: String, unit: String = "") = ChecklistFieldSpec(
        name, label, FieldType.STRING, unit, required = name == "weight",
        allowNotAssessed = false, critical = name != "note"
    )
}
