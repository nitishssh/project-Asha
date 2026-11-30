package com.asha.voicecopilot.identity

data class PatientRecord(
    val patientRef: String,
    val patientName: String,
    val ageDisplay: String,
    val householdId: String,
    val wardOrGuardian: String,
    val assignedTo: String
)

enum class IdentityMismatchReason {
    INSUFFICIENT_IDENTIFIERS,
    IDENTIFIER_MISMATCH,
    AMBIGUOUS_NAME
}

sealed class IdentityCorrectionAction {
    data class ConfirmAndProceed(
        val explicitAffirmation: Boolean,
        val note: String? = null
    ) : IdentityCorrectionAction()

    data class SearchAssignedList(
        val query: String
    ) : IdentityCorrectionAction()

    data class DeferVisit(
        val note: String
    ) : IdentityCorrectionAction()
}

sealed class IdentityCheckResult {
    data class Verified(
        val patientRef: String,
        val matchedIdentifiers: List<String>
    ) : IdentityCheckResult()

    data class Blocked(
        val patientRef: String,
        val reasons: List<IdentityMismatchReason>,
        val matchedIdentifiers: List<String>,
        val mismatchedIdentifiers: List<String>,
        val correctionOptions: List<String> = listOf(
            "confirm_and_proceed",
            "search_assigned_list",
            "defer_visit"
        )
    ) : IdentityCheckResult()
}

sealed class IdentityResolutionOutcome {
    data class ConfirmedToProceed(
        val patient: PatientRecord,
        val note: String?
    ) : IdentityResolutionOutcome()

    data class SearchResults(
        val matches: List<PatientRecord>
    ) : IdentityResolutionOutcome()

    data class Deferred(
        val patientRef: String,
        val status: String = "deferred",
        val reason: String = "identity_not_confirmed",
        val note: String
    ) : IdentityResolutionOutcome()
}
