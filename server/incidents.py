from dataclasses import dataclass, field
from enum import StrEnum

from confidence import confidence
from models import Event

CONFIRM_P = 0.8
NEW_TIMEOUT_MS = 30_000
LOST_AFTER_MS = 10_000
CLOSE_AFTER_MS = 120_000


class State(StrEnum):
    NEW = "new"
    CONFIRMED = "confirmed"   # decided by the system
    ACTIVE = "active"         # accepted by a security officer
    LOST = "lost"
    CLOSED = "closed"


@dataclass
class Incident:
    id: int
    drone_id: str
    opened_at: int
    last_seen: int
    event: Event                                             # latest event
    state: State | None = None
    before_lost: State | None = None                         # where T6 returns to
    confidence: float = 0.0
    last_heard: dict[str, int] = field(default_factory=dict)  # receiver_id -> t_srv


@dataclass
class Transition:
    incident: Incident
    rule: str
    old: State | None
    new: State
    at: int
    confidence: float


class IncidentManager:
    def __init__(self, next_id: int = 1):
        self.next_id = next_id
        self.open: dict[str, Incident] = {}

    def on_event(self, event: Event, t_srv: int) -> list[Transition]:
        """Called for every event, duplicates too: they show who hears the drone."""
        changes = []

        inc = self.open.get(event.drone_id)
        if inc is None:
            inc = Incident(self.next_id, event.drone_id, t_srv, t_srv, event)
            self.next_id += 1
            self.open[event.drone_id] = inc
            changes.append(self._move(inc, State.NEW, "T1", t_srv))

        inc.event = event
        inc.last_seen = t_srv
        inc.last_heard[event.receiver_id] = t_srv
        inc.confidence = confidence(inc.last_heard, t_srv)

        if inc.state == State.LOST:
            changes.append(self._move(inc, inc.before_lost, "T6", t_srv))

        if inc.state == State.NEW and inc.confidence >= CONFIRM_P:
            changes.append(self._move(inc, State.CONFIRMED, "T2", t_srv))

        return changes

    def tick(self, now: int) -> list[Transition]:
        """Called every second: silence sends no event, so time must be checked."""
        changes = []
        for inc in list(self.open.values()):
            silent = now - inc.last_seen
            inc.confidence = confidence(inc.last_heard, now)

            if inc.state == State.NEW and silent >= NEW_TIMEOUT_MS:
                changes.append(self._move(inc, State.CLOSED, "T3", now))
            elif inc.state in  (State.CONFIRMED, State.ACTIVE) and silent >= LOST_AFTER_MS:
                inc.before_lost = inc.state
                changes.append(self._move(inc, State.LOST, "T5", now))
            elif inc.state == State.LOST and silent >= CLOSE_AFTER_MS:
                changes.append(self._move(inc, State.CLOSED, "T7", now))

        return changes

    def accept(self, incident_id: int, now: int) -> list[Transition]:
        """Security officer confirms the incident."""
        return self._by_officer(incident_id, State.CONFIRMED, State.ACTIVE, "T4", now)

    def close(self, incident_id: int, now: int) -> list[Transition]:
        """Security officer closes the incident."""
        return self._by_officer(incident_id, State.ACTIVE, State.CLOSED, "T8", now)

    def _by_officer(self, incident_id, required, new, rule, now) -> list[Transition]:
        for inc in list(self.open.values()):
            if inc.id == incident_id and inc.state == required:
                return [self._move(inc, new, rule, now)]
        return []

    def _move(self, inc: Incident, new: State, rule: str, now: int) -> Transition:
        old = inc.state
        inc.state = new
        if new == State.CLOSED:
            del self.open[inc.drone_id]
        return Transition(inc, rule, old, new, now, inc.confidence)
