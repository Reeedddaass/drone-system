import math
import os
from dataclasses import dataclass

from incidents import Incident, State, Transition

RUNWAY_LAT = float(os.environ.get("RUNWAY_LAT", "55.7100"))
RUNWAY_LON = float(os.environ.get("RUNWAY_LON", "21.1400"))
RUNWAY_RADIUS_M = 500

OFFLINE_AFTER_MS = 15_000


@dataclass
class Alert:
    rule: str
    role: str 
    text: str
    at: int
    incident_id: int | None = None


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Flat-earth distance: accurate enough for a few kilometres."""
    north = (lat2 - lat1) * 111_320
    east = (lon2 - lon1) * 111_320 * math.cos(math.radians(lat1))
    return math.hypot(north, east)


class AlertManager:
    """Rules R1, R2, R3 and R5: who must know about an incident."""

    def __init__(self):
        self.informed: dict[int, set[str]] = {}

    def check(self, inc: Incident, now: int) -> list[Alert]:
        """Called after every event: the drone can come near the runway later."""
        if inc.state not in (State.CONFIRMED, State.ACTIVE):
            return []

        e = inc.event
        alerts = []

        def send(rule: str, role: str, text: str) -> None:
            informed = self.informed.setdefault(inc.id, set())
            if role not in informed:#
                informed.add(role)
                alerts.append(Alert(rule, role, text, now, inc.id))

        send("R1", "security", f"Drone {inc.drone_id} at {e.lat:.5f}, {e.lon:.5f}, {e.alt:.0f} m, P={inc.confidence:.2f}")

        d = distance_m(e.lat, e.lon, RUNWAY_LAT, RUNWAY_LON)
        if d <= RUNWAY_RADIUS_M:
            send("R2", "tower", f"Drone {inc.drone_id} is {d:.0f} m from the runway")

        if e.operator_lat is not None and e.operator_lon is not None:
            send("R3", "police", f"Operator: lat = {e.operator_lat} lon = {e.operator_lon}" )

        return alerts

    def on_transition(self, t: Transition) -> list[Alert]:
        """R5: tell everyone informed earlier that the incident is lost or closed."""
        if t.new not in (State.LOST, State.CLOSED):
            return []
        inc = t.incident
        roles = sorted(self.informed.get(inc.id, set()))
        if t.new == State.CLOSED:
            self.informed.pop(inc.id, None)
        return [Alert("R5", role, f"Incident #{inc.id} is {t.new}", t.at, inc.id) for role in roles]


class ReceiverMonitor:
    """Rule R4: a receiver without heartbeats is not working (FR-08)."""

    def __init__(self, receivers: list[str], now: int):
        self.last_beat = {r: now for r in receivers}
        self.offline: set[str] = set()

    def on_heartbeat(self, receiver_id: str, now: int) -> None:
        self.last_beat[receiver_id] = now
        if receiver_id in self.offline:
            self.offline.remove(receiver_id)
            print(f"{receiver_id} is back online")

    def tick(self, now: int) -> list[Alert]:
        alerts = []
        for r, t in self.last_beat.items():
            if now - t > OFFLINE_AFTER_MS and r not in self.offline:
                self.offline.add(r)
                alerts.append(Alert("R4", "admin", f"Receiver {r} is not working", now))
        return alerts
