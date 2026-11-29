package com.asha.voicecopilot.dayplan

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class DayPlanSorterAndFilterTest {

    private val sampleItems = listOf(
        DayPlanItem(
            visitId = "V1",
            patientRef = "A001",
            patientName = "Baby of Anitha",
            householdId = "H001",
            assignedTo = "demo_rural_1",
            wardOrFacility = "Ward 3, Rural North",
            programme = Programme.SSBSK,
            deadlineUtc = "2026-11-30T11:30:00Z",
            isOverdue = false,
            priority = VisitPriority.HIGH,
            priorityRationale = "Newborn day-14 check",
            sourceProvenance = "SSBSK Schedule",
            status = "due"
        ),
        DayPlanItem(
            visitId = "V2",
            patientRef = "A002",
            patientName = "Lakshmi Nair",
            householdId = "H002",
            assignedTo = "demo_rural_1",
            wardOrFacility = "Ward 3, Rural North",
            programme = Programme.NCD,
            deadlineUtc = "2026-11-28T11:30:00Z",
            isOverdue = true,
            priority = VisitPriority.HIGH,
            priorityRationale = "Overdue hypertension follow-up",
            sourceProvenance = "SHAILI NCD Register (Simulation)",
            status = "overdue"
        ),
        DayPlanItem(
            visitId = "V3",
            patientRef = "A004",
            patientName = "Baby of Deepa",
            householdId = "H004",
            assignedTo = "demo_rural_1",
            wardOrFacility = "Ward 4, Rural North",
            programme = Programme.SSBSK,
            deadlineUtc = "2026-11-30T16:00:00Z",
            isOverdue = false,
            priority = VisitPriority.LOW,
            priorityRationale = "Routine day-28 check",
            sourceProvenance = "SSBSK Schedule",
            status = "due"
        ),
        DayPlanItem(
            visitId = "U1",
            patientRef = "U001",
            patientName = "Urban Patient",
            householdId = "H007",
            assignedTo = "demo_urban_1",
            wardOrFacility = "Ward 14, Urban Kochi",
            programme = Programme.SSBSK,
            deadlineUtc = "2026-11-30T09:00:00Z",
            isOverdue = true,
            priority = VisitPriority.HIGH,
            priorityRationale = "Urban newborn check",
            sourceProvenance = "SSBSK Schedule",
            status = "overdue"
        )
    )

    @Test
    fun `filterAndSort scopes strictly to persona and sorts overdue then priority then deadline`() {
        val sorted = DayPlanSorterAndFilter.filterAndSort("demo_rural_1", sampleItems)
        assertEquals(listOf("V2", "V1", "V3"), sorted.map { it.visitId })
        assertTrue(sorted.all { it.assignedTo == "demo_rural_1" })
    }

    @Test
    fun `filterAndSort supports programme, wardOrFacility, and overdueOnly filters`() {
        val ssbskOnly = DayPlanSorterAndFilter.filterAndSort(
            "demo_rural_1",
            sampleItems,
            DayPlanFilter(programme = Programme.SSBSK)
        )
        assertEquals(listOf("V1", "V3"), ssbskOnly.map { it.visitId })

        val ward4Only = DayPlanSorterAndFilter.filterAndSort(
            "demo_rural_1",
            sampleItems,
            DayPlanFilter(wardOrFacility = "Ward 4")
        )
        assertEquals(listOf("V3"), ward4Only.map { it.visitId })

        val overdueOnly = DayPlanSorterAndFilter.filterAndSort(
            "demo_rural_1",
            sampleItems,
            DayPlanFilter(overdueOnly = true)
        )
        assertEquals(listOf("V2"), overdueOnly.map { it.visitId })
    }
}
