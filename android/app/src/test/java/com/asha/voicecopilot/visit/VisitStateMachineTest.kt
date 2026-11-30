package com.asha.voicecopilot.visit

import org.junit.Assert.assertEquals
import org.junit.Test

class VisitStateMachineTest {
    @Test fun happyPathReachesConfirmed() {
        val machine = VisitStateMachine()
        machine.transitionTo(VisitState.PatientSelected)
        machine.transitionTo(VisitState.Recording)
        machine.transitionTo(VisitState.DraftReady)
        machine.transitionTo(VisitState.ReadingBack)
        machine.transitionTo(VisitState.Confirmed)
        assertEquals(VisitState.Confirmed, machine.state)
    }

    @Test fun reviewCanReturnToDraftAndReadBack() {
        val machine = VisitStateMachine(VisitState.NeedsReview)
        machine.transitionTo(VisitState.DraftReady)
        machine.transitionTo(VisitState.ReadingBack)
        assertEquals(VisitState.ReadingBack, machine.state)
    }

    @Test(expected = InvalidVisitTransition::class)
    fun cannotConfirmBeforeReadback() {
        VisitStateMachine(VisitState.DraftReady).transitionTo(VisitState.Confirmed)
    }

    @Test(expected = InvalidVisitTransition::class)
    fun confirmedIsTerminal() {
        VisitStateMachine(VisitState.Confirmed).transitionTo(VisitState.Recording)
    }

    @Test fun failureCanRestartAtPatientSelection() {
        val machine = VisitStateMachine(VisitState.Recording)
        machine.transitionTo(VisitState.Failed)
        machine.transitionTo(VisitState.PatientSelected)
        assertEquals(VisitState.PatientSelected, machine.state)
    }
}
