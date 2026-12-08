"""Explicit workflow state machine for central agent orchestration."""

from app.models import WorkflowState

ALLOWED_TRANSITIONS: dict[WorkflowState, set[WorkflowState]] = {
    WorkflowState.CREATED: {WorkflowState.MONITORING, WorkflowState.FAILED},
    WorkflowState.MONITORING: {WorkflowState.PLANNING, WorkflowState.FAILED},
    WorkflowState.PLANNING: {WorkflowState.VALIDATING, WorkflowState.FAILED},
    WorkflowState.VALIDATING: {WorkflowState.RESERVING, WorkflowState.FAILED},
    WorkflowState.RESERVING: {
        WorkflowState.DISPATCHING,
        WorkflowState.COMPENSATING,
        WorkflowState.FAILED,
    },
    WorkflowState.DISPATCHING: {
        WorkflowState.COMPLETED,
        WorkflowState.COMPENSATING,
        WorkflowState.FAILED,
    },
    WorkflowState.COMPENSATING: {WorkflowState.COMPENSATED, WorkflowState.FAILED},
    WorkflowState.COMPLETED: set(),
    WorkflowState.COMPENSATED: set(),
    WorkflowState.FAILED: set(),
}


class WorkflowStateMachine:
    """Tracks and validates workflow state transitions during coordination."""

    def __init__(self) -> None:
        self._state = WorkflowState.CREATED
        self._history: list[WorkflowState] = [WorkflowState.CREATED]

    @property
    def current_state(self) -> WorkflowState:
        """Return the current workflow state."""
        return self._state

    @property
    def history(self) -> list[WorkflowState]:
        """Return an ordered copy of visited workflow states."""
        return list(self._history)

    def transition(self, next_state: WorkflowState) -> WorkflowState:
        """Advance to next_state if permitted by ALLOWED_TRANSITIONS."""
        allowed = ALLOWED_TRANSITIONS[self._state]
        if next_state not in allowed:
            raise ValueError(
                f"Invalid workflow state transition: {self._state.value} -> {next_state.value}."
            )
        self._state = next_state
        self._history.append(next_state)
        return self._state
