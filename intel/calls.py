"""The calls of the language model that a day holds, and how many of them are kept for the normal pieces still to come.

The desk allows CALLS a day for everything the robot asks (desk/worker.js) and begins anew at 00:00 UTC, two hours before the first normal piece. Alerts of those hours took nearly all of them,
so the later pieces found none left. Now a piece of its own time has PIECE calls kept for it, and alerts and the mind only get what is over.
The count stands in data/intel_state.json under `calls`, because it has to last from one run to the next. The calls of the mind are counted from its own lines (llm.py).
"""
from datetime import timezone

from . import llm

CALLS, PIECE = 16, 4  # PIECE: the least an assessment needs, written and checked twice


def today(state, now):
    day = f"{now.astimezone(timezone.utc):%Y-%m-%d}"
    if state.get("calls", {}).get("day") != day:
        state["calls"] = {"day": day, "made": 0, "kept": 0}
    return state["calls"]


def count(state, now, full=False):
    """One call goes out. `full`: the desk says that the day's calls are gone, whatever was counted here."""
    row = today(state, now)
    row["made"] = CALLS if full else row["made"] + 1


def keep(state, now, pieces):
    """Keep enough for so many normal pieces."""
    today(state, now)["kept"] = pieces * PIECE


def free(state, now):
    """How many calls may be made now without touching those that are kept."""
    row = today(state, now)
    return max(0, CALLS - row["made"] - len(llm.rows(now.astimezone(timezone.utc).date())) - row["kept"])
