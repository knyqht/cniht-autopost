"""What the robot makes nothing about (owner, 2 January 2027): India, Pakistan and Kashmir. Rules: intel/ROBOT.md.

No piece, forecast, picture or thought, and no aircraft counts of the region around them. A piece about something else that only names them is held as well: too much is held rather than too little.
What the owner makes at the desk or puts into queue/ is the owner's own and is not touched. Standard library only, because intel/room.py runs without an installation."""
import re

STATES = {"india", "pakistan", "kashmir", "jammu-and-kashmir", "azad-kashmir"}  # as `slug` writes them
REGIONS = {"South Asia"}  # of collect.REGIONS
KASHMIR = (32.2, 72.5, 37.1, 80.5)  # south, west, north, east: all of it, whoever holds which part
NAMES = re.compile(r"\b(india|indians?|pakistan|pakistanis?|kashmir|kashmiris?|jammu|srinagar|ladakh|kargil|siachen|gilgit|baltistan|muzaffarabad|pahalgam|pulwama|baramulla|kupwara|anantnag|kulgam|shopian|sopore|"
                   r"gulmarg|poonch|rajouri|udhampur|line of control|(new )?delhi|mumbai|islamabad|rawalpindi|lahore|karachi|peshawar|quetta|balochistan|punjab)\b", re.I)
# names that hold one of these words and mean something else: an ocean, peoples of the Americas, and newsrooms that stand in a source line
OTHER = re.compile(r"\bindian ocean\b|\b(american|west) indians?\b|\b(the )?times of india\b|\bpress trust of india\b|\bindia today\b|\b(the )?(new )?indian express\b|\bradio pakistan\b|"
                   r"\bpakistan (today|observer)\b|\b(greater|rising) kashmir\b|\bkashmir (reader|observer|life)\b", re.I)


def named(text):
    """The first of these places that a text names, or ""."""
    m = NAMES.search(OTHER.sub(" ", text or ""))
    return m[0] if m else ""


def state(c):
    """`c`: a state as STATES in leads.py or `slug` writes it."""
    return (c or "") in STATES


def spot(name, lat, lon):
    """A point on the map with the full name its source gives it."""
    s, w, n, e = KASHMIR
    return bool(named(name)) or s <= lat <= n and w <= lon <= e


def event(e):
    """Something alert.py found."""
    return state(e.get("country")) or state(e.get("topic")) or e.get("region") in REGIONS
