"""Print everything the server decided since a given time: evidence for scenarios S1-S8.
Usage: python report.py <drone.db> <start_ms>"""
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

db = sqlite3.connect(sys.argv[1])
start = (int(sys.argv[2]),)
LT = timezone(timedelta(hours=2))

lines = [
    (at, f"{rule} incident #{inc} {drone}: {old or '-'} -> {new} P={p:.2f}")
    for at, rule, inc, drone, old, new, p in db.execute(
        "SELECT t.at, t.rule, t.incident_id, i.drone_id, t.old_state, t.new_state, t.confidence"
        " FROM transitions t JOIN incidents i ON i.id = t.incident_id WHERE t.at >= ? ORDER BY t.id", start)
] + [
    (at, f"   ALERT {rule} -> {role}: {text}")
    for at, rule, role, text in db.execute("SELECT at, rule, role, text FROM alerts WHERE at >= ? ORDER BY id", start)
]
for at, text in sorted(lines, key=lambda x: x[0]):
    print(f"{datetime.fromtimestamp(at / 1000, LT):%H:%M:%S}  {text}")

broadcasts = db.execute("SELECT COUNT(*) FROM detections WHERE t_srv >= ?", start).fetchone()[0]
messages = db.execute("SELECT COUNT(*) FROM receptions WHERE t_srv >= ?", start).fetchone()[0]
print(f"\n{messages} messages saved as {broadcasts} broadcasts")
