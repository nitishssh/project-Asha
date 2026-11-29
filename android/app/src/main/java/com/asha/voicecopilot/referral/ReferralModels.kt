package com.asha.voicecopilot.referral

enum class ReferralStatus {
    PENDING_ACK,
    ACKNOWLEDGED,
    ACCEPTED,
    NEEDS_CLARIFICATION,
    CLOSED
}

data class StatusTransition(
    val fromStatus: ReferralStatus?,
    val toStatus: ReferralStatus,
    val actorId: String,
    val actorRole: String,
    val note: String?,
    val timestampUtc: String
)

data class ReferralRecord(
    val referralId: String,
    val visitId: String,
    val ashaPersonaId: String,
    val recipientAnmId: String,
    val patientRef: String,
    val programme: String,
    val referralReason: String,
    val reviewedSummaryFields: Map<String, String>,
    val status: ReferralStatus,
    val statusHistory: List<StatusTransition>,
    val simulationOnly: Boolean = true
)

data class AnmInboxState(
    val anmPersonaId: String,
    val referrals: List<ReferralRecord>,
    val unresolvedCount: Int
)
