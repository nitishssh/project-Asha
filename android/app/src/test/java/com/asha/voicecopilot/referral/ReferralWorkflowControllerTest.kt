package com.asha.voicecopilot.referral

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant

class ReferralWorkflowControllerTest {

    @Test
    fun `createReferral requires explicit approval and starts in PENDING_ACK`() {
        val controller = ReferralWorkflowController()
        assertThrows(IllegalArgumentException::class.java) {
            controller.createReferral(
                visitId = "V1",
                ashaPersonaId = "demo_rural_1",
                patientRef = "A001",
                programme = "ssbsk",
                reviewStatus = "ready_to_submit",
                explicitAshaApproval = false,
                reviewedSummaryFields = mapOf("weight" to "2.1 kg"),
                referralReason = "Low newborn weight observed"
            )
        }

        val created = controller.createReferral(
            visitId = "V1",
            ashaPersonaId = "demo_rural_1",
            patientRef = "A001",
            programme = "ssbsk",
            reviewStatus = "ready_to_submit",
            explicitAshaApproval = true,
            reviewedSummaryFields = mapOf("weight" to "2.1 kg"),
            referralReason = "Low newborn weight observed",
            nowUtc = Instant.parse("2026-11-30T10:00:00Z")
        )
        assertEquals(ReferralStatus.PENDING_ACK, created.status)
        assertTrue(created.simulationOnly)
        assertEquals(1, controller.getAnmInbox("demo_anm_1").unresolvedCount)
    }

    @Test
    fun `transitionStatus enforces full lifecycle and rejects skipping to CLOSED`() {
        val controller = ReferralWorkflowController()
        val created = controller.createReferral(
            visitId = "V1",
            ashaPersonaId = "demo_rural_1",
            patientRef = "A001",
            programme = "ssbsk",
            reviewStatus = "ready_to_submit",
            explicitAshaApproval = true,
            reviewedSummaryFields = mapOf("weight" to "2.1 kg"),
            referralReason = "Low newborn weight observed"
        )

        assertThrows(IllegalArgumentException::class.java) {
            controller.transitionStatus(
                referralId = created.referralId,
                anmPersonaId = "demo_anm_1",
                newStatus = ReferralStatus.CLOSED,
                outcomeNote = "Skipped"
            )
        }

        controller.transitionStatus(created.referralId, "demo_anm_1", ReferralStatus.ACKNOWLEDGED)
        controller.transitionStatus(created.referralId, "demo_anm_1", ReferralStatus.ACCEPTED)
        val closed = controller.transitionStatus(
            created.referralId,
            "demo_anm_1",
            ReferralStatus.CLOSED,
            outcomeNote = "PHC visit scheduled"
        )
        assertEquals(ReferralStatus.CLOSED, closed.status)
        assertEquals(4, closed.statusHistory.size)
        assertEquals(0, controller.getAnmInbox("demo_anm_1").unresolvedCount)
    }
}
