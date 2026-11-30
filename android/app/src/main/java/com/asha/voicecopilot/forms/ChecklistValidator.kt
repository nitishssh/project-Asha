package com.asha.voicecopilot.forms

object ChecklistValidator {

    private val ISO_DATE_REGEX = Regex("^\\d{4}-\\d{2}-\\d{2}$")

    fun validate(programme: String, entries: List<ChecklistEntry>): ChecklistValidationResult {
        val template = ProgrammeTemplates.forProgramme(programme)
        val specMap = template.fields.associateBy { it.name }

        val seen = mutableSetOf<String>()
        val unknown = mutableListOf<String>()
        val invalid = mutableListOf<String>()
        val notAssessed = mutableListOf<String>()
        val unconfirmedCritical = mutableListOf<String>()

        for (entry in entries) {
            val spec = specMap[entry.field]
            if (spec == null) {
                unknown.add(entry.field)
                continue
            }

            seen.add(entry.field)
            val raw = entry.value.trim()
            if (raw.isEmpty()) {
                invalid.add(entry.field)
                continue
            }

            if (raw.equals("not_assessed", ignoreCase = true)) {
                if (!spec.allowNotAssessed) {
                    invalid.add(entry.field)
                } else {
                    notAssessed.add(entry.field)
                }
                continue
            }

            when (spec.type) {
                FieldType.NUMBER -> {
                    val num = raw.toDoubleOrNull()
                    if (num == null || num <= 0.0) {
                        invalid.add(entry.field)
                        continue
                    }
                }
                FieldType.ENUM -> {
                    if (spec.allowedValues != null && raw !in spec.allowedValues) {
                        invalid.add(entry.field)
                        continue
                    }
                }
                FieldType.DATE -> {
                    if (!ISO_DATE_REGEX.matches(raw)) {
                        invalid.add(entry.field)
                        continue
                    }
                }
                FieldType.STRING -> Unit
            }

            if (spec.critical && !entry.confirmed) {
                unconfirmedCritical.add(entry.field)
            }
        }

        val missingRequired = template.fields
            .filter { it.required && it.name !in seen }
            .map { it.name }

        val valid = missingRequired.isEmpty() &&
            unconfirmedCritical.isEmpty() &&
            invalid.isEmpty() &&
            unknown.isEmpty()

        return ChecklistValidationResult(
            programme = template.programme,
            schemaVersion = template.schemaVersion,
            validForSubmission = valid,
            missingRequiredFields = missingRequired,
            unconfirmedCriticalFields = unconfirmedCritical,
            invalidFields = invalid,
            notAssessedFields = notAssessed,
            unknownFields = unknown
        )
    }
}
