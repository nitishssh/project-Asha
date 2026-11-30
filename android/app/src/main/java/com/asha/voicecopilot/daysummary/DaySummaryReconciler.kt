package com.asha.voicecopilot.daysummary

import com.asha.voicecopilot.dayplan.DayPlanItem
import com.asha.voicecopilot.referral.ReferralRecord
import com.asha.voicecopilot.referral.ReferralStatus
import com.asha.voicecopilot.storage.VisitEntity
import java.time.Instant

object DaySummaryReconciler {

    fun reconcile(
        personaId: String,
        assignedPlanItems: List<DayPlanItem>,
        localVisits: List<VisitEntity>,
        referrals: List<ReferralRecord>,
        syncJobs: List<SyncRecordItem>,
        followUps: List<FollowUpSummaryItem> = emptyList(),
        isOffline: Boolean = false,
        nowUtc: Instant = Instant.now()
    ): DaySummaryUiState {
        require(personaId.isNotBlank()) { "personaId must not be blank." }

        val scopedPlan = assignedPlanItems.filter { it.assignedTo == personaId }
        val scopedVisits = localVisits.filter { it.workerId == personaId }
        val scopedReferrals = referrals.filter { it.ashaPersonaId == personaId }
        val scopedJobs = syncJobs.filter { it.workerId == personaId }
        val scopedFollowUps = followUps.filter { it.workerId == personaId }

        val deliveredJobs = scopedJobs.filter { it.status == SyncJobOutcome.SIMULATION_DELIVERED }
        val failedJobs = scopedJobs.filter { it.status == SyncJobOutcome.SIMULATION_FAILED }
        val queuedJobs = scopedJobs.filter { it.status == SyncJobOutcome.QUEUED_OFFLINE }
        val pendingJobs = scopedJobs.filter { it.status == SyncJobOutcome.SIMULATION_PENDING }

        val completedVisitIds = buildSet {
            scopedPlan.filter { it.status == "completed" }.forEach { add(it.visitId) }
            scopedVisits.filter { it.status == "completed" }.forEach { add(it.id) }
            deliveredJobs.forEach { add(it.visitId) }
        }

        val deferredCount = buildSet {
            scopedPlan
                .filter { it.status == "deferred" && it.visitId !in completedVisitIds }
                .forEach { add(it.patientRef) }
            scopedVisits
                .filter { it.status == "deferred" && it.id !in completedVisitIds }
                .forEach { add(it.patientRef) }
        }.size

        val latestDeliveredByPatientProgramme = mutableMapOf<Pair<String, String>, String>()
        for (job in deliveredJobs) {
            val key = job.patientRef to job.programme
            val existing = latestDeliveredByPatientProgramme[key]
            if (existing == null || job.updatedAtUtc > existing) {
                latestDeliveredByPatientProgramme[key] = job.updatedAtUtc
            }
        }

        val draftCount = scopedVisits.count { visit ->
            val isDraft = visit.status == "draft" || visit.status == "draft_local"
            if (!isDraft || visit.id in completedVisitIds) {
                false
            } else {
                val deliveredTs = latestDeliveredByPatientProgramme[visit.patientRef to visit.programme]
                deliveredTs == null || visit.updatedAt > deliveredTs
            }
        }

        val referralByStatus = linkedMapOf(
            ReferralStatus.PENDING_ACK to 0,
            ReferralStatus.ACKNOWLEDGED to 0,
            ReferralStatus.ACCEPTED to 0,
            ReferralStatus.NEEDS_CLARIFICATION to 0,
            ReferralStatus.CLOSED to 0
        )
        for (ref in scopedReferrals) {
            referralByStatus[ref.status] = (referralByStatus[ref.status] ?: 0) + 1
        }
        val unresolvedReferrals = scopedReferrals.count { it.status != ReferralStatus.CLOSED }

        val lastSyncedUtc = deliveredJobs.maxOfOrNull { it.updatedAtUtc }

        val totals = DaySummaryTotals(
            assignedTotal = scopedPlan.size,
            completed = completedVisitIds.size,
            deferred = deferredCount,
            draft = draftCount,
            followUp = scopedFollowUps.size,
            referralTotal = scopedReferrals.size,
            referralsUnresolved = unresolvedReferrals,
            referralByStatus = referralByStatus,
            failedSync = failedJobs.size,
            queuedOffline = queuedJobs.size,
            simulationPending = pendingJobs.size,
            simulationDelivered = deliveredJobs.size
        )

        return DaySummaryUiState(
            personaId = personaId,
            generatedAtUtc = nowUtc.toString(),
            lastSyncedUtc = lastSyncedUtc,
            isOffline = isOffline,
            totals = totals,
            failedSyncJobs = failedJobs,
            queuedOfflineJobs = queuedJobs,
            simulationOnly = true
        )
    }

    fun applyRetryOutcome(
        job: SyncRecordItem,
        isOffline: Boolean,
        outcome: SyncJobOutcome,
        errorDetail: String? = null,
        nowUtc: Instant = Instant.now()
    ): SyncRecordItem {
        require(!isOffline) { "Cannot retry sync while offline." }
        if (job.status == SyncJobOutcome.SIMULATION_DELIVERED) {
            return job
        }
        return job.copy(
            status = outcome,
            retryCount = job.retryCount + 1,
            errorDetail = if (outcome == SyncJobOutcome.SIMULATION_FAILED) {
                errorDetail ?: "SIMULATION ONLY: Mock connector retry failed."
            } else {
                null
            },
            updatedAtUtc = nowUtc.toString()
        )
    }

    fun buildExport(state: DaySummaryUiState): DaySummaryExport {
        val t = state.totals
        val text = buildString {
            appendLine("[${state.disclaimer}]")
            appendLine("ASHA Evening Day Summary & Reconciliation")
            appendLine("Persona: ${state.personaId}")
            appendLine("Generated (UTC): ${state.generatedAtUtc}")
            appendLine("Last Synced (UTC): ${state.lastSyncedUtc ?: "Not synced yet"}")
            appendLine("Provenance: ${state.sourceProvenance} (schema v1.0)")
            appendLine()
            appendLine("Totals:")
            appendLine("- Assigned: ${t.assignedTotal}")
            appendLine("- Completed: ${t.completed}")
            appendLine("- Deferred: ${t.deferred}")
            appendLine("- Drafts: ${t.draft}")
            appendLine("- Follow-ups: ${t.followUp}")
            appendLine("- Referrals: ${t.referralTotal} (unresolved=${t.referralsUnresolved}, pending_ack=${t.referralByStatus[ReferralStatus.PENDING_ACK] ?: 0})")
            appendLine("- Failed syncs: ${t.failedSync}")
            appendLine("- Queued offline (NOT synced): ${t.queuedOffline}")
            append("- Delivered (Simulation only): ${t.simulationDelivered}")
        }
        return DaySummaryExport(
            simulationOnly = true,
            schemaVersion = "1.0",
            personaId = state.personaId,
            generatedAtUtc = state.generatedAtUtc,
            lastSyncedUtc = state.lastSyncedUtc,
            sourceProvenance = state.sourceProvenance,
            disclaimer = state.disclaimer,
            totals = state.totals,
            summaryText = text
        )
    }
}
