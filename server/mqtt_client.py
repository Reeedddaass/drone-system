import os
import time

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from dedup import Deduplicator
from models import Event, Heartbeat
from storage import Storage

MQTT_HOST = os.environ.get("MQTT_HOST", "192.168.50.1")
MQTT_PASS = os.environ["MQTT_PASS"]
DB_PATH = os.environ.get("DB_PATH", "drone.db")

dedup = Deduplicator()
storage = Storage(DB_PATH)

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


def handle_event(event: Event, t_srv: int) -> None:
    detection, is_new = dedup.add(event, t_srv)
    if is_new:
        detection.id = storage.save_detection(detection)
    storage.save_reception(detection.id, event, t_srv)

    line = f"{'NEW' if is_new else 'DUP'} #{detection.id} {event.drone_id} heard by {sorted(detection.receivers)}"
    if {"rx1", "rx2"} <= detection.receivers.keys():
        diff = detection.receivers["rx1"].t_rx - detection.receivers["rx2"].t_rx
        line += f" clock diff={diff} ms"
    print(line)


def on_message(client, userdata, message):
    t_srv = time.time_ns() // 1_000_000
    msg = parse_message(message.topic, message.payload)
    if isinstance(msg, Event):
        handle_event(msg, t_srv)
    elif isinstance(msg, Heartbeat):
        storage.save_heartbeat(msg, t_srv)
        print(f"HEARTBEAT {msg.receiver_id} uptime={msg.uptime_s} s")


def create_client() -> mqtt.Client:
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="server")
    client.username_pw_set("server", MQTT_PASS)
    client.on_connect = on_connect
    client.on_message = on_message
    return client


if __name__ == "__main__":
    client = create_client()
    client.connect(MQTT_HOST, 1883)
    client.loop_forever()
