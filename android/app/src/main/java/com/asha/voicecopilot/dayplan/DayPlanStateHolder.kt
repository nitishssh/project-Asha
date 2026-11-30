package com.asha.voicecopilot.dayplan

import com.asha.voicecopilot.offline.OfflineWorkflowManager
import java.time.Instant

class DayPlanStateHolder(
    private val personaId: String,
    private val offlineWorkflowManager: OfflineWorkflowManager? = null
) {

    var uiState: DayPlanUiState = DayPlanUiState(
        personaId = personaId,
        lastSyncedUtc = null,
        isOffline = false,
        cacheAgeLabel = "Not synced",
        items = emptyList(),
        counts = DayPlanCounts(0, 0, 0, 0, 0)
    )
        private set

    fun updateFromItems(
        assignedItems: List<DayPlanItem>,
        filter: DayPlanFilter = DayPlanFilter(),
        lastSyncedUtc: String? = uiState.lastSyncedUtc,
        isOffline: Boolean = uiState.isOffline,
        cacheAgeLabel: String = uiState.cacheAgeLabel
    ): DayPlanUiState {
        val sorted = DayPlanSorterAndFilter.filterAndSort(personaId, assignedItems, filter)
        val counts = DayPlanSorterAndFilter.computeCounts(sorted)
        uiState = DayPlanUiState(
            personaId = personaId,
            lastSyncedUtc = lastSyncedUtc,
            isOffline = isOffline,
            cacheAgeLabel = cacheAgeLabel,
            items = sorted,
            counts = counts
        )
        return uiState
    }

    suspend fun refreshCacheMetadata(nowUtc: Instant = Instant.now()): DayPlanUiState {
        val manager = offlineWorkflowManager ?: return uiState
        val cached = manager.loadCachedDayPlan(personaId, nowUtc)
        val ageLabel = cached.cacheAgeMinutes?.let { "${it}m ago" } ?: "Not synced"
        uiState = uiState.copy(
            lastSyncedUtc = cached.lastSyncedUtc,
            isOffline = cached.isOffline,
            cacheAgeLabel = ageLabel
        )
        return uiState
    }

    /**
     * Supports the <=2-tap UX constraint by selecting the top-priority visit directly.
     */
    fun selectPrimaryVisit(): DayPlanItem? = uiState.items.firstOrNull()
}
