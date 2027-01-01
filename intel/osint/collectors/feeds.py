"""RSS and Atom, read with patterns and not with an XML parser, because a hostile file can make a parser run out of memory."""
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from ...collect import plain


def _when(t):
    try:
        d = parsedate_to_datetime(t) if "," in t else datetime.fromisoformat(t.strip())
        return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def items(raw, most=200):
    out = []
    for it in re.findall(r"<(?:item|entry)\b[^>]*>([\s\S]*?)</(?:item|entry)>", raw.decode("utf8", "replace"))[:most]:
        def tag(*names):
            return next((m[1] for n in names if (m := re.search(rf"<{n}\b[^>]*>([\s\S]*?)</{n}>", it))), "")
        link = plain(tag("link")) or (m[1] if (m := re.search(r'<link [^>]*href="([^"]+)"', it)) else "")
        out.append({"title": plain(tag("title")), "text": plain(tag("content:encoded", "description", "summary", "content"))[:4000], "at": _when(tag("pubDate", "updated", "published", "dc:date")),
                    "link": link if link.startswith("https://") or link.startswith("http://") else ""})
    return out
