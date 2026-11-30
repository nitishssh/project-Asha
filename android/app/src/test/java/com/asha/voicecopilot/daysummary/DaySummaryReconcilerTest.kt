package com.asha.voicecopilot.daysummary

import com.asha.voicecopilot.dayplan.DayPlanItem
import com.asha.voicecopilot.dayplan.Programme
import com.asha.voicecopilot.dayplan.VisitPriority
import com.asha.voicecopilot.referral.ReferralRecord
import com.asha.voicecopilot.referral.ReferralStatus
import com.asha.voicecopilot.storage.VisitEntity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant

class DaySummaryReconcilerTest {

    private fun planItem(visitId: String, patientRef: String, assignedTo: String = "demo_rural_1") =
        DayPlanItem(
            visitId = visitId,
            patientRef = patientRef,
            patientName = "Patient $patientRef",
            householdId = "H-$patientRef",
            assignedTo = assignedTo,
            wardOrFacility = "Ward 3, Rural North",
            programme = Programme.SSBSK,
            deadlineUtc = "2026-11-30T12:00:00Z",
            isOverdue = false,
            priority = VisitPriority.HIGH,
            priorityRationale = "Scheduled check",
            sourceProvenance = "SSBSK Schedule",
            status = "due"
        )

    @Test
    fun `reconcile computes all totals scoped to persona without counting queued or failed as synced`() {
        val plan = listOf(
            planItem("V-R01", "A001"),
            planItem("V-R02", "A002"),
            planItem("V-R03", "A003"),
            planItem("V-U01", "U001", assignedTo = "demo_urban_1")
        )
        val visits = listOf(
            VisitEntity("V-R01", "demo_rural_1", "A001", "ssbsk", "completed", "1.0", "2026-11-30T09:00:00Z", "2026-11-30T09:10:00Z"),
            VisitEntity("V-R02", "demo_rural_1", "A002", "ncd", "draft_local", "1.0", "2026-11-30T09:20:00Z", "2026-11-30T09:25:00Z"),
            VisitEntity("V-R03", "demo_rural_1", "A003", "ncd", "deferred", "1.0", "2026-11-30T09:30:00Z", "2026-11-30T09:35:00Z"),
            VisitEntity("V-U01", "demo_urban_1", "U001", "ssbsk", "completed", "1.0", "2026-11-30T09:00:00Z", "2026-11-30T09:10:00Z")
        )
        val referrals = listOf(
            ReferralRecord(
                referralId = "ref-1",
                visitId = "V-R01",
                ashaPersonaId = "demo_rural_1",
                recipientAnmId = "demo_anm_1",
                patientRef = "A001",
                programme = "ssbsk",
                referralReason = "Low weight",
                reviewedSummaryFields = mapOf("weight" to "2.1 kg"),
                status = ReferralStatus.PENDING_ACK,
                statusHistory = emptyList()
            )
        )
        val jobs = listOf(
            SyncRecordItem(
                jobId = "sync-1",
                workerId = "demo_rural_1",
                visitId = "V-R02",
                patientRef = "A002",
                programme = "ncd",
                idempotencyKey = "A002:2026-11-30:ncd:550e8400-e29b-41d4-a716-446655440001",
                status = SyncJobOutcome.SIMULATION_FAILED,
                errorDetail = "Connector 503",
                updatedAtUtc = "2026-11-30T10:00:00Z"
            ),
            SyncRecordItem(
                jobId = "sync-2",
                workerId = "demo_rural_1",
                visitId = "V-R03",
                patientRef = "A003",
                programme = "ncd",
                idempotencyKey = "A003:2026-11-30:ncd:550e8400-e29b-41d4-a716-446655440002",
                status = SyncJobOutcome.QUEUED_OFFLINE,
                updatedAtUtc = "2026-11-30T10:05:00Z"
            )
        )
        val followUps = listOf(
            FollowUpSummaryItem(id = "fu-1", workerId = "demo_rural_1", visitId = "V-R01", target = "reweigh_48h")
        )

        val state = DaySummaryReconciler.reconcile(
            personaId = "demo_rural_1",
            assignedPlanItems = plan,
            localVisits = visits,
            referrals = referrals,
            syncJobs = jobs,
            followUps = followUps,
            isOffline = false,
            nowUtc = Instant.parse("2026-11-30T18:00:00Z")
        )

        assertEquals(3, state.totals.assignedTotal)
        assertEquals(1, state.totals.completed)
        assertEquals(1, state.totals.deferred)
        assertEquals(1, state.totals.draft)
        assertEquals(1, state.totals.followUp)
        assertEquals(1, state.totals.referralTotal)
        assertEquals(1, state.totals.referralsUnresolved)
        assertEquals(1, state.totals.failedSync)
        assertEquals(1, state.totals.queuedOffline)
        assertEquals(0, state.totals.simulationDelivered)
        assertNull(state.lastSyncedUtc)

        val export = DaySummaryReconciler.buildExport(state)
        assertTrue(export.simulationOnly)
        assertTrue(export.summaryText.contains("SIMULATION ONLY"))
        assertTrue(export.summaryText.contains("Failed syncs: 1"))
    }

    @Test
    fun `applyRetryOutcome preserves idempotencyKey and updates retryCount`() {
        val failed = SyncRecordItem(
            jobId = "sync-1",
            workerId = "demo_rural_1",
            visitId = "V-R02",
            patientRef = "A002",
            programme = "ncd",
            idempotencyKey = "A002:2026-11-30:ncd:550e8400-e29b-41d4-a716-446655440001",
            status = SyncJobOutcome.SIMULATION_FAILED,
            errorDetail = "Connector 503",
            updatedAtUtc = "2026-11-30T10:00:00Z"
        )

        val retried = DaySummaryReconciler.applyRetryOutcome(
            job = failed,
            isOffline = false,
            outcome = SyncJobOutcome.SIMULATION_DELIVERED,
            nowUtc = Instant.parse("2026-11-30T11:00:00Z")
        )

        assertEquals(failed.idempotencyKey, retried.idempotencyKey)
        assertEquals(SyncJobOutcome.SIMULATION_DELIVERED, retried.status)
        assertEquals(1, retried.retryCount)
        assertNull(retried.errorDetail)
    }
}
