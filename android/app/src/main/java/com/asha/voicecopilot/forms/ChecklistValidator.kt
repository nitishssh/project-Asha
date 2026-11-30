package com.asha.voicecopilot.forms

object ChecklistValidator {

    private val ISO_DATE_REGEX = Regex("^\\d{4}-\\d{2}-\\d{2}$")
    private const val PART_A_MAX_SCORE = 10
    private const val HIGH_RISK_THRESHOLD = 4

    fun validate(programme: String, entries: List<ChecklistEntry>): ChecklistValidationResult {
        val template = ProgrammeTemplates.forProgramme(programme)
        val specMap = template.fields.associateBy { it.name }
        val submittedSex = entries.lastOrNull { it.field == "sex" }?.value?.trim()

        val seen = mutableSetOf<String>()
        val unknown = mutableListOf<String>()
        val invalid = mutableListOf<String>()
        val notAssessed = mutableListOf<String>()
        val unconfirmedCritical = mutableListOf<String>()
        val validValues = mutableMapOf<String, String>()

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
                    validValues[entry.field] = "not_assessed"
                }
                continue
            }

            if (!isTypedValueValid(spec, raw, submittedSex)) {
                invalid.add(entry.field)
                continue
            }

            validValues[entry.field] = raw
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

        val cbacAssessment = if (template.programme == "ncd") {
            computeCbacAssessment(template.fields, validValues)
        } else {
            null
        }

        return ChecklistValidationResult(
            programme = template.programme,
            schemaVersion = template.schemaVersion,
            validForSubmission = valid,
            missingRequiredFields = missingRequired,
            unconfirmedCriticalFields = unconfirmedCritical,
            invalidFields = invalid,
            notAssessedFields = notAssessed,
            unknownFields = unknown,
            cbacAssessment = cbacAssessment
        )
    }

    private fun isTypedValueValid(
        spec: ChecklistFieldSpec,
        raw: String,
        submittedSex: String?
    ): Boolean {
        return when (spec.type) {
            FieldType.NUMBER -> {
                val num = raw.toDoubleOrNull()
                num != null && num > 0.0
            }
            FieldType.ENUM -> {
                val allowed = spec.allowedValues == null || raw in spec.allowedValues
                val contradictsSex = spec.applicability == "women_only" && submittedSex == "male" && raw == "yes"
                allowed && !contradictsSex
            }
            FieldType.DATE -> ISO_DATE_REGEX.matches(raw)
            FieldType.STRING -> true
        }
    }

    private fun scoreWaist(waistStr: String?, sex: String?): Pair<Int, String?> {
        if (waistStr == null || waistStr.equals("not_assessed", ignoreCase = true)) {
            return 0 to "waist_circumference"
        }
        val waist = waistStr.toDoubleOrNull() ?: return 0 to "waist_circumference"
        return when (sex) {
            "female" -> when {
                waist <= 80.0 -> 0 to null
                waist <= 90.0 -> 1 to null
                else -> 2 to null
            }
            "male" -> when {
                waist <= 90.0 -> 0 to null
                waist <= 100.0 -> 1 to null
                else -> 2 to null
            }
            else -> 0 to "sex"
        }
    }

    private fun computeCbacAssessment(
        fields: List<ChecklistFieldSpec>,
        validValues: Map<String, String>
    ): CbacAssessmentSummary {
        var partAScore = 0
        val missingForScoring = mutableListOf<String>()

        for (spec in fields) {
            if (spec.cbacSection != "part_a_risk_assessment") continue
            val value = validValues[spec.name]
            if (spec.name == "waist_circumference") {
                val (points, missing) = scoreWaist(value, validValues["sex"])
                partAScore += points
                if (missing != null) missingForScoring.add(missing)
                continue
            }

            val scoreMap = spec.scoring
            if (value == null || value.equals("not_assessed", ignoreCase = true) || scoreMap == null || value !in scoreMap) {
                missingForScoring.add(spec.name)
            } else {
                partAScore += scoreMap.getValue(value)
            }
        }

        val partBTriggers = fields
            .filter { spec ->
                val triggers = spec.referralTrigger ?: return@filter false
                validValues[spec.name] in triggers
            }
            .map { it.name }

        val highRisk = partAScore > HIGH_RISK_THRESHOLD
        return CbacAssessmentSummary(
            partAScore = partAScore,
            partAMaxScore = PART_A_MAX_SCORE,
            highRiskThreshold = HIGH_RISK_THRESHOLD,
            highRiskFlagged = highRisk,
            scoreComplete = missingForScoring.isEmpty(),
            missingForScoring = missingForScoring,
            partBReferralTriggers = partBTriggers,
            referralRecommended = highRisk || partBTriggers.isNotEmpty()
        )
    }
}
