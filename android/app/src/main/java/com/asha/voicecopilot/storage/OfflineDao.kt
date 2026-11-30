package com.asha.voicecopilot.storage

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query

@Dao
interface OfflineDao {

    @Query("SELECT * FROM cached_task WHERE workerId = :workerId ORDER BY priority DESC, dueDateUtc ASC")
    suspend fun getCachedTasks(workerId: String): List<CachedTaskEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertCachedTasks(tasks: List<CachedTaskEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertVisit(visit: VisitEntity)

    @Query("SELECT * FROM visit WHERE workerId = :workerId AND status = 'draft_local' ORDER BY updatedAt DESC")
    suspend fun getDraftVisits(workerId: String): List<VisitEntity>

    @Query("SELECT * FROM visit WHERE workerId = :workerId ORDER BY updatedAt DESC")
    suspend fun getVisitsForWorker(workerId: String): List<VisitEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertObservations(observations: List<ObservationEntity>)

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun enqueueSyncJob(job: SyncJobEntity): Long

    @Query("SELECT * FROM sync_job WHERE status = 'queued_offline' ORDER BY createdAt ASC")
    suspend fun getPendingSyncJobs(): List<SyncJobEntity>

    @Query("SELECT * FROM sync_job WHERE status = 'simulation_failed' ORDER BY createdAt ASC")
    suspend fun getFailedSyncJobs(): List<SyncJobEntity>

    @Query("SELECT * FROM sync_job ORDER BY createdAt DESC")
    suspend fun getAllSyncJobs(): List<SyncJobEntity>

    @Query("UPDATE sync_job SET status = :status WHERE id = :jobId")
    suspend fun updateSyncJobStatus(jobId: String, status: String)
}
