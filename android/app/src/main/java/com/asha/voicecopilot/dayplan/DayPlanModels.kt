package com.asha.voicecopilot.dayplan

enum class Programme {
    SSBSK,
    NCD
}

enum class VisitPriority(val rank: Int) {
    HIGH(0),
    MEDIUM(1),
    LOW(2)
}

data class DayPlanItem(
    val visitId: String,
    val patientRef: String,
    val patientName: String,
    val householdId: String,
    val assignedTo: String,
    val wardOrFacility: String,
    val programme: Programme,
    val deadlineUtc: String,
    val isOverdue: Boolean,
    val priority: VisitPriority,
    val priorityRationale: String,
    val sourceProvenance: String,
    val status: String
)

data class DayPlanFilter(
    val programme: Programme? = null,
    val wardOrFacility: String? = null,
    val priority: VisitPriority? = null,
    val overdueOnly: Boolean = false
)

data class DayPlanCounts(
    val total: Int,
    val overdue: Int,
    val dueToday: Int,
    val ssbskCount: Int,
    val ncdCount: Int
)

data class DayPlanUiState(
    val personaId: String,
    val lastSyncedUtc: String?,
    val isOffline: Boolean,
    val cacheAgeLabel: String,
    val items: List<DayPlanItem>,
    val counts: DayPlanCounts,
    val simulationOnly: Boolean = true
)
