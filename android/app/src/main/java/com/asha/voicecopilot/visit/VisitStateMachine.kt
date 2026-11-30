package com.asha.voicecopilot.visit

sealed interface VisitState {
    data object Idle : VisitState
    data object PatientSelected : VisitState
    data object Recording : VisitState
    data object DraftReady : VisitState
    data object NeedsReview : VisitState
    data object ReadingBack : VisitState
    data object Confirmed : VisitState
    data object Failed : VisitState
}

class InvalidVisitTransition(from: VisitState, to: VisitState) :
    IllegalStateException("Invalid visit transition: $from -> $to")

class VisitStateMachine(initial: VisitState = VisitState.Idle) {
    var state: VisitState = initial
        private set

    fun transitionTo(next: VisitState) {
        if (next !in allowedTransitions[state].orEmpty()) {
            throw InvalidVisitTransition(state, next)
        }
        state = next
    }

    private companion object {
        val allowedTransitions = mapOf(
            VisitState.Idle to setOf(VisitState.PatientSelected),
            VisitState.PatientSelected to setOf(VisitState.Recording, VisitState.Failed),
            VisitState.Recording to setOf(VisitState.DraftReady, VisitState.Failed),
            VisitState.DraftReady to setOf(VisitState.NeedsReview, VisitState.ReadingBack, VisitState.Failed),
            VisitState.NeedsReview to setOf(VisitState.DraftReady, VisitState.ReadingBack, VisitState.Failed),
            VisitState.ReadingBack to setOf(VisitState.Confirmed, VisitState.NeedsReview, VisitState.Failed),
            VisitState.Confirmed to emptySet(),
            VisitState.Failed to setOf(VisitState.PatientSelected),
        )
    }
}
