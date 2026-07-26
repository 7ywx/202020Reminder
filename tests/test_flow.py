from __future__ import annotations

import pytest

from twenty_twenty_twenty_reminder.flow import FlowEvent, FlowState, can_transition, transition


def test_complete_flow_uses_one_authoritative_state() -> None:
    state = FlowState.NOT_STARTED
    state = transition(state, FlowEvent.START)
    assert state is FlowState.FOCUSING

    state = transition(state, FlowEvent.REQUEST_BREAK)
    assert state is FlowState.WAITING_BREAK_CONFIRMATION

    state = transition(state, FlowEvent.BEGIN_BREAK)
    assert state is FlowState.RESTING

    state = transition(state, FlowEvent.COMPLETE_AND_CONTINUE)
    assert state is FlowState.FOCUSING


def test_snooze_and_skip_return_to_focusing() -> None:
    waiting = FlowState.WAITING_BREAK_CONFIRMATION

    assert transition(waiting, FlowEvent.SNOOZE) is FlowState.FOCUSING
    assert transition(waiting, FlowEvent.SKIP_BREAK) is FlowState.FOCUSING


def test_invalid_transition_is_rejected() -> None:
    assert can_transition(FlowState.NOT_STARTED, FlowEvent.BEGIN_BREAK) is False

    with pytest.raises(ValueError, match="Invalid reminder transition"):
        transition(FlowState.NOT_STARTED, FlowEvent.BEGIN_BREAK)


def test_reset_without_start_keeps_initial_state_unstarted() -> None:
    assert can_transition(FlowState.NOT_STARTED, FlowEvent.RESET_AND_PAUSE) is False
    assert transition(FlowState.FOCUSING, FlowEvent.RESET_AND_PAUSE) is FlowState.PAUSED
