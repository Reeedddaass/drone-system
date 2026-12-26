"""S8 load test: send many valid events at a fixed rate.
Usage: MQTT_PASS=... python load.py <broker> <messages per second> <seconds>"""
import json
import os
import sys
import time

import paho.mqtt.client as mqtt

host, rate, seconds = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
run = int(time.time())

# own client ID: with "rx1" the broker would disconnect the real receiver
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="load-tool")
client.username_pw_set("rx1", os.environ["MQTT_PASS"])
client.connect(host, 1883)
client.loop_start()
time.sleep(1)
if not client.is_connected():
    sys.exit("Not connected: check the rx1 password")

total = rate * seconds
start = time.perf_counter()
for i in range(total):
    event = {
        "event_id": f"load-{run}-{i}", "receiver_id": "rx1", "transport": "mqtt",
        "drone_id": "LOAD-TEST", "counter": i % 256, "rssi": -50,
        "lat": 55.7, "lon": 21.14, "alt": 50.0,
        "t_drone": round(i % 36000 / 10, 1), "t_rx": time.time_ns() // 1_000_000,
    }
    info = client.publish("drones/rid/rx1/events", json.dumps(event))
    time.sleep(max(0, start + (i + 1) / rate - time.perf_counter()))

info.wait_for_publish(10)
took = time.perf_counter() - start
client.disconnect()
client.loop_stop()
print(f"Sent {total} messages in {took:.1f} s = {total / took:.0f} per second, run id: load-{run}")
