package com.asha.voicecopilot.identity

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class PatientIdentityGateTest {

    private val lakshmi1 = PatientRecord(
        patientRef = "A002",
        patientName = "Lakshmi Nair",
        ageDisplay = "62 yrs",
        householdId = "H002",
        wardOrGuardian = "Ward 3, Rural North",
        assignedTo = "demo_rural_1"
    )

    private val lakshmi2 = PatientRecord(
        patientRef = "A003",
        patientName = "Lakshmi Nair",
        ageDisplay = "54 yrs",
        householdId = "H003",
        wardOrGuardian = "Ward 4, Rural North",
        assignedTo = "demo_rural_1"
    )

    private val urbanPatient = PatientRecord(
        patientRef = "U001",
        patientName = "Thomas Varghese",
        ageDisplay = "59 yrs",
        householdId = "H008",
        wardOrGuardian = "Ward 14, Urban Kochi",
        assignedTo = "demo_urban_1"
    )

    private val caseload = listOf(lakshmi1, lakshmi2, urbanPatient)

    @Test
    fun `verify succeeds when at least 2 identifiers match`() {
        val result = PatientIdentityGate.verify(
            target = lakshmi1,
            providedIdentifiers = mapOf("patient_name" to "Lakshmi Nair", "household_id" to "H002"),
            assignedCaseload = caseload
        )
        assertTrue(result is IdentityCheckResult.Verified)
    }

    @Test
    fun `verify blocks on identical name when only name matches`() {
        val result = PatientIdentityGate.verify(
            target = lakshmi1,
            providedIdentifiers = mapOf("patient_name" to "Lakshmi Nair"),
            assignedCaseload = caseload
        )
        assertTrue(result is IdentityCheckResult.Blocked)
        val blocked = result as IdentityCheckResult.Blocked
        assertTrue(IdentityMismatchReason.AMBIGUOUS_NAME in blocked.reasons)
        assertEquals(3, blocked.correctionOptions.size)
    }

    @Test
    fun `verify blocks on identifier mismatch`() {
        val result = PatientIdentityGate.verify(
            target = lakshmi1,
            providedIdentifiers = mapOf("patient_name" to "Lakshmi Nair", "household_id" to "H999"),
            assignedCaseload = caseload
        )
        assertTrue(result is IdentityCheckResult.Blocked)
        val blocked = result as IdentityCheckResult.Blocked
        assertTrue(IdentityMismatchReason.IDENTIFIER_MISMATCH in blocked.reasons)
    }

    @Test
    fun `resolve supports confirm, persona-scoped search, and defer`() {
        assertThrows(IllegalArgumentException::class.java) {
            PatientIdentityGate.resolve(
                IdentityCorrectionAction.ConfirmAndProceed(explicitAffirmation = false),
                lakshmi1,
                caseload
            )
        }

        val confirmed = PatientIdentityGate.resolve(
            IdentityCorrectionAction.ConfirmAndProceed(explicitAffirmation = true, note = "Verified in person"),
            lakshmi1,
            caseload
        )
        assertTrue(confirmed is IdentityResolutionOutcome.ConfirmedToProceed)

        val searched = PatientIdentityGate.resolve(
            IdentityCorrectionAction.SearchAssignedList(query = ""),
            lakshmi1,
            caseload
        ) as IdentityResolutionOutcome.SearchResults
        assertEquals(2, searched.matches.size)
        assertTrue(searched.matches.all { it.assignedTo == "demo_rural_1" })

        val deferred = PatientIdentityGate.resolve(
            IdentityCorrectionAction.DeferVisit(note = "Patient away"),
            lakshmi1,
            caseload
        ) as IdentityResolutionOutcome.Deferred
        assertEquals("deferred", deferred.status)
        assertEquals("identity_not_confirmed", deferred.reason)
    }
}
