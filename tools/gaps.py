"""Show when a receiver was silent and whether it restarted.
Usage: python gaps.py <drone.db> <start_ms>"""
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

db = sqlite3.connect(sys.argv[1])
LT = timezone(timedelta(hours=2))   # Lithuanian winter time

for r in ("rx1", "rx2"):
    rows = db.execute(
        "SELECT t_srv, uptime_s FROM heartbeats WHERE receiver_id = ? AND t_srv >= ? ORDER BY t_srv",
        (r, int(sys.argv[2]))).fetchall()
    print(f"{r}: {len(rows)} heartbeats")
    for (t1, up1), (t2, up2) in zip(rows, rows[1:]):
        if t2 - t1 > 7000:
            reason = "RESTARTED" if up2 < up1 else "connection lost, no restart"
            print(f"   silent until {datetime.fromtimestamp(t2 / 1000, LT):%H:%M:%S} for {(t2 - t1) / 1000:.0f} s,"
                  f" uptime {up1} -> {up2} s: {reason}")
