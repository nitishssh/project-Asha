package com.asha.voicecopilot.offline

import com.asha.voicecopilot.storage.CachedTaskEntity
import com.asha.voicecopilot.storage.ObservationEntity
import com.asha.voicecopilot.storage.OfflineDao
import com.asha.voicecopilot.storage.SyncJobEntity
import com.asha.voicecopilot.storage.VisitEntity
import java.time.Duration
import java.time.Instant
import java.util.UUID

data class CachedDayPlan(
    val tasks: List<CachedTaskEntity>,
    val lastSyncedUtc: String?,
    val cacheAgeMinutes: Long?,
    val isOffline: Boolean
)

data class ManualObservationInput(
    val fieldName: String,
    val value: String,
    val unit: String = ""
)

data class OfflineDraftReceipt(
    val visitId: String,
    val idempotencyKey: String,
    val syncStatus: String = "queued_offline",
    val simulationOnly: Boolean = true,
    val message: String = "SIMULATION ONLY: Saved locally offline; queued for sync when online."
)

class OfflineWorkflowManager(
    private val offlineDao: OfflineDao,
    private val networkMonitor: NetworkStatusMonitor
) {

    suspend fun loadCachedDayPlan(
        workerId: String,
        nowUtc: Instant = Instant.now()
    ): CachedDayPlan {
        val tasks = offlineDao.getCachedTasks(workerId)
        val latestCachedUtc = tasks.maxOfOrNull { it.cachedAtUtc }
        val ageMinutes = latestCachedUtc?.let {
            val cachedInstant = Instant.parse(it)
            maxOf(0L, Duration.between(cachedInstant, nowUtc).toMinutes())
        }
        return CachedDayPlan(
            tasks = tasks,
            lastSyncedUtc = latestCachedUtc,
            cacheAgeMinutes = ageMinutes,
            isOffline = !networkMonitor.isOnline()
        )
    }

    suspend fun saveManualDraftOffline(
        workerId: String,
        patientRef: String,
        programme: String,
        manualFields: List<ManualObservationInput>,
        nowUtc: Instant = Instant.now()
    ): OfflineDraftReceipt {
        val nowIso = nowUtc.toString()
        val visitId = "visit-${UUID.randomUUID()}"

        val visit = VisitEntity(
            id = visitId,
            workerId = workerId,
            patientRef = patientRef,
            programme = programme,
            status = "draft_local",
            schemaVersion = "1.0",
            createdAt = nowIso,
            updatedAt = nowIso
        )
        offlineDao.upsertVisit(visit)

        val observations = manualFields.map { input ->
            ObservationEntity(
                id = "obs-${UUID.randomUUID()}",
                visitId = visitId,
                fieldName = input.fieldName,
                value = input.value,
                unit = input.unit,
                source = "manual",
                needsConfirmation = 0,
                utteranceExcerpt = "",
                confirmedAt = nowIso,
                confirmedBy = workerId
            )
        }
        if (observations.isNotEmpty()) {
            offlineDao.insertObservations(observations)
        }

        val idempotencyKey = IdempotencyKeyGenerator.generate(
            patientRef = patientRef,
            programme = programme,
            instant = nowUtc
        )
        val syncJob = SyncJobEntity(
            id = "sync-${UUID.randomUUID()}",
            idempotencyKey = idempotencyKey,
            action = "submit_${programme}_visit",
            status = "queued_offline",
            payload = "{\"visit_id\":\"$visitId\",\"patient_ref\":\"$patientRef\",\"programme\":\"$programme\"}",
            createdAt = nowIso
        )
        offlineDao.enqueueSyncJob(syncJob)

        return OfflineDraftReceipt(
            visitId = visitId,
            idempotencyKey = idempotencyKey
        )
    }

    suspend fun recoverInProgressDrafts(workerId: String): List<VisitEntity> {
        return offlineDao.getDraftVisits(workerId)
    }
}
