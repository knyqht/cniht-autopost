"""Writes desk/rules.json: the robot's own settings that the situation room needs, so that no weight, doubt or word is typed a second time.
Run it after a change to intel/osint/priority_geo.toml, source_registry.toml, correlate.py, signal.py, forecast.py, arms.py or leads.py, then deploy: python desk/dev/rules.py
tests/test_situation.py fails when it was forgotten."""
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from intel import arms, forecast, leads  # noqa: E402
from intel.osint import baseline, correlate, escalation, signal  # noqa: E402
from intel.osint.config import PriorityGeo, Registry  # noqa: E402

# which kind of evidence a collector gives, for a source that could not be read and so gave no signal to tell it
FAMILY = {"adsb_military": "air", "navigation_interference": "air", "ais_vessels": "sea", "proximity_activity": "proximity", "prediction_markets": "market", "defense_markets": "market",
          "satellite_imagery": "imagery", "local_media_notams": "notice", "thermal_hotspots": "thermal", "cyber_outages": "cyber", "ground_movement": "ground",
          "narrative_claims": "claim", "official_records": "claim", "telegram_public": "claim", "conflict_reports": "report"}


def rules():  # gated: it switches itself on, and only the heartbeat says whether it is. So this file stays right when the owner sets the flag or the key
    geo, reg = PriorityGeo(), Registry(env={})
    return {
        "families": list(signal.FAMILIES), "identities": sorted(signal.IDENTITIES), "doubtful": sorted(correlate.DOUBTFUL), "statements": sorted(correlate.STATEMENTS),
        "compared": {k: bool(v.get("both")) for k, v in reg.baselines.items()}, "days": baseline.LEAST, "grades": list(escalation.GRADES),
        "default_weight": geo.default, "region_weight": geo.region_weight, "regions": {k: list(v) for k, v in geo.regions.items()}, "inside": geo.inside,
        "places": [{"name": p.name, "lat": p.lat, "lon": p.lon, "weight": p.weight, "km": p.radius_km, "region": p.region} for p in geo.places.values()],
        "sources": {s["id"]: {"collector": s["collector"], "family": FAMILY[s["collector"]], "host": urlsplit(s.get("url", "")).hostname or "", "enabled": s["enabled"] or "gate" in s, **({"gated": True} if s.get("probe") else {}),
                              "credit": s.get("attribution", ""), "reliability": s["reliability"], "every": reg.collectors[s["collector"]]["every_minutes"]} for s in reg.sources},
        "chances": [list(x) for x in forecast.WORDS], "states": {k: v[1] for k, v in leads.STATES.items()}, "arms": dict(arms.KIND),
    }


def text():
    return json.dumps(rules(), ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    (ROOT / "desk" / "rules.json").write_text(text(), "utf8", newline="\n")
