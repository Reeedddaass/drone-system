from dedup import Deduplicator
from models import Event


def make_event(receiver_id="rx1", drone_id="TEST-DRONE-01", t_drone=2091.6, t_rx=1000):
    return Event(event_id=f"{receiver_id}-{t_rx}", receiver_id=receiver_id, transport="mqtt",
                 drone_id=drone_id, counter=1, rssi=-50, lat=55.7, lon=21.14, alt=50,
                 t_drone=t_drone, t_rx=t_rx)


def test_two_receivers_one_detection():
    d = Deduplicator()
    first, is_new_1 = d.add(make_event("rx1"), t_srv=1000)
    second, is_new_2 = d.add(make_event("rx2"), t_srv=1003)
    assert is_new_1 is True
    assert is_new_2 is False
    assert second is first
    assert set(first.receivers) == {"rx1", "rx2"}


def test_next_broadcast_is_new():
    d = Deduplicator()
    d.add(make_event(t_drone=2091.6), t_srv=1000)
    _, is_new = d.add(make_event(t_drone=2092.2), t_srv=1500)
    assert is_new is True


def test_two_drones_are_separate():
    d = Deduplicator()
    d.add(make_event(drone_id="TEST-DRONE-01"), t_srv=1000)
    _, is_new = d.add(make_event(drone_id="TEST-DRONE-02"), t_srv=1001)
    assert is_new is True


def test_same_t_drone_after_window_is_new():
    # transmitter restarted: its clock starts from 12:00:00 again
    d = Deduplicator()
    d.add(make_event(t_drone=1.2), t_srv=1000)
    _, is_new = d.add(make_event(t_drone=1.2), t_srv=21000)
    assert is_new is True
    assert len(d.recent) == 1  # the old one was forgotten
