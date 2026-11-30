package com.asha.voicecopilot.referral

import java.time.Instant
import java.util.UUID

class ReferralWorkflowController {

    private val referrals = linkedMapOf<String, ReferralRecord>()

    private val allowedTransitions: Map<ReferralStatus, Set<ReferralStatus>> = mapOf(
        ReferralStatus.PENDING_ACK to setOf(ReferralStatus.ACKNOWLEDGED),
        ReferralStatus.ACKNOWLEDGED to setOf(ReferralStatus.ACCEPTED, ReferralStatus.NEEDS_CLARIFICATION),
        ReferralStatus.ACCEPTED to setOf(ReferralStatus.CLOSED),
        ReferralStatus.NEEDS_CLARIFICATION to setOf(ReferralStatus.CLOSED),
        ReferralStatus.CLOSED to emptySet()
    )

    fun createReferral(
        visitId: String,
        ashaPersonaId: String,
        recipientAnmId: String = "demo_anm_1",
        patientRef: String,
        programme: String,
        reviewStatus: String,
        explicitAshaApproval: Boolean,
        reviewedSummaryFields: Map<String, String>,
        referralReason: String,
        nowUtc: Instant = Instant.now()
    ): ReferralRecord {
        require(explicitAshaApproval) {
            "ASHA must explicitly approve referral submission."
        }
        require(reviewStatus == "ready_to_submit") {
            "Referral cannot be created from an unreviewed draft."
        }
        require(referralReason.isNotBlank()) {
            "referralReason must not be blank."
        }

        val referralId = "ref-${UUID.randomUUID().toString().take(8)}"
        val nowIso = nowUtc.toString()
        val record = ReferralRecord(
            referralId = referralId,
            visitId = visitId,
            ashaPersonaId = ashaPersonaId,
            recipientAnmId = recipientAnmId,
            patientRef = patientRef,
            programme = programme,
            referralReason = referralReason.trim(),
            reviewedSummaryFields = reviewedSummaryFields.toMap(),
            status = ReferralStatus.PENDING_ACK,
            statusHistory = listOf(
                StatusTransition(
                    fromStatus = null,
                    toStatus = ReferralStatus.PENDING_ACK,
                    actorId = ashaPersonaId,
                    actorRole = "asha",
                    note = "Explicitly approved by ASHA; awaiting ANM acknowledgement.",
                    timestampUtc = nowIso
                )
            ),
            simulationOnly = true
        )
        referrals[referralId] = record
        return record
    }

    fun getAnmInbox(anmPersonaId: String = "demo_anm_1"): AnmInboxState {
        val routed = referrals.values.filter { it.recipientAnmId == anmPersonaId }
        val unresolved = routed.count { it.status != ReferralStatus.CLOSED }
        return AnmInboxState(
            anmPersonaId = anmPersonaId,
            referrals = routed,
            unresolvedCount = unresolved
        )
    }

    fun transitionStatus(
        referralId: String,
        anmPersonaId: String,
        newStatus: ReferralStatus,
        note: String? = null,
        outcomeNote: String? = null,
        nowUtc: Instant = Instant.now()
    ): ReferralRecord {
        val existing = referrals[referralId]
            ?: throw NoSuchElementException("Referral '$referralId' not found.")
        val allowed = allowedTransitions[existing.status].orEmpty()
        require(newStatus in allowed) {
            "Invalid transition from ${existing.status} to $newStatus."
        }
        if (newStatus == ReferralStatus.CLOSED) {
            require(!outcomeNote.isNullOrBlank()) {
                "Closing a referral requires a non-empty outcomeNote."
            }
        }

        val eventNote = if (newStatus == ReferralStatus.CLOSED) outcomeNote?.trim() else note
        val updated = existing.copy(
            status = newStatus,
            statusHistory = existing.statusHistory + StatusTransition(
                fromStatus = existing.status,
                toStatus = newStatus,
                actorId = anmPersonaId,
                actorRole = "anm",
                note = eventNote,
                timestampUtc = nowUtc.toString()
            )
        )
        referrals[referralId] = updated
        return updated
    }
}
