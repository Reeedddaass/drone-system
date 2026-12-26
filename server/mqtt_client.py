import os
import threading
import time

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from dedup import Deduplicator
from incidents import IncidentManager, Transition
from models import Event, Heartbeat
from storage import Storage
from alerts import Alert, AlertManager, ReceiverMonitor

MQTT_HOST = os.environ.get("MQTT_HOST", "192.168.50.1")
MQTT_PASS = os.environ["MQTT_PASS"]
DB_PATH = os.environ.get("DB_PATH", "drone.db")
STALE_MS = 5000

dedup = Deduplicator()
storage = Storage(DB_PATH)
incidents = IncidentManager(storage.next_incident_id())
alert_rules = AlertManager()
monitor = ReceiverMonitor(["rx1", "rx2"], time.time_ns() // 1_000_000)
lock = threading.Lock()

def parse_message(topic: str, payload: bytes) -> Event | Heartbeat | None:
    if topic.startswith("drones/rid/"):
        model = Event
        topic_receiver = topic.split("/")[2]
    else:
        model = Heartbeat
        topic_receiver = topic.split("/")[1]

    try:
        msg = model.model_validate_json(payload)
    except ValidationError as e:
        err = e.errors()[0]
        print(f"REJECTED {topic}: {err['loc']} {err['msg']}")
        return None

    if topic_receiver != msg.receiver_id:
        print(f"REJECTED {topic}: topic differs from receiver_id={msg.receiver_id}")
        return None

    return msg


def on_connect(client, userdata, flags, reason_code, properties):
    print(f"MQTT connected: {reason_code}")
    if not reason_code.is_failure:
        client.subscribe("drones/rid/+/events")
        client.subscribe("nodes/+/heartbeat")


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def handle_event(event: Event, t_srv: int) -> None:
    detection, is_new = dedup.add(event, t_srv)
    if is_new:
        detection.id = storage.save_detection(detection)
    storage.save_reception(detection.id, event, t_srv)
    if t_srv - event.t_rx > STALE_MS:
        return
    handle_transitions(incidents.on_event(event, t_srv))
    handle_alerts(alert_rules.check(incidents.open[event.drone_id], t_srv))


def handle_transitions(changes: list[Transition]) -> None:
    for t in changes:
        storage.save_transition(t)
        print(f"{t.rule} incident #{t.incident.id} {t.incident.drone_id}: {t.old} -> {t.new} P={t.confidence:.2f}")
        handle_alerts(alert_rules.on_transition(t))


def handle_alerts(alerts: list[Alert]) -> None:
    for a in alerts:
        storage.save_alert(a)
        print(f"ALERT {a.rule} -> {a.role}: {a.text}")


def on_message(client, userdata, message):
    t_srv = now_ms()  # first line: as close to arrival as possible
    msg = parse_message(message.topic, message.payload)
    with lock:
        if isinstance(msg, Event):
            handle_event(msg, t_srv)
        elif isinstance(msg, Heartbeat):
            storage.save_heartbeat(msg, t_srv)
            monitor.on_heartbeat(msg.receiver_id, t_srv)


def run_timer() -> None:
    """Check timeouts every second, show open incidents every 5 seconds."""
    seconds = 0
    while True:
        time.sleep(1)
        seconds += 1
        with lock:
            handle_transitions(incidents.tick(now_ms()))
            handle_alerts(monitor.tick(now_ms()))
            if seconds % 5 == 0:
                for inc in incidents.open.values():
                    print(f"   #{inc.id} {inc.drone_id} {inc.state} P={inc.confidence:.2f}")


def create_client() -> mqtt.Client:
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="server")
    client.username_pw_set("server", MQTT_PASS)
    client.on_connect = on_connect
    client.on_message = on_message
    return client


if __name__ == "__main__":
    client = create_client()
    client.connect(MQTT_HOST, 1883)
    client.loop_start()
    run_timer()
