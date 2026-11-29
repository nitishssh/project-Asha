package com.asha.voicecopilot.review

enum class FieldCaptureStatus {
    CAPTURED,
    EDITED,
    NOT_CAPTURED,
    NOT_ASSESSED
}

enum class ReviewStatus {
    NEEDS_REVIEW,
    READY_TO_SUBMIT
}

data class DraftFieldItem(
    val field: String,
    val label: String,
    val value: String?,
    val unit: String = "",
    val required: Boolean,
    val critical: Boolean,
    val status: FieldCaptureStatus,
    val source: String,
    val needsConfirmation: Boolean,
    val originalValue: String? = null,
    val confirmedAtUtc: String? = null,
    val confirmedBy: String? = null
) {
    val displayValue: String
        get() = if (value.isNullOrBlank()) "Not captured" else value
}

data class FieldEditRecord(
    val field: String,
    val previousValue: String?,
    val newValue: String?,
    val editedBy: String,
    val editedAtUtc: String
)

data class StructuredDraftState(
    val patientRef: String,
    val programme: String,
    val utteranceExcerpt: String,
    val fields: List<DraftFieldItem>,
    val missingRequiredFields: List<String>,
    val unconfirmedCriticalFields: List<String>,
    val reviewStatus: ReviewStatus,
    val editHistory: List<FieldEditRecord> = emptyList(),
    val schemaVersion: String = "1.0"
)
