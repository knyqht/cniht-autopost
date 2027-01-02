"""The one shape every collector returns. No provenance, no signal; no identities of aircraft, ships or traders in it."""
from __future__ import annotations

import hashlib
import math
from dataclasses import asdict, dataclass, field
from datetime import datetime

# Two money markets react to one headline, so they are one family: together they must not count as two independent ones.
# report: what journalists wrote, whoever counted it: GDELT, UCDP or ACLED on one strike are one kind of evidence, because all of them read the same press.
# thermal: heat seen by weather satellites, other instruments than the cameras of `imagery`. cyber: networks measured from outside. ground: people counted at borders.
FAMILIES = ("air", "sea", "proximity", "market", "imagery", "notice", "thermal", "cyber", "ground", "report", "claim")
DIRECTIONS = ("up", "down", "flat", "unknown")
IDENTITIES = {"hex", "icao24", "flight", "callsign", "registration", "mmsi", "imo", "vessel_name", "wallet", "proxy_wallet", "trader",
              "icao", "tail", "tail_number", "squawk_aircraft", "ship_name", "vessel", "shipname", "passport", "username", "handle", "user_id", "sender", "phone",
              "designee", "person", "first_name", "last_name", "supplier_name"}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def combined(hashes) -> str:
    """One payload: its own hash. Several: the hash of the sorted hashes."""
    h = sorted(set(hashes))
    return h[0] if len(h) == 1 else digest("".join(h).encode())


def _aware(t, what):
    if not isinstance(t, datetime) or t.tzinfo is None:
        raise ValueError(f"{what} needs a time zone")


@dataclass(frozen=True)
class Geo:
    region: str
    lat: float | None = None
    lon: float | None = None

    def __post_init__(self):
        if not self.region:
            raise ValueError("a place needs a name")
        if (self.lat is None) != (self.lon is None) or self.lat is not None and not (-90 <= self.lat <= 90 and -180 <= self.lon <= 180):
            raise ValueError("bad coordinates")


@dataclass(frozen=True)
class Provenance:
    url: str  # without keys
    fetched_at: datetime
    collector: str
    version: str
    payload_sha256: str
    size: int
    fixture: bool = False  # read from a test file, not from the world

    def __post_init__(self):
        _aware(self.fetched_at, "fetched_at")
        if not (self.url and self.collector and self.version) or len(self.payload_sha256) != 64:
            raise ValueError("incomplete provenance")


@dataclass(frozen=True)
class Signal:
    source: str
    signal_type: str
    family: str
    geo: Geo
    timestamp: datetime
    observed_value: float
    confidence: float  # how far to trust the reading, not how likely an event is
    provenance: tuple[Provenance, ...]
    baseline_value: float | None = None
    z_score: float | None = None
    direction: str = "unknown"
    unit: str = ""
    flags: tuple[str, ...] = ()
    attributes: dict = field(default_factory=dict)
    provenance_hash: str = ""

    def __post_init__(self):
        if not self.provenance or not all(isinstance(p, Provenance) for p in self.provenance):
            raise ValueError("no signal without provenance")
        want = combined(p.payload_sha256 for p in self.provenance)
        if self.provenance_hash not in ("", want):
            raise ValueError("provenance_hash does not match the payloads")
        object.__setattr__(self, "provenance_hash", want)
        _aware(self.timestamp, "timestamp")
        if not self.source or not self.signal_type or self.family not in FAMILIES or self.direction not in DIRECTIONS:
            raise ValueError("unknown source, type, family or direction")
        for v in (self.observed_value, self.baseline_value, self.z_score):
            if v is not None and not math.isfinite(v):
                raise ValueError("a value is not a number")
        if self.observed_value is None or not 0 <= self.confidence <= 1:
            raise ValueError("no value, or confidence outside 0 to 1")
        if self.baseline_value is None and (self.z_score is not None or self.direction != "unknown"):
            raise ValueError("no direction or z-score without a baseline")
        if self.family == "claim" and not self.attributes.get("claim_provenance"):
            raise ValueError("a claim must say whose claim it is")
        if bad := _keys(self.attributes) & IDENTITIES:
            raise ValueError(f"identities are never stored: {sorted(bad)}")

    @property
    def is_evidence(self):
        """What a government says is a claim to be tested, never evidence."""
        return self.family != "claim"

    @property
    def is_fixture(self):
        return any(p.fixture for p in self.provenance)

    def to_dict(self):
        d = asdict(self)
        d["timestamp"] = self.timestamp.isoformat()
        d["flags"] = list(self.flags)
        d["provenance"] = [asdict(p) | {"fetched_at": p.fetched_at.isoformat()} for p in self.provenance]
        return d

    @classmethod
    def from_dict(cls, d):
        when = datetime.fromisoformat
        return cls(**d | {"geo": Geo(**d["geo"]), "timestamp": when(d["timestamp"]), "flags": tuple(d["flags"]),
                          "provenance": tuple(Provenance(**p | {"fetched_at": when(p["fetched_at"])}) for p in d["provenance"])})


def _keys(x):
    if isinstance(x, dict):
        return {str(k).lower() for k in x}.union(*map(_keys, x.values()))
    return set().union(*map(_keys, x)) if isinstance(x, (list, tuple)) else set()
