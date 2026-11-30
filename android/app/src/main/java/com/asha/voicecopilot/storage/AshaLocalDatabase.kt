package com.asha.voicecopilot.storage

import androidx.room.Database
import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.PrimaryKey
import androidx.room.RoomDatabase

@Entity(tableName = "visit")
data class VisitEntity(
    @PrimaryKey val id: String,
    val workerId: String,
    val patientRef: String,
    val programme: String,
    val status: String,
    val schemaVersion: String,
    val createdAt: String,
    val updatedAt: String
)

@Entity(
    tableName = "observation",
    foreignKeys = [
        ForeignKey(
            entity = VisitEntity::class,
            parentColumns = ["id"],
            childColumns = ["visitId"],
            onDelete = ForeignKey.CASCADE
        )
    ],
    indices = [Index(value = ["visitId"], name = "idx_observation_visit")]
)
data class ObservationEntity(
    @PrimaryKey val id: String,
    val visitId: String,
    val fieldName: String,
    val value: String,
    val unit: String,
    val source: String,
    val needsConfirmation: Int,
    val utteranceExcerpt: String,
    val confirmedAt: String?,
    val confirmedBy: String?
)

@Entity(
    tableName = "sync_job",
    indices = [
        Index(value = ["idempotencyKey"], unique = true),
        Index(value = ["status"], name = "idx_sync_job_status")
    ]
)
data class SyncJobEntity(
    @PrimaryKey val id: String,
    val idempotencyKey: String,
    val action: String,
    val status: String,
    val payload: String,
    val createdAt: String
)

@Database(
    entities = [
        VisitEntity::class,
        ObservationEntity::class,
        SyncJobEntity::class,
        CachedTaskEntity::class
    ],
    version = 2,
    exportSchema = false
)
abstract class AshaLocalDatabase : RoomDatabase() {
    abstract fun offlineDao(): OfflineDao
}
