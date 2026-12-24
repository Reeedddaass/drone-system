from pydantic import BaseModel, Field


class Event(BaseModel):
    event_id: str = Field(min_length=1, max_length=64)
    receiver_id: str = Field(min_length=1, max_length=16)
    transport: str
    drone_id: str = Field(min_length=1, max_length=20)
    counter: int = Field(ge=0, le=255)
    rssi: int = Field(ge=-120, le=0)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    alt: float
    t_drone: float = Field(ge=0, le=3600)
    t_rx: int = Field(gt=0)
    operator_lat: float | None = Field(default=None, ge=-90, le=90)
    operator_lon: float | None = Field(default=None, ge=-180, le=180)


class Heartbeat(BaseModel):
    receiver_id: str = Field(min_length=1, max_length=16)
    t_rx: int = Field(gt=0)
    uptime_s: int = Field(ge=0)
