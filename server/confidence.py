P_RECEIVER = 0.7
FULL_MS = 2000
ZERO_MS = 10000


def aged(p: float, age_ms: int) -> float:
    if age_ms <= FULL_MS:
        return p
    if age_ms >= ZERO_MS:
        return 0.0
    return p * (ZERO_MS - age_ms) / (ZERO_MS - FULL_MS)


def confidence(last_heard: dict[str, int], now: int) -> float:
    all_wrong = 1.0
    for t in last_heard.values():
        p = aged(P_RECEIVER, now - t)
        all_wrong *= 1 - p
    return 1 - all_wrong
