package com.asha.voicecopilot.dayplan

object DayPlanSorterAndFilter {

    fun filterAndSort(
        personaId: String,
        allAssignedItems: List<DayPlanItem>,
        filter: DayPlanFilter = DayPlanFilter()
    ): List<DayPlanItem> {
        val scoped = allAssignedItems.filter { it.assignedTo == personaId }

        val filtered = scoped.filter { item ->
            val programmeMatch = filter.programme == null || item.programme == filter.programme
            val facilityMatch = filter.wardOrFacility.isNullOrBlank() ||
                item.wardOrFacility.contains(filter.wardOrFacility.trim(), ignoreCase = true)
            val priorityMatch = filter.priority == null || item.priority == filter.priority
            val overdueMatch = !filter.overdueOnly || item.isOverdue
            programmeMatch && facilityMatch && priorityMatch && overdueMatch
        }

        return filtered.sortedWith(
            compareByDescending<DayPlanItem> { it.isOverdue }
                .thenBy { it.priority.rank }
                .thenBy { it.deadlineUtc }
        )
    }

    fun computeCounts(items: List<DayPlanItem>): DayPlanCounts {
        return DayPlanCounts(
            total = items.size,
            overdue = items.count { it.isOverdue },
            dueToday = items.count { it.status == "due" },
            ssbskCount = items.count { it.programme == Programme.SSBSK },
            ncdCount = items.count { it.programme == Programme.NCD }
        )
    }
}
