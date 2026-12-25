import sqlite3

from dedup import Detection
from models import Event, Heartbeat
from incidents import Transition
from alerts import Alert

SCHEMA = """
CREATE TABLE IF NOT EXISTS detections (      -- one row per drone broadcast
    id INTEGER PRIMARY KEY,
    drone_id TEXT NOT NULL,
    t_drone REAL NOT NULL,
    t_srv INTEGER NOT NULL,
    lat REAL, lon REAL, alt REAL,
    operator_lat REAL, operator_lon REAL
);
CREATE TABLE IF NOT EXISTS receptions (      -- one row per receiver that heard it
    id INTEGER PRIMARY KEY,
    detection_id INTEGER NOT NULL REFERENCES detections(id),
    event_id TEXT NOT NULL,
    receiver_id TEXT NOT NULL,
    counter INTEGER NOT NULL,
    rssi INTEGER NOT NULL,
    t_rx INTEGER NOT NULL,
    t_srv INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS heartbeats (
    id INTEGER PRIMARY KEY,
    receiver_id TEXT NOT NULL,
    t_rx INTEGER NOT NULL,
    t_srv INTEGER NOT NULL,
    uptime_s INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS incidents (       -- current state of each incident
    id INTEGER PRIMARY KEY,
    drone_id TEXT NOT NULL,
    opened_at INTEGER NOT NULL,
    state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transitions (     -- full history, never changed
    id INTEGER PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id),
    rule TEXT NOT NULL,
    old_state TEXT,
    new_state TEXT NOT NULL,
    at INTEGER NOT NULL,
    confidence REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY,
    incident_id INTEGER REFERENCES incidents(id),   -- empty for R4
    rule TEXT NOT NULL,
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    at INTEGER NOT NULL
);
"""


class Storage:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def save_detection(self, d: Detection) -> int:
        e = d.event
        with self.db:
            cur = self.db.execute(
                "INSERT INTO detections (drone_id, t_drone, t_srv, lat, lon, alt, operator_lat, operator_lon)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (e.drone_id, e.t_drone, d.t_srv, e.lat, e.lon, e.alt, e.operator_lat, e.operator_lon),
            )
        return cur.lastrowid

    def save_reception(self, detection_id: int, e: Event, t_srv: int) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO receptions (detection_id, event_id, receiver_id, counter, rssi, t_rx, t_srv)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (detection_id, e.event_id, e.receiver_id, e.counter, e.rssi, e.t_rx, t_srv),
            )

    def save_heartbeat(self, h: Heartbeat, t_srv: int) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO heartbeats (receiver_id, t_rx, t_srv, uptime_s) VALUES (?, ?, ?, ?)",
                (h.receiver_id, h.t_rx, t_srv, h.uptime_s),
            )

    def next_incident_id(self) -> int:
        return self.db.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM incidents").fetchone()[0]

    def save_transition(self, t: Transition) -> None:
        inc = t.incident
        with self.db:
            self.db.execute(
                "INSERT INTO incidents (id, drone_id, opened_at, state) VALUES (?, ?, ?, ?)"
                " ON CONFLICT(id) DO UPDATE SET state = excluded.state",
                (inc.id, inc.drone_id, inc.opened_at, t.new),
            )
            self.db.execute(
                "INSERT INTO transitions (incident_id, rule, old_state, new_state, at, confidence)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (inc.id, t.rule, t.old, t.new, t.at, t.confidence),
            )

    def save_alert(self, a: Alert) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO alerts (incident_id, rule, role, text, at) VALUES (?, ?, ?, ?, ?)",
                (a.incident_id, a.rule, a.role, a.text, a.at),
            )

    def last_alerts(self, limit: int = 30) -> list[dict]:
        rows = self.db.execute(
            "SELECT id, incident_id, rule, role, text, at FROM alerts ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [dict(zip(("id", "incident_id", "rule", "role", "text", "at"), r)) for r in rows]
