package com.asha.voicecopilot.storage

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "cached_task")
data class CachedTaskEntity(
    @PrimaryKey val id: String,
    val workerId: String,
    val patientRef: String,
    val patientName: String,
    val programme: String,
    val dueDateUtc: String,
    val priority: String,
    val cachedAtUtc: String
)
