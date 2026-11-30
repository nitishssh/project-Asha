package com.asha.voicecopilot.forms

enum class FieldType {
    NUMBER,
    ENUM,
    STRING,
    DATE
}

data class ChecklistFieldSpec(
    val name: String,
    val label: String,
    val type: FieldType,
    val unit: String = "",
    val required: Boolean,
    val allowNotAssessed: Boolean,
    val critical: Boolean,
    val allowedValues: List<String>? = null
)

data class ChecklistTemplate(
    val programme: String,
    val title: String,
    val schemaVersion: String = "1.0",
    val fields: List<ChecklistFieldSpec>
)

data class ChecklistEntry(
    val field: String,
    val value: String,
    val unit: String = "",
    val confirmed: Boolean = false,
    val source: String = "manual"
)

data class ChecklistValidationResult(
    val programme: String,
    val schemaVersion: String = "1.0",
    val validForSubmission: Boolean,
    val missingRequiredFields: List<String>,
    val unconfirmedCriticalFields: List<String>,
    val invalidFields: List<String>,
    val notAssessedFields: List<String>,
    val unknownFields: List<String>
)
