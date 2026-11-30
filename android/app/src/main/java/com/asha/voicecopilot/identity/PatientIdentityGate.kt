package com.asha.voicecopilot.identity

object PatientIdentityGate {

    private const val MIN_REQUIRED_IDENTIFIERS = 2

    fun verify(
        target: PatientRecord,
        providedIdentifiers: Map<String, String>,
        assignedCaseload: List<PatientRecord>
    ): IdentityCheckResult {
        val expected = mapOf(
            "patient_name" to target.patientName.trim().lowercase(),
            "age" to target.ageDisplay.trim().lowercase(),
            "household_id" to target.householdId.trim().lowercase(),
            "ward_or_guardian" to target.wardOrGuardian.trim().lowercase()
        )

        val matched = mutableListOf<String>()
        val mismatched = mutableListOf<String>()

        for ((key, rawValue) in providedIdentifiers) {
            val expectedValue = expected[key] ?: continue
            val normalized = rawValue.trim().lowercase()
            val isMatch = if (key == "ward_or_guardian") {
                normalized.isNotEmpty() && expectedValue.contains(normalized)
            } else {
                normalized == expectedValue
            }
            if (isMatch) {
                matched.add(key)
            } else {
                mismatched.add(key)
            }
        }

        val duplicateNameCount = assignedCaseload.count {
            it.assignedTo == target.assignedTo &&
                it.patientName.trim().lowercase() == target.patientName.trim().lowercase()
        }
        val ambiguousName =
            duplicateNameCount > 1 && "patient_name" in matched && matched.size < MIN_REQUIRED_IDENTIFIERS

        val reasons = mutableListOf<IdentityMismatchReason>()
        if (mismatched.isNotEmpty()) {
            reasons.add(IdentityMismatchReason.IDENTIFIER_MISMATCH)
        }
        if (ambiguousName) {
            reasons.add(IdentityMismatchReason.AMBIGUOUS_NAME)
        } else if (matched.size < MIN_REQUIRED_IDENTIFIERS) {
            reasons.add(IdentityMismatchReason.INSUFFICIENT_IDENTIFIERS)
        }

        return if (reasons.isEmpty()) {
            IdentityCheckResult.Verified(
                patientRef = target.patientRef,
                matchedIdentifiers = matched
            )
        } else {
            IdentityCheckResult.Blocked(
                patientRef = target.patientRef,
                reasons = reasons,
                matchedIdentifiers = matched,
                mismatchedIdentifiers = mismatched
            )
        }
    }

    fun resolve(
        action: IdentityCorrectionAction,
        target: PatientRecord,
        assignedCaseload: List<PatientRecord>
    ): IdentityResolutionOutcome {
        return when (action) {
            is IdentityCorrectionAction.ConfirmAndProceed -> {
                require(action.explicitAffirmation) {
                    "explicitAffirmation must be true to confirm_and_proceed."
                }
                IdentityResolutionOutcome.ConfirmedToProceed(
                    patient = target,
                    note = action.note
                )
            }
            is IdentityCorrectionAction.SearchAssignedList -> {
                val q = action.query.trim().lowercase()
                val matches = assignedCaseload.filter { record ->
                    record.assignedTo == target.assignedTo &&
                        (q.isEmpty() ||
                            record.patientName.lowercase().contains(q) ||
                            record.patientRef.lowercase().contains(q) ||
                            record.householdId.lowercase().contains(q))
                }
                IdentityResolutionOutcome.SearchResults(matches = matches)
            }
            is IdentityCorrectionAction.DeferVisit -> {
                IdentityResolutionOutcome.Deferred(
                    patientRef = target.patientRef,
                    note = action.note.ifBlank { "Identity could not be confirmed" }
                )
            }
        }
    }
}
