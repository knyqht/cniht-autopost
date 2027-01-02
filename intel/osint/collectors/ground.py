"""People who had to move, as UNHCR counts them. Totals come every few days or weeks, so what counts is how many were added per day between two of them."""
from datetime import datetime, timedelta, timezone

from ..signal import Geo
from .base import Collector, NoReading


class GroundMovement(Collector):
    name, version, family = "ground_movement", "1.0", "ground"
    kinds = {"unhcr_flow": "refugees"}

    def refugees(self, src):
        """A total is remembered (public, it is UNHCR's own) until a newer one replaces it; only then there is a flow to tell."""
        name, out, read = f"unhcr-{src['id']}", [], 0
        known = dict(self.ctx.state.recall(name))
        for b in src["borders"]:
            r = self.ctx.fetch.get(src["url"], {"widget_id": b["widget"], "sv_id": b["situation"], "population_group": b["group"]})
            rows = r.json().get("data")
            if not rows:
                continue  # one border without a figure does not cost the others
            x, read = rows[0], read + 1
            at, total = datetime.fromisoformat(x["date"]).replace(hour=12, tzinfo=timezone.utc), int(x["individuals"])
            was = known.get(b["name"])
            if was and was["date"] < x["date"]:
                known[b["name"]] = {"date": x["date"], "total": total, "flow": (total - was["total"]) / (at.date() - datetime.fromisoformat(was["date"]).date()).days}
            elif not was:
                known[b["name"]] = {"date": x["date"], "total": total, "flow": None}
            k = known[b["name"]]
            if k["flow"] is not None and self.ctx.now - at <= timedelta(days=60):  # an old figure says nothing about now
                out.append(self.signal(src, "refugee_flow", Geo(b["name"], b["lat"], b["lon"]), k["flow"], [r.provenance], at=at, unit="people a day", attributes={"total": k["total"], "as_of": k["date"]}))
        if not read:
            raise NoReading("no border has a figure")
        self.ctx.state.note(name, known)
        return out
