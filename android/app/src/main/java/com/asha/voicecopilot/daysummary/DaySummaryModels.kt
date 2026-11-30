package com.asha.voicecopilot.daysummary

import com.asha.voicecopilot.referral.ReferralStatus

enum class SyncJobOutcome {
    QUEUED_OFFLINE,
    SIMULATION_PENDING,
    SIMULATION_DELIVERED,
    SIMULATION_FAILED;

    companion object {
        fun fromWireStatus(value: String): SyncJobOutcome = when (value) {
            "queued_offline" -> QUEUED_OFFLINE
            "simulation_pending" -> SIMULATION_PENDING
            "simulation_delivered" -> SIMULATION_DELIVERED
            "simulation_failed" -> SIMULATION_FAILED
            else -> QUEUED_OFFLINE
        }
    }
}

data class SyncRecordItem(
    val jobId: String,
    val workerId: String,
    val visitId: String,
    val patientRef: String,
    val programme: String,
    val idempotencyKey: String,
    val status: SyncJobOutcome,
    val retryCount: Int = 0,
    val errorDetail: String? = null,
    val updatedAtUtc: String,
    val simulationOnly: Boolean = true
)

data class FollowUpSummaryItem(
    val id: String,
    val workerId: String,
    val visitId: String,
    val target: String,
    val status: String = "open"
)

data class DaySummaryTotals(
    val assignedTotal: Int,
    val completed: Int,
    val deferred: Int,
    val draft: Int,
    val followUp: Int,
    val referralTotal: Int,
    val referralsUnresolved: Int,
    val referralByStatus: Map<ReferralStatus, Int>,
    val failedSync: Int,
    val queuedOffline: Int,
    val simulationPending: Int,
    val simulationDelivered: Int
)

data class DaySummaryUiState(
    val personaId: String,
    val generatedAtUtc: String,
    val lastSyncedUtc: String?,
    val isOffline: Boolean,
    val sourceProvenance: String = "local_room_cache + synthetic_fixture",
    val disclaimer: String = "SIMULATION ONLY — Synthetic Demo Data · Not a Government Clinical Submission",
    val totals: DaySummaryTotals,
    val failedSyncJobs: List<SyncRecordItem>,
    val queuedOfflineJobs: List<SyncRecordItem>,
    val simulationOnly: Boolean = true
)

data class DaySummaryExport(
    val simulationOnly: Boolean = true,
    val schemaVersion: String = "1.0",
    val personaId: String,
    val generatedAtUtc: String,
    val lastSyncedUtc: String?,
    val sourceProvenance: String,
    val disclaimer: String,
    val totals: DaySummaryTotals,
    val summaryText: String
)
