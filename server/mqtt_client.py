import os
import time

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from models import Event, Heartbeat

MQTT_HOST = os.environ.get("MQTT_HOST", "192.168.50.1")
MQTT_PASS = os.environ["MQTT_PASS"]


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


def on_message(client, userdata, message):
    t_srv = time.time_ns() // 1_000_000
    msg = parse_message(message.topic, message.payload)
    if isinstance(msg, Event):
        print(f"EVENT {msg.receiver_id} {msg.drone_id} counter={msg.counter} delay={t_srv - msg.t_rx} ms")
    elif isinstance(msg, Heartbeat):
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
