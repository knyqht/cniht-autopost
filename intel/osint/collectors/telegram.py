"""How often public Telegram channels speak of armed force. Built and switched off: Telegram's terms (read 2 January 2027) forbid collecting its content for any use with a language model,
and this robot uses one. Do not switch it on unless Telegram allows it in writing. It would then need `pip install telethon`, a user account and three keys.
It does not go through `Fetcher.get`, because Telegram speaks its own protocol and not HTTP; what comes back is still recorded with its time and SHA-256."""
import json
from collections import Counter
from datetime import datetime, timedelta

from ..signal import Geo
from .base import Collector, NoReading
from .language import detect


class TelegramPublic(Collector):
    name, version, family = "telegram_public", "1.0", "claim"
    kinds = {"telegram_public": "channels"}

    def messages(self, channel):
        """(raw bytes, proof): a list of {"at", "text"}. Who wrote, forwarded or answered is thrown away before anything is kept."""
        url = f"https://t.me/{channel}"
        if self.ctx.dry:
            r = self.ctx.fetch.get(url)
            return r.raw, r.provenance
        from telethon.sessions import StringSession
        from telethon.sync import TelegramClient
        key = self.ctx.registry.secret
        with TelegramClient(StringSession(key("TELEGRAM_SESSION")), int(key("TELEGRAM_API_ID")), key("TELEGRAM_API_HASH")) as c:
            rows = [{"at": m.date.isoformat(), "text": m.message or ""} for m in c.iter_messages(channel, limit=200)]
        raw = json.dumps(rows, ensure_ascii=False).encode()
        return raw, self.ctx.fetch.record(url, raw)

    def channels(self, src):
        out = []
        for c in src["channels"]:
            raw, proof = self.messages(c["channel"])
            new = [x for x in json.loads(raw) if timedelta(0) <= self.ctx.now - datetime.fromisoformat(x["at"]) <= timedelta(hours=12)]
            if not new:
                continue
            words = [w.lower() for w in c["keywords"]]
            hits = [x for x in new if any(w in x["text"].lower() for w in words)]
            geo = self.ctx.geo.region(c["region"]) if c["region"] in self.ctx.geo.regions else Geo(c["region"])
            out.append(self.signal(src, "telegram_mention", geo, len(hits), [proof], unit="posts in 12 h",
                                   attributes={"claim_provenance": f"Telegram channel {c['channel']}", "of": len(new), "languages": dict(Counter(detect(x["text"]) for x in new))}))
        if not out:
            raise NoReading("nothing new in any channel")
        return out
