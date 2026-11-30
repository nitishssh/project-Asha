package com.asha.voicecopilot.review

import com.asha.voicecopilot.visit.VisitState
import com.asha.voicecopilot.visit.VisitStateMachine

private val spokenFields = setOf(
    "weight", "BP_systolic", "BP_diastolic", "date_of_visit", "medicine_name", "dose"
)

internal interface ReadbackSpeech {
    fun speak(id: String, text: String)
    fun stop()
}

internal enum class SpeechAvailability {
    CHECKING, READY, MISSING_LANGUAGE_DATA, LANGUAGE_UNSUPPORTED, ENGINE_UNAVAILABLE;

    val canAttemptSpeech: Boolean
        get() = this == CHECKING || this == READY
}

internal enum class ReadbackState {
    IDLE, PENDING, FINISHED, VISUAL, CONFIRMED
}

internal class MeasurementReadback(
    private val speech: ReadbackSpeech,
    private val restartTimeout: (String?) -> Unit,
    private val onChanged: () -> Unit
) {
    private var visit = VisitStateMachine(VisitState.DraftReady)
    private var generation = 0
    private var activeId: String? = null

    var draft: StructuredDraftState? = null
        private set
    var silentMode = false
        private set
    var state = ReadbackState.IDLE
        private set

    var speechAvailability = SpeechAvailability.CHECKING
        private set

    val canReplay: Boolean
        get() = !silentMode && speechAvailability == SpeechAvailability.READY &&
            state in setOf(ReadbackState.FINISHED, ReadbackState.VISUAL)

    val canConfirm: Boolean
        get() = draft?.missingRequiredFields?.isEmpty() == true &&
            state in setOf(ReadbackState.FINISHED, ReadbackState.VISUAL)

    fun open(newDraft: StructuredDraftState, playAudio: Boolean = true) {
        cancelPlayback()
        draft = newDraft
        visit = VisitStateMachine(VisitState.DraftReady)
        visit.transitionTo(VisitState.ReadingBack)
        if (playAudio) start() else showVisual()
    }

    fun setSilent(silent: Boolean) {
        if (silentMode == silent) return
        silentMode = silent
        if (draft == null || state == ReadbackState.CONFIRMED) {
            onChanged()
        } else if (silent) {
            showVisual()
        } else {
            start()
        }
    }

    fun edit(field: String, value: String?, worker: String) {
        val current = draft ?: return
        if (state == ReadbackState.CONFIRMED) return
        draft = DraftReviewController.editField(current, field, value, worker)
        if (field in spokenFields) start() else onChanged()
    }

    fun updateSpeechAvailability(availability: SpeechAvailability) {
        if (speechAvailability == availability) return
        speechAvailability = availability
        if (!availability.canAttemptSpeech && state == ReadbackState.PENDING) showVisual()
        else onChanged()
    }

    fun replay() {
        if (canReplay) start()
    }

    fun progress(id: String) {
        if (id == activeId) restartTimeout(id)
    }

    fun complete(id: String) {
        if (id != activeId) return
        activeId = null
        restartTimeout(null)
        state = ReadbackState.FINISHED
        onChanged()
    }

    fun failed(id: String) {
        if (id == activeId) showVisual()
    }

    fun pause() {
        if (state == ReadbackState.PENDING) showVisual()
    }

    fun confirm(worker: String) {
        var current = draft ?: return
        if (!canConfirm) return
        for (field in current.unconfirmedCriticalFields) {
            current = DraftReviewController.confirmField(current, field, worker)
        }
        if (current.reviewStatus != ReviewStatus.READY_TO_SUBMIT) return
        draft = current
        visit.transitionTo(VisitState.Confirmed)
        state = ReadbackState.CONFIRMED
        onChanged()
    }

    private fun start() {
        cancelPlayback()
        val text = draft?.fields.orEmpty()
            .filter {
                it.field in spokenFields && it.critical && it.needsConfirmation &&
                    it.status != FieldCaptureStatus.NOT_ASSESSED && !it.value.isNullOrBlank()
            }
            .joinToString(". ") { field ->
                listOfNotNull(field.label, field.value, field.unit.takeIf {
                    it.isNotBlank() && it != "ISO-8601"
                }).joinToString(" ")
            }
        if (silentMode || !speechAvailability.canAttemptSpeech || text.isBlank()) {
            showVisual()
            return
        }
        val id = (++generation).toString()
        activeId = id
        state = ReadbackState.PENDING
        restartTimeout(id)
        onChanged()
        speech.speak(id, text)
    }

    private fun showVisual() {
        cancelPlayback()
        state = ReadbackState.VISUAL
        onChanged()
    }

    private fun cancelPlayback() {
        val wasPlaying = activeId != null
        activeId = null
        restartTimeout(null)
        if (wasPlaying) speech.stop()
    }
}
