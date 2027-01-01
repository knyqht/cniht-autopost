"""Median and MAD, so that one wild reading does not move what counts as normal."""
from statistics import median


def robust(values, floor):
    """(median, spread). `floor` is the smallest spread that makes sense, so a flat history does not turn a wobble into an alarm."""
    m = median(values)
    return m, max(1.4826 * median(abs(x - m) for x in values), floor)


def z(value, history, floor, least):
    """baseline_value, z_score and direction for a Signal; nothing at all with fewer than `least` earlier values."""
    if len(history) < least:
        return {}
    m, s = robust(history, floor)
    score = (value - m) / s
    return {"baseline_value": float(m), "z_score": round(score, 2), "direction": "flat" if abs(score) < 1 else "up" if score > 0 else "down"}
