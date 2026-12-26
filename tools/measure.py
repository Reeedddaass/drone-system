"""Latency, loss and clock difference for one time interval.
Usage: python measure.py <drone.db> <start_ms> [end_ms]"""
import sqlite3
import sys

db = sqlite3.connect(sys.argv[1])
start = int(sys.argv[2])
end = int(sys.argv[3]) if len(sys.argv) > 3 else 10**15
span = (start, end)


def stats(values):
    v = sorted(values)
    n = len(v)
    return f"min={v[0]} median={v[n // 2]} p95={v[int(n * 0.95)]} p99={v[int(n * 0.99)]} max={v[-1]} ms"


def broadcasts_between(a, b):
    """The counter grows by 1 with every broadcast and returns to 0 after 255.
    In a gap longer than ~128 s it makes full circles: time (2 broadcasts/s) tells how many."""
    step = (b[0] - a[0]) % 256
    circles = max(0, round(((b[2] - a[2]) / 500 - step) / 256))
    return step + 256 * circles


first, last = db.execute("SELECT MIN(t_srv), MAX(t_srv) FROM receptions WHERE t_srv BETWEEN ? AND ?", span).fetchone()
print(f"Duration: {(last - first) / 60000:.1f} min\n")

for r in ("rx1", "rx2"):
    rows = db.execute(
        "SELECT counter, t_srv - t_rx, t_rx FROM receptions"
        " WHERE receiver_id = ? AND t_srv BETWEEN ? AND ? ORDER BY t_rx", (r, *span)).fetchall()
    n = len(rows)
    delays = [x[1] for x in rows]
    sent = 1 + sum(broadcasts_between(a, b) for a, b in zip(rows, rows[1:]))
    longest = max(b[2] - a[2] for a, b in zip(rows, rows[1:])) / 1000
    print(f"{r}: received={n} sent={sent} lost={sent - n} ({100 * (sent - n) / sent:.2f} %) longest gap={longest:.1f} s")
    print(f"     delay {stats(delays)}; under 1 s: {100 * sum(d < 1000 for d in delays) / n:.2f} %")

heard = dict(db.execute(
    "SELECT k, COUNT(*) FROM (SELECT COUNT(DISTINCT receiver_id) AS k FROM receptions"
    " WHERE t_srv BETWEEN ? AND ? GROUP BY detection_id) GROUP BY k", span).fetchall())
print(f"\nBroadcasts heard by both: {heard.get(2, 0)}, by one only: {heard.get(1, 0)}")

diffs = [x[0] for x in db.execute(
    "SELECT ABS(a.t_rx - b.t_rx) FROM receptions a JOIN receptions b ON a.detection_id = b.detection_id"
    " WHERE a.receiver_id = 'rx1' AND b.receiver_id = 'rx2' AND a.t_srv BETWEEN ? AND ?", span)]
print(f"Clock difference rx1/rx2: {stats(diffs)}")
