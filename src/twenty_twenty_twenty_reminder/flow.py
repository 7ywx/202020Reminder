from __future__ import annotations

from enum import Enum, auto


class FlowState(Enum):
    """The single authoritative state of the reminder flow."""

    NOT_STARTED = auto()
    FOCUSING = auto()
    PAUSED = auto()
    WAITING_BREAK_CONFIRMATION = auto()
    RESTING = auto()


class FlowEvent(Enum):
    START = auto()
    PAUSE = auto()
    REQUEST_BREAK = auto()
    BEGIN_BREAK = auto()
    COMPLETE_AND_CONTINUE = auto()
    COMPLETE_AND_PAUSE = auto()
    SKIP_BREAK = auto()
    SNOOZE = auto()
    RESET_AND_START = auto()
    RESET_AND_PAUSE = auto()


_TRANSITIONS: dict[tuple[FlowState, FlowEvent], FlowState] = {
    (FlowState.NOT_STARTED, FlowEvent.START): FlowState.FOCUSING,
    (FlowState.PAUSED, FlowEvent.START): FlowState.FOCUSING,
    (FlowState.FOCUSING, FlowEvent.PAUSE): FlowState.PAUSED,
    (FlowState.FOCUSING, FlowEvent.REQUEST_BREAK): FlowState.WAITING_BREAK_CONFIRMATION,
    (FlowState.PAUSED, FlowEvent.REQUEST_BREAK): FlowState.WAITING_BREAK_CONFIRMATION,
    (FlowState.WAITING_BREAK_CONFIRMATION, FlowEvent.BEGIN_BREAK): FlowState.RESTING,
    (FlowState.RESTING, FlowEvent.COMPLETE_AND_CONTINUE): FlowState.FOCUSING,
    (FlowState.RESTING, FlowEvent.COMPLETE_AND_PAUSE): FlowState.PAUSED,
    (FlowState.WAITING_BREAK_CONFIRMATION, FlowEvent.SKIP_BREAK): FlowState.FOCUSING,
    (FlowState.RESTING, FlowEvent.SKIP_BREAK): FlowState.FOCUSING,
    (FlowState.WAITING_BREAK_CONFIRMATION, FlowEvent.SNOOZE): FlowState.FOCUSING,
    (FlowState.RESTING, FlowEvent.SNOOZE): FlowState.FOCUSING,
}

for _state in (FlowState.NOT_STARTED, FlowState.FOCUSING, FlowState.PAUSED):
    _TRANSITIONS[(_state, FlowEvent.RESET_AND_START)] = FlowState.FOCUSING
for _state in (FlowState.FOCUSING, FlowState.PAUSED):
    _TRANSITIONS[(_state, FlowEvent.RESET_AND_PAUSE)] = FlowState.PAUSED


def transition(state: FlowState, event: FlowEvent) -> FlowState:
    """Return the next state, rejecting invalid flow transitions."""

    try:
        return _TRANSITIONS[(state, event)]
    except KeyError as exc:
        raise ValueError(f"Invalid reminder transition: {state.name} + {event.name}") from exc


def can_transition(state: FlowState, event: FlowEvent) -> bool:
    return (state, event) in _TRANSITIONS
