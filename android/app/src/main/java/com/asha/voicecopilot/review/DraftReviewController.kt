package com.asha.voicecopilot.review

import com.asha.voicecopilot.forms.ChecklistFieldSpec
import java.time.Instant

data class ExtractedObservationInput(
    val field: String,
    val value: String,
    val unit: String = "",
    val source: String = "spoken",
    val needsConfirmation: Boolean = false
)

object DraftReviewController {

    fun buildDraft(
        patientRef: String,
        programme: String,
        utteranceExcerpt: String,
        extractedObservations: List<ExtractedObservationInput>,
        expectedFields: List<ChecklistFieldSpec>
    ): StructuredDraftState {
        val obsMap = extractedObservations.associateBy { it.field }
        val fields = expectedFields.map { spec ->
            val obs = obsMap[spec.name]
            if (obs == null || obs.value.isBlank()) {
                DraftFieldItem(
                    field = spec.name,
                    label = spec.label,
                    value = null,
                    unit = spec.unit,
                    required = spec.required,
                    critical = spec.critical,
                    status = FieldCaptureStatus.NOT_CAPTURED,
                    source = "none",
                    needsConfirmation = false
                )
            } else {
                val trimmed = obs.value.trim()
                val isNotAssessed = trimmed.equals("not_assessed", ignoreCase = true)
                DraftFieldItem(
                    field = spec.name,
                    label = spec.label,
                    value = trimmed,
                    unit = obs.unit.ifBlank { spec.unit },
                    required = spec.required,
                    critical = spec.critical,
                    status = if (isNotAssessed) FieldCaptureStatus.NOT_ASSESSED else FieldCaptureStatus.CAPTURED,
                    source = obs.source,
                    needsConfirmation = (obs.needsConfirmation || spec.critical) && !isNotAssessed
                )
            }
        }
        return recompute(
            StructuredDraftState(
                patientRef = patientRef,
                programme = programme,
                utteranceExcerpt = utteranceExcerpt,
                fields = fields,
                missingRequiredFields = emptyList(),
                unconfirmedCriticalFields = emptyList(),
                reviewStatus = ReviewStatus.NEEDS_REVIEW
            )
        )
    }

    fun editField(
        draft: StructuredDraftState,
        fieldName: String,
        newValue: String?,
        workerId: String,
        nowUtc: Instant = Instant.now()
    ): StructuredDraftState {
        val nowIso = nowUtc.toString()
        val updatedHistory = draft.editHistory.toMutableList()
        val updatedFields = draft.fields.map { item ->
            if (item.field != fieldName) {
                item
            } else {
                val cleaned = newValue?.trim()?.takeIf { it.isNotEmpty() }
                updatedHistory.add(
                    FieldEditRecord(
                        field = fieldName,
                        previousValue = item.value,
                        newValue = cleaned,
                        editedBy = workerId,
                        editedAtUtc = nowIso
                    )
                )
                if (cleaned == null) {
                    item.copy(
                        value = null,
                        status = FieldCaptureStatus.NOT_CAPTURED,
                        source = "edited",
                        originalValue = item.originalValue ?: item.value,
                        needsConfirmation = false,
                        confirmedAtUtc = null,
                        confirmedBy = null
                    )
                } else {
                    val isNotAssessed = cleaned.equals("not_assessed", ignoreCase = true)
                    item.copy(
                        value = cleaned,
                        status = if (isNotAssessed) FieldCaptureStatus.NOT_ASSESSED else FieldCaptureStatus.EDITED,
                        source = "edited",
                        originalValue = item.originalValue ?: item.value,
                        needsConfirmation = item.critical && !isNotAssessed,
                        confirmedAtUtc = null,
                        confirmedBy = null
                    )
                }
            }
        }
        return recompute(draft.copy(fields = updatedFields, editHistory = updatedHistory))
    }

    fun confirmField(
        draft: StructuredDraftState,
        fieldName: String,
        workerId: String,
        nowUtc: Instant = Instant.now()
    ): StructuredDraftState {
        val nowIso = nowUtc.toString()
        val updatedFields = draft.fields.map { item ->
            if (item.field != fieldName || item.status == FieldCaptureStatus.NOT_CAPTURED) {
                item
            } else {
                item.copy(
                    needsConfirmation = false,
                    confirmedAtUtc = nowIso,
                    confirmedBy = workerId
                )
            }
        }
        return recompute(draft.copy(fields = updatedFields))
    }

    private fun recompute(draft: StructuredDraftState): StructuredDraftState {
        val missingRequired = draft.fields
            .filter { it.required && it.status == FieldCaptureStatus.NOT_CAPTURED }
            .map { it.field }
        val unconfirmedCritical = draft.fields
            .filter { it.critical && it.status != FieldCaptureStatus.NOT_CAPTURED && it.needsConfirmation }
            .map { it.field }
        val reviewStatus = if (missingRequired.isEmpty() && unconfirmedCritical.isEmpty()) {
            ReviewStatus.READY_TO_SUBMIT
        } else {
            ReviewStatus.NEEDS_REVIEW
        }
        return draft.copy(
            missingRequiredFields = missingRequired,
            unconfirmedCriticalFields = unconfirmedCritical,
            reviewStatus = reviewStatus
        )
    }
}
