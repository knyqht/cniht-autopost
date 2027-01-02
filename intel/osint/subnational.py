"""Sub-national resolution: the districts the priority theaters are watched at, for forecasts that can fail.

A district has its own key ("sn:<slug>"), a parent region that must already exist, a box, and the names reports
use. It is a *forecast target only*: no collector counts into a district, and the regional boxes in
collect.REGIONS are not touched, so every baseline and z-score stays comparable with the history already stored.
An incident settles a district forecast only when it gives a place inside the box or one of the names.
Incidents are rows of the ledger (`location_geo`: a point, or only the name of a state) or anything with lat, lon or place.
"""
import re
import tomllib
from pathlib import Path

PATH = Path(__file__).with_name("subnational.toml")


def load(path=None):
    return tomllib.loads(Path(path or PATH).read_text("utf8")).get("district", {})


def validate(tax, regions):
    """Problems with a taxonomy, empty when it is sound. `regions`: the regions that exist (collect.REGIONS + priority_geo)."""
    bad = []
    for key, d in tax.items():
        if not key.startswith("sn:"):
            bad.append(f"{key}: a key must start with sn:")
        if d.get("region") not in regions:
            bad.append(f"{key}: parent region {d.get('region')!r} does not exist")
        box = d.get("box")
        if not (isinstance(box, list) and len(box) == 4 and box[0] < box[2] and box[1] < box[3]):
            bad.append(f"{key}: box must be [south, west, north, east] and well formed")
        try:
            re.compile(d.get("names", ""))
        except re.error:
            bad.append(f"{key}: names is not a regular expression")
        if not d.get("names"):
            bad.append(f"{key}: no names")
    return bad


def which(tax, lat=None, lon=None, name=None):
    """The district a place belongs to, or None. A box match is enough; a name is used when no box holds the point."""
    for key, d in tax.items():
        s, w, n, e = d["box"]
        if lat is not None and lon is not None and s <= lat <= n and w <= lon <= e:
            return key
    if name:
        for key, d in tax.items():
            if re.search(d["names"], name):
                return key
    return None


def point(incident):
    """(lat, lon), or (None, None). The ledger writes the name of a state where it knows no point."""
    at = incident.get("location_geo")
    return tuple(at) if isinstance(at, (list, tuple)) else (incident.get("lat"), incident.get("lon"))


def district(incident, tax=None):
    tax = tax if tax is not None else load()
    return which(tax, *point(incident), incident.get("place") or incident.get("location"))


def settles(forecast, incidents, tax=None):
    """True, False, or None. None when there are no incidents to judge from, or when one of them may lie in the district and does not say where: unknown stays unknown (law 5).
    The caller picks the incidents: those of the right kind, confirmed, and inside the time of the forecast."""
    if not incidents:
        return None
    key = forecast.get("region") if str(forecast.get("region", "")).startswith("sn:") else forecast.get("subnational")
    if not key:
        return None
    tax = tax if tax is not None else load()
    if key not in tax:
        return None
    found = [district(i, tax) for i in incidents]
    if key in found:
        return True
    return None if any(d is None and None in point(i) for d, i in zip(found, incidents)) else False
