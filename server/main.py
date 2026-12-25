import asyncio
import json
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse

import mqtt_client as core


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start MQTT and the timer together with the web server."""
    client = core.create_client()
    client.connect_async(core.MQTT_HOST, 1883) 
    client.loop_start()
    threading.Thread(target=core.run_timer, daemon=True).start()
    yield
    client.loop_stop()


app = FastAPI(lifespan=lifespan)


def snapshot() -> dict:
    """Everything the dashboard shows."""
    with core.lock:
        now = core.now_ms()
        return {
            "incidents": [
                {
                    "id": i.id,
                    "drone_id": i.drone_id,
                    "state": i.state,
                    "confidence": round(i.confidence, 2),
                    "lat": i.event.lat,
                    "lon": i.event.lon,
                    "alt": i.event.alt,
                    "silent_s": (now - i.last_seen) // 1000,
                }
                for i in core.incidents.open.values()
            ],
            "receivers": [
                {"id": r, "online": r not in core.monitor.offline, "silent_s": (now - t) // 1000}
                for r, t in core.monitor.last_beat.items()
            ],
            "alerts": core.storage.last_alerts(),
        }


@app.get("/")
def page():
    return FileResponse("dashboard.html")


@app.get("/stream")
async def stream():
    """SSE: one long answer, a new snapshot every second."""

    async def events():
        while True:
            yield f"data: {json.dumps(snapshot())}\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(events(), media_type="text/event-stream")


@app.post("/incidents/{incident_id}/accept")
def accept(incident_id: int):
    return officer_action(core.incidents.accept, incident_id)


@app.post("/incidents/{incident_id}/close")
def close(incident_id: int):
    return officer_action(core.incidents.close, incident_id)


def officer_action(action, incident_id: int) -> dict:
    with core.lock:
        changes = action(incident_id, core.now_ms())
        core.handle_transitions(changes)
    if not changes:
        raise HTTPException(409, "Not allowed in the current state")
    return {"state": changes[0].new}
