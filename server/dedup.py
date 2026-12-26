from dataclasses import dataclass, field

from models import Event

WINDOW_MS = 5000
KEEP_MS = 300_000


@dataclass
class Detection:
    event: Event
    t_srv: int
    receivers: dict[str, Event] = field(default_factory=dict)
    id: int | None = None


class Deduplicator:
    def __init__(self, window_ms: int = WINDOW_MS):
        self.window_ms = window_ms
        self.recent: dict[tuple[str, float], Detection] = {}

    def add(self, event: Event, t_srv: int) -> tuple[Detection, bool]:
        self._forget_old(t_srv)

        key = (event.drone_id, event.t_drone)

        detection = self.recent.get(key)
        is_new = detection is None or abs(event.t_rx - detection.event.t_rx) > self.window_ms

        if is_new:
            detection = Detection(event, t_srv)
            self.recent[key] = detection
        
        detection.receivers[event.receiver_id] = event
        return detection, is_new

    def _forget_old(self, t_srv: int) -> None:
        self.recent = {
            key: d for key, d in self.recent.items() if t_srv - d.t_srv <= KEEP_MS
        }
